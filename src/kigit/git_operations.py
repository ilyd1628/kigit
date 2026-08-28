# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from kigit.constants import MIN_GIT_VERSION_FOR_SPARSE, SUBDIR_FOR_DIFFS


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


def _git(args: list, root_path: Path = Path("."), check: bool = True):
    """Run git and return the CompletedProcess, always capturing both streams.

    Capturing is not optional: an uncaptured failure leaks git's raw stderr into the
    user's terminal *and* leaves `CalledProcessError.stderr` as None, so the error
    kigit reports says 'None' instead of what went wrong.
    """
    return subprocess.run(
        ["git", *args],
        cwd=root_path.as_posix(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=check,
    )


def git_version(root_path: Path = Path(".")) -> tuple:
    """Git's version as a comparable tuple, e.g. (2, 43, 0). Empty when unknown."""
    try:
        output = _git(["--version"], root_path).stdout
    except (OSError, subprocess.SubprocessError):
        return ()

    digits = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", output)
    if digits is None:
        return ()
    return tuple(int(part) for part in digits.groups() if part is not None)


def repo_prefix(root_path: Path = Path(".")) -> str:
    """Where the working directory sits inside the repo, as a posix prefix.

    '' at the repository root, 'hw/' one level down. Every path kigit compares against
    git has to be expressed relative to the repository root rather than to the shell's
    current directory, or a project found from a subdirectory will not be found in a
    commit.
    """
    try:
        return _git(["rev-parse", "--show-prefix"], root_path).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def repo_relative(path: Path, root_path: Path = Path(".")) -> str:
    """Convert a working-directory-relative path into a repository-relative one."""
    prefix = repo_prefix(root_path)
    relative = Path(path).as_posix().lstrip("./")
    return f"{prefix}{relative}" if prefix else relative


def list_tree(ref: str, directory: str, root_path: Path = Path(".")) -> dict:
    """`{repo-relative path: blob sha}` for everything under `directory` at `ref`.

    The blob sha is git's content hash, so it is directly comparable with
    `hash_files`, which is what lets a committed state and the working tree be
    compared without materialising either of them.
    """
    pathspec = directory if directory else "."
    try:
        output = _git(["ls-tree", "-r", ref, "--", pathspec], root_path).stdout
    except (OSError, subprocess.SubprocessError):
        return {}

    blobs = {}
    for line in output.splitlines():
        if not line:
            continue
        meta, _, path = line.partition("\t")
        parts = meta.split()
        if len(parts) < 3 or parts[1] != "blob":
            continue
        blobs[path] = parts[2]
    return blobs


def list_worktree_files(directory: str, root_path: Path = Path(".")) -> list:
    """Repo-relative paths under `directory` that could feed an export.

    Tracked files *and* untracked ones that are not ignored. Untracked matters: a
    freshly drawn child sheet is not in any commit, but `kicad-cli` will read it off
    disk, so leaving it out would make two genuinely different states look identical.
    Ignored files (local settings, backups) are excluded on both sides.
    """
    pathspec = directory if directory else "."
    try:
        output = _git(
            [
                "ls-files",
                "--cached",
                "--others",
                "--exclude-standard",
                "-z",
                "--",
                pathspec,
            ],
            root_path,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []

    return [entry for entry in output.split("\0") if entry]


def hash_files(paths: list, root_path: Path = Path(".")) -> dict:
    """`{path: blob sha}` for files on disk, hashed exactly as git would.

    Missing paths are skipped rather than reported: a tracked file deleted in the
    working tree simply drops out of the snapshot, which is itself the difference.
    """
    existing = [path for path in paths if (Path(root_path) / path).is_file()]
    if not existing:
        return {}

    try:
        output = _git(["hash-object", "--", *existing], root_path).stdout
    except (OSError, subprocess.SubprocessError):
        return {}

    shas = output.split()
    if len(shas) != len(existing):
        return {}
    return dict(zip(existing, shas))


def remove_worktree(project_root: Path, worktree_path: Path) -> None:
    try:
        _git(
            ["worktree", "remove", "--force", str(worktree_path.as_posix())],
            project_root,
        )
    except subprocess.CalledProcessError as e:
        raise Exception(
            f"Error occured while removing worktree in path {worktree_path}\n Error:\n {e.stderr}"
        )


def resolve_commit(ref: str, root_path: Path = Path(".")) -> str:
    """The full commit id `ref` names, or `ref` itself if it cannot be resolved."""
    try:
        return _git(["rev-parse", ref + "^{commit}"], root_path).stdout.strip() or ref
    except (OSError, subprocess.SubprocessError):
        return ref


def worktree_path_for(ref: str, project_root: Path = Path(".")) -> Path:
    """Where the temporary checkout of `ref` goes.

    Named by resolved commit id rather than by the ref string. A ref is not
    necessarily a legal path component - `origin/main` nests a directory,
    `HEAD@{2}` is awkward on Windows - and naming by commit means the path that
    cleanup reconstructs cannot drift from the path creation chose.
    """
    return project_root / SUBDIR_FOR_DIFFS / resolve_commit(ref, project_root)[:40]


def _sparse_checkout(worktree: Path, keep: list, project_root: Path) -> bool:
    """Materialise only `keep` inside an already-created empty worktree.

    Returns False if git declined, leaving the caller to fall back to a full
    checkout: this is an optimisation, never a requirement.
    """
    try:
        _git(["sparse-checkout", "set", "--no-cone", *keep], worktree)
        _git(["checkout", "-q"], worktree)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def add_worktree_detached(
    ref: str,
    project_root: Path = Path("."),
    sparse_paths: list = None,
) -> Path:
    """Check `ref` out into a temporary worktree and return its path.

    A worktree rather than `git show` because `kicad-cli` resolves child sheets and
    the `.kicad_pro` (where net classes live) relative to the schematic on disk;
    extracting the one file would silently degrade net classes to Default.

    `sparse_paths` restricts the checkout to the directories actually needed, which
    is most of the cost on a repository whose hardware is a small corner of a large
    tree. It is best-effort: too old a git, or any failure setting it up, falls back
    to a full checkout, which is slower but identical in content.
    """
    temp_worktree = worktree_path_for(ref, project_root)

    if temp_worktree.exists():
        remove_worktree(project_root, temp_worktree)

    use_sparse = bool(sparse_paths) and git_version(project_root) >= MIN_GIT_VERSION_FOR_SPARSE

    _git(
        [
            "worktree",
            "add",
            "-f",
            "-q",
            *(["--no-checkout"] if use_sparse else []),
            "--detach",
            str(temp_worktree.as_posix()),
            ref,
        ],
        project_root,
    )

    if use_sparse and not _sparse_checkout(temp_worktree, sparse_paths, project_root):
        # Sparse setup failed after the worktree was created, so it is currently
        # empty. Fill it in rather than handing back a checkout with nothing in it.
        _git(["checkout", "-q"], temp_worktree)

    return temp_worktree


def in_repository(root_path: Path = Path(".")) -> bool:
    """Whether the working directory is inside a git repository at all.

    Asked before anything else, because every other question kigit asks git assumes
    the answer is yes: without it, "not a repository" surfaces as the much less
    helpful "commit HEAD doesn't exist in this repository".
    """
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--git-dir"],
            cwd=root_path.as_posix(),
            capture_output=True,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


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
    """Whether `path` is somewhere kigit could look for a project.

    The cheap question is asked first. `git cat-file -e HEAD:<path>` is a single walk
    down the commit's tree, and it answers for every path that has been committed,
    which is nearly all of them.

    Only if that fails does the index get consulted, and its output is discarded at
    the OS rather than read back: `git ls-files --error-unmatch <dir>` answers by
    printing every tracked file below the directory, so on a large repository 0.0.7
    was piping a list of the entire tree into Python purely to look at an exit code.
    """
    posix_path = Path(path).as_posix()
    tree_path = "" if posix_path in (".", "") else posix_path

    try:
        probe = subprocess.run(
            ["git", "cat-file", "-e", f"HEAD:{tree_path}"],
            cwd=root_path.as_posix(),
            capture_output=True,
        )
        if probe.returncode == 0:
            return True
    except FileNotFoundError:
        return False

    # Tracked but not yet committed, or a repository with no commits at all.
    try:
        result = subprocess.run(
            ["git", "ls-files", "--error-unmatch", "--", path],
            cwd=root_path.as_posix(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return result.returncode == 0
    except FileNotFoundError:
        return False


def list_worktrees(project_root: Path = Path(".")) -> list:
    """Every worktree git currently has registered for this repository.

    Used by cleanup, which needs to know what actually exists rather than what it
    expects to exist: a run killed halfway through leaves a registration behind, and
    the next run should tidy it up rather than trip over it.
    """
    try:
        output = _git(["worktree", "list", "--porcelain"], project_root).stdout
    except (OSError, subprocess.SubprocessError):
        return []

    return [
        Path(line[len("worktree ") :].strip())
        for line in output.splitlines()
        if line.startswith("worktree ")
    ]
