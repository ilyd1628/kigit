# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""
Integration tests for file_processor's orchestration: worktree/board discovery, schematic
diffing, and board (stats + placement) diffing. The worktree and kicad-cli exports are
mocked, so these exercise the wiring without needing git or KiCad installed.
"""

import json
from pathlib import Path

import kigit.file_processor as file_processor
from kigit.schematics_parser import ConnectivityIndex, Netlist, SchematicModel

EMPTY_NETLIST_XML = "<export><components></components><nets></nets></export>"

_POS_V1 = (
    "Ref,Val,Package,PosX,PosY,Rot,Side\n"
    '"U1","LT1762","MSOP-8",10.0,20.0,0.0,top\n'
)
_POS_V2 = (
    "Ref,Val,Package,PosX,PosY,Rot,Side\n"
    '"U1","LT1762","MSOP-8",12.0,20.0,0.0,top\n'  # moved +2mm
)


def _patch_worktree_and_sch(monkeypatch):
    """Stub the git/kicad-cli side so tests only exercise process_project's wiring."""
    monkeypatch.setattr(
        file_processor, "add_worktree_detached", lambda ref: Path(f"/wt/{ref}")
    )
    monkeypatch.setattr(file_processor, "export_netlist", lambda p: EMPTY_NETLIST_XML)
    monkeypatch.setattr(
        file_processor,
        "parse_schematic_model",
        lambda xml: SchematicModel(
            components=(),
            netlist=Netlist(nets=()),
            connectivity=ConnectivityIndex.empty(),
        ),
    )


def _fake_export_pcb_stats(path):
    total = 42 if "c1" in str(path) else 45
    return json.dumps({"components": {"total": {"total": total}}})


def test_process_sch_file_returns_net_and_schematic_diffs(monkeypatch):
    """Tests if process_sch_file exports, parses and diffs both schematic sides."""
    _patch_worktree_and_sch(monkeypatch)

    result = file_processor.process_sch_file(Path("c1.kicad_sch"), Path("c2.kicad_sch"))

    assert set(result.keys()) == {"net", "schematic"}
    assert not result["net"].added
    assert not result["schematic"].added


def test_process_project_combines_sch_and_board_diffs(monkeypatch):
    """Tests if process_project wires the schematic, board-stats and placement diffs into one ProjectDiff."""
    _patch_worktree_and_sch(monkeypatch)

    def fake_find_project_files(root, depth):
        if str(root).endswith("c1"):
            return {"SCH": Path("c1.kicad_sch"), "PCB": Path("c1.kicad_pcb")}
        return {"SCH": Path("c2.kicad_sch"), "PCB": Path("c2.kicad_pcb")}

    monkeypatch.setattr(file_processor, "find_project_files", fake_find_project_files)
    monkeypatch.setattr(file_processor, "export_pcb_stats", _fake_export_pcb_stats)
    monkeypatch.setattr(
        file_processor,
        "export_pcb_pos",
        lambda p: _POS_V1 if "c1" in str(p) else _POS_V2,
    )

    result = file_processor.process_project(
        "c1", "c2", Path("unused.kicad_sch"), Path("unused.kicad_pcb"), 2
    )

    assert result.netlist is not None
    assert result.schematic is not None

    assert result.board_stats.has_changes
    by_label = {d.label: d for d in result.board_stats.stats}
    assert by_label["components"].old == 42
    assert by_label["components"].new == 45

    (change,) = result.placement.changed
    assert change.new.ref == "U1"
    assert "component-moved" in change.impact_tags


def test_process_project_uses_working_directory_paths_when_c2_ref_is_none(monkeypatch):
    """Tests if, with no c2 ref, the working-directory schematic and PCB paths are used."""
    _patch_worktree_and_sch(monkeypatch)

    monkeypatch.setattr(
        file_processor,
        "find_project_files",
        lambda root, depth: {"SCH": Path("c1.kicad_sch"), "PCB": Path("c1.kicad_pcb")},
    )

    seen_pcb_paths = []

    def fake_export_pcb_stats(path):
        seen_pcb_paths.append(path)
        return json.dumps({"components": {"total": {"total": 1}}})

    monkeypatch.setattr(file_processor, "export_pcb_stats", fake_export_pcb_stats)
    monkeypatch.setattr(file_processor, "export_pcb_pos", lambda p: _POS_V1)

    working_sch = Path("working/board.kicad_sch")
    working_pcb = Path("working/board.kicad_pcb")
    file_processor.process_project("c1", None, working_sch, working_pcb, 2)

    assert working_pcb in seen_pcb_paths


def test_process_project_without_board_has_empty_board_diffs(monkeypatch):
    """A project missing a PCB on either side still diffs cleanly (the board is optional)."""
    _patch_worktree_and_sch(monkeypatch)

    def _fail_stats(_):
        raise AssertionError("export_pcb_stats must not run when there is no board file")

    def _fail_pos(_):
        raise AssertionError("export_pcb_pos must not run when there is no board file")

    monkeypatch.setattr(file_processor, "export_pcb_stats", _fail_stats)
    monkeypatch.setattr(file_processor, "export_pcb_pos", _fail_pos)

    monkeypatch.setattr(
        file_processor,
        "find_project_files",
        lambda root, depth: {"SCH": Path("c1.kicad_sch"), "PCB": None},
    )

    result = file_processor.process_project(
        "c1", "c2", Path("unused.kicad_sch"), None, 2
    )

    assert result.board_stats.stats == ()
    assert not result.board_stats.has_changes
    assert result.placement.added == ()
    assert result.placement.removed == ()
    assert result.placement.changed == ()
