# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import subprocess
from pathlib import Path

import pytest

from kigit import git_operations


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


# --- new plumbing: version, tree listing, worktree naming ---------------------


def test_git_version_parses_a_tuple(monkeypatch):
    monkeypatch.setattr(
        git_operations,
        "_git",
        lambda *a, **k: subprocess.CompletedProcess([], 0, stdout="git version 2.43.0"),
    )
    assert git_operations.git_version() == (2, 43, 0)


def test_git_version_is_empty_when_git_is_missing(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("git")

    monkeypatch.setattr(git_operations, "_git", boom)
    assert git_operations.git_version() == ()


def test_list_tree_maps_paths_to_blob_shas(monkeypatch):
    output = (
        "100644 blob aaa1\thw/board.kicad_sch\n"
        "100644 blob bbb2\thw/board.kicad_pcb\n"
        "040000 tree ccc3\thw/nested\n"
    )
    monkeypatch.setattr(
        git_operations,
        "_git",
        lambda *a, **k: subprocess.CompletedProcess([], 0, stdout=output),
    )

    assert git_operations.list_tree("HEAD", "hw") == {
        "hw/board.kicad_sch": "aaa1",
        "hw/board.kicad_pcb": "bbb2",
    }


def test_list_tree_is_empty_when_git_fails(monkeypatch):
    def boom(*a, **k):
        raise subprocess.SubprocessError()

    monkeypatch.setattr(git_operations, "_git", boom)
    assert git_operations.list_tree("HEAD", "hw") == {}


def test_hash_files_skips_paths_that_are_not_there(tmp_path, monkeypatch):
    """A tracked file deleted in the working tree drops out of the snapshot, which
    is itself the difference."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "present.txt").write_text("x", encoding="utf-8")

    captured = {}

    def fake_git(args, *a, **k):
        captured["args"] = args
        return subprocess.CompletedProcess([], 0, stdout="deadbeef\n")

    monkeypatch.setattr(git_operations, "_git", fake_git)
    result = git_operations.hash_files(["present.txt", "gone.txt"])

    assert result == {"present.txt": "deadbeef"}
    assert "gone.txt" not in captured["args"]


def test_worktree_paths_are_named_by_commit_not_by_ref(monkeypatch):
    """A ref is not necessarily a legal path component; 'origin/main' would nest a
    directory and cleanup would have to rebuild the same string to find it again."""
    monkeypatch.setattr(git_operations, "resolve_commit", lambda ref, root=None: "a" * 40)

    path = git_operations.worktree_path_for("origin/main")

    assert path.name == "a" * 40
    assert "/" not in path.name


def test_list_worktrees_reads_the_porcelain_format(monkeypatch):
    output = "worktree /repo\nHEAD abc\n\nworktree /repo/.kigit_temp/aaa\ndetached\n"
    monkeypatch.setattr(
        git_operations,
        "_git",
        lambda *a, **k: subprocess.CompletedProcess([], 0, stdout=output),
    )

    assert git_operations.list_worktrees() == [
        Path("/repo"),
        Path("/repo/.kigit_temp/aaa"),
    ]


def test_remove_worktree_reports_gits_actual_error(monkeypatch):
    """0.0.7 ran git without capturing, so this message said 'None' and git's real
    error went straight to the user's terminal unformatted."""
    def boom(*a, **k):
        raise subprocess.CalledProcessError(
            1, ["git"], stderr="fatal: not a working tree"
        )

    monkeypatch.setattr(git_operations, "_git", boom)
    with pytest.raises(Exception, match="not a working tree"):
        git_operations.remove_worktree(Path("."), Path(".kigit_temp/x"))


def test_in_repository_is_true_inside_one(tmp_path, monkeypatch):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    monkeypatch.chdir(tmp_path)
    assert git_operations.in_repository() is True


def test_in_repository_is_false_outside_one(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert git_operations.in_repository() is False


def test_in_repository_is_false_when_git_is_missing(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("git")

    monkeypatch.setattr(git_operations.subprocess, "run", boom)
    assert git_operations.in_repository() is False
