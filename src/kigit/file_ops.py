from os import walk
from os.path import join
from pathlib import Path
from shutil import rmtree
import re
from kigit.constants import SUBDIR_FOR_DIFFS, NETLIST_TEMP_DIR, IGNORED_LOOKUP_PATHS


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

        result = [
            path
            for path in IGNORED_LOOKUP_PATHS
            if (path in dirpath)
        ]

        if bool(result):
            continue

        print(dirpath)

        for file in files:
            if file.endswith(extension):
                return Path(join(dirpath, file))

    return None


def cleanup_temp_data():
    if Path.exists(Path(SUBDIR_FOR_DIFFS)):
        rmtree(SUBDIR_FOR_DIFFS, ignore_errors=True)

    if Path.exists(Path(NETLIST_TEMP_DIR)):
        rmtree(NETLIST_TEMP_DIR, ignore_errors=True)
