# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.


from os import walk
from os.path import join
from pathlib import Path
from shutil import rmtree
from kigit.constants import SUBDIR_FOR_DIFFS, NETLIST_TEMP_DIR


def find_first_file(root_path: Path, extension: str, depth: int) -> Path | None:
    """Searches the current directory with the provided depth for the first file that matches the provided extension"""

    if not extension.startswith("."):
        extension = "." + extension

    current_directory = root_path

    for dirpath, dirs, files in walk(current_directory):
        current_depth = dirpath.count("/")
        if current_depth > depth:
            dirs.clear()
            continue

        for file in files:
            if file.endswith(extension):
                return Path(join(dirpath, file))

    return None


def cleanup_temp_data():
    rmtree(SUBDIR_FOR_DIFFS, ignore_errors=True)
    rmtree(NETLIST_TEMP_DIR, ignore_errors=True)
