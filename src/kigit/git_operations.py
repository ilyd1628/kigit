# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import shutil
from pathlib import Path
from kigit.constants import SUBDIR_FOR_DIFFS, REF_SCH_FILENAME
import subprocess


def get_reference_file(ref: str, file_path: Path) -> Path:
    """Extracts a file from the git reference and stores it locally."""
    out_file_path = Path(SUBDIR_FOR_DIFFS) / REF_SCH_FILENAME

    try:
        result = subprocess.run(
            ["git", "show", f"{ref}:{Path(file_path).as_posix()}"],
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
