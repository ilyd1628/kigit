# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""file_processor's orchestration: what work it decides to do, and how it wires it up.

Git and kicad-cli are stubbed at two seams. `snapshot_of_*` decides what changed, and
`run_exports` is handed the resulting list of jobs; asserting on that list is how the
export-skipping is tested, because "which exports did it ask for" is exactly the
question. End-to-end behaviour with a real git repository lives in tests/integration.
"""

import json
from pathlib import Path

import pytest

import kigit.file_processor as file_processor
from kigit.project_snapshot import ProjectSnapshot

_NETLIST_XML = (
    "<export><components>"
    '<comp ref="U1"><value>LT1762</value><tstamps>u-u1</tstamps></comp>'
    "</components><nets>"
    '<net code="1" name="GND"><node ref="U1" pin="4" pintype="power_in"/></net>'
    "</nets></export>"
)

_POS_V1 = 'Ref,Val,Package,PosX,PosY,Rot,Side\n"U1","LT1762","MSOP-8",10.0,20.0,0.0,top\n'
_POS_V2 = 'Ref,Val,Package,PosX,PosY,Rot,Side\n"U1","LT1762","MSOP-8",12.0,20.0,0.0,top\n'

_STATS_V1 = json.dumps({"components": {"total": {"total": 42}}})
_STATS_V2 = json.dumps({"components": {"total": {"total": 45}}})

_ALL_ARTEFACTS = {
    "netlist:c1": _NETLIST_XML,
    "netlist:c2": _NETLIST_XML,
    "stats:c1": _STATS_V1,
    "stats:c2": _STATS_V2,
    "pos:c1": _POS_V1,
    "pos:c2": _POS_V2,
}

PROJECT_DIR = "hw/board"
SCH = f"{PROJECT_DIR}/board.kicad_sch"
PCB = f"{PROJECT_DIR}/board.kicad_pcb"
PRO = f"{PROJECT_DIR}/board.kicad_pro"


def _snapshot(sch="sch-1", pcb="pcb-1", pro="pro-1") -> ProjectSnapshot:
    return ProjectSnapshot(blobs={SCH: sch, PCB: pcb, PRO: pro})


@pytest.fixture
def orchestration(monkeypatch):
    """Stub git and the exporter; hand back what the run asked for.

    Returns a dict that fills in with `jobs` (what run_exports was given) and
    `checkouts` (which refs were materialised), which is what the assertions below
    are actually about.
    """
    seen = {"jobs": None, "checkouts": []}

    monkeypatch.setattr(file_processor, "repo_relative", lambda p, *a, **k: Path(p).as_posix())

    def fake_checkout(ref, project_root=Path("."), sparse_paths=None):
        seen["checkouts"].append(ref)
        seen["sparse_paths"] = sparse_paths
        return Path(f"/wt/{ref}")

    monkeypatch.setattr(file_processor, "add_worktree_detached", fake_checkout)
    monkeypatch.setattr(
        file_processor,
        "find_project_files",
        lambda root, depth: {
            "SCH": Path(root) / SCH,
            "PCB": Path(root) / PCB,
        },
    )

    def fake_run_exports(jobs, cache=None, max_workers=None):
        seen["jobs"] = list(jobs)
        seen["max_workers"] = max_workers
        return {job.label: _ALL_ARTEFACTS[job.label] for job in seen["jobs"]}

    monkeypatch.setattr(file_processor, "run_exports", fake_run_exports)
    return seen


def _set_states(monkeypatch, old: ProjectSnapshot, new: ProjectSnapshot):
    monkeypatch.setattr(file_processor, "snapshot_of_ref", lambda ref, d, *a: old if ref == "c1" else new)
    monkeypatch.setattr(file_processor, "snapshot_of_worktree", lambda d, *a: new)


def _labels(seen) -> set:
    return {job.label for job in (seen["jobs"] or ())}


def _run(**over):
    kwargs = dict(
        c1_ref="c1",
        c2_ref="c2",
        schematics_file_path=Path(SCH),
        pcb_file_path=Path(PCB),
        depth=2,
    )
    kwargs.update(over)
    return file_processor.process_project(**kwargs)


# --- wiring -----------------------------------------------------------------------


def test_combines_schematic_board_and_placement_diffs(monkeypatch, orchestration):
    """Everything changed, so everything is exported and every section is populated."""
    _set_states(monkeypatch, _snapshot(), _snapshot(sch="sch-2", pcb="pcb-2"))

    result = _run()

    assert _labels(orchestration) == set(_ALL_ARTEFACTS)
    assert result.netlist is not None and result.schematic is not None

    by_label = {d.label: d for d in result.board_stats.stats}
    assert by_label["components"].old == 42
    assert by_label["components"].new == 45

    (change,) = result.placement.changed
    assert change.new.ref == "U1"
    assert "component-moved" in change.impact_tags


def test_working_tree_paths_are_used_when_there_is_no_second_ref(
    monkeypatch, orchestration
):
    """With no -c2 the second side is the files on disk, not a checkout."""
    _set_states(monkeypatch, _snapshot(), _snapshot(sch="sch-2", pcb="pcb-2"))

    _run(c2_ref=None)

    assert orchestration["checkouts"] == ["c1"]
    sources = {job.label: job.source for job in orchestration["jobs"]}
    assert sources["netlist:c2"] == Path(SCH)
    assert sources["pos:c2"] == Path(PCB)


def test_a_project_without_a_board_exports_no_board_artefacts(
    monkeypatch, orchestration
):
    """The board is optional; its absence must not break the schematic diff."""
    _set_states(
        monkeypatch,
        ProjectSnapshot(blobs={SCH: "sch-1", PRO: "pro-1"}),
        ProjectSnapshot(blobs={SCH: "sch-2", PRO: "pro-1"}),
    )
    monkeypatch.setattr(
        file_processor,
        "find_project_files",
        lambda root, depth: {"SCH": Path(root) / SCH, "PCB": None},
    )

    result = _run(pcb_file_path=None)

    assert _labels(orchestration) == {"netlist:c1", "netlist:c2"}
    assert result.board_stats.stats == ()
    assert result.placement.changed == ()


def test_process_sch_file_still_diffs_two_schematics_directly(monkeypatch):
    """The narrow entry point keeps working for a plain two-file comparison."""
    monkeypatch.setattr(
        file_processor,
        "run_exports",
        lambda jobs, cache=None, max_workers=None: {
            job.label: _NETLIST_XML for job in jobs
        },
    )

    result = file_processor.process_sch_file(Path("c1.kicad_sch"), Path("c2.kicad_sch"))

    assert set(result.keys()) == {"net", "schematic"}
    assert not result["net"].added
    assert not result["schematic"].added


# --- deciding what not to do ------------------------------------------------------


def test_identical_states_export_nothing_and_check_nothing_out(
    monkeypatch, orchestration
):
    """The cheapest possible run: two content hashes and an empty diff.

    In a repository where hardware is one corner of a larger tree, this is the most
    common outcome of all.
    """
    _set_states(monkeypatch, _snapshot(), _snapshot())

    result = _run()

    assert orchestration["jobs"] is None
    assert orchestration["checkouts"] == []
    assert not result.schematic.added and not result.netlist.added
    assert not result.board_stats.has_changes


def test_an_unchanged_board_skips_four_exports(monkeypatch, orchestration):
    """Only the schematic moved, so the position and stats exports cannot differ."""
    _set_states(monkeypatch, _snapshot(), _snapshot(sch="sch-2"))

    _run()

    assert _labels(orchestration) == {"netlist:c1", "netlist:c2"}


def test_an_unchanged_schematic_skips_both_netlist_exports(monkeypatch, orchestration):
    """Only the board moved."""
    _set_states(monkeypatch, _snapshot(), _snapshot(pcb="pcb-2"))

    _run()

    assert _labels(orchestration) == {"stats:c1", "stats:c2", "pos:c1", "pos:c2"}


def test_a_changed_project_file_re_exports_the_netlist(monkeypatch, orchestration):
    """Net classes live in the .kicad_pro, so the netlist can change when the
    .kicad_sch has not. Gating on the schematic file alone would serve stale data."""
    _set_states(monkeypatch, _snapshot(), _snapshot(pro="pro-2"))

    _run()

    assert "netlist:c1" in _labels(orchestration)


# --- cache keys -------------------------------------------------------------------


def test_the_netlist_cache_key_covers_every_schematic_input(monkeypatch, orchestration):
    """Two states differing only in the .kicad_pro must not share a cached netlist."""
    _set_states(monkeypatch, _snapshot(), _snapshot(pro="pro-2"))

    _run()

    keys = {job.label: job.input_sha for job in orchestration["jobs"]}
    assert keys["netlist:c1"] != keys["netlist:c2"]


def test_the_board_cache_key_is_the_board_blob(monkeypatch, orchestration):
    _set_states(monkeypatch, _snapshot(), _snapshot(pcb="pcb-2"))

    _run()

    keys = {job.label: job.input_sha for job in orchestration["jobs"]}
    assert keys["stats:c1"] == "pcb-1"
    assert keys["stats:c2"] == "pcb-2"


# --- both sides resolve the same project ------------------------------------------


def test_both_sides_use_the_same_repository_relative_path(monkeypatch, orchestration):
    """0.0.7 re-ran the project search inside the checkout from its own root, with a
    depth budget measured from somewhere else, so the two sides could disagree about
    which project - or whether there was one at all."""
    _set_states(monkeypatch, _snapshot(), _snapshot(sch="sch-2"))

    def _no_searching(root, depth):
        raise AssertionError("the checkout side must not search for the project again")

    monkeypatch.setattr(file_processor, "find_project_files", _no_searching)
    monkeypatch.setattr(Path, "is_file", lambda self: True)

    _run()

    sources = {job.label: job.source for job in orchestration["jobs"]}
    assert sources["netlist:c1"] == Path("/wt/c1") / SCH
    assert sources["netlist:c2"] == Path("/wt/c2") / SCH


def test_the_checkout_is_restricted_to_the_project_directory(
    monkeypatch, orchestration
):
    """A sparse checkout keeps the cost proportional to the project, not the repo."""
    _set_states(monkeypatch, _snapshot(), _snapshot(sch="sch-2"))

    _run()

    assert PROJECT_DIR in orchestration["sparse_paths"]
    # Library tables a project may resolve symbols through live at the repo root, so
    # restricting the checkout must not hide them.
    assert "sym-lib-table" in orchestration["sparse_paths"]


def test_sparse_can_be_turned_off(monkeypatch, orchestration):
    _set_states(monkeypatch, _snapshot(), _snapshot(sch="sch-2"))

    _run(sparse=False)

    assert orchestration["sparse_paths"] is None
