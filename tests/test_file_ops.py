# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from pathlib import Path

from kigit.constants import NETLIST_TEMP_DIR, SUBDIR_FOR_DIFFS
from kigit.file_ops import cleanup_temp_data, find_project_files


def test_finds_file_in_root(tmp_path, monkeypatch):
    """Tests if a sch file gets found in root."""
    (tmp_path / "board.kicad_pro").write_text("x")
    (tmp_path / "board.kicad_sch").write_text("x")
    (tmp_path / "board.kicad_pcb").write_text("x")
    monkeypatch.chdir(tmp_path)
    project_files = find_project_files(Path("."), depth=2)
    assert project_files is not None
    sch = project_files.get("SCH")
    assert sch is not None
    assert sch.name == "board.kicad_sch"
    pcb = project_files.get("PCB")
    assert pcb is not None
    assert pcb.name == "board.kicad_pcb"


def test_finds_nested_file_within_depth(tmp_path, monkeypatch):
    """Tests if a nested sch file is found within a certain depth."""
    nested = tmp_path / "hardware" / "main"
    nested.mkdir(parents=True)
    (nested / "board.kicad_pro").write_text("x")
    (nested / "board.kicad_sch").write_text("x")
    (nested / "board.kicad_pcb").write_text("x")
    monkeypatch.chdir(tmp_path)
    project_files = find_project_files(Path("."), depth=5)
    assert project_files is not None
    sch = project_files.get("SCH")
    pcb = project_files.get("PCB")
    assert sch is not None
    assert pcb is not None


def test_returns_none_when_no_match(tmp_path, monkeypatch):
    """Tests if no file is found it returns None."""
    (tmp_path / "notes.txt").write_text("x")
    monkeypatch.chdir(tmp_path)
    project_files = find_project_files(Path("."), depth=5)
    assert project_files is None


def test_extension_is_normalised_without_leading_dot(tmp_path, monkeypatch):
    """Tests if an extension is normalised without it having a leading dot."""
    (tmp_path / "board.kicad_pro").write_text("x")
    (tmp_path / "board.kicad_sch").write_text("x")
    (tmp_path / "board.kicad_pcb").write_text("x")
    monkeypatch.chdir(tmp_path)
    project_files = find_project_files(Path("."), depth=2)
    assert project_files is not None


def test_ignores_dot_git_directory(tmp_path, monkeypatch):
    """Tests if files get ignored in the .git directory."""
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "board.kicad_sch").write_text("x")
    monkeypatch.chdir(tmp_path)
    project_files = find_project_files(Path("."), depth=2)
    assert project_files is None


def test_depth_is_relative_to_root(tmp_path):
    """Tests if depth 0 is the root."""
    (tmp_path / "board.kicad_pro").write_text("x")
    (tmp_path / "board.kicad_sch").write_text("x")
    (tmp_path / "board.kicad_pcb").write_text("x")
    project_files = find_project_files(Path("."), depth=2)
    assert project_files is not None


def test_ignore_matches_path_components_not_substrings(tmp_path, monkeypatch):
    """Tests if a ignored matching path is not a substring."""
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    (catalog / "board.kicad_pro").write_text("x")
    (catalog / "board.kicad_sch").write_text("x")
    (catalog / "board.kicad_pcb").write_text("x")
    monkeypatch.chdir(tmp_path)
    project_files = find_project_files(Path("."), depth=5)
    assert project_files is not None


def test_cleanup_removes_temp_directories(tmp_path, monkeypatch):
    """Tests if the cleanup actually removes the temporary directories."""
    monkeypatch.chdir(tmp_path)
    for name in (SUBDIR_FOR_DIFFS, NETLIST_TEMP_DIR):
        d = Path(name)
        d.mkdir()
        (d / "leftover").write_text("x")
    cleanup_temp_data()
    assert not Path(SUBDIR_FOR_DIFFS).exists()
    assert not Path(NETLIST_TEMP_DIR).exists()


def test_cleanup_is_safe_when_nothing_to_remove(tmp_path, monkeypatch):
    """Tests if the clean up is safe when there is nothing to remove."""
    monkeypatch.chdir(tmp_path)
    cleanup_temp_data()


# --- discovery hazards fixed in 0.0.8 ---------------------------------------------


def test_a_stale_temp_checkout_does_not_shadow_the_real_project(tmp_path, monkeypatch):
    """A run that was killed leaves a checkout of the project in .kigit_temp.

    0.0.7 did not exclude it, so the next run could find that copy instead of the
    real one - and which won depended on the order the filesystem returned entries,
    making the failure machine-specific.
    """
    monkeypatch.chdir(tmp_path)
    for name in ("board.kicad_pro", "board.kicad_sch"):
        (tmp_path / name).write_text("real", encoding="utf-8")

    stale = tmp_path / SUBDIR_FOR_DIFFS / "abcdef"
    stale.mkdir(parents=True)
    for name in ("board.kicad_pro", "board.kicad_sch"):
        (stale / name).write_text("stale", encoding="utf-8")

    found = find_project_files(Path("."), depth=3)

    assert found["SCH"].read_text(encoding="utf-8") == "real"


def test_nested_ignored_directories_are_skipped(tmp_path, monkeypatch):
    """0.0.7 matched the ignore list against a path prefix, so it only ever caught
    these at the top level."""
    monkeypatch.chdir(tmp_path)
    buried = tmp_path / "vendor" / ".git" / "modules"
    buried.mkdir(parents=True)
    (buried / "board.kicad_pro").write_text("x", encoding="utf-8")

    assert find_project_files(Path("."), depth=4) is None


def test_discovery_is_deterministic(tmp_path, monkeypatch):
    """Two equally valid candidates must not resolve differently run to run."""
    monkeypatch.chdir(tmp_path)
    for name in ("beta", "alpha"):
        directory = tmp_path / name
        directory.mkdir()
        (directory / f"{name}.kicad_pro").write_text("x", encoding="utf-8")
        (directory / f"{name}.kicad_sch").write_text("x", encoding="utf-8")

    chosen = {find_project_files(Path("."), depth=2)["PRO"] for _ in range(5)}

    assert len(chosen) == 1
    assert next(iter(chosen)).stem == "alpha"


def test_more_than_one_project_is_reported(tmp_path, monkeypatch, capsys):
    """Silently picking one of several is how an afternoon disappears."""
    monkeypatch.chdir(tmp_path)
    for name in ("alpha", "beta"):
        directory = tmp_path / name
        directory.mkdir()
        (directory / f"{name}.kicad_pro").write_text("x", encoding="utf-8")
        (directory / f"{name}.kicad_sch").write_text("x", encoding="utf-8")

    find_project_files(Path("."), depth=2)

    assert "more than one KiCad project" in capsys.readouterr().out


def test_a_single_project_is_not_reported(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "board.kicad_pro").write_text("x", encoding="utf-8")
    (tmp_path / "board.kicad_sch").write_text("x", encoding="utf-8")

    find_project_files(Path("."), depth=2)

    assert capsys.readouterr().out == ""
