# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from pathlib import Path

import pytest
from typer.testing import CliRunner

import kigit.argument_validators as av
import kigit.cli as cli
from kigit.argument_validators import commit_ref_callback
from kigit.file_ops import cleanup_temp_data, find_project_files
from kigit.file_processor import process_project
from kigit.git_operations import build_diff_header, commit_exists_in_repo
from kigit.health_checker import verify_dependencies
from kigit.output_generator import generate_project_output
from kigit.project_diff import ProjectDiff
from kigit.schematics_diff import NetlistDiff, SchematicDiff

runner = CliRunner()

EMPTY_PROJECT_DIFF = ProjectDiff(
    netlist=NetlistDiff(
        added=frozenset(), removed=frozenset(), changed=frozenset(), renamed=frozenset()
    ),
    schematic=SchematicDiff(added=(), removed=(), changed=()),
)


@pytest.fixture(autouse=True)
def _isolate_git(monkeypatch):
    """Make the validator callbacks independent of the host's git state."""
    monkeypatch.setattr(av, "commit_exists_in_repo", lambda *a, **k: True)
    monkeypatch.setattr(av, "path_exists_in_repo", lambda *a, **k: True)


def _mock_happy_path(monkeypatch, output="DIFF-OUTPUT"):
    """Mocks the happy path."""
    monkeypatch.setattr(cli, verify_dependencies.__name__, lambda *a, **k: True)
    monkeypatch.setattr(
        cli,
        find_project_files.__name__,
        lambda *a, **k: {
            "PRO": Path("board.kicad_pro"),
            "SCH": Path("board.kicad_sch"),
            "PCB": Path("board.kicad_pcb"),
        },
    )

    monkeypatch.setattr(
        cli,
        process_project.__name__,
        lambda *a, **k: EMPTY_PROJECT_DIFF,
    )

    monkeypatch.setattr(
        cli,
        generate_project_output.__name__,
        lambda diff, detail, header=None: output,
    )
    # Keep the CLI tests hermetic: no real git calls for the comparison header.
    monkeypatch.setattr(cli, build_diff_header.__name__, lambda *a, **k: None)
    monkeypatch.setattr(cli, cleanup_temp_data.__name__, lambda *a, **k: None)
    # The export cache reaches for git and kicad-cli; the CLI tests are hermetic.
    monkeypatch.setattr(cli.ExportCache, "enabled_for", classmethod(lambda cls, *a: cls.disabled()))


def test_version_prints_package_version(monkeypatch):
    """Tests if the version is printed correct."""
    monkeypatch.setattr(cli.importlib.metadata, "version", lambda name: "9.9.9")
    result = runner.invoke(cli.app, ["version"])
    assert result.exit_code == 0
    assert "9.9.9" in result.output


def test_check_health_runs_non_silent(monkeypatch):
    """Test if check_health runs in non silent mode."""
    seen = {}
    monkeypatch.setattr(
        cli,
        verify_dependencies.__name__,
        lambda silent=True: seen.update(silent=silent) or True,
    )
    result = runner.invoke(cli.app, ["check-health"])
    assert result.exit_code == 0
    assert seen["silent"] is False


def test_diff_happy_path_shows_output(monkeypatch):
    """Tests if the happy path (ideal errorfree process run) shows an output."""
    _mock_happy_path(monkeypatch)
    result = runner.invoke(cli.app, ["diff"])
    assert result.exit_code == 0
    assert "DIFF-OUTPUT" in result.output


def test_diff_passes_both_refs_when_given(monkeypatch):
    """Tests if the diff parses both references when given 2."""
    refs = []
    _mock_happy_path(monkeypatch)

    monkeypatch.setattr(
        cli,
        process_project.__name__,
        lambda c1_ref, c2_ref, sch_path, pcb_path, depth, **k: (
            refs.append(c1_ref) or refs.append(c2_ref) or EMPTY_PROJECT_DIFF
        ),
    )

    monkeypatch.setattr(
        f"{commit_ref_callback.__module__}.{commit_exists_in_repo.__name__}",
        lambda *a, **k: True,
    )
    runner.invoke(cli.app, ["diff", "-c1", "main", "-c2", "feature"])
    assert refs == ["main", "feature"]


def test_diff_passes_comparison_header_to_output(monkeypatch):
    """The header built from the two refs reaches the output generator."""
    _mock_happy_path(monkeypatch)
    sentinel = object()
    refs, captured = [], {}
    monkeypatch.setattr(
        cli,
        build_diff_header.__name__,
        lambda c1, c2: refs.extend((c1, c2)) or sentinel,
    )
    monkeypatch.setattr(
        cli,
        generate_project_output.__name__,
        lambda diff, detail, header=None: captured.update(header=header) or "OUT",
    )

    result = runner.invoke(cli.app, ["diff", "-c1", "main", "-c2", "feature"])
    assert result.exit_code == 0
    assert refs == ["main", "feature"]
    assert captured["header"] is sentinel


