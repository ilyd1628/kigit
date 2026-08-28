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
from kigit.constants import STATUS_MESSAGES
from kigit.git_operations import list_worktrees, remove_worktree
from kigit.logger import get_logger
from kigit.message_printer import print_message


def _walk_project_files(root_path: Path, depth: int) -> list:
    """Every candidate KiCad file under `root_path`, within `depth`, in a stable order.

    One walk rather than one per extension. Sorted, because which of two equally valid
    candidates wins should not depend on the order the filesystem happens to return
    directory entries in - that turns "which project did it diff?" into a question
    with a different answer on different machines.
    """
    wanted = (PROJECT_FILE_EXTENSION, SCHEMATICS_FILE_EXTENSION, PCB_FILE_EXTENSION)
    found = []

    for dirpath, dirs, files in walk(root_path):
        current_dir = Path(dirpath).relative_to(root_path)

        if len(current_dir.parts) > depth:
            dirs.clear()
            continue

        dirs[:] = sorted(d for d in dirs if not should_ignore_path(d))

        for file in sorted(files):
            if file.endswith(wanted):
                found.append(Path(join(dirpath, file)))

    return found


def _first_match(candidates: list, extension: str, stem: str = None):
    for path in candidates:
        if path.name.endswith(extension) and (stem is None or path.stem == stem):
            return path
    return None


def find_project_files(root_path: Path, depth: int) -> dict[str, Path | None] | None:
    candidates = _walk_project_files(root_path, depth)

    pro_file_path = _first_match(candidates, PROJECT_FILE_EXTENSION)
    if pro_file_path is None:
        return None

    others = [
        path
        for path in candidates
        if path.name.endswith(PROJECT_FILE_EXTENSION) and path != pro_file_path
    ]
    if others:
        # Silently picking one of several projects is how you spend an afternoon
        # wondering why a change you definitely made is not showing up.
        print_message(
            STATUS_MESSAGES["MULTIPLE_PROJECTS_MESSAGE"].format(
                chosen=pro_file_path,
                others=", ".join(str(path) for path in others),
            ),
            type="Warning",
        )

    return {
        "PRO": pro_file_path,
        "SCH": _first_match(candidates, SCHEMATICS_FILE_EXTENSION, pro_file_path.stem),
        "PCB": _first_match(candidates, PCB_FILE_EXTENSION, pro_file_path.stem),
    }


def should_ignore_path(directory_name: str) -> bool:
    """Whether a directory should be skipped during the project lookup.

    Matches on the directory's own name at any depth. Matching on a path prefix, as
    0.0.7 did, only ever caught these at the top level, so a nested `.git` or a
    leftover temp directory one level down was walked into.
    """
    return directory_name in IGNORED_LOOKUP_PATHS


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
