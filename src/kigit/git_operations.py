# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from pathlib import Path
from kigit.constants import SUBDIR_FOR_DIFFS, REF_SCH_FILENAME
import subprocess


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


def commit_exists_in_repo(ref: str, root_path: Path = Path(".")) -> bool:
    try:
        result = subprocess.run(
            ["git", "cat-file", "-e", ref],
            cwd=root_path.as_posix(),
            capture_output=True,
        )

        return result.returncode == 0
    except subprocess.CalledProcessError:
        return False


def path_exists_in_repo(path: Path, root_path: Path = Path(".")) -> bool:
    try:
        result = subprocess.run(
            ["git", "ls-files", "--error-unmatch", path],
            cwd=root_path.as_posix(),
            capture_output=True,
        )
        return result.returncode == 0
    except subprocess.CalledProcessError:
        return False
