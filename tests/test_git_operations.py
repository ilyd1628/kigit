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


# --- describe_ref / is_ancestor / build_diff_header ---------------------------


def test_describe_ref_none_is_working_tree():
    """A missing second ref describes the working tree, with no git metadata."""
    info = git_operations.describe_ref(None)
    assert info == git_operations.RefInfo(label="working tree")
    assert info.short_sha is None and info.when is None and info.subject is None


def test_describe_ref_parses_git_metadata(monkeypatch):
    """Short SHA, date and subject are read from one NUL-separated git log call."""
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        return subprocess.CompletedProcess(
            cmd, 0, stdout="abc1234\x002026-07-12\x00Add feature X\n", stderr=""
        )

    monkeypatch.setattr(git_operations.subprocess, "run", fake_run)
    info = git_operations.describe_ref("HEAD")
    assert captured["cmd"][:3] == ["git", "log", "-1"]
    assert "HEAD" in captured["cmd"]
    assert info == git_operations.RefInfo(
        label="HEAD", short_sha="abc1234", when="2026-07-12", subject="Add feature X"
    )


def test_describe_ref_degrades_on_git_failure(monkeypatch):
    """A failing git call yields the plain label - the header can never break a diff."""

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="fatal: bad rev")

    monkeypatch.setattr(git_operations.subprocess, "run", fake_run)
    assert git_operations.describe_ref("badref") == git_operations.RefInfo(
        label="badref"
    )


def test_describe_ref_degrades_when_git_is_missing(monkeypatch):
    """A missing git binary degrades to the plain label instead of raising."""

    def fake_run(cmd, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(git_operations.subprocess, "run", fake_run)
    assert git_operations.describe_ref("HEAD") == git_operations.RefInfo(label="HEAD")


def test_is_ancestor_maps_return_code(monkeypatch):
    """merge-base --is-ancestor communicates via return code: 0 = yes, 1 = no."""
    for code, expected in ((0, True), (1, False)):

        def fake_run(cmd, code=code, **kwargs):
            assert cmd[:3] == ["git", "merge-base", "--is-ancestor"]
            return subprocess.CompletedProcess(cmd, code)

        monkeypatch.setattr(git_operations.subprocess, "run", fake_run)
        assert git_operations.is_ancestor("HEAD~5", "HEAD") is expected


def test_is_ancestor_is_false_when_git_is_missing(monkeypatch):
    def fake_run(cmd, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(git_operations.subprocess, "run", fake_run)
    assert git_operations.is_ancestor("HEAD~5", "HEAD") is False


def test_build_diff_header_flags_reverse_chronological(monkeypatch):
    """-c1 HEAD -c2 HEAD~5 compares against an ancestor: flagged as reverse."""
    infos = {
        "HEAD": git_operations.RefInfo("HEAD", "aaa1111", "2026-07-12", "new"),
        "HEAD~5": git_operations.RefInfo("HEAD~5", "bbb2222", "2026-06-27", "old"),
    }
    monkeypatch.setattr(
        git_operations, "describe_ref", lambda ref, root_path=None: infos[ref]
    )
    monkeypatch.setattr(git_operations, "is_ancestor", lambda *a, **k: True)

    header = git_operations.build_diff_header("HEAD", "HEAD~5")
    assert header.old == infos["HEAD"]
    assert header.new == infos["HEAD~5"]
    assert header.reverse_chronological is True


def test_build_diff_header_working_tree_target_skips_ancestor_check(monkeypatch):
    """Comparing against the working tree is never reverse-chronological."""
    monkeypatch.setattr(
        git_operations,
        "describe_ref",
        lambda ref, root_path=None: git_operations.RefInfo(
            label=ref or "working tree", short_sha="aaa1111" if ref else None
        ),
    )
    calls = {"n": 0}
    monkeypatch.setattr(
        git_operations,
        "is_ancestor",
        lambda *a, **k: calls.update(n=calls["n"] + 1) or True,
    )

    header = git_operations.build_diff_header("HEAD", None)
    assert header.new.label == "working tree"
    assert header.reverse_chronological is False
    assert calls["n"] == 0


def test_build_diff_header_same_commit_is_not_reverse(monkeypatch):
    """HEAD vs HEAD~0 resolve to the same SHA: a commit is its own ancestor, but
    the comparison is not backwards, so no note."""
    same = git_operations.RefInfo(label="x", short_sha="aaa1111", when="2026-07-12")
    monkeypatch.setattr(
        git_operations, "describe_ref", lambda ref, root_path=None: same
    )
    monkeypatch.setattr(git_operations, "is_ancestor", lambda *a, **k: True)

    header = git_operations.build_diff_header("HEAD", "HEAD~0")
    assert header.reverse_chronological is False
