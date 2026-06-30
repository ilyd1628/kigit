# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import subprocess
from pathlib import Path

from kigit.constants import REF_SCH_FILENAME, SUBDIR_FOR_DIFFS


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