def test_diff_no_schematic_reports_message(monkeypatch):
    """Tests if no schematic file found results in a No schematics file message."""
    monkeypatch.setattr(cli, verify_dependencies.__name__, lambda *a, **k: True)
    monkeypatch.setattr(
        cli,
        find_project_files.__name__,
        lambda a, b: {"PRO": Path("board.kicad_pro"), "SCH": None, "PCB": None},
    )
    monkeypatch.setattr(
        cli,
        process_project.__name__,
        lambda c1_ref, c2_ref, sch_path, pcb_path, depth, **k: None,
    )
    monkeypatch.setattr(cli, cleanup_temp_data.__name__, lambda *a, **k: None)
    # The export cache reaches for git and kicad-cli; the CLI tests are hermetic.
    monkeypatch.setattr(cli.ExportCache, "enabled_for", classmethod(lambda cls, *a: cls.disabled()))
    result = runner.invoke(cli.app, ["diff"])
    assert "No schematics file" in result.output


def test_diff_without_board_still_succeeds(monkeypatch):
    """Tests that a project without a PCB file diffs cleanly (the board is optional)."""
    monkeypatch.setattr(cli, verify_dependencies.__name__, lambda *a, **k: True)
    monkeypatch.setattr(
        cli,
        find_project_files.__name__,
        lambda a, b: {
            "PRO": Path("board.kicad_pro"),
            "SCH": Path("board.kicad_sch"),
            "PCB": None,
        },
    )
    seen_pcb_paths = []
    monkeypatch.setattr(
        cli,
        process_project.__name__,
        lambda c1_ref, c2_ref, sch_path, pcb_path, depth, **k: (
            seen_pcb_paths.append(pcb_path) or EMPTY_PROJECT_DIFF
        ),
    )
    monkeypatch.setattr(cli, build_diff_header.__name__, lambda *a, **k: None)
    monkeypatch.setattr(
        cli, generate_project_output.__name__, lambda diff, detail, header=None: "OUT"
    )
    monkeypatch.setattr(cli, cleanup_temp_data.__name__, lambda *a, **k: None)
    # The export cache reaches for git and kicad-cli; the CLI tests are hermetic.
    monkeypatch.setattr(cli.ExportCache, "enabled_for", classmethod(lambda cls, *a: cls.disabled()))
    result = runner.invoke(cli.app, ["diff"])
    assert result.exit_code == 0
    assert seen_pcb_paths == [None]


def test_diff_always_cleans_up_temp_data(monkeypatch):
    """Tests if the diff always cleans up the generated temporal data."""
    calls = {"n": 0}
    monkeypatch.setattr(cli, verify_dependencies.__name__, lambda *a, **k: True)
    monkeypatch.setattr(cli, find_project_files.__name__, lambda *a, **k: None)
    monkeypatch.setattr(
        cli, cleanup_temp_data.__name__, lambda *a, **k: calls.update(n=calls["n"] + 1)
    )
    runner.invoke(cli.app, ["diff"])
    assert calls["n"] == 1


def test_no_args_shows_help():
    """Tests when given no command, the app shows help rather than erroring."""
    result = runner.invoke(cli.app, [])
    assert "kigit" in result.output


def test_diff_no_schematic_exits_nonzero(monkeypatch):
    """Tests if with not schematic file it exits in a non zero code."""
    monkeypatch.setattr(cli, verify_dependencies.__name__, lambda *a, **k: True)
    monkeypatch.setattr(cli, find_project_files.__name__, lambda *a, **k: None)
    monkeypatch.setattr(cli, cleanup_temp_data.__name__, lambda *a, **k: None)
    # The export cache reaches for git and kicad-cli; the CLI tests are hermetic.
    monkeypatch.setattr(cli.ExportCache, "enabled_for", classmethod(lambda cls, *a: cls.disabled()))
    result = runner.invoke(cli.app, ["diff"])
    assert result.exit_code != 0


# --- detail levels ----------------------------------------------------------------


def _capture_detail(monkeypatch):
    """Run the happy path but record which Detail level the renderer was handed."""
    seen = {}
    _mock_happy_path(monkeypatch)
    monkeypatch.setattr(
        cli,
        generate_project_output.__name__,
        lambda diff, detail, header=None: seen.update(detail=detail) or "OUT",
    )
    return seen


@pytest.mark.parametrize(
    "args,expected",
    [
        ([], cli.Detail.SUMMARY),
        (["-v"], cli.Detail.NAMES),
        (["--verbose"], cli.Detail.NAMES),
        (["-vv"], cli.Detail.FULL),
        (["-v", "-v"], cli.Detail.FULL),
        (["--verbose", "--verbose"], cli.Detail.FULL),
        (["-vvv"], cli.Detail.FULL),
    ],
)
def test_repeated_verbose_flags_select_the_detail_level(monkeypatch, args, expected):
    seen = _capture_detail(monkeypatch)

    result = runner.invoke(cli.app, ["diff", *args])

    assert result.exit_code == 0, result.output
    assert seen["detail"] is expected
