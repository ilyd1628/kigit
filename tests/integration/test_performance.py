# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""What the performance work is allowed to change, and what it must not.

Every optimisation here removes a `kicad-cli` invocation. The only honest way to test
that is to count the invocations, which is what the fake CLI's call log is for. None
of these tests assert on wall-clock time: a timing assertion in CI is a flaky test
wearing a benchmark's clothes.

The correctness half matters more than the counting half. An optimisation that skips
an export it should have run produces a *wrong diff*, silently, so each skip test is
paired with a test that the answer is unchanged.
"""

import re

import pytest

pytestmark = pytest.mark.integration

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _text(result) -> str:
    return _ANSI.sub("", result.output)


# --- not doing work that cannot matter --------------------------------------------


def test_an_unchanged_project_launches_kicad_zero_times(project, fake_kicad_cli, run):
    """The most common outcome in a mixed software and hardware repository.

    Nothing under the project directory differs, so there is nothing KiCad could say
    that the content hashes have not already settled.
    """
    result = run("diff", "-c1", "HEAD", "-c2", "HEAD")

    assert result.exit_code == 0, _text(result)
    assert fake_kicad_cli.exports() == []
    assert "No semantically meaningful changes to show." in _text(result)


def test_an_unrelated_commit_launches_kicad_zero_times(project, fake_kicad_cli, run):
    """A commit that touches no hardware file at all."""
    (project.root / "unrelated.py").write_text("# edited\n", encoding="utf-8")
    project.commit("software only")

    result = run("diff", "-c1", "HEAD~1", "-c2", "HEAD")

    assert result.exit_code == 0, _text(result)
    assert fake_kicad_cli.exports() == []


def test_an_unchanged_board_skips_the_board_exports(project, fake_kicad_cli, run):
    """Only the schematic moved between these two commits."""
    run("diff", "-c1", "HEAD~1", "-c2", "HEAD")

    assert fake_kicad_cli.export_count("sch", "netlist") == 2
    assert fake_kicad_cli.export_count("pcb", "pos") == 0
    assert fake_kicad_cli.export_count("pcb", "stats") == 0


def test_an_unchanged_schematic_skips_the_netlist_exports(project, fake_kicad_cli, run):
    """Only the board moved."""
    project.write(pcb="reworked")
    project.commit("rework the board")

    run("diff", "-c1", "HEAD~1", "-c2", "HEAD")

    assert fake_kicad_cli.export_count("sch", "netlist") == 0
    assert fake_kicad_cli.export_count("pcb", "pos") == 2
    assert fake_kicad_cli.export_count("pcb", "stats") == 2


def test_skipping_the_board_exports_does_not_change_the_answer(
    project, fake_kicad_cli, run
):
    """The correctness half: a skipped export must be an export that could not
    have said anything."""
    with_skipping = _text(run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "-vv"))
    baseline = _text(run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "-vv", "--no-cache"))

    assert with_skipping == baseline


def test_a_changed_project_file_still_re_exports_the_netlist(
    project, fake_kicad_cli, run
):
    """Net classes live in the .kicad_pro, so the netlist can change when the
    schematic has not. Gating on the .kicad_sch alone would serve stale net classes -
    which is a trap this project has fallen into before."""
    (project.root / project.SUBDIR / "proj.kicad_pro").write_text(
        '{"net_settings": {}}\n', encoding="utf-8"
    )
    project.commit("change net classes")

    run("diff", "-c1", "HEAD~1", "-c2", "HEAD")

    assert fake_kicad_cli.export_count("sch", "netlist") == 2


def test_an_untracked_sheet_is_not_mistaken_for_no_change(
    project, fake_kicad_cli, run
):
    """A freshly drawn sub-sheet is in no commit, but kicad-cli will read it off
    disk. Comparing only tracked files would call this an empty diff."""
    (project.root / project.SUBDIR / "power.kicad_sch").write_text(
        "base\n", encoding="utf-8"
    )

    run("diff")

    assert fake_kicad_cli.export_count("sch", "netlist") == 2


# --- not asking kicad-cli whether kicad-cli exists ---------------------------------


def test_diff_does_not_probe_the_kicad_version(project, fake_kicad_cli, run):
    """Starting kicad-cli to learn that it is installed costs as much as an export."""
    run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "--no-cache")

    assert fake_kicad_cli.version_probes() == 0


def test_check_health_does_probe_the_kicad_version(project, fake_kicad_cli, run):
    """There, running the tool is the question being asked."""
    run("check-health")

    assert fake_kicad_cli.version_probes() >= 1


# --- the cache ---------------------------------------------------------------------


def test_a_second_identical_run_is_served_from_cache(project, fake_kicad_cli, run):
    project.write(sch="moved-part")

    run("diff")
    after_first = len(fake_kicad_cli.exports())
    run("diff")

    assert after_first > 0
    assert len(fake_kicad_cli.exports()) == after_first, "second run re-exported"


def test_the_cache_is_transparent(project, fake_kicad_cli, run):
    """Cached and uncached runs must be byte-identical. A cache that changes the
    answer is worse than no cache."""
    project.write(sch="moved-part")

    cold = _text(run("diff", "-vv", "--no-cache"))
    warm_populate = _text(run("diff", "-vv"))
    warm = _text(run("diff", "-vv"))

    assert cold == warm_populate == warm


def test_no_cache_really_re_exports(project, fake_kicad_cli, run):
    project.write(sch="moved-part")

    run("diff")
    fake_kicad_cli.reset()
    run("diff", "--no-cache")

    assert len(fake_kicad_cli.exports()) > 0


def test_a_kicad_upgrade_invalidates_the_cache(project, fake_kicad_cli, monkeypatch, run):
    """Exports are not comparable across KiCad versions.

    The stub's mtime is bumped alongside the reported version, because that is what a
    real upgrade does and what the version memoisation keys on.
    """
    project.write(sch="moved-part")
    run("diff")
    fake_kicad_cli.reset()

    monkeypatch.setenv("KIGIT_FAKE_VERSION", "11.0.0")
    stub = fake_kicad_cli.bin_dir / "kicad-cli"
    stub.write_text(stub.read_text(encoding="utf-8") + "\n# upgraded\n", encoding="utf-8")

    run("diff")

    assert len(fake_kicad_cli.exports()) > 0, "cache survived a version change"


def test_cache_clear_empties_the_cache(project, fake_kicad_cli, run):
    project.write(sch="moved-part")
    run("diff")
    fake_kicad_cli.reset()

    result = run("cache", "clear")
    assert result.exit_code == 0, _text(result)

    run("diff")
    assert len(fake_kicad_cli.exports()) > 0


def test_the_cache_is_not_visible_to_git(project, fake_kicad_cli, run):
    """It lives under the git directory, so it needs no .gitignore entry."""
    project.write(sch="moved-part")
    run("diff")

    status = project.git("status", "--porcelain")
    assert "kigit-cache" not in status, status
    # Only the edit the test itself made is pending.
    assert [line[3:] for line in status.splitlines()] == ["hw/board/proj.kicad_sch"]


# --- concurrency -------------------------------------------------------------------


@pytest.mark.parametrize("jobs", ["1", "4"])
def test_the_answer_does_not_depend_on_how_many_exports_run_at_once(
    project, fake_kicad_cli, run, jobs
):
    project.write(pcb="reworked")
    project.commit("rework")

    serial = _text(run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "-vv", "-j", "1", "--no-cache"))
    parallel = _text(run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "-vv", "-j", jobs, "--no-cache"))

    assert serial == parallel


def test_concurrent_exports_do_not_share_an_output_path(project, fake_kicad_cli, run):
    """Every invocation must be given its own file, or two of them racing on one
    path would hand back whichever finished last."""
    project.write(pcb="reworked")
    project.commit("rework")

    run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "-j", "4", "--no-cache")

    outputs = [
        call[call.index("--output") + 1]
        for call in fake_kicad_cli.exports()
        if "--output" in call
    ]
    assert len(outputs) == len(set(outputs)), outputs


def test_a_failing_export_is_reported_even_when_running_in_parallel(
    project, fake_kicad_cli, run, monkeypatch
):
    project.write(pcb="reworked")
    project.commit("rework")
    monkeypatch.setenv("KIGIT_FAKE_FAIL", "the board is on fire")

    result = run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "-j", "4")

    assert result.exit_code != 0
    assert not (project.root / ".kigit_temp").exists()


# --- observability ------------------------------------------------------------------


def test_timings_reports_the_phases(project, fake_kicad_cli, run):
    result = run("diff", "-c1", "HEAD~1", "-c2", "HEAD", "--timings")

    assert result.exit_code == 0
    combined = _text(result) + (result.stderr if result.stderr else "")
    assert "timings" in combined


def test_timings_names_what_was_skipped(project, fake_kicad_cli, run):
    """An optimisation you cannot observe is an optimisation you cannot trust."""
    result = run("diff", "-c1", "HEAD", "-c2", "HEAD", "--timings")

    combined = _text(result) + (result.stderr if result.stderr else "")
    assert "skipped exports" in combined
