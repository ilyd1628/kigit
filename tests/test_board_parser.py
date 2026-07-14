# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import json

from hypothesis import given

from kigit.board_parser import KiCadBoardStats, Measurement, parse_kicad_stats
from tests.strategies import board_stats_snapshots


def _measurement_to_raw(m: Measurement | None):
    if m is None:
        return None
    return f"{m.value} {m.unit}".strip()


def _component_count_to_raw(cc):
    return {"front": cc.front, "back": cc.back, "total": cc.total}


def _to_json_dict(stats: KiCadBoardStats) -> dict:
    """Serialize a KiCadBoardStats back into the raw dict shape parse_kicad_stats expects."""
    return {
        "metadata": {
            "date": stats.metadata.date,
            "generator": stats.metadata.generator,
            "project": stats.metadata.project,
            "board_name": stats.metadata.board_name,
        },
        "board": {
            "has_outline": stats.board.has_outline,
            "width": _measurement_to_raw(stats.board.width),
            "height": _measurement_to_raw(stats.board.height),
            "area": _measurement_to_raw(stats.board.area),
            "front_component_density": _measurement_to_raw(
                stats.board.front_component_density
            ),
            "back_component_density": _measurement_to_raw(
                stats.board.back_component_density
            ),
            "front_copper_area": _measurement_to_raw(stats.board.front_copper_area),
            "back_copper_area": _measurement_to_raw(stats.board.back_copper_area),
            "min_track_clearance": _measurement_to_raw(stats.board.min_track_clearance),
            "min_track_width": _measurement_to_raw(stats.board.min_track_width),
            "min_drill_diameter": _measurement_to_raw(stats.board.min_drill_diameter),
            "board_thickness": _measurement_to_raw(stats.board.board_thickness),
            "front_footprint_area": _measurement_to_raw(
                stats.board.front_footprint_area
            ),
            "back_footprint_area": _measurement_to_raw(stats.board.back_footprint_area),
            "front_footprint_density": _measurement_to_raw(
                stats.board.front_footprint_density
            ),
            "back_footprint_density": _measurement_to_raw(
                stats.board.back_footprint_density
            ),
        },
        "pads": {
            "through_hole": stats.pads.through_hole,
            "smd": stats.pads.smd,
            "connector": stats.pads.connector,
            "npth": stats.pads.npth,
            "castellated": stats.pads.castellated,
            "press_fit": stats.pads.press_fit,
        },
        "vias": {
            "through": stats.vias.through,
            "blind": stats.vias.blind,
            "buried": stats.vias.buried,
            "micro": stats.vias.micro,
        },
        "components": {
            "tht": _component_count_to_raw(stats.components.tht),
            "smd": _component_count_to_raw(stats.components.smd),
            "unspecified": _component_count_to_raw(stats.components.unspecified),
            "total": _component_count_to_raw(stats.components.total),
        },
        "drill_holes": list(stats.drill_holes),
    }


@given(board_stats_snapshots)
def test_parse_kicad_stats_round_trips(stats: KiCadBoardStats):
    """Tests if parsing the serialised form of a stats snapshot reproduces it exactly."""
    raw = json.dumps(_to_json_dict(stats))
    assert parse_kicad_stats(raw) == stats


def test_parse_fixture_extracts_expected_summary_numbers():
    """Tests if the sample fixture parses into the numbers a board summary cares about."""
    raw = open("tests/fixtures/pcb_stats_sample.json", encoding="utf-8").read()
    stats = parse_kicad_stats(raw)

    assert stats.components.total is not None
    assert stats.components.total.total == 42
    assert stats.board.area == Measurement(value=1200.0, unit="mm²")
    assert stats.board.front_copper_area == Measurement(value=450.0, unit="mm²")
    assert stats.board.back_copper_area == Measurement(value=300.0, unit="mm²")
    assert len(stats.drill_holes) == 2


def test_parse_empty_json_never_crashes():
    """Tests if a completely empty export doesn't crash, and every field is None/empty."""
    stats = parse_kicad_stats("{}")

    assert stats.board.area is None
    assert stats.components.total is None or stats.components.total.total is None
    assert stats.drill_holes == []


def test_parse_captures_unknown_top_level_fields_in_extra():
    """Tests if unknown top-level keys are preserved instead of silently dropped."""
    stats = parse_kicad_stats(json.dumps({"future_section": {"x": 1}}))
    assert stats.extra == {"future_section": {"x": 1}}


def test_parse_captures_unknown_board_fields_in_extra():
    """Tests if unknown keys inside the board section are preserved rather than dropped."""
    stats = parse_kicad_stats(json.dumps({"board": {"area": "5 mm2", "layers": 4}}))
    assert stats.board.area == Measurement(value=5.0, unit="mm2")
    assert stats.board.extra == {"layers": 4}
