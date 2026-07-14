# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from os import walk
from os.path import join
from pathlib import Path
from shutil import rmtree

from kigit.constants import (
    IGNORED_LOOKUP_PATHS,
    NETLIST_TEMP_DIR,
    PCB_FILE_EXTENSION,
    PROJECT_FILE_EXTENSION,
    SCHEMATICS_FILE_EXTENSION,
    STATS_TEMP_DIR,
    SUBDIR_FOR_DIFFS,
)
from kigit.git_operations import remove_worktree


def _find_first_file(
    root_path: Path, extension: str, depth: int, stem: str | None = None
) -> Path | None:
    """Searches the current directory with the provided depth for the first file that matches the provided extension"""

    # if extension does not start with a "." it will be added prior to the extension.
    if not extension.startswith("."):
        extension = "." + extension

    # Searches at a certain depth for files.
    for dirpath, dirs, files in walk(root_path):
        current_dir = Path(dirpath).relative_to(root_path)

        current_depth = len(current_dir.parts)
        if current_depth > depth:
            dirs.clear()
            continue

        dirs[:] = [d for d in dirs if not should_ignore_path(current_dir / d)]

        # returns file that ends with searched extension.
        if stem is None:
            for file in files:
                if file.endswith(extension):
                    return Path(join(dirpath, file))
        else:
            for file in files:
                if file.endswith(extension) and Path(file).stem == stem:
                    return Path(join(dirpath, file))

    return None


def find_project_files(root_path: Path, depth: int) -> dict[str, Path | None] | None:
    pro_file_path: Path | None = _find_first_file(
        root_path=root_path, extension=PROJECT_FILE_EXTENSION, depth=depth
    )

    if pro_file_path is None:
        return None

    sch_file_path: Path | None = _find_first_file(
        root_path=root_path,
        extension=SCHEMATICS_FILE_EXTENSION,
        depth=depth,
        stem=pro_file_path.stem,
    )

    pcb_file_path: Path | None = _find_first_file(
        root_path=root_path,
        extension=PCB_FILE_EXTENSION,
        depth=depth,
        stem=pro_file_path.stem,
    )

    return {"PRO": pro_file_path, "SCH": sch_file_path, "PCB": pcb_file_path}


def should_ignore_path(path: Path) -> bool:
    """Looks and marks if a path should be ignored."""
    for ignored in IGNORED_LOOKUP_PATHS:
        ignored_path = Path(ignored)
        try:
            path.relative_to(ignored_path)
            return True
        except ValueError:
            # Not relative, continue
            pass

    return False


def cleanup_temp_data(ref_1: str | None, ref_2: str | None):
    """Deletes temporary data."""
    if Path.exists(Path(SUBDIR_FOR_DIFFS)):
        if ref_1:
            p1 = Path(".") / SUBDIR_FOR_DIFFS / ref_1
            if Path.exists(p1):
                remove_worktree(Path("."), p1)

        if ref_2:
            p2 = Path(".") / SUBDIR_FOR_DIFFS / ref_2
            if Path.exists(p2):
                remove_worktree(Path("."), p2)

        rmtree(SUBDIR_FOR_DIFFS, ignore_errors=True)

    if Path.exists(Path(NETLIST_TEMP_DIR)):
        rmtree(NETLIST_TEMP_DIR, ignore_errors=True)

    if Path.exists(Path(STATS_TEMP_DIR)):
        rmtree(STATS_TEMP_DIR, ignore_errors=True)
