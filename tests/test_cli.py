from pathlib import Path

from typer.testing import CliRunner

import kigit.cli as cli

runner = CliRunner()


def _mock_happy_path(monkeypatch, output="DIFF-OUTPUT"):
    monkeypatch.setattr(cli, "verify_dependencies", lambda *a, **k: True)
    monkeypatch.setattr(cli, "find_first_file", lambda *a, **k: Path("board.kicad_sch"))
    monkeypatch.setattr(
        cli, "get_reference_file", lambda ref, path: Path("ref.kicad_sch")
    )
    monkeypatch.setattr(cli, "export_netlist", lambda path: "<export/>")
    monkeypatch.setattr(cli, "parse_netlist_from_xml", lambda xml: object())
    monkeypatch.setattr(cli, "diff_netlists", lambda a, b: object())
    monkeypatch.setattr(cli, "generate_output", lambda diff, verbose: output)
    monkeypatch.setattr(cli, "cleanup_temp_data", lambda: None)


def test_version_prints_package_version(monkeypatch):
    monkeypatch.setattr(cli.importlib.metadata, "version", lambda name: "9.9.9")
    result = runner.invoke(cli.app, ["version"])
    assert result.exit_code == 0
    assert "9.9.9" in result.output


def test_check_health_runs_non_silent(monkeypatch):
    seen = {}
    monkeypatch.setattr(
        cli,
        "verify_dependencies",
        lambda silent=True: seen.update(silent=silent) or True,
    )
    result = runner.invoke(cli.app, ["check-health"])
    assert result.exit_code == 0
    assert seen["silent"] is False


def test_diff_happy_path_shows_output(monkeypatch):
    _mock_happy_path(monkeypatch)
    result = runner.invoke(cli.app, ["diff"])
    assert result.exit_code == 0
    assert "DIFF-OUTPUT" in result.output


def test_diff_passes_both_refs_when_given(monkeypatch):
    refs = []
    _mock_happy_path(monkeypatch)
    monkeypatch.setattr(
        cli,
        "get_reference_file",
        lambda ref, path: refs.append(ref) or Path("r.kicad_sch"),
    )
    runner.invoke(cli.app, ["diff", "-c1", "main", "-c2", "feature"])
    assert refs == ["main", "feature"]


def test_diff_no_schematic_reports_message(monkeypatch):
    monkeypatch.setattr(cli, "verify_dependencies", lambda *a, **k: True)
    monkeypatch.setattr(cli, "find_first_file", lambda *a, **k: None)
    monkeypatch.setattr(cli, "cleanup_temp_data", lambda: None)
    result = runner.invoke(cli.app, ["diff"])
    assert "No schematics file" in result.output


def test_diff_always_cleans_up_temp_data(monkeypatch):
    calls = {"n": 0}
    monkeypatch.setattr(cli, "verify_dependencies", lambda *a, **k: True)
    monkeypatch.setattr(cli, "find_first_file", lambda *a, **k: None)
    monkeypatch.setattr(
        cli, "cleanup_temp_data", lambda: calls.update(n=calls["n"] + 1)
    )
    runner.invoke(cli.app, ["diff"])
    assert calls["n"] == 1


def test_status_runs_diff(monkeypatch):
    _mock_happy_path(monkeypatch, output="STATUS-OUTPUT")
    result = runner.invoke(cli.app, ["status"])
    assert result.exit_code == 0
    assert "STATUS-OUTPUT" in result.output


def test_no_args_shows_help():
    # When given no command, the app shows help rather than erroring
    result = runner.invoke(cli.app, [])
    assert "kigit" in result.output


def test_diff_no_schematic_exits_nonzero(monkeypatch):
    monkeypatch.setattr(cli, "verify_dependencies", lambda *a, **k: True)
    monkeypatch.setattr(cli, "find_first_file", lambda *a, **k: None)
    monkeypatch.setattr(cli, "cleanup_temp_data", lambda: None)
    result = runner.invoke(cli.app, ["diff"])
    assert result.exit_code != 0
