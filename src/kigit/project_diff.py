from dataclasses import dataclass

from kigit.board_stats_diff import BoardStatsDiff, _EMPTY_BOARD_STATS_DIFF
from kigit.schematics_diff import NetlistDiff, SchematicDiff, PlacementDiff, _EMPTY_PLACEMENT_DIFF


@dataclass(frozen=True)
class ProjectDiff:
    """Everything kigit knows about the difference between two project states."""

    netlist: NetlistDiff
    schematic: SchematicDiff
    board_stats: BoardStatsDiff = _EMPTY_BOARD_STATS_DIFF
    placement: PlacementDiff = _EMPTY_PLACEMENT_DIFF
