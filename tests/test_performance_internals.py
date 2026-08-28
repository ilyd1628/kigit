# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""The pieces the performance work is built from, tested in isolation.

Deciding *not* to export is the one optimisation here that can produce a wrong
answer rather than a slow one, so `plan_exports` gets the most attention.
"""

import subprocess
from pathlib import Path

import pytest

from kigit import export_cache, timing
from kigit.export_cache import ExportCache
from kigit.extractor import ExportJob, run_exports
from kigit.project_snapshot import (
    ExportPlan,
    ProjectSnapshot,
    plan_exports,
    snapshot_of_ref,
    snapshot_of_worktree,
)

SCH = "hw/board.kicad_sch"
PCB = "hw/board.kicad_pcb"
PRO = "hw/board.kicad_pro"
PRL = "hw/board.kicad_prl"


def _snap(**blobs) -> ProjectSnapshot:
    return ProjectSnapshot(blobs=blobs)


# --- what a snapshot considers an input -------------------------------------------


def test_schematic_inputs_exclude_the_board():
    snapshot = ProjectSnapshot(blobs={SCH: "a", PCB: "b", PRO: "c"})
    assert set(snapshot.schematic_inputs()) == {SCH, PRO}


def test_schematic_inputs_exclude_local_settings():
    """The .kicad_prl is editor state; counting it would defeat the optimisation."""
    snapshot = ProjectSnapshot(blobs={SCH: "a", PRL: "b"})
    assert set(snapshot.schematic_inputs()) == {SCH}


def test_schematic_inputs_include_child_sheets_and_the_project_file():
    """Both feed the netlist, so both have to be watched."""
    snapshot = ProjectSnapshot(blobs={SCH: "a", "hw/power.kicad_sch": "b", PRO: "c"})
    assert set(snapshot.schematic_inputs()) == {SCH, "hw/power.kicad_sch", PRO}


def test_blob_of_an_absent_path_is_empty():
    assert ProjectSnapshot(blobs={}).blob(SCH) == ""


# --- planning ----------------------------------------------------------------------


def test_identical_snapshots_need_no_exports():
    plan = plan_exports(_snap(**{SCH: "a", PCB: "b"}), _snap(**{SCH: "a", PCB: "b"}), PCB)
    assert plan == ExportPlan(
        schematic=False,
        board=False,
        reason="project directory is byte-identical in both states",
    )
    assert not plan.anything


def test_a_changed_schematic_needs_only_the_schematic_exports():
    plan = plan_exports(_snap(**{SCH: "a", PCB: "b"}), _snap(**{SCH: "z", PCB: "b"}), PCB)
    assert plan.schematic and not plan.board


def test_a_changed_board_needs_only_the_board_exports():
    plan = plan_exports(_snap(**{SCH: "a", PCB: "b"}), _snap(**{SCH: "a", PCB: "z"}), PCB)
    assert plan.board and not plan.schematic


def test_a_changed_project_file_needs_the_schematic_exports():
    """Net classes live there, so the netlist can change when the schematic has not."""
    plan = plan_exports(_snap(**{SCH: "a", PRO: "b"}), _snap(**{SCH: "a", PRO: "z"}))
    assert plan.schematic


def test_a_changed_child_sheet_needs_the_schematic_exports():
    plan = plan_exports(
        _snap(**{SCH: "a", "hw/power.kicad_sch": "b"}),
        _snap(**{SCH: "a", "hw/power.kicad_sch": "z"}),
    )
    assert plan.schematic


def test_a_changed_local_settings_file_needs_nothing():
    plan = plan_exports(_snap(**{SCH: "a", PRL: "b"}), _snap(**{SCH: "a", PRL: "z"}))
    assert not plan.anything


def test_a_project_without_a_board_never_plans_board_exports():
    plan = plan_exports(_snap(**{SCH: "a"}), _snap(**{SCH: "z"}), board_path="")
    assert plan.schematic and not plan.board


def test_an_empty_snapshot_errs_toward_running_everything():
    """git told us nothing useful, so the answer comes from KiCad, not from a guess."""
    plan = plan_exports(_snap(), _snap(**{SCH: "a", PCB: "b"}), PCB)
    assert plan.schematic and plan.board


def test_a_plan_explains_what_it_skipped():
    plan = plan_exports(_snap(**{SCH: "a", PCB: "b"}), _snap(**{SCH: "z", PCB: "b"}), PCB)
    assert "board unchanged" in plan.reason


# --- snapshots against a real repository -------------------------------------------


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for key, value in (("user.email", "t@e.com"), ("user.name", "t")):
        subprocess.run(["git", "config", key, value], cwd=tmp_path, check=True)
    (tmp_path / "hw").mkdir()
    (tmp_path / "hw" / "board.kicad_sch").write_text("one\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp_path, check=True)
    return tmp_path


def test_ref_and_worktree_hashes_are_directly_comparable(repo, monkeypatch):
    """The whole optimisation rests on this: a commit and the working tree are
    hashed the same way, so an uncommitted state can be compared to a committed one
    without materialising either."""
    monkeypatch.chdir(repo)

    assert snapshot_of_ref("HEAD", "hw").blobs == snapshot_of_worktree("hw").blobs


def test_an_edit_shows_up_in_the_worktree_snapshot(repo, monkeypatch):
    monkeypatch.chdir(repo)
    (repo / "hw" / "board.kicad_sch").write_text("two\n", encoding="utf-8")

    assert snapshot_of_ref("HEAD", "hw").blobs != snapshot_of_worktree("hw").blobs


def test_an_untracked_file_counts(repo, monkeypatch):
    """kicad-cli reads it off disk, so it is an input whether git knows it or not."""
    monkeypatch.chdir(repo)
    (repo / "hw" / "power.kicad_sch").write_text("new sheet\n", encoding="utf-8")

    assert "hw/power.kicad_sch" in snapshot_of_worktree("hw").blobs


def test_an_ignored_file_does_not(repo, monkeypatch):
    monkeypatch.chdir(repo)
    (repo / "hw" / "ignored.txt").write_text("noise\n", encoding="utf-8")

    assert "hw/ignored.txt" not in snapshot_of_worktree("hw").blobs


# --- export jobs --------------------------------------------------------------------


def test_each_job_gets_its_own_output_path():
    """The bug from 0.0.7, prevented at the level where it was possible."""
    c1 = ExportJob(kind="netlist", source=Path("a.kicad_sch"), label="netlist:c1")
    c2 = ExportJob(kind="netlist", source=Path("b.kicad_sch"), label="netlist:c2")

    assert c1.output_path() != c2.output_path()


def test_job_output_paths_avoid_characters_windows_dislikes():
    job = ExportJob(kind="netlist", source=Path("a.kicad_sch"), label="netlist:c1")
    assert ":" not in job.output_path().name


def test_the_command_carries_the_kinds_flags():
    job = ExportJob(kind="pos", source=Path("b.kicad_pcb"), label="pos:c1")
    command = job.command()

    assert command[:5] == ["kicad-cli", "pcb", "export", "pos", "--format"]
    assert "--units" in command and "mm" in command
    assert command[-1] == "b.kicad_pcb"


def test_a_missing_source_raises_before_kicad_is_started(tmp_path):
    job = ExportJob(kind="netlist", source=tmp_path / "nope.kicad_sch", label="x")
    with pytest.raises(FileNotFoundError):
        run_exports([job], max_workers=1)


def test_no_jobs_is_not_an_error():
    assert run_exports([]) == {}


# --- the cache ----------------------------------------------------------------------


def test_a_disabled_cache_never_stores_or_serves():
    cache = ExportCache.disabled()
    cache.put(cache.key("netlist", (), "abc"), "content")

    assert cache.get(cache.key("netlist", (), "abc")) is None
    assert not cache.active


def _cache(tmp_path, version="10.0.1") -> ExportCache:
    return ExportCache(directory=tmp_path / "cache", kicad_version=version)


def test_a_stored_export_comes_back(tmp_path):
    cache = _cache(tmp_path)
    key = cache.key("netlist", ("--format", "kicadxml"), "sha-1")
    cache.put(key, "<export/>")

    assert cache.get(key) == "<export/>"


def test_different_inputs_do_not_collide(tmp_path):
    cache = _cache(tmp_path)
    assert cache.key("netlist", (), "sha-1") != cache.key("netlist", (), "sha-2")


def test_different_kinds_do_not_collide(tmp_path):
    cache = _cache(tmp_path)
    assert cache.key("netlist", (), "sha") != cache.key("stats", (), "sha")


def test_different_flags_do_not_collide(tmp_path):
    """`--format csv` and `--format gerber` are different answers to the same file."""
    cache = _cache(tmp_path)
    assert cache.key("pos", ("--format", "csv"), "sha") != cache.key(
        "pos", ("--format", "gerber"), "sha"
    )


def test_a_different_kicad_version_does_not_collide(tmp_path):
    """Exports are not comparable across KiCad releases."""
    old = _cache(tmp_path, version="10.0.1")
    new = _cache(tmp_path, version="11.0.0")

    assert old.key("netlist", (), "sha") != new.key("netlist", (), "sha")


def test_an_unknown_kicad_version_disables_caching(tmp_path):
    """An entry whose key cannot name its producing version is not safe to reuse."""
    cache = _cache(tmp_path, version="")
    key = cache.key("netlist", (), "sha")
    cache.put(key, "content")

    assert not cache.active
    assert cache.get(key) is None


def test_the_cache_prunes_itself(tmp_path, monkeypatch):
    monkeypatch.setattr(export_cache, "MAX_CACHE_ENTRIES", 3)
    cache = _cache(tmp_path)

    for index in range(10):
        cache.put(cache.key("netlist", (), f"sha-{index}"), f"content {index}")

    assert len(list((tmp_path / "cache").glob("*.export"))) <= 3


def test_an_unwritable_cache_slows_kigit_down_rather_than_breaking_it(tmp_path):
    """A cache is an optimisation; it must never be a dependency."""
    cache = ExportCache(directory=tmp_path / "file-in-the-way", kicad_version="10")
    (tmp_path / "file-in-the-way").write_text("not a directory", encoding="utf-8")

    key = cache.key("netlist", (), "sha")
    cache.put(key, "content")  # must not raise

    assert cache.get(key) is None


def test_clear_reports_what_it_removed(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cache = ExportCache(directory=tmp_path / "cache", kicad_version="10")
    cache.put(cache.key("netlist", (), "a"), "one")
    cache.put(cache.key("netlist", (), "b"), "two")

    monkeypatch.setattr(export_cache, "cache_directory", lambda *a: tmp_path / "cache")
    assert export_cache.clear() == 2
    assert export_cache.clear() == 0


# --- timings -------------------------------------------------------------------------


def test_timings_record_nothing_until_enabled():
    timing.reset()
    with timing.phase("work"):
        pass
    timing.note("something")

    assert timing.render() == ""


def test_timings_report_the_phases_they_were_given():
    timing.reset()
    timing.enable()
    with timing.phase("export:netlist:c1"):
        pass
    timing.note("export cache: 1 hit(s)")

    report = timing.render()
    timing.reset()

    assert "export:netlist:c1" in report
    assert "export cache: 1 hit(s)" in report
    assert "ms" in report
