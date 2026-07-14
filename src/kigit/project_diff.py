from dataclasses import dataclass

from kigit.board_stats_diff import BoardStatsDiff
from kigit.schematics_diff import NetlistDiff, SchematicDiff


@dataclass(frozen=True)
class ProjectDiff:
    """Everything kigit knows about the difference between two project states."""

    netlist: NetlistDiff
    schematic: SchematicDiff
    board_stats: BoardStatsDiff
