# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""Orchestration: decide what work is needed, do only that, and diff the results.

The ordering here is the whole performance story. Snapshots are taken from git
before anything is materialised, so a comparison with nothing to say costs two cheap
plumbing commands and starts neither a worktree nor `kicad-cli`. Only when an export
is genuinely required does a checkout happen, and then every required export is
handed to one concurrent runner rather than being taken in turn.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from kigit import timing
from kigit.board_parser import parse_kicad_stats
from kigit.board_stats_diff import BoardStatsDiff, _EMPTY_BOARD_STATS_DIFF, diff_board_stats
from kigit.constants import POSITION_DELTA_MM, ROTATION_DELTA_DEG
from kigit.export_cache import ExportCache
from kigit.extractor import ExportJob, run_exports
from kigit.file_ops import find_project_files
from kigit.git_operations import add_worktree_detached, repo_relative
from kigit.project_diff import ProjectDiff
from kigit.project_snapshot import (
    ProjectSnapshot,
    plan_exports,
    snapshot_of_ref,
    snapshot_of_worktree,
)
from kigit.schematics_diff import (
    _EMPTY_NETLIST_DIFF,
    _EMPTY_PLACEMENT_DIFF,
    _EMPTY_SCHEMATIC_DIFF,
    PlacementDiff,
    diff_components,
    diff_netlists,
    diff_placements,
)
from kigit.schematics_parser import (
    parse_placements_from_csv,
    parse_schematic_model,
)

#: Library tables at the repository root that a project may resolve symbols through.
#: Included in a sparse checkout so restricting it cannot change what KiCad sees.
_ROOT_LIBRARY_FILES = ("sym-lib-table", "fp-lib-table")


@dataclass(frozen=True)
class SidePaths:
    """Where one side's project files ended up."""

    sch: Path
    pcb: Path = None


def _resolve_side(root: Path, project_dir: str, sch_name: str, pcb_name: str, depth: int):
    """Find one side's files, preferring the path the other side used.

    Looking the project up again from scratch on the checkout side is what made
    `-d`/`-p` behave differently between the two sides: the search restarted from the
    worktree root with a depth budget measured from somewhere else, so a project the
    working tree found could be missed in the checkout. Reusing the repository-
    relative path means both sides are by construction the same project. The search
    stays as a fallback for the case that path genuinely is not there, such as a
    project that was moved between the two commits.
    """
    direct_sch = root / project_dir / sch_name if sch_name else None
    if direct_sch is not None and direct_sch.is_file():
        direct_pcb = root / project_dir / pcb_name if pcb_name else None
        return SidePaths(
            sch=direct_sch,
            pcb=direct_pcb if direct_pcb is not None and direct_pcb.is_file() else None,
        )

    found = find_project_files(root, depth)
    if not found or not found.get("SCH"):
        raise RuntimeError(
            f"No KiCad project was found in the checkout at '{root}'. Expected "
            f"'{project_dir}/{sch_name}'; if the project moved between the two states, "
            f"try pointing --search-directory at it."
        )
    return SidePaths(sch=found["SCH"], pcb=found.get("PCB"))


def _board_diffs(results: dict) -> tuple:
    """Board-level stats and placement diffs from already-exported artefacts."""
    if "stats:c1" not in results or "stats:c2" not in results:
        return _EMPTY_BOARD_STATS_DIFF, _EMPTY_PLACEMENT_DIFF

    board_stats_diff = diff_board_stats(
        parse_kicad_stats(results["stats:c1"]),
        parse_kicad_stats(results["stats:c2"]),
    )
    placement_diff = diff_placements(
        parse_placements_from_csv(results["pos:c1"]),
        parse_placements_from_csv(results["pos:c2"]),
        POSITION_DELTA_MM,
        ROTATION_DELTA_DEG,
    )
    return board_stats_diff, placement_diff


def _schematic_diffs(results: dict) -> tuple:
    """Component and netlist diffs from already-exported netlists."""
    if "netlist:c1" not in results or "netlist:c2" not in results:
        return _EMPTY_SCHEMATIC_DIFF, _EMPTY_NETLIST_DIFF

    with timing.phase("parse"):
        c1 = parse_schematic_model(results["netlist:c1"])
        c2 = parse_schematic_model(results["netlist:c2"])

    with timing.phase("diff"):
        # Component diff first: its renames feed the netlist diff so a renamed
        # component does not read as spurious node add/remove on every net it
        # touches. The connectivity indexes come from the same parse, so the wiring
        # a rename is checked against is the wiring the netlist diff reports on.
        schematic_diff = diff_components(
            c1.components, c2.components, c1.connectivity, c2.connectivity
        )
        rename_map = {r.old.ref: r.new.ref for r in schematic_diff.renamed}
        netlist_diff = diff_netlists(c1.netlist, c2.netlist, rename_map)

    return schematic_diff, netlist_diff


