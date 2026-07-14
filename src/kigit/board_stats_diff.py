# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from dataclasses import dataclass

from kigit.board_parser import KiCadBoardStats, Measurement


@dataclass(frozen=True)
class StatDelta:
    """Old and new value of a single board-level summary statistic."""

    label: str
    old: Measurement | int
    new: Measurement | int

    @property
    def changed(self) -> bool:
        return self.old != self.new


@dataclass(frozen=True)
class BoardStatsDiff:
    """Board-level summary numbers (component count, board area, copper area, drill count, ...)."""

    stats: tuple[StatDelta, ...]

    @property
    def has_changes(self) -> bool:
        return any(s.changed for s in self.stats)


# Shared immutable default so a ProjectDiff built without a board (no PCB) still has a well-formed, empty board-stats section.
_EMPTY_BOARD_STATS_DIFF = BoardStatsDiff(stats=())


def _board_summary_fields(
    stats: KiCadBoardStats,
) -> dict[str, Measurement | int | None]:
    """Reduce full board stats to the handful of numbers a brief board diff reports."""
    return {
        "components": stats.components.total.total if stats.components.total else None,
        "board area": stats.board.area,
        "front copper area": stats.board.front_copper_area,
        "back copper area": stats.board.back_copper_area,
        "drill holes": len(stats.drill_holes),
    }


def diff_board_stats(old: KiCadBoardStats, new: KiCadBoardStats) -> BoardStatsDiff:
    """Compare two board stats snapshots.

    A field missing (None) on either side isn't comparable, so it's left out of the
    result entirely rather than being reported as a change.
    """
    old_fields = _board_summary_fields(old)
    new_fields = _board_summary_fields(new)

    stats = []
    for label, old_value in old_fields.items():
        new_value = new_fields[label]
        if old_value is None or new_value is None:
            continue
        stats.append(StatDelta(label=label, old=old_value, new=new_value))

    return BoardStatsDiff(stats=tuple(stats))
