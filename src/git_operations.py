import shutil
from pathlib import Path
import subprocess

SUBDIR_FOR_DIFFS = ".kigit_temp"


def _ensure_git_available() -> None:
    if shutil.which("git") is None:
        raise RuntimeError("Git is not available or is not on Path.")


def _remove_worktree(project_root: Path, worktree_path: Path) -> None:
    subprocess.run(
        ["git", "worktree", "remove", "--force", str(worktree_path)],
        cwd=project_root,
        check=True,
        text=True,
        encoding="utf-8",
    )


def add_worktree_detached(project_root: Path, ref: str) -> Path:
    _ensure_git_available()
    temp_worktree: Path = project_root / SUBDIR_FOR_DIFFS

    if temp_worktree.exists():
        _remove_worktree(project_root, temp_worktree)

    subprocess.run(
        ["git", "worktree", "add", "--detach", str(temp_worktree), ref],
        cwd=project_root,
        text=True,
        check=True,
        encoding="utf-8",
    )

    return temp_worktree

