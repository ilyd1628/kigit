# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.


from os import walk
from os.path import join
from pathlib import Path
from shutil import rmtree
from kigit.constants import (
    PROJECT_FILE_EXTENSION,
    SUBDIR_FOR_DIFFS,
    NETLIST_TEMP_DIR,
    IGNORED_LOOKUP_PATHS,
)


def _find_first_file(root_path: Path, extension: str, depth: int) -> Path | None:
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
        for file in files:
            if file.endswith(extension):
                return Path(join(dirpath, file))

    return None


def find_sch_file(root_path: Path, extension: str, depth: int) -> Path | None:
    """Searches the current directory with the provided depth for the first file that matches the provided extension"""

    #If no pro file is found the return will be None.
    pro_file_path: Path | None = _find_first_file(
        root_path=root_path, extension=PROJECT_FILE_EXTENSION, depth=depth
    )
    if pro_file_path is None:
        return None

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

        # returns file that ends with searched extension and has a certain stem.
        for file in files:
            if file.endswith(extension) and Path(file).stem == pro_file_path.stem:
                return Path(join(dirpath, file))

    return None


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


def cleanup_temp_data():
    """Deletes temporary data."""
    if Path.exists(Path(SUBDIR_FOR_DIFFS)):
        rmtree(SUBDIR_FOR_DIFFS, ignore_errors=True)

    if Path.exists(Path(NETLIST_TEMP_DIR)):
        rmtree(NETLIST_TEMP_DIR, ignore_errors=True)
