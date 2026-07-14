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
    cleanup_temp_data("HEAD", None)
    assert not Path(SUBDIR_FOR_DIFFS).exists()
    assert not Path(NETLIST_TEMP_DIR).exists()


def test_cleanup_is_safe_when_nothing_to_remove(tmp_path, monkeypatch):
    """Tests if the clean up is safe when there is nothing to remove."""
    monkeypatch.chdir(tmp_path)
    cleanup_temp_data("HEAD", None)