def process_sch_file(c1_sch_path: Path, c2_sch_path: Path) -> dict:
    """Export, parse and diff two schematics. Kept for direct, uncached use."""
    results = run_exports(
        [
            ExportJob(kind="netlist", source=c1_sch_path, label="netlist:c1"),
            ExportJob(kind="netlist", source=c2_sch_path, label="netlist:c2"),
        ],
        max_workers=1,
    )
    schematic_diff, netlist_diff = _schematic_diffs(results)
    return {"net": netlist_diff, "schematic": schematic_diff}


def process_project(
    c1_ref: str,
    c2_ref: str,
    schematics_file_path: Path,
    pcb_file_path: Path,
    depth: int,
    cache: ExportCache = None,
    max_workers: int = None,
    sparse: bool = True,
) -> ProjectDiff:
    if cache is None:
        cache = ExportCache.disabled()

    project_dir = repo_relative(schematics_file_path.parent)
    sch_name = schematics_file_path.name
    pcb_name = pcb_file_path.name if pcb_file_path else ""
    pcb_repo_path = repo_relative(pcb_file_path) if pcb_file_path else ""

    with timing.phase("snapshot"):
        old_snapshot = snapshot_of_ref(c1_ref, project_dir)
        new_snapshot = (
            snapshot_of_ref(c2_ref, project_dir)
            if c2_ref
            else snapshot_of_worktree(project_dir)
        )

    plan = plan_exports(old_snapshot, new_snapshot, pcb_repo_path)
    if plan.reason:
        timing.note(f"skipped exports: {plan.reason}")

    if not plan.anything:
        # Nothing that feeds an export differs, so there is nothing KiCad could tell
        # us that the content hashes have not already settled.
        return ProjectDiff(
            netlist=_EMPTY_NETLIST_DIFF,
            schematic=_EMPTY_SCHEMATIC_DIFF,
            board_stats=_EMPTY_BOARD_STATS_DIFF,
            placement=_EMPTY_PLACEMENT_DIFF,
        )

    sparse_paths = [project_dir, *_ROOT_LIBRARY_FILES] if sparse and project_dir else None

    with timing.phase(f"checkout:{c1_ref}"):
        work_tree_1 = add_worktree_detached(c1_ref, sparse_paths=sparse_paths)
    c1_paths = _resolve_side(work_tree_1, project_dir, sch_name, pcb_name, depth)

    if c2_ref is None:
        c2_paths = SidePaths(sch=schematics_file_path, pcb=pcb_file_path)
    else:
        with timing.phase(f"checkout:{c2_ref}"):
            work_tree_2 = add_worktree_detached(c2_ref, sparse_paths=sparse_paths)
        c2_paths = _resolve_side(work_tree_2, project_dir, sch_name, pcb_name, depth)

    jobs = []
    if plan.schematic:
        jobs.append(
            ExportJob(
                kind="netlist",
                source=c1_paths.sch,
                label="netlist:c1",
                input_sha=_schematic_signature(old_snapshot),
            )
        )
        jobs.append(
            ExportJob(
                kind="netlist",
                source=c2_paths.sch,
                label="netlist:c2",
                input_sha=_schematic_signature(new_snapshot),
            )
        )

    if plan.board and c1_paths.pcb is not None and c2_paths.pcb is not None:
        for kind in ("stats", "pos"):
            jobs.append(
                ExportJob(
                    kind=kind,
                    source=c1_paths.pcb,
                    label=f"{kind}:c1",
                    input_sha=old_snapshot.blob(pcb_repo_path),
                )
            )
            jobs.append(
                ExportJob(
                    kind=kind,
                    source=c2_paths.pcb,
                    label=f"{kind}:c2",
                    input_sha=new_snapshot.blob(pcb_repo_path),
                )
            )

    with timing.phase("exports"):
        results = run_exports(jobs, cache=cache, max_workers=max_workers)

    schematic_diff, netlist_diff = _schematic_diffs(results)
    board_stats_diff, placement_diff = _board_diffs(results)

    return ProjectDiff(
        netlist=netlist_diff,
        schematic=schematic_diff,
        board_stats=board_stats_diff,
        placement=placement_diff,
    )


def _schematic_signature(snapshot: ProjectSnapshot) -> str:
    """One hash covering every file the netlist export could read.

    Not the `.kicad_sch` blob alone: a netlist depends on child sheets and on the
    `.kicad_pro`, so keying a cached netlist on the mother file would serve a stale
    answer after a net class or a sub-sheet changed.
    """
    digest = hashlib.sha256()
    for path, sha in sorted(snapshot.schematic_inputs().items()):
        digest.update(path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(sha.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()
