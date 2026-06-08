# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import subprocess
from pathlib import Path

import pytest

from kigit import git_operations
from kigit.constants import REF_SCH_FILENAME, SUBDIR_FOR_DIFFS


def test_writes_content_and_returns_temp_path(tmp_path, monkeypatch):
    """Tests if written content returns a temporary path."""
    monkeypatch.chdir(tmp_path)
    content = "(kicad_sch (version 20250101))"

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout=content, stderr="")

    monkeypatch.setattr(git_operations.subprocess, "run", fake_run)
    out = git_operations.get_reference_file("HEAD", Path("hw/board.kicad_sch"))
    assert out == Path(SUBDIR_FOR_DIFFS) / REF_SCH_FILENAME
    assert out.read_text(encoding="utf-8") == content


def test_builds_git_show_ref_colon_path(tmp_path, monkeypatch):
    """Tests if the git reference file gets shown with the right path."""
    # For cross platform
    monkeypatch.chdir(tmp_path)
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, 0, stdout="x", stderr="")

    monkeypatch.setattr(git_operations.subprocess, "run", fake_run)
    git_operations.get_reference_file("abc123", Path("hw/board.kicad_sch"))
    assert captured["cmd"][:2] == ["git", "show"]
    assert captured["cmd"][2] == "abc123:./hw/board.kicad_sch"


def test_failure_is_wrapped_with_ref_and_stderr(tmp_path, monkeypatch):
    """Tests if a failure is shown with reference and standard error."""
    monkeypatch.chdir(tmp_path)

    def fake_run(cmd, **kwargs):
        raise subprocess.CalledProcessError(128, cmd, stderr="fatal: invalid object")

    monkeypatch.setattr(git_operations.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="badref"):
        git_operations.get_reference_file("badref", Path("board.kicad_sch"))
