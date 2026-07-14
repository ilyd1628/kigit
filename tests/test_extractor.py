# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import subprocess
from pathlib import Path

import pytest

from kigit import extractor


def test_missing_schematic_raises_file_not_found(tmp_path):
    """Tests if a missing schematic file raises a file not found error."""
    with pytest.raises(FileNotFoundError):
        extractor.export_netlist(tmp_path / "does_not_exist.kicad_sch")


def test_export_returns_netlist_xml(tmp_path, monkeypatch):
    """Tests if the export xml returns a netlist xml."""
    monkeypatch.chdir(tmp_path)
    sch = tmp_path / "board.kicad_sch"
    sch.write_text("(kicad_sch)")
    xml = "<export><nets></nets></export>"

    def fake_run(cmd, **kwargs):
        out_path = Path(cmd[cmd.index("--output") + 1])
        out_path.write_text(xml, encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(extractor.subprocess, "run", fake_run)
    assert extractor.export_netlist(sch) == xml


def test_kicad_cli_failure_is_wrapped_with_stderr(tmp_path, monkeypatch):
    """Tests if a failure in the KiCad cli is shown with the standard error."""
    monkeypatch.chdir(tmp_path)
    sch = tmp_path / "board.kicad_sch"
    sch.write_text("(kicad_sch)")

    def fake_run(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd, stderr="boom: bad schematic")

    monkeypatch.setattr(extractor.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="boom: bad schematic"):
        extractor.export_netlist(sch)


def test_export_invokes_kicad_cli_netlist_export(tmp_path, monkeypatch):
    """Tests if the export triggers the KiCad cli netlist export."""
    monkeypatch.chdir(tmp_path)
    sch = tmp_path / "board.kicad_sch"
    sch.write_text("(kicad_sch)")
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        Path(cmd[cmd.index("--output") + 1]).write_text("<export/>", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(extractor.subprocess, "run", fake_run)
    extractor.export_netlist(sch)
    assert captured["cmd"][:5] == [
        "kicad-cli",
        "sch",
        "export",
        "netlist",
        "--format",
    ]
    assert "kicadxml" in captured["cmd"]


def test_missing_pcb_raises_file_not_found_for_stats(tmp_path):
    """Tests if a missing pcb file raises a file not found error."""
    with pytest.raises(FileNotFoundError):
        extractor.export_pcb_stats(tmp_path / "does_not_exist.kicad_pcb")


def test_export_pcb_stats_returns_json(tmp_path, monkeypatch):
    """Tests if the export returns the stats json as text."""
    monkeypatch.chdir(tmp_path)
    pcb = tmp_path / "board.kicad_pcb"
    pcb.write_text("(kicad_pcb)")
    stats_json = '{"board": {"area": "1200.0 mm2"}}'

    def fake_run(cmd, **kwargs):
        out_path = Path(cmd[cmd.index("--output") + 1])
        out_path.write_text(stats_json, encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(extractor.subprocess, "run", fake_run)
    assert extractor.export_pcb_stats(pcb) == stats_json


def test_pcb_stats_kicad_cli_failure_is_wrapped_with_stderr(tmp_path, monkeypatch):
    """Tests if a failure in the KiCad cli is shown with the standard error."""
    monkeypatch.chdir(tmp_path)
    pcb = tmp_path / "board.kicad_pcb"
    pcb.write_text("(kicad_pcb)")

    def fake_run(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd, stderr="boom: bad board")

    monkeypatch.setattr(extractor.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="boom: bad board"):
        extractor.export_pcb_stats(pcb)


def test_export_pcb_stats_invokes_kicad_cli_stats_export(tmp_path, monkeypatch):
    """Tests if the export triggers the KiCad cli pcb stats export."""
    monkeypatch.chdir(tmp_path)
    pcb = tmp_path / "board.kicad_pcb"
    pcb.write_text("(kicad_pcb)")
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        Path(cmd[cmd.index("--output") + 1]).write_text("{}", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(extractor.subprocess, "run", fake_run)
    extractor.export_pcb_stats(pcb)
    assert captured["cmd"][:5] == [
        "kicad-cli",
        "pcb",
        "export",
        "stats",
        "--format",
    ]
    assert "json" in captured["cmd"]


def test_missing_pcb_raises_file_not_found_for_pos(tmp_path):
    """Tests if a missing board file raises a file not found error."""
    with pytest.raises(FileNotFoundError):
        extractor.export_pcb_pos(tmp_path / "does_not_exist.kicad_pcb")


def test_export_pcb_pos_returns_csv(tmp_path, monkeypatch):
    """Tests if the position export returns the CSV kicad-cli wrote."""
    monkeypatch.chdir(tmp_path)
    pcb = tmp_path / "board.kicad_pcb"
    pcb.write_text("(kicad_pcb)")
    csv_text = "Ref,Val,Package,PosX,PosY,Rot,Side\n"

    def fake_run(cmd, **kwargs):
        out_path = Path(cmd[cmd.index("--output") + 1])
        out_path.write_text(csv_text, encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(extractor.subprocess, "run", fake_run)
    assert extractor.export_pcb_pos(pcb) == csv_text


def test_pcb_pos_cli_failure_is_wrapped_with_stderr(tmp_path, monkeypatch):
    """Tests if a failure in the KiCad cli is surfaced with the standard error."""
    monkeypatch.chdir(tmp_path)
    pcb = tmp_path / "board.kicad_pcb"
    pcb.write_text("(kicad_pcb)")

    def fake_run(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd, stderr="boom: bad board")

    monkeypatch.setattr(extractor.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="boom: bad board"):
        extractor.export_pcb_pos(pcb)


def test_export_invokes_kicad_cli_pos_export(tmp_path, monkeypatch):
    """Tests if the export triggers the KiCad cli position export as CSV in mm."""
    monkeypatch.chdir(tmp_path)
    pcb = tmp_path / "board.kicad_pcb"
    pcb.write_text("(kicad_pcb)")
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        Path(cmd[cmd.index("--output") + 1]).write_text("Ref\n", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(extractor.subprocess, "run", fake_run)
    extractor.export_pcb_pos(pcb)
    assert captured["cmd"][:5] == [
        "kicad-cli",
        "pcb",
        "export",
        "pos",
        "--format",
    ]
    assert "csv" in captured["cmd"]
    assert captured["cmd"][captured["cmd"].index("--units") + 1] == "mm"
