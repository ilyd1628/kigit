# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from kigit.board_parser import (
    Board,
    Components,
    ComponentCount,
    KiCadBoardStats,
    Measurement,
    Metadata,
    Pads,
    Vias,
    parse_kicad_stats,
)
from kigit.board_stats_diff import diff_board_stats


def _load_stats(path):
    return parse_kicad_stats(open(path, encoding="utf-8").read())


def test_diff_board_stats_reports_component_count_and_area_changes():
    """Tests if a board with more components and a smaller area is reported as such."""
    old = _load_stats("tests/fixtures/pcb_stats_sample.json")
    new = _load_stats("tests/fixtures/pcb_stats_sample_changed.json")

    diff = diff_board_stats(old, new)

    assert diff.has_changes
    by_label = {d.label: d for d in diff.stats}
    assert by_label["components"].old == 42
    assert by_label["components"].new == 45
    assert by_label["components"].changed
    assert by_label["board area"].old.value == 1200.0
    assert by_label["board area"].new.value == 1180.0
    assert by_label["drill holes"].old == 2
    assert by_label["drill holes"].new == 3


def test_diff_board_stats_identical_boards_has_no_changes():
    """Tests if diffing a board against itself reports no changes."""
    stats = _load_stats("tests/fixtures/pcb_stats_sample.json")

    diff = diff_board_stats(stats, stats)

    assert not diff.has_changes
    assert all(not d.changed for d in diff.stats)


def _board_stats(board_area=None, components_total=None, drill_holes=()):
    return KiCadBoardStats(
        metadata=Metadata(),
        board=Board(area=board_area),
        pads=Pads(),
        vias=Vias(),
        components=Components(total=ComponentCount(total=components_total)),
        drill_holes=list(drill_holes),
    )


def test_diff_board_stats_field_missing_on_one_side_is_left_out():
    """Tests if a stats field absent from one export is skipped rather than reported as a change."""
    old = _board_stats(board_area=None, components_total=42, drill_holes=[1, 2])
    new = _board_stats(
        board_area=Measurement(value=1180.0, unit="mm2"),
        components_total=45,
        drill_holes=[1, 2],
    )

    diff = diff_board_stats(old, new)

    labels = {d.label for d in diff.stats}
    assert "board area" not in labels  # missing on the old side isn't comparable

    by_label = {d.label: d for d in diff.stats}
    assert by_label["components"].changed
    assert not by_label["drill holes"].changed
