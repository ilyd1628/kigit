# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import shutil
from pathlib import Path
from kigit.constants import SUBDIR_FOR_DIFFS, REF_SCH_FILENAME
import subprocess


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


def get_reference_file(ref: str, file_path: Path) -> Path:
    out_file_path = Path(SUBDIR_FOR_DIFFS) / REF_SCH_FILENAME

    try:
        result = subprocess.run(
            ["git", "show", f"{ref}:{Path(file_path).as_posix()}"],
            cwd=".",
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
