# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""
Integration tests for process_sch_file's placement wiring. The worktree and kicad-cli
exports are mocked, so these exercise the orchestration (board discovery + placement diff)
without needing git or KiCad installed.
"""

from pathlib import Path

from kigit import file_processor

_EMPTY_NETLIST_XML = "<export><components></components><nets></nets></export>"

_POS_V1 = (
    "Ref,Val,Package,PosX,PosY,Rot,Side\n"
    '"U1","LT1762","MSOP-8",10.0,20.0,0.0,top\n'
)
_POS_V2 = (
    "Ref,Val,Package,PosX,PosY,Rot,Side\n"
    '"U1","LT1762","MSOP-8",12.0,20.0,0.0,top\n'  # moved +2mm
)


def _setup_working_project(tmp_path):
    """A working-tree schematic with a board file beside it (the c2 == None case)."""
    sch = tmp_path / "board.kicad_sch"
    sch.write_text("(kicad_sch)")
    (tmp_path / "board.kicad_pcb").write_text("(kicad_pcb)")
    return sch


def test_process_sch_file_reports_placement_changes(tmp_path, monkeypatch):
    """With a board on both sides, a moved component surfaces in the placement diff."""
    sch = _setup_working_project(tmp_path)

    monkeypatch.setattr(file_processor, "add_worktree_detached", lambda ref: tmp_path / "wt1")
    monkeypatch.setattr(
        file_processor,
        "find_project_files",
        lambda root, depth: {"SCH": tmp_path / "wt1" / "board.kicad_sch",
                             "PCB": tmp_path / "wt1" / "board.kicad_pcb"},
    )
    monkeypatch.setattr(file_processor, "export_netlist", lambda p: _EMPTY_NETLIST_XML)
    # c1 comes from the worktree, c2 from the working tree (sibling board).
    monkeypatch.setattr(
        file_processor,
        "export_pcb_pos",
        lambda p: _POS_V1 if "wt1" in str(p) else _POS_V2,
    )

    project = file_processor.process_sch_file("HEAD", None, sch, 5)

    (change,) = project.placement.changed
    assert change.new.ref == "U1"
    assert "component-moved" in change.impact_tags


def test_process_sch_file_without_board_has_empty_placement(tmp_path, monkeypatch):
    """When no board file exists, placement is empty and nothing raises (board is optional)."""
    sch = tmp_path / "board.kicad_sch"
    sch.write_text("(kicad_sch)")  # note: no board.kicad_pcb beside it

    monkeypatch.setattr(file_processor, "add_worktree_detached", lambda ref: tmp_path / "wt1")
    monkeypatch.setattr(
        file_processor,
        "find_project_files",
        lambda root, depth: {"SCH": tmp_path / "wt1" / "board.kicad_sch"},  # no PCB key
    )
    monkeypatch.setattr(file_processor, "export_netlist", lambda p: _EMPTY_NETLIST_XML)

    def _fail(_):
        raise AssertionError("export_pcb_pos must not run when there is no board file")

    monkeypatch.setattr(file_processor, "export_pcb_pos", _fail)

    project = file_processor.process_sch_file("HEAD", None, sch, 5)

    assert project.placement.added == ()
    assert project.placement.removed == ()
    assert project.placement.changed == ()
