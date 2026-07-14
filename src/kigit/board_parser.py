# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, fields
from typing import Any, Optional

# Matches a leading number followed by an optional unit label,
# e.g. "5.125 mm²".
_VALUE_UNIT_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*(.*)$")

# Board fields that are measurements (numeric + unit) as opposed to
# plain values (bool). Used to decide which parser to apply per field.
_BOARD_MEASUREMENT_FIELDS = {
    "width",
    "height",
    "area",
    "front_component_density",
    "back_component_density",
    "front_copper_area",
    "back_copper_area",
    "min_track_clearance",
    "min_track_width",
    "min_drill_diameter",
    "board_thickness",
    "front_footprint_area",
    "back_footprint_area",
    "front_footprint_density",
    "back_footprint_density",
}


@dataclass
class Measurement:
    """A numeric value with its unit, e.g. 5.125 mm²."""

    value: float
    unit: str

    def __str__(self) -> str:
        return f"{self.value} {self.unit}".strip()


def _parse_measurement(raw: Any) -> Optional[Measurement]:
    """Convert a string like '5.125 mm²' into a Measurement, or None.

    Accepts None, a bare number, or a "<number> <unit>" string.
    """
    if raw is None:
        return None
    if isinstance(raw, bool):
        # Guard against accidentally treating True/False as 1.0/0.0.
        raise TypeError(f"Unexpected boolean where a measurement was expected: {raw!r}")
    if isinstance(raw, (int, float)):
        return Measurement(value=float(raw), unit="")
    if isinstance(raw, str):
        match = _VALUE_UNIT_RE.match(raw)
        if not match:
            raise ValueError(f"Could not parse measurement string: {raw!r}")
        value_str, unit = match.groups()
        return Measurement(value=float(value_str), unit=unit.strip())
    raise TypeError(f"Unsupported type for measurement: {type(raw)!r} ({raw!r})")


def _split_known_and_extra(raw: dict | None, known_names: set) -> tuple[dict, dict]:
    """Split a raw dict into (known-key values, leftover/unknown values).

    `raw` may itself be missing or not a dict (e.g. the whole "board"
    section absent from an older export) — callers pass {} in that case.
    """
    if raw is None:
        raw = {}
    known = {k: raw.get(k) for k in known_names}
    extra = {k: v for k, v in raw.items() if k not in known_names}
    return known, extra


@dataclass
class Metadata:
    date: Optional[str] = None
    generator: Optional[str] = None
    project: Optional[str] = None
    board_name: Optional[str] = None
    extra: dict = field(default_factory=dict)


@dataclass
class Board:
    has_outline: Optional[bool] = None
    width: Optional[Measurement] = None
    height: Optional[Measurement] = None
    area: Optional[Measurement] = None
    front_component_density: Optional[Measurement] = None
    back_component_density: Optional[Measurement] = None
    front_copper_area: Optional[Measurement] = None
    back_copper_area: Optional[Measurement] = None
    min_track_clearance: Optional[Measurement] = None
    min_track_width: Optional[Measurement] = None
    min_drill_diameter: Optional[Measurement] = None
    board_thickness: Optional[Measurement] = None
    front_footprint_area: Optional[Measurement] = None
    back_footprint_area: Optional[Measurement] = None
    front_footprint_density: Optional[Measurement] = None
    back_footprint_density: Optional[Measurement] = None
    extra: dict = field(default_factory=dict)


@dataclass
class Pads:
    through_hole: Optional[int] = None
    smd: Optional[int] = None
    connector: Optional[int] = None
    npth: Optional[int] = None
    castellated: Optional[int] = None
    press_fit: Optional[int] = None
    extra: dict = field(default_factory=dict)


@dataclass
class Vias:
    through: Optional[int] = None
    blind: Optional[int] = None
    buried: Optional[int] = None
    micro: Optional[int] = None
    extra: dict = field(default_factory=dict)


@dataclass
class ComponentCount:
    front: Optional[int] = None
    back: Optional[int] = None
    total: Optional[int] = None
    extra: dict = field(default_factory=dict)


@dataclass
class Components:
    tht: Optional[ComponentCount] = None
    smd: Optional[ComponentCount] = None
    unspecified: Optional[ComponentCount] = None
    total: Optional[ComponentCount] = None
    extra: dict = field(default_factory=dict)


@dataclass
class KiCadBoardStats:
    metadata: Metadata
    board: Board
    pads: Pads
    vias: Vias
    components: Components
    drill_holes: list = field(default_factory=list)
    # Catch all other JSON fileds that aren't accounted for or introduced in the future.
    extra: dict = field(default_factory=dict)


def _parse_component_count(raw: Optional[dict]) -> ComponentCount:
    known_names = {"front", "back", "total"}
    known, extra = _split_known_and_extra(raw, known_names)
    return ComponentCount(
        front=known["front"],
        back=known["back"],
        total=known["total"],
        extra=extra,
    )


def _parse_metadata(raw: Optional[dict]) -> Metadata:
    known_names = {f.name for f in fields(Metadata) if f.name != "extra"}
    known, extra = _split_known_and_extra(raw, known_names)
    return Metadata(**known, extra=extra)


def _parse_board(raw: Optional[dict]) -> Board:
    known_names = {f.name for f in fields(Board) if f.name != "extra"}
    known, extra = _split_known_and_extra(raw, known_names)
    for name in known_names:
        if name in _BOARD_MEASUREMENT_FIELDS:
            known[name] = _parse_measurement(known[name])
    return Board(**known, extra=extra)


def _parse_pads(raw: Optional[dict]) -> Pads:
    known_names = {f.name for f in fields(Pads) if f.name != "extra"}
    known, extra = _split_known_and_extra(raw, known_names)
    return Pads(**known, extra=extra)


def _parse_vias(raw: Optional[dict]) -> Vias:
    known_names = {f.name for f in fields(Vias) if f.name != "extra"}
    known, extra = _split_known_and_extra(raw, known_names)
    return Vias(**known, extra=extra)


def _parse_components(raw: Optional[dict]) -> Components:
    known_names = {"tht", "smd", "unspecified", "total"}
    known, extra = _split_known_and_extra(raw, known_names)
    return Components(
        tht=_parse_component_count(known["tht"]),
        smd=_parse_component_count(known["smd"]),
        unspecified=_parse_component_count(known["unspecified"]),
        total=_parse_component_count(known["total"]),
        extra=extra,
    )


def parse_kicad_stats(json_data: str) -> KiCadBoardStats:
    """Parse JSON text into a KiCadBoardStats object."""
    data = json.loads(json_data)
    known_top_level = {"metadata", "board", "pads", "vias", "components", "drill_holes"}
    top_known, top_extra = _split_known_and_extra(data, known_top_level)

    return KiCadBoardStats(
        metadata=_parse_metadata(top_known["metadata"]),
        board=_parse_board(top_known["board"]),
        pads=_parse_pads(top_known["pads"]),
        vias=_parse_vias(top_known["vias"]),
        components=_parse_components(top_known["components"]),
        drill_holes=top_known["drill_holes"]
        if top_known["drill_holes"] is not None
        else [],
        extra=top_extra,
    )
