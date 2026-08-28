# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""End-to-end runs of `kigit diff` against a real git repository.

These cover the layer the unit suite mocks away: project discovery, worktree
lifecycle, temp-file handling and cleanup. Only `kicad-cli` is faked.
"""

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _text(result) -> str:
    return _ANSI.sub("", result.output)


def _flat(result) -> str:
    """Output with rich's box drawing and line wrapping flattened away.

    Typer renders errors inside a bordered panel wrapped to the terminal width, so a
    message long enough to be useful is never on one line.
    """
    stripped = _text(result).replace("\u2502", " ")
    return " ".join(stripped.split())


# --- the happy path ---------------------------------------------------------------


def test_diff_between_two_commits_reports_the_component_change(
    project, fake_kicad_cli, run
):
    result = run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "-v")

    assert result.exit_code == 0, _text(result)
    out = _text(result)
    assert "R4" in out
    assert "10k → 4k7" in out


def test_diff_surfaces_the_lcsc_field_change(project, fake_kicad_cli, run):
    """The lead developer's stated use case: seeing when a part number moves."""
    result = run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "-v")

    out = _text(result)
    assert "LCSC: C25744 → C999999" in out
    # LCSC is a sourcing field, not the unrecognised-field fallback.
    assert "sourcing-change" in out


def test_diff_against_the_working_tree_sees_uncommitted_edits(
    project, fake_kicad_cli, run
):
    project.write(sch="moved-part")

    result = run("diff", "-v")

    assert result.exit_code == 0, _text(result)
    out = _text(result)
    assert "R9" in out


def test_identical_states_report_no_changes(project, fake_kicad_cli, run):
    result = run("diff", "-c1", "HEAD", "-c2", "HEAD")

    assert result.exit_code == 0, _text(result)
    assert "No semantically meaningful changes to show." in _text(result)


# --- the rename gate, end to end --------------------------------------------------


def test_a_part_recreated_on_different_nets_is_not_narrated_as_a_rename(
    project, fake_kicad_cli, run
):
    """Epic A's regression, exercised through the real pipeline.

    `moved-part` deletes R4 and creates R9 with the same value and footprint but on
    only one of the two nets. 0.0.7 called that a rename.
    """
    project.write(sch="moved-part")

    result = run("diff", "-v")

    out = _text(result)
    assert "renamed" not in out
    assert "component added" in out and "component removed" in out


# --- discovery and arguments ------------------------------------------------------


def test_a_nested_project_is_found_from_the_repository_root(
    project, fake_kicad_cli, run
):
    """The project sits two levels down, at the default search depth."""
    result = run("diff", "-c1", "HEAD~1", "-c2", "HEAD")
    assert result.exit_code == 0, _text(result)


def test_an_unknown_commit_is_rejected_before_any_export(
    project, fake_kicad_cli, run
):
    result = run("diff", "-c1", "no-such-ref")

    assert result.exit_code != 0
    assert fake_kicad_cli.exports() == []


def test_a_negative_search_depth_is_rejected(project, fake_kicad_cli, run):
    result = run("diff", "-p", "-1")

    assert result.exit_code != 0
    assert fake_kicad_cli.exports() == []


# --- lifecycle --------------------------------------------------------------------


def test_temporary_directories_are_cleaned_up(project, fake_kicad_cli, run):
    run("diff", "-c1", "HEAD~1", "-c2", "HEAD")

    for leftover in (".kigit_temp", ".kigit_netlist_temp", ".kigit_stats_temp"):
        assert not (project.root / leftover).exists(), leftover


def test_no_worktrees_are_left_registered(project, fake_kicad_cli, run):
    run("diff", "-c1", "HEAD~1", "-c2", "HEAD")

    listed = project.git("worktree", "list")
    assert listed.strip().count("\n") == 0, listed


def test_a_failing_export_exits_non_zero_and_still_cleans_up(
    project, fake_kicad_cli, run, monkeypatch
):
    monkeypatch.setenv("KIGIT_FAKE_FAIL", "boom")

    result = run("diff", "-c1", "HEAD~1", "-c2", "HEAD")

    assert result.exit_code != 0
    assert not (project.root / ".kigit_temp").exists()


def test_two_runs_in_a_row_both_succeed(project, fake_kicad_cli, run):
    """A stale temp directory from a previous run must not affect the next one."""
    first = run("diff", "-c1", "HEAD~1", "-c2", "HEAD")
    second = run("diff", "-c1", "HEAD~1", "-c2", "HEAD")

    assert first.exit_code == 0, _text(first)
    assert second.exit_code == 0, _text(second)
    assert _text(first) == _text(second)


# --- the exports themselves -------------------------------------------------------


