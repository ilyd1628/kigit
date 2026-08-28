from pathlib import Path

from kigit.board_parser import parse_kicad_stats
from kigit.board_stats_diff import BoardStatsDiff, _EMPTY_BOARD_STATS_DIFF, diff_board_stats
from kigit.constants import POSITION_DELTA_MM, ROTATION_DELTA_DEG
from kigit.extractor import export_netlist, export_pcb_pos, export_pcb_stats
from kigit.file_ops import find_project_files
from kigit.git_operations import add_worktree_detached
from kigit.project_diff import ProjectDiff
from kigit.schematics_diff import (
    PlacementDiff,
    _EMPTY_PLACEMENT_DIFF,
    diff_components,
    diff_netlists,
    diff_placements,
)
from kigit.schematics_parser import (
    parse_placements_from_csv,
    parse_schematic_model,
)


def _diff_board(
    c1_pcb_path: Path | None, c2_pcb_path: Path | None
) -> tuple[BoardStatsDiff, PlacementDiff]:
    """Diff board-level stats and placements when both sides have a board file.

    The board file is optional: a project without a `.kicad_pcb` (or one missing it on
    only one side) still diffs cleanly, just without the board-level sections.
    """
    if c1_pcb_path is None or c2_pcb_path is None:
        return _EMPTY_BOARD_STATS_DIFF, _EMPTY_PLACEMENT_DIFF

    c1_stats = parse_kicad_stats(export_pcb_stats(c1_pcb_path))
    c2_stats = parse_kicad_stats(export_pcb_stats(c2_pcb_path))
    board_stats_diff = diff_board_stats(c1_stats, c2_stats)

    placement_diff = diff_placements(
        parse_placements_from_csv(export_pcb_pos(c1_pcb_path)),
        parse_placements_from_csv(export_pcb_pos(c2_pcb_path)),
        POSITION_DELTA_MM,
        ROTATION_DELTA_DEG,
    )

    return board_stats_diff, placement_diff


def process_sch_file(c1_sch_path: Path, c2_sch_path: Path) -> dict:
    # builds and parses xml through the KiCad cli of the sch.
    c1 = parse_schematic_model(export_netlist(c1_sch_path))
    c2 = parse_schematic_model(export_netlist(c2_sch_path))

    # Component diff first: its renames feed the netlist diff so a renamed component
    # does not read as spurious node add/remove on every net it touches. The
    # connectivity indexes come from the same parse, so the wiring a rename is
    # checked against is exactly the wiring the netlist diff will report on.
    schematic_diff = diff_components(
        c1.components, c2.components, c1.connectivity, c2.connectivity
    )

    rename_map = {r.old.ref: r.new.ref for r in schematic_diff.renamed}

    netlist_diff = diff_netlists(c1.netlist, c2.netlist, rename_map)

    return {"net": netlist_diff, "schematic": schematic_diff}


def process_project(
    c1_ref: str,
    c2_ref: str | None,
    schematics_file_path: Path,
    pcb_file_path: Path | None,
    depth: int,
) -> ProjectDiff:
    work_tree_1 = add_worktree_detached(c1_ref)
    project_files_in_work_tree_1 = find_project_files(work_tree_1, depth)

    if not project_files_in_work_tree_1:
        raise Exception("Project files weren't found in the detached work tree!")

    c1_sch_path = project_files_in_work_tree_1.get("SCH")

    if not c1_sch_path:
        raise Exception("Schematics file wasn't found in the detached work tree!")

    c1_pcb_path = project_files_in_work_tree_1.get("PCB")

    if c2_ref is None:
        c2_sch_path = schematics_file_path
        c2_pcb_path = pcb_file_path
    else:
        work_tree_2 = add_worktree_detached(c2_ref)
        project_files_in_work_tree_2 = find_project_files(work_tree_2, depth)

        if not project_files_in_work_tree_2:
            raise Exception("Project files weren't found in the detached work tree!")

        c2_sch_path = project_files_in_work_tree_2.get("SCH")

        if not c2_sch_path:
            raise Exception("Schematics file wasn't found in the detached work tree!")

        c2_pcb_path = project_files_in_work_tree_2.get("PCB")

    sch_diff = process_sch_file(c1_sch_path, c2_sch_path)
    board_stats_diff, placement_diff = _diff_board(c1_pcb_path, c2_pcb_path)

    return ProjectDiff(
        netlist=sch_diff["net"],
        schematic=sch_diff["schematic"],
        board_stats=board_stats_diff,
        placement=placement_diff,
    )
