# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""Unit tests for kigit.semantic_categorization.

The module turns raw netlist facts into human-meaningful tags. It exposes two
public functions:

  * classify_net_properties(net)            -> what a net *is*
  * classify_change_impact(old, new, diff)  -> what a change *means*

These tests pin the categorization rules (critical/power/ground/high-speed
detection, connectivity thresholds) and the impact rules (critical-net change,
connectivity direction, node add/remove, pin function/type changes), including
boundaries and the two documented heuristics (substring matching, and the
helpers being case-sensitive on already-upper-cased input).
"""

import pytest

from kigit.parser import Net, Node
from kigit.diff import get_net_changes
from kigit.semantic_categorization import (
    classify_net_properties,
    classify_change_impact,
    _is_critical_net,
    _is_power_net,
)


def make_node(ref="U1", pin="1", pin_function=None, pintype="passive") -> Node:
    return Node(ref=ref, pin=pin, pin_function=pin_function, pintype=pintype)


def make_net(
    name, *, node_count=None, nodes=(), net_class="Default", code="N/A"
) -> Net:
    if node_count is not None:
        nodes = tuple(make_node(ref=f"U{i}", pin=str(i)) for i in range(node_count))
    return Net(code=code, name=name, net_class=net_class, nodes=tuple(nodes))


def changes_with_nodes(added=(), removed=(), changed=()) -> dict:
    return {
        "nodes": {
            "added": list(added),
            "removed": list(removed),
            "changed": list(changed),
        }
    }


@pytest.mark.parametrize(
    "name,expected",
    [
        ("VCC", True),
        ("3V3", True),
        ("+5V", True),
        ("VIN_SENSE", True),
        ("VCC_CORE", True),
        ("GND", False),
        ("SIGNAL", False),
        ("CLK", False),
    ],
)
def test_is_power_net_matches_fragments(name, expected):
    assert _is_power_net(name) is expected


def test_is_power_net_is_case_sensitive():
    # Documents the contract: the helper expects an already-upper-cased name, which is what both public functions pass in. Lower-case will not match.
    assert _is_power_net("vcc") is False


@pytest.mark.parametrize(
    "name,expected",
    [
        ("GND", True),
        ("VCC", True),
        ("+3V3", True),
        ("3V3", True),
        ("VCC_AUX", True),
        ("SIG", False),
        ("DGND", False),
        ("DATA", False),
    ],
)
def test_is_critical_net(name, expected):
    assert _is_critical_net(name) is expected


def test_props_plain_net_has_no_tags():
    assert classify_net_properties(make_net("SIG", node_count=3)) == []


def test_props_returns_list_type():
    assert isinstance(classify_net_properties(make_net("GND", node_count=2)), list)


def test_props_gnd_is_critical_and_ground():
    # GND is an exact critical rail but is NOT a power rail, so no 'power-net'.
    assert set(classify_net_properties(make_net("GND", node_count=2))) == {
        "critical-net",
        "ground-net",
    }


def test_props_vcc_is_critical_and_power():
    assert set(classify_net_properties(make_net("VCC", node_count=2))) == {
        "critical-net",
        "power-net",
    }


def test_props_plus_3v3_is_critical_and_power():
    assert set(classify_net_properties(make_net("+3V3", node_count=2))) == {
        "critical-net",
        "power-net",
    }


def test_props_3v3_without_plus_is_critical_and_power():
    # Consistency: '3V3' is recognised via the power fragment even without '+'.
    assert set(classify_net_properties(make_net("3V3", node_count=2))) == {
        "critical-net",
        "power-net",
    }


def test_props_agnd_is_ground_but_not_critical():
    assert set(classify_net_properties(make_net("AGND", node_count=2))) == {
        "ground-net"
    }


def test_props_case_insensitive_gnd():
    assert set(classify_net_properties(make_net("gnd", node_count=2))) == {
        "critical-net",
        "ground-net",
    }


def test_props_case_insensitive_vcc():
    assert set(classify_net_properties(make_net("vcc", node_count=2))) == {
        "critical-net",
        "power-net",
    }


@pytest.mark.parametrize(
    "name,is_critical",
    [
        ("GND", True),
        ("VCC", True),
        ("+3V3", True),
        ("+5V", True),
        ("+24V", True),
        ("VIN", True),
        ("3V3", True),
        ("5V", True),
        ("VCC_AUX", True),
        ("SIG", False),
        ("DATA", False),
        ("RESET_N", False),
        ("LED1", False),
    ],
)
def test_props_critical_detection(name, is_critical):
    tags = classify_net_properties(make_net(name, node_count=2))
    assert ("critical-net" in tags) is is_critical


@pytest.mark.parametrize(
    "name",
    [
        "CLK",
        "SYS_CLOCK",
        "SPI_MOSI",
        "USB_DP",
        "I2C_SDA",
        "UART_TX",
        "RX_DATA",
        "SDIO_CLK",
    ],
)
def test_props_high_speed_detection(name):
    assert "high-speed-net" in classify_net_properties(make_net(name, node_count=2))


@pytest.mark.parametrize("name", ["GND", "VCC", "DATA", "RESET", "ENABLE"])
def test_props_not_high_speed(name):
    assert "high-speed-net" not in classify_net_properties(make_net(name, node_count=2))


@pytest.mark.parametrize(
    "count,expected",
    [
        (0, {"empty-net"}),
        (1, set()),
        (5, set()),
        (6, {"medium-connectivity"}),
        (10, {"medium-connectivity"}),
        (11, {"high-connectivity"}),
        (12, {"high-connectivity"}),
    ],
)
def test_props_connectivity_boundaries(count, expected):
    assert set(classify_net_properties(make_net("DATA", node_count=count))) == expected


def test_props_combined_power_and_high_connectivity():
    assert set(classify_net_properties(make_net("VCC", node_count=12))) == {
        "critical-net",
        "power-net",
        "high-connectivity",
    }


def test_props_gnd_with_zero_nodes_combines_tags():
    assert set(classify_net_properties(make_net("GND", node_count=0))) == {
        "critical-net",
        "ground-net",
        "empty-net",
    }


def test_props_substring_match_is_a_known_heuristic():
    assert set(classify_net_properties(make_net("5V_TOLERANT_IO", node_count=2))) == {
        "critical-net",
        "power-net",
    }


def test_impact_critical_when_name_is_critical():
    old = make_net("VCC", node_count=2)
    new = make_net("VCC", node_count=2)
    assert set(classify_change_impact(old, new, None)) == {"critical-net-change"}


def test_impact_critical_when_renamed_to_critical():
    old = make_net("SIG", node_count=2)
    new = make_net("VCC", node_count=2)
    assert set(classify_change_impact(old, new, None)) == {"critical-net-change"}


def test_impact_critical_when_renamed_from_critical():
    old = make_net("VCC", node_count=2)
    new = make_net("SIG", node_count=2)
    assert set(classify_change_impact(old, new, None)) == {"critical-net-change"}


def test_impact_gnd_is_critical():
    old = make_net("GND", node_count=2)
    new = make_net("GND", node_count=2)
    assert set(classify_change_impact(old, new, None)) == {"critical-net-change"}


def test_impact_3v3_without_plus_is_critical():
    old = make_net("3V3", node_count=2)
    new = make_net("3V3", node_count=2)
    assert set(classify_change_impact(old, new, None)) == {"critical-net-change"}


def test_impact_no_critical_for_plain_nets():
    old = make_net("SIG", node_count=2)
    new = make_net("DATA", node_count=2)
    assert classify_change_impact(old, new, None) == []


def test_impact_connectivity_increased():
    assert set(
        classify_change_impact(
            make_net("SIG", node_count=2), make_net("SIG", node_count=4), None
        )
    ) == {"connectivity-increased"}


def test_impact_connectivity_decreased():
    assert set(
        classify_change_impact(
            make_net("SIG", node_count=5), make_net("SIG", node_count=2), None
        )
    ) == {"connectivity-decreased"}


def test_impact_no_connectivity_change_on_equal_counts():
    assert (
        classify_change_impact(
            make_net("SIG", node_count=3), make_net("SIG", node_count=3), None
        )
        == []
    )


def test_impact_node_tags_require_net_changes():
    tags = classify_change_impact(
        make_net("SIG", node_count=2), make_net("SIG", node_count=3), None
    )
    assert set(tags) == {"connectivity-increased"}
    assert "node-added" not in tags


def test_impact_node_added():
    old = make_net("SIG", node_count=2)
    new = make_net("SIG", node_count=2)
    nc = changes_with_nodes(added=[make_node("R9", "9")])
    assert set(classify_change_impact(old, new, nc)) == {"node-added"}


def test_impact_node_removed():
    old = make_net("SIG", node_count=2)
    new = make_net("SIG", node_count=2)
    nc = changes_with_nodes(removed=[make_node("R9", "9")])
    assert set(classify_change_impact(old, new, nc)) == {"node-removed"}


def test_impact_pin_function_changed():
    old = make_net("SIG", node_count=2)
    new = make_net("SIG", node_count=2)
    nc = changes_with_nodes(
        changed=[
            {"old": make_node(pin_function=None), "new": make_node(pin_function="GND")}
        ]
    )
    assert set(classify_change_impact(old, new, nc)) == {"pin-function-changed"}


def test_impact_pin_type_changed():
    old = make_net("SIG", node_count=2)
    new = make_net("SIG", node_count=2)
    nc = changes_with_nodes(
        changed=[
            {"old": make_node(pintype="passive"), "new": make_node(pintype="power_in")}
        ]
    )
    assert set(classify_change_impact(old, new, nc)) == {"pin-type-changed"}


def test_impact_pin_function_and_type_changed_together():
    old = make_net("SIG", node_count=2)
    new = make_net("SIG", node_count=2)
    nc = changes_with_nodes(
        changed=[
            {
                "old": make_node(pin_function=None, pintype="passive"),
                "new": make_node(pin_function="GND", pintype="power_in"),
            }
        ]
    )
    assert set(classify_change_impact(old, new, nc)) == {
        "pin-function-changed",
        "pin-type-changed",
    }


def test_impact_changed_entry_with_no_real_diff_emits_nothing():
    old = make_net("SIG", node_count=2)
    new = make_net("SIG", node_count=2)
    nc = changes_with_nodes(changed=[{"old": make_node(), "new": make_node()}])
    assert classify_change_impact(old, new, nc) == []


def test_impact_net_changes_without_nodes_key_is_ignored():
    old = make_net("SIG", node_count=2)
    new = make_net("SIG", node_count=2)
    nc = {"net_class": {"old": "Default", "new": "Power"}}  # no 'nodes' key
    assert classify_change_impact(old, new, nc) == []


def test_impact_realistic_node_added():
    old = make_net("SIG", nodes=(make_node("R1", "1"),))
    new = make_net("SIG", nodes=(make_node("R1", "1"), make_node("R2", "2")))
    tags = classify_change_impact(old, new, get_net_changes(old, new))
    assert set(tags) == {"connectivity-increased", "node-added"}


def test_impact_realistic_node_removed():
    old = make_net("SIG", nodes=(make_node("R1", "1"), make_node("R2", "2")))
    new = make_net("SIG", nodes=(make_node("R1", "1"),))
    tags = classify_change_impact(old, new, get_net_changes(old, new))
    assert set(tags) == {"connectivity-decreased", "node-removed"}


def test_impact_realistic_pin_type_changed_without_connectivity():
    old = make_net("SIG", nodes=(make_node("R1", "1", pintype="passive"),))
    new = make_net("SIG", nodes=(make_node("R1", "1", pintype="power_in"),))
    tags = classify_change_impact(old, new, get_net_changes(old, new))
    assert set(tags) == {"pin-type-changed"}


def test_impact_realistic_critical_with_node_added():
    old = make_net("GND", nodes=(make_node("R1", "1"),))
    new = make_net("GND", nodes=(make_node("R1", "1"), make_node("R2", "2")))
    tags = classify_change_impact(old, new, get_net_changes(old, new))
    assert set(tags) == {"critical-net-change", "connectivity-increased", "node-added"}


def test_impact_result_is_sorted_unique_list():
    old = make_net("GND", nodes=(make_node("R1", "1"),))
    new = make_net("GND", nodes=(make_node("R1", "1"), make_node("R2", "2")))
    tags = classify_change_impact(old, new, get_net_changes(old, new))
    assert isinstance(tags, list)
    assert tags == sorted(tags)
    assert len(tags) == len(set(tags))


def test_impact_empty_result_is_empty_list():
    result = classify_change_impact(
        make_net("SIG", node_count=2), make_net("SIG", node_count=2), None
    )
    assert result == []
    assert isinstance(result, list)
