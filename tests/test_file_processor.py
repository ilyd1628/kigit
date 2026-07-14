# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import json
from pathlib import Path

import pytest

import kigit.file_processor as file_processor
from kigit.schematics_parser import Netlist

EMPTY_NETLIST_XML = "<export><nets></nets></export>"


def _patch_worktree_and_sch(monkeypatch):
    """Stub the git/kicad-cli side so tests only exercise process_project's wiring."""
    monkeypatch.setattr(
        file_processor, "add_worktree_detached", lambda ref: Path(f"/wt/{ref}")
    )
    monkeypatch.setattr(file_processor, "export_netlist", lambda p: EMPTY_NETLIST_XML)
    monkeypatch.setattr(file_processor, "parse_components_from_xml", lambda xml: ())
    monkeypatch.setattr(
        file_processor, "parse_netlist_from_xml", lambda xml: Netlist(nets=())
    )


def test_process_pcb_file_diffs_two_states(monkeypatch):
    """Tests if process_pcb_file exports, parses and diffs both sides."""

    def fake_export_pcb_stats(path):
        total = 42 if "c1" in str(path) else 45
        return json.dumps({"components": {"total": {"total": total}}})

    monkeypatch.setattr(file_processor, "export_pcb_stats", fake_export_pcb_stats)

    diff = file_processor.process_pcb_file(Path("c1.kicad_pcb"), Path("c2.kicad_pcb"))

    assert diff.has_changes
    by_label = {d.label: d for d in diff.stats}
    assert by_label["components"].old == 42
    assert by_label["components"].new == 45


def test_process_sch_file_returns_net_and_schematic_diffs(monkeypatch):
    """Tests if process_sch_file exports, parses and diffs both schematic sides."""
    _patch_worktree_and_sch(monkeypatch)

    result = file_processor.process_sch_file(Path("c1.kicad_sch"), Path("c2.kicad_sch"))

    assert set(result.keys()) == {"net", "schematic"}
    assert not result["net"].added
    assert not result["schematic"].added


def test_process_project_combines_sch_and_pcb_diffs(monkeypatch):
    """Tests if process_project wires the schematic and board diffs into one ProjectDiff."""
    _patch_worktree_and_sch(monkeypatch)

    def fake_find_project_files(root, depth):
        if str(root).endswith("c1"):
            return {"SCH": Path("c1.kicad_sch"), "PCB": Path("c1.kicad_pcb")}
        return {"SCH": Path("c2.kicad_sch"), "PCB": Path("c2.kicad_pcb")}

    monkeypatch.setattr(file_processor, "find_project_files", fake_find_project_files)

    def fake_export_pcb_stats(path):
        total = 42 if "c1" in str(path) else 45
        return json.dumps({"components": {"total": {"total": total}}})

    monkeypatch.setattr(file_processor, "export_pcb_stats", fake_export_pcb_stats)

    result = file_processor.process_project(
        "c1", "c2", Path("unused.kicad_sch"), Path("unused.kicad_pcb"), 2
    )

    assert result.netlist is not None
    assert result.schematic is not None
    assert result.board_stats.has_changes
    by_label = {d.label: d for d in result.board_stats.stats}
    assert by_label["components"].old == 42
    assert by_label["components"].new == 45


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

    working_sch = Path("working/board.kicad_sch")
    working_pcb = Path("working/board.kicad_pcb")
    file_processor.process_project("c1", None, working_sch, working_pcb, 2)

    assert working_pcb in seen_pcb_paths


def test_process_project_raises_when_pcb_missing_on_c1_side(monkeypatch):
    """Tests if a project without a PCB on the c1 side raises rather than silently skipping."""
    _patch_worktree_and_sch(monkeypatch)

    monkeypatch.setattr(
        file_processor,
        "find_project_files",
        lambda root, depth: {"SCH": Path("c1.kicad_sch"), "PCB": None},
    )

    with pytest.raises(Exception, match="Board file"):
        file_processor.process_project(
            "c1", "c2", Path("unused.kicad_sch"), Path("unused.kicad_pcb"), 2
        )


def test_process_project_raises_when_pcb_missing_on_c2_side(monkeypatch):
    """Tests if a project without a PCB on the c2 side raises rather than silently skipping."""
    _patch_worktree_and_sch(monkeypatch)

    def fake_find_project_files(root, depth):
        if str(root).endswith("c1"):
            return {"SCH": Path("c1.kicad_sch"), "PCB": Path("c1.kicad_pcb")}
        return {"SCH": Path("c2.kicad_sch"), "PCB": None}

    monkeypatch.setattr(file_processor, "find_project_files", fake_find_project_files)

    with pytest.raises(Exception, match="Board file"):
        file_processor.process_project(
            "c1", "c2", Path("unused.kicad_sch"), Path("unused.kicad_pcb"), 2
        )
