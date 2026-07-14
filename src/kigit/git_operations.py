# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import subprocess
from dataclasses import dataclass
from pathlib import Path

from kigit.constants import REF_SCH_FILENAME, SUBDIR_FOR_DIFFS


@dataclass(frozen=True)
class RefInfo:
    """Human-readable description of one side of a diff.

    `label` is the ref exactly as the user typed it (or 'working tree'); the other
    fields are best-effort git metadata and stay None when unavailable.
    """

    label: str
    short_sha: str | None = None
    when: str | None = None
    subject: str | None = None


@dataclass(frozen=True)
class DiffHeader:
    """Both sides of a comparison, plus whether it runs backwards in history."""

    old: RefInfo
    new: RefInfo
    reverse_chronological: bool = False


def describe_ref(ref: str | None, root_path: Path = Path(".")) -> RefInfo:
    """Best-effort metadata (short SHA, date, subject) for a ref; None = working tree.

    Never raises: on any git failure the plain ref label is returned, so a broken or
    missing git can degrade the diff header but can never break the diff itself.
    """
    if ref is None:
        return RefInfo(label="working tree")

    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%h%x00%cs%x00%s", ref, "--"],
            cwd=root_path.as_posix(),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except (OSError, subprocess.SubprocessError):
        return RefInfo(label=ref)

    if result.returncode != 0:
        return RefInfo(label=ref)

    parts = result.stdout.rstrip("\n").split("\x00", 2)
    if len(parts) != 3:
        return RefInfo(label=ref)

    short_sha, when, subject = parts
    return RefInfo(
        label=ref,
        short_sha=short_sha or None,
        when=when or None,
        subject=subject or None,
    )


def is_ancestor(candidate: str, of: str, root_path: Path = Path(".")) -> bool:
    """True when `candidate` is an ancestor of `of` (git merge-base --is-ancestor).

    Any git failure reads as False, so this can only ever suppress the informational
    reverse-chronological note - never break the diff.
    """
    try:
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", candidate, of],
            cwd=root_path.as_posix(),
            capture_output=True,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def build_diff_header(
    c1_ref: str, c2_ref: str | None, root_path: Path = Path(".")
) -> DiffHeader:
    """Describe both sides of a diff for the comparison header.

    Arrows in the output read c1 -> c2 (c1 is the base, c2 the target; a missing c2
    is the working tree). When the target is an *ancestor* of the base - e.g.
    `-c1 HEAD -c2 HEAD~5` - the comparison runs backwards in history, which is
    flagged so the arrows are not misread as pointing forward in time. Identical
    commits under two spellings (HEAD vs HEAD~0) are not flagged.
    """
    old = describe_ref(c1_ref, root_path)
    new = describe_ref(c2_ref, root_path)
    reverse = (
        c2_ref is not None
        and old.short_sha is not None
        and new.short_sha is not None
        and old.short_sha != new.short_sha
        and is_ancestor(c2_ref, c1_ref, root_path)
    )
    return DiffHeader(old=old, new=new, reverse_chronological=reverse)


def get_reference_file(ref: str, file_path: Path) -> Path:
    """Extracts a file from the git reference and stores it locally."""
    out_file_path = Path(SUBDIR_FOR_DIFFS) / REF_SCH_FILENAME

    p = Path(file_path)
    git_file_path = p.as_posix()
    if not p.is_absolute() and not git_file_path.startswith("../"):
        git_file_path = f"./{git_file_path}"

    try:
        result = subprocess.run(
            ["git", "show", f"{ref}:{git_file_path}"],
            text=True,
            check=True,
            capture_output=True,
            encoding="utf-8",
        )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            f"Failed to retrieve file '{file_path}' from git ref '{ref}': {e.stderr}"
        )

    out_file_path.parent.mkdir(parents=True, exist_ok=True)
    out_file_path.write_text(result.stdout, encoding="utf-8")

    return out_file_path


def remove_worktree(project_root: Path, worktree_path: Path) -> None:
    try:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(worktree_path.as_posix())],
            cwd=project_root.as_posix(),
            check=True,
            text=True,
            encoding="utf-8",
        )
    except subprocess.CalledProcessError as e:
        raise Exception(
            f"Error occured while removing worktree in path {worktree_path}\n Error:\n {e.stderr}"
        )


def add_worktree_detached(ref: str, project_root: Path = Path(".")) -> Path:
    temp_worktree: Path = project_root / SUBDIR_FOR_DIFFS / ref

    if temp_worktree.exists():
        remove_worktree(project_root, temp_worktree)

    subprocess.run(
        [
            "git",
            "worktree",
            "add",
            "-f",
            "-q",
            "--detach",
            str(temp_worktree.as_posix()),
            ref,
        ],
        cwd=project_root,
        text=True,
        check=True,
        encoding="utf-8",
    )

    return temp_worktree


def commit_exists_in_repo(ref: str, root_path: Path = Path(".")) -> bool:
    try:
        result = subprocess.run(
            ["git", "cat-file", "-e", ref],
            cwd=root_path.as_posix(),
            capture_output=True,
        )

        return result.returncode == 0
    except FileNotFoundError:
        return False


def path_exists_in_repo(path: Path, root_path: Path = Path(".")) -> bool:
    try:
        result = subprocess.run(
            ["git", "ls-files", "--error-unmatch", path],
            cwd=root_path.as_posix(),
            capture_output=True,
        )
        return result.returncode == 0
    except FileNotFoundError:
        return False
