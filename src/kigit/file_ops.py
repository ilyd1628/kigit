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
from kigit.git_operations import list_worktrees, remove_worktree
from kigit.logger import get_logger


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


def cleanup_temp_data(project_root: Path = Path(".")):
    """Delete temporary data: registered worktrees first, then the directories.

    Worktrees are found by asking git which ones it has under the temp directory,
    rather than by rebuilding a path from the refs that created them. Rebuilding is
    fragile - the two computations have to agree forever - and it can only ever clean
    up after the run that is finishing, leaving anything a crashed run abandoned.
    Asking git cleans up both.

    Never raises. This runs in a `finally`, where an exception would replace whatever
    actually went wrong with a confusing one from the cleanup.
    """
    logger = get_logger()
    temp_root = (Path(project_root) / SUBDIR_FOR_DIFFS).resolve()

    for worktree in list_worktrees(project_root):
        try:
            if worktree.resolve() == temp_root or temp_root in worktree.resolve().parents:
                remove_worktree(Path(project_root), worktree)
        except Exception as error:  # cleanup must not mask the real failure
            logger.warning("Could not remove worktree %s: %s", worktree, error)

    for directory in (SUBDIR_FOR_DIFFS, NETLIST_TEMP_DIR, STATS_TEMP_DIR):
        rmtree(Path(project_root) / directory, ignore_errors=True)
