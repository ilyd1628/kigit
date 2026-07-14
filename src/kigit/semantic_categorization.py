# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import math

from kigit.schematics_parser import Net, Component, Placement

CRITICAL_NET_NAMES = {"GND", "VCC", "+3V3", "+5V", "+24V", "VIN"}
POWER_NAME_FRAGMENTS = ("VCC", "3V3", "5V", "24V", "VIN")
HIGH_SPEED_KEYWORDS = {"CLK", "CLOCK", "SPI", "USB", "I2C", "UART", "TX", "RX"}

MEDIUM_CONNECTIVITY_THRESHOLD = 5
HIGH_CONNECTIVITY_THRESHOLD = 10


def _normalize_field_name(name: str) -> str:
    """Unify separators/case so property-name variants map to one bucket key."""
    return name.replace("_", " ").replace("-", " ").lower().strip()


SOURCING_FIELDS = {
    _normalize_field_name(n)
    for n in (
        "Manufacturer",
        "Manufacturer Part Number",
        "Manufacturer1 Part Number",
        "MPN",
        "Part Number",
        "P/N",
        "LCSC",
        "LCSC Part",
        "Mouser Part Number",
        "Arrow Part Number",
        "Digikey Part Number",
        "SCEM",
    )
}
ELECTRICAL_FIELDS = {
    _normalize_field_name(n)
    for n in (
        "Tolerance",
        "Voltage",
        "Power",
        "TC",
        "Current",
        "Frequency",
    )
}
FITMENT_FIELDS = {
    _normalize_field_name(n)
    for n in (
        "dnp",
        "dni",
        "exclude_from_bom",
        "exclude_from_board",
        "Mounted",
        "Populate",
    )
}


def _is_do_not_populate(component: Component) -> bool:
    """True when a populate-style flag marks the part as not fitted."""
    for name, value in component.properties:
        n = _normalize_field_name(name)
        if n in {"dnp", "dni", "exclude from bom", "exclude from board"}:
            return True
        if n in {"mounted", "populate"} and value.lower() in {"no", "false", "0"}:
            return True
    return False


def _is_power_net(name: str) -> bool:
    """Looks if net is a power net."""
    return any(fragment in name for fragment in POWER_NAME_FRAGMENTS)


def _is_critical_net(name: str) -> bool:
    """Looks if net is a critical net."""
    return name in CRITICAL_NET_NAMES or _is_power_net(name)


def classify_net_properties(net: Net) -> list[str]:
    """Describe the *nature* of a net (power, ground, high-speed, ...)."""
    tags: list[str] = []
    name = net.name.upper()

    # if net is special (critical, power, GND or High Speed) the tag gets appended.
    if _is_critical_net(name):
        tags.append("critical-net")
    if _is_power_net(name):
        tags.append("power-net")
    if "GND" in name:
        tags.append("ground-net")
    if any(keyword in name for keyword in HIGH_SPEED_KEYWORDS):
        tags.append("high-speed-net")

    # counts the nodes and compare if they have a high connectivity or a medium one.
    node_count = len(net.nodes)
    if node_count > HIGH_CONNECTIVITY_THRESHOLD:
        tags.append("high-connectivity")
    elif node_count > MEDIUM_CONNECTIVITY_THRESHOLD:
        tags.append("medium-connectivity")
    if node_count == 0:
        tags.append("empty-net")

    return tags


def classify_change_impact(old: Net, new: Net, net_changes: dict | None) -> list[str]:
    """Describe the *meaning* of a change."""
    tags: list[str] = []

    # Looks if a net changed the critical part (crit old - new or old -crit new)
    if _is_critical_net(old.name.upper()) or _is_critical_net(new.name.upper()):
        tags.append("critical-net-change")

    # Looks if the connectivity increased or decreased
    if len(new.nodes) > len(old.nodes):
        tags.append("connectivity-increased")
    elif len(new.nodes) < len(old.nodes):
        tags.append("connectivity-decreased")

    # adds added/removed/changed(specifies pin-type change, pin function change) to the tags
    if net_changes and "nodes" in net_changes:
        nodes_diff = net_changes["nodes"]
        if nodes_diff.get("added"):
            tags.append("node-added")
        if nodes_diff.get("removed"):
            tags.append("node-removed")
        for change in nodes_diff.get("changed", []):
            old_node, new_node = change["old"], change["new"]
            if old_node.pin_function != new_node.pin_function:
                tags.append("pin-function-changed")
            if old_node.pintype != new_node.pintype:
                tags.append("pin-type-changed")

    return sorted(set(tags))