def test_each_side_gets_its_own_export(project, fake_kicad_cli, run):
    """Both sides must be exported from their own input, not share a temp path.

    0.0.7 wrote every netlist export to `.kigit_netlist_temp/netlist.xml` and only
    worked because each side was read back before the next overwrote it.
    """
    run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "-v")

    assert fake_kicad_cli.export_count("sch", "netlist") == 2
    outputs = {
        call[call.index("--output") + 1]
        for call in fake_kicad_cli.exports()
        if "netlist" in call
    }
    assert len(outputs) == 2, f"both netlist exports wrote to {outputs}"


def test_check_health_reports_a_healthy_environment(project, fake_kicad_cli, run):
    result = run("check-health")

    assert result.exit_code == 0
    assert "All dependencies OK" in _text(result)


# --- detail levels, end to end ----------------------------------------------------


def test_the_default_view_counts_without_naming(project, fake_kicad_cli, run):
    out = _text(run("diff", "-c1", "HEAD~1", "-c2", "HEAD"))

    assert "2 components changed" in out
    assert "Changed Components:" not in out
    assert "run with -v " in out


def test_v_names_the_changed_fields(project, fake_kicad_cli, run):
    out = _text(run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "-v"))

    assert "Changed Components:" in out
    assert "LCSC: C25744 → C999999" in out
    assert "run with -vv" in out


def test_vv_adds_the_per_pin_detail_and_stops_hinting(project, fake_kicad_cli, run):
    project.write(sch="moved-part")
    out = _text(run("diff", "-vv"))

    assert "pin" in out
    assert "run with -" not in out


def test_each_level_contains_the_one_below_it(project, fake_kicad_cli, run):
    """The counters that answer 'can I commit this?' are never buried."""
    summary = _text(run("diff", "-c1", "HEAD~1", "-c2", "HEAD")).splitlines()[0]

    for level in ("-v", "-vv"):
        assert summary in _text(run("diff", "-c1", "HEAD~1", "-c2", "HEAD", level))


# --- the same tests, against a real KiCad when one is available --------------------


@pytest.mark.requires_kicad
def test_real_kicad_cli_exports_a_parseable_netlist(tmp_path):
    """Guards our assumptions about KiCad 10's actual output.

    Skipped unless `kicad-cli` is genuinely installed. The fake stub cannot tell us
    that the real one still emits `<property>` elements for custom fields, or that
    `--format kicadxml` still means what we think it means.
    """
    import shutil
    import subprocess

    from kigit.schematics_parser import parse_schematic_model

    if shutil.which("kicad-cli") is None:
        pytest.skip("kicad-cli is not installed")

    source = Path("tests/fixtures/my_project.kicad_sch").resolve()
    output = tmp_path / "netlist.xml"
    subprocess.run(
        [
            "kicad-cli", "sch", "export", "netlist",
            "--format", "kicadxml",
            "--output", str(output),
            str(source),
        ],
        check=True,
        capture_output=True,
    )

    model = parse_schematic_model(output.read_text(encoding="utf-8"))
    assert model.components
    assert model.connectivity.has_data


# --- search directory and depth ---------------------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        ["-d", "hw/board", "-p", "0"],
        ["-d", "hw", "-p", "1"],
        ["-d", "hw/board"],
        ["-p", "5"],
    ],
)
def test_search_directory_and_depth_apply_to_both_states(
    project, fake_kicad_cli, run, args
):
    """0.0.7 applied -d and -p to the working tree only.

    The checked-out side searched again from its own root with a depth budget measured
    from somewhere else, so `-d hw/board -p 0` found the project on one side and
    failed on the other with "Project files weren't found in the detached work tree!".
    """
    result = run("diff", "-c1", "HEAD~1", "-c2", "HEAD", *args)

    assert result.exit_code == 0, _text(result)
    assert "2 components changed" in _text(result)


def test_running_from_inside_the_project_directory_works(
    project, fake_kicad_cli, run, monkeypatch
):
    """Paths are resolved relative to the repository root, not the shell's cwd."""
    monkeypatch.chdir(project.root / project.SUBDIR)

    result = run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "-p", "0")

    assert result.exit_code == 0, _text(result)
    assert "2 components changed" in _text(result)


def test_a_search_directory_outside_the_repository_is_rejected(
    project, fake_kicad_cli, run
):
    result = run("diff", "-d", "no/such/place")

    assert result.exit_code != 0
    assert fake_kicad_cli.exports() == []


def test_running_outside_a_repository_says_so(tmp_path, fake_kicad_cli, run, monkeypatch):
    """The first thing a new user does wrong.

    Every other question kigit asks git assumes it is in a repository, so without an
    explicit check this surfaced as "Commit HEAD doesn't exist in this repository",
    which sends people looking for the wrong problem.
    """
    monkeypatch.chdir(tmp_path)

    result = run("diff")

    assert result.exit_code != 0
    assert "isn't inside a Git repository" in _flat(result)
    assert fake_kicad_cli.exports() == []
