# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from kigit.parser import Net

CRITICAL_NET_NAMES = {"GND", "VCC", "+3V3", "+5V", "+24V", "VIN"}
POWER_NAME_FRAGMENTS = ("VCC", "3V3", "5V", "24V", "VIN")
HIGH_SPEED_KEYWORDS = {"CLK", "CLOCK", "SPI", "USB", "I2C", "UART", "TX", "RX"}

MEDIUM_CONNECTIVITY_THRESHOLD = 5
HIGH_CONNECTIVITY_THRESHOLD = 10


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

    #counts the nodes and compare if they have a high connectivity or a medium one.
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
