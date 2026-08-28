# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""Content hashes of a KiCad project directory, used to skip work that cannot matter.

The most expensive thing `kigit diff` does is start `kicad-cli`, and it does so up to
six times. Byte-identical inputs cannot produce different exports, so the cheapest
optimisation available is not to run them.

A snapshot is `{repo-relative path: git blob sha}` for every file under the project
directory. Both sides produce one the same way - `git ls-tree` for a commit, `git
hash-object` for the working tree - so a committed state and an uncommitted one are
directly comparable without materialising either.

Three questions get answered from it:

* **Did anything change at all?** Two equal snapshots mean there is no diff to
  compute and no reason to start anything.
* **Do the schematic exports need running?** Gated on the whole project directory
  minus the board, not on the `.kicad_sch` alone. `kicad-cli` resolves child sheets
  relative to the schematic and reads net classes out of the `.kicad_pro`, so a
  netlist can change when the `.kicad_sch` has not. Gating on the one file would
  serve stale net classes, which is the failure this project already recorded once.
* **Do the board exports need running?** Gated on the `.kicad_pcb` blob alone. The
  position and statistics exports read the board and nothing else.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from kigit.git_operations import hash_files, list_tree, list_worktree_files

#: Read only by the board exports, so irrelevant to whether the netlist must re-run.
_BOARD_SUFFIXES = (".kicad_pcb",)

#: Local editor state. Usually gitignored, never an input to any export, and noisy
#: enough to defeat the whole optimisation if it were counted.
_IGNORED_SUFFIXES = (".kicad_prl",)


@dataclass(frozen=True)
class ProjectSnapshot:
    """What every file in the project directory contained, in one state."""

    blobs: Mapping[str, str]

    def schematic_inputs(self) -> dict:
        """Everything the netlist export could read."""
        return {
            path: sha
            for path, sha in self.blobs.items()
            if not path.endswith(_BOARD_SUFFIXES + _IGNORED_SUFFIXES)
        }

    def blob(self, path) -> str:
        """The content hash of one file, or '' when it is not in this state."""
        return self.blobs.get(Path(path).as_posix(), "")

    def is_empty(self) -> bool:
        return not self.blobs


def snapshot_of_ref(ref: str, directory: str, root_path: Path = Path(".")) -> ProjectSnapshot:
    """The project directory as it stands at a git reference."""
    return ProjectSnapshot(blobs=list_tree(ref, directory, root_path))


def snapshot_of_worktree(directory: str, root_path: Path = Path(".")) -> ProjectSnapshot:
    """The project directory as it stands on disk right now."""
    return ProjectSnapshot(
        blobs=hash_files(list_worktree_files(directory, root_path), root_path)
    )


@dataclass(frozen=True)
class ExportPlan:
    """Which exports this comparison actually requires.

    `reason` explains a skip in the words a user would want under `--timings`, so the
    optimisation can be observed rather than merely trusted.
    """

    schematic: bool
    board: bool
    reason: str = ""

    @property
    def anything(self) -> bool:
        return self.schematic or self.board


def plan_exports(
    old: ProjectSnapshot,
    new: ProjectSnapshot,
    board_path: str = "",
) -> ExportPlan:
    """Decide which exports are needed to diff `old` against `new`.

    Errs toward running: an empty snapshot means git told us nothing useful, so the
    exports run and the answer comes from KiCad rather than from a guess.
    """
    if old.is_empty() or new.is_empty():
        return ExportPlan(schematic=True, board=bool(board_path), reason="")

    if old.blobs == new.blobs:
        return ExportPlan(
            schematic=False,
            board=False,
            reason="project directory is byte-identical in both states",
        )

    schematic = old.schematic_inputs() != new.schematic_inputs()
    board = bool(board_path) and old.blob(board_path) != new.blob(board_path)

    reasons = []
    if not schematic:
        reasons.append("schematic inputs unchanged")
    if board_path and not board:
        reasons.append("board unchanged")

    return ExportPlan(schematic=schematic, board=board, reason="; ".join(reasons))