def classify_net_flow_impact(
    source_nets: tuple[str, ...], target_nets: tuple[str, ...]
) -> list[str]:
    """Describe the severity of a structural reconnection between nets.

    Pads leaving or joining a power/ground/critical rail is significant: a split that
    peels pins off +5V, or a merge into GND, must not read as a neutral shuffle.
    """
    tags: list[str] = []
    involved = [name.upper() for name in (*source_nets, *target_nets)]

    if any(_is_critical_net(name) for name in involved):
        tags.append("critical-net-involved")
    if any(_is_power_net(name) for name in involved):
        tags.append("power-net-involved")
    if any("GND" in name for name in involved):
        tags.append("ground-net-involved")

    return sorted(set(tags))


def classify_component_properties(component: Component) -> list[str]:
    """Describe the *nature* of a component (passive, connector, active, DNP, multi-unit)."""
    tags: list[str] = []
    prefix = "".join(c for c in component.ref if c.isalpha()).upper()

    if prefix in {"R", "C", "L"}:
        tags.append("passive")
    if prefix in {"J", "P", "CN", "X"}:
        tags.append("connector")
    if prefix in {"U", "IC", "Q", "D"}:
        tags.append("active")
    if _is_do_not_populate(component):
        tags.append("do-not-populate")
    if " " in component.uuid:
        tags.append("multi-unit")

    return sorted(set(tags))


def classify_component_change_impact(changed_field_names: tuple[str, ...]) -> list[str]:
    """Describe the *meaning* of a component change from the names of its changed fields."""
    tags: list[str] = []
    for name in changed_field_names:
        if name == "value":
            tags.append("value-change")
        elif name == "footprint":
            tags.append("footprint-change")
        elif name == "ref":
            tags.append("reference-change")
        elif name in {"lib", "part"}:
            tags.append("symbol-change")
        elif name in {"datasheet", "description"}:
            tags.append("documentation-change")
        elif name == "sheet":
            tags.append("sheet-moved")
        else:
            n = _normalize_field_name(name)
            if n in FITMENT_FIELDS:
                tags.append("fitment-change")
            elif n in SOURCING_FIELDS:
                tags.append("sourcing-change")
            elif n in ELECTRICAL_FIELDS:
                tags.append("electrical-spec-change")
            else:
                tags.append("metadata-change")
    return sorted(set(tags))


def placement_distance_mm(old: Placement, new: Placement) -> float:
    """Euclidean distance a component's origin moved between the two placements, in mm."""
    return math.hypot(new.x - old.x, new.y - old.y)


def rotation_delta_deg(old_deg: float, new_deg: float) -> float:
    """Smallest absolute angle between two rotations, accounting for 360 degree wraparound."""
    delta = abs(new_deg - old_deg) % 360.0
    return min(delta, 360.0 - delta)


def classify_placement_change_impact(
    old: Placement,
    new: Placement,
    position_threshold: float,
    rotation_threshold: float,
) -> list[str]:
    """Describe a placement change: moved past the threshold, rotated, and/or flipped sides.

    Position and rotation each ignore sub-threshold jitter; a side flip is always significant.
    A flip usually shifts position/rotation too, so several tags can apply at once.
    """
    tags: list[str] = []
    if placement_distance_mm(old, new) > position_threshold:
        tags.append("component-moved")
    if rotation_delta_deg(old.rotation, new.rotation) > rotation_threshold:
        tags.append("component-rotated")
    if old.side != new.side:
        tags.append("side-changed")
    return sorted(set(tags))
