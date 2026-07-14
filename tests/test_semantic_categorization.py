# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from strategies import nodes, single_nets

from kigit.schematics_diff import get_net_changes
from kigit.schematics_parser import Net, Node
from kigit.semantic_categorization import (
    HIGH_SPEED_KEYWORDS,
    _is_critical_net,
    _is_power_net,
    classify_change_impact,
    classify_component_change_impact,
    classify_net_flow_impact,
    classify_net_properties,
)

PROPERTY_TAGS = {
    "critical-net",
    "power-net",
    "ground-net",
    "high-speed-net",
    "high-connectivity",
    "medium-connectivity",
    "empty-net",
}
SUBSTRING_NAME_TAGS = {"power-net", "ground-net", "high-speed-net"}
IMPACT_TAGS = {
    "critical-net-change",
    "connectivity-increased",
    "connectivity-decreased",
    "node-added",
    "node-removed",
    "pin-function-changed",
    "pin-type-changed",
}

NEUTRAL_NAMES = st.sampled_from(["Net-1", "SIG", "DATA", "LINE", "/SDA"])
NAME_SUFFIX = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_+-/", max_size=6)


def _with_name(net, name):
    """Sets name in net to 'name'."""
    return Net(code=net.code, name=name, net_class=net.net_class, nodes=net.nodes)


def _with_nodes(net, node_seq):
    """Sets nodes in net to nodes from 'node_seq'."""
    return Net(
        code=net.code, name=net.name, net_class=net.net_class, nodes=tuple(node_seq)
    )


def _other_pintype(pintype):
    """Returns a different output to the one given (input -> output and output -> input)."""
    return "input" if pintype != "input" else "output"


def _other_pin_function(pin_function):
    """Returns a different pinfunction to the one given (VCC -> GND and GND -> VCC)."""
    return "VCC" if pin_function == "GND" else "GND"


def _neutral_net(node_count):
    """Returns a neutral net."""
    return Net(
        code="c",
        name="Net-1",
        net_class="Default",
        nodes=tuple(
            Node(ref=f"N{i}", pin=str(i), pin_function=None, pintype="passive")
            for i in range(node_count)
        ),
    )


@st.composite
def nets_with_node_count(draw, max_nodes=25):
    """Returns nets with random node count."""
    n = draw(st.integers(min_value=0, max_value=max_nodes))
    return _with_name(_neutral_net(n), draw(NEUTRAL_NAMES))


@given(single_nets)
def test_props_tags_are_known_and_unique(net):
    """Tests if tags of single nets are known and unique."""
    tags = classify_net_properties(net)
    assert isinstance(tags, list)
    assert all(isinstance(t, str) for t in tags)
    assert set(tags) <= PROPERTY_TAGS
    assert len(tags) == len(set(tags))


@given(single_nets)
def test_props_connectivity_levels_are_exclusive(net):
    """Tests if the connectivity levels (high, medium) are not shown in tags of nets at the same time and also not if the tag 'empty-net' is in the tags."""
    tags = set(classify_net_properties(net))
    assert not {"medium-connectivity", "high-connectivity"} <= tags
    if "empty-net" in tags:
        assert "medium-connectivity" not in tags
        assert "high-connectivity" not in tags


@given(single_nets)
def test_props_empty_iff_no_nodes(net):
    """Tests if 'empty-net' is shown in tags when no nodes are in it."""
    assert ("empty-net" in classify_net_properties(net)) is (len(net.nodes) == 0)


@given(single_nets)
def test_props_ground_iff_gnd_in_name(net):
    """Tests if a ground net is rightfully marked as ground."""
    assert ("ground-net" in classify_net_properties(net)) is ("GND" in net.name.upper())


@given(single_nets)
def test_props_power_iff_power_fragment(net):
    """Tests if a power net is rightfully marked as power net."""
    assert ("power-net" in classify_net_properties(net)) is _is_power_net(
        net.name.upper()
    )


@given(single_nets)
def test_props_critical_iff_critical_rule(net):
    """Tests if a critical net is rightfully marked as critical."""
    assert ("critical-net" in classify_net_properties(net)) is _is_critical_net(
        net.name.upper()
    )


@given(single_nets)
def test_props_high_speed_iff_keyword_in_name(net):
    """Tests if highspeed keyword is in the name, it also has a highspeed tag."""
    name = net.name.upper()
    expected = any(keyword in name for keyword in HIGH_SPEED_KEYWORDS)
    assert ("high-speed-net" in classify_net_properties(net)) is expected


@given(single_nets)
def test_props_power_implies_critical(net):
    """Tests if a net has the power tag, it also has the critical tag."""
    tags = classify_net_properties(net)
    if "power-net" in tags:
        assert "critical-net" in tags


@given(single_nets)
def test_props_is_deterministic(net):
    """Tests if the classification is deterministic and has the same result each time."""
    assert classify_net_properties(net) == classify_net_properties(net)


@given(nets_with_node_count())
def test_props_connectivity_bucket_matches_node_count(net):
    """Tests if the connectivity bucket is matching the node count."""
    n = len(net.nodes)
    tags = set(classify_net_properties(net))
    if n == 0:
        assert tags == {"empty-net"}
    elif n <= 5:
        assert tags == set()
    elif n <= 10:
        assert tags == {"medium-connectivity"}
    else:
        assert tags == {"high-connectivity"}


@given(single_nets, single_nets)
def test_impact_tags_known_sorted_unique(old, new):
    """Tests if tags are sorted and unique."""
    tags = classify_change_impact(old, new, get_net_changes(old, new))
    assert isinstance(tags, list)
    assert set(tags) <= IMPACT_TAGS
    assert tags == sorted(tags)
    assert len(tags) == len(set(tags))


@given(single_nets, single_nets)
def test_impact_critical_change_iff_either_name_critical(old, new):
    """Tests if either the old or new has a critical net, it gets marked as a critical net change."""
    tags = classify_change_impact(old, new, get_net_changes(old, new))
    expected = _is_critical_net(old.name.upper()) or _is_critical_net(new.name.upper())
    assert ("critical-net-change" in tags) is expected


@given(single_nets, single_nets)
def test_impact_connectivity_direction_matches_counts(old, new):
    """Tests if the increase/decrease tags match the number of nodes increasing/decreasing."""
    tags = classify_change_impact(old, new, get_net_changes(old, new))
    if len(new.nodes) > len(old.nodes):
        assert "connectivity-increased" in tags
        assert "connectivity-decreased" not in tags
    elif len(new.nodes) < len(old.nodes):
        assert "connectivity-decreased" in tags
        assert "connectivity-increased" not in tags
    else:
        assert "connectivity-increased" not in tags
        assert "connectivity-decreased" not in tags


@given(single_nets, single_nets)
def test_impact_connectivity_is_antisymmetric(old, new):
    """Tests if the connectivity is antisymmetric as a change, so old new diff is the opposite to new old diff."""
    forward = classify_change_impact(old, new, None)
    backward = classify_change_impact(new, old, None)
    assert ("connectivity-increased" in forward) == (
        "connectivity-decreased" in backward
    )
    assert ("connectivity-decreased" in forward) == (
        "connectivity-increased" in backward
    )


@given(single_nets)
def test_impact_self_change_is_at_most_critical(net):
    """Tests if self changes are at most a critical net change."""
    tags = classify_change_impact(net, net, get_net_changes(net, net))
    assert set(tags) <= {"critical-net-change"}
    assert ("critical-net-change" in tags) is _is_critical_net(net.name.upper())


@given(single_nets, NAME_SUFFIX)
def test_mutation_appending_to_name_preserves_substring_tags(net, suffix):
    """Tests if appending a name still keeps the substring tags."""
    before = set(classify_net_properties(net)) & SUBSTRING_NAME_TAGS
    after = (
        set(classify_net_properties(_with_name(net, net.name + suffix)))
        & SUBSTRING_NAME_TAGS
    )
    assert before <= after


@given(single_nets)
def test_mutation_injecting_ground_token_adds_ground_tag(net):
    """Tests if adding a ground token to the name adds the ground tag."""
    mutated = _with_name(net, net.name + "GND")
    assert "ground-net" in classify_net_properties(mutated)


@given(single_nets, st.sampled_from(sorted(HIGH_SPEED_KEYWORDS)))
def test_mutation_injecting_high_speed_keyword_adds_tag(net, keyword):
    """Tests if adding highspeed to the name adds the highspeed tag."""
    mutated = _with_name(net, net.name + keyword)
    assert "high-speed-net" in classify_net_properties(mutated)


@given(single_nets)
def test_mutation_injecting_power_fragment_adds_power_and_critical(net):
    """Tests if adding a power fragment to the name adds the power and critical tags."""
    mutated = _with_name(net, net.name + "VCC")
    tags = classify_net_properties(mutated)
    assert "power-net" in tags
    assert "critical-net" in tags


@given(st.integers(min_value=0, max_value=5), st.integers(min_value=6, max_value=30))
def test_mutation_growing_past_threshold_adds_connectivity(small_n, big_n):
    """Tests if changing the count of nodes to be bigger then the limit for the conncetivity level adds a connectivity tag."""
    # <=5 nodes -> no connectivity tag; >5 -> exactly one connectivity level.
    small_tags = set(classify_net_properties(_neutral_net(small_n)))
    assert not {"medium-connectivity", "high-connectivity"} & small_tags
    big_tags = set(classify_net_properties(_neutral_net(big_n)))
    assert {"medium-connectivity", "high-connectivity"} & big_tags


@given(single_nets, nodes)
def test_mutation_adding_a_node_is_reported(base, extra):
    """Tests if adding a node gets reported."""
    keys = {(n.ref, n.pin) for n in base.nodes}
    assume((extra.ref, extra.pin) not in keys)
    new = _with_nodes(base, base.nodes + (extra,))
    tags = classify_change_impact(base, new, get_net_changes(base, new))
    assert "node-added" in tags
    assert "connectivity-increased" in tags


@given(single_nets, nodes)
def test_mutation_removing_a_node_is_reported(base, extra):
    """Tests if removing a node gets reported."""
    keys = {(n.ref, n.pin) for n in base.nodes}
    assume((extra.ref, extra.pin) not in keys)
    bigger = _with_nodes(base, base.nodes + (extra,))
    tags = classify_change_impact(bigger, base, get_net_changes(bigger, base))
    assert "node-removed" in tags
    assert "connectivity-decreased" in tags


@given(single_nets, nodes)
def test_mutation_changing_pintype_is_reported(base, extra):
    """Tests if changing the pintype of a node gets reported."""
    keys = {(n.ref, n.pin) for n in base.nodes}
    assume((extra.ref, extra.pin) not in keys)
    old = _with_nodes(base, base.nodes + (extra,))
    mutated = Node(
        ref=extra.ref,
        pin=extra.pin,
        pin_function=extra.pin_function,
        pintype=_other_pintype(extra.pintype),
    )
    new = _with_nodes(base, base.nodes + (mutated,))
    tags = classify_change_impact(old, new, get_net_changes(old, new))
    assert "pin-type-changed" in tags
    assert "connectivity-increased" not in tags
    assert "connectivity-decreased" not in tags


@given(single_nets, nodes)
def test_mutation_changing_pin_function_is_reported(base, extra):
    """Tests if changing the pin function of a node gets reported."""
    keys = {(n.ref, n.pin) for n in base.nodes}
    assume((extra.ref, extra.pin) not in keys)
    old = _with_nodes(base, base.nodes + (extra,))
    mutated = Node(
        ref=extra.ref,
        pin=extra.pin,
        pin_function=_other_pin_function(extra.pin_function),
        pintype=extra.pintype,
    )
    new = _with_nodes(base, base.nodes + (mutated,))
    tags = classify_change_impact(old, new, get_net_changes(old, new))
    assert "pin-function-changed" in tags
    assert "connectivity-increased" not in tags
    assert "connectivity-decreased" not in tags


@given(single_nets)
def test_mutation_renaming_to_a_critical_name_is_reported(base):
    """Tests if renaming a net to a critical one gets reported."""
    new = _with_name(base, "VCC")  # VCC is a critical rail
    tags = classify_change_impact(base, new, get_net_changes(base, new))
    assert "critical-net-change" in tags


@given(single_nets)
def test_mutation_renaming_away_from_critical_is_still_reported(base):
    """Tests if renaming a critical net away from critical still gets reported."""
    old = _with_name(base, "VCC")
    new = _with_name(base, "Net-1")  # neutral
    tags = classify_change_impact(old, new, get_net_changes(old, new))
    assert "critical-net-change" in tags


def test_example_gnd_is_critical_and_ground():
    """Tests if gnd gets marked as critical and ground"""
    net = Net(code="1", name="GND", net_class="Power", nodes=())
    assert set(classify_net_properties(net)) >= {
        "critical-net",
        "ground-net",
        "empty-net",
    }


def test_example_substring_match_is_a_known_heuristic():
    """Tests if the net classification uses substring heuristic for tagging."""
    net = _with_name(_neutral_net(2), "5V_TOLERANT_IO")
    assert set(classify_net_properties(net)) == {"critical-net", "power-net"}


def test_example_connectivity_thresholds_are_strict():
    """Tests if the connectivity (medium, high) restrains are clarified correctly."""
    assert classify_net_properties(_neutral_net(5)) == []
    assert classify_net_properties(_neutral_net(6)) == ["medium-connectivity"]
    assert classify_net_properties(_neutral_net(10)) == ["medium-connectivity"]
    assert classify_net_properties(_neutral_net(11)) == ["high-connectivity"]


def test_example_appending_to_exact_critical_name_can_drop_critical():
    """Tests if the critical tag gets removed when the name changes the critical."""
    assert "critical-net" in classify_net_properties(_with_name(_neutral_net(0), "GND"))
    relaxed = classify_net_properties(_with_name(_neutral_net(0), "GND0"))
    assert "critical-net" not in relaxed
    assert "ground-net" in relaxed


@pytest.mark.parametrize(
    "field_name, expected_tag",
    [
        ("value", "value-change"),
        ("footprint", "footprint-change"),
        ("ref", "reference-change"),
        ("lib", "symbol-change"),
        ("part", "symbol-change"),
        ("datasheet", "documentation-change"),
        ("description", "documentation-change"),
        ("sheet", "sheet-moved"),
        ("Manufacturer Part Number", "sourcing-change"),
        ("Tolerance", "electrical-spec-change"),
        ("exclude_from_bom", "fitment-change"),
        ("Some Vendor Library Field", "metadata-change"),
    ],
)
def test_single_change_maps_to_its_bucket(field_name, expected_tag):
    assert classify_component_change_impact((field_name,)) == [expected_tag]


@pytest.mark.parametrize(
    "variant",
    [
        "Manufacturer Part Number",
        "Manufacturer_Part_Number",
        "manufacturer-part-number",
    ],
)
def test_property_name_variants_collapse_to_one_bucket(variant):
    assert classify_component_change_impact((variant,)) == ["sourcing-change"]


def test_impact_tags_accumulate_dedupe_and_sort():
    names = (
        "value",
        "footprint",
        "Manufacturer Part Number",
        "LCSC",
    )  # LCSC dups sourcing
    assert classify_component_change_impact(names) == [
        "footprint-change",
        "sourcing-change",
        "value-change",
    ]


def test_no_changes_yields_no_tags():
    assert classify_component_change_impact(()) == []


# --- placement classification -------------------------------------------------

from dataclasses import replace

from kigit.schematics_parser import Placement
from kigit.semantic_categorization import (
    classify_placement_change_impact,
    placement_distance_mm,
    rotation_delta_deg,
)
from kigit.constants import POSITION_DELTA_MM, ROTATION_DELTA_DEG


def _place(**over) -> Placement:
    base = Placement(ref="U1", val="x", package="p", x=0.0, y=0.0, rotation=0.0, side="top")
    return replace(base, **over)


def test_placement_distance_is_euclidean():
    """Distance combines the X and Y shift (3-4-5 triangle => 5)."""
    assert placement_distance_mm(_place(), _place(x=3.0, y=4.0)) == 5.0


def test_rotation_delta_wraps_around_360():
    """359 deg -> 1 deg is a 2 degree change, not 358."""
    assert rotation_delta_deg(359.0, 1.0) == pytest.approx(2.0)
    assert rotation_delta_deg(0.0, 360.0) == pytest.approx(0.0)


def test_classify_placement_moved_only_beyond_threshold():
    """Just above threshold is moved; just below is silent."""
    assert classify_placement_change_impact(
        _place(), _place(x=POSITION_DELTA_MM * 2), POSITION_DELTA_MM, ROTATION_DELTA_DEG
    ) == ["component-moved"]
    assert classify_placement_change_impact(
        _place(), _place(x=POSITION_DELTA_MM / 2), POSITION_DELTA_MM, ROTATION_DELTA_DEG
    ) == []


def test_classify_placement_tags_are_sorted_and_deduped():
    """Multiple simultaneous changes yield a sorted, unique tag list."""
    tags = classify_placement_change_impact(
        _place(x=0.0, rotation=0.0, side="top"),
        _place(x=5.0, rotation=90.0, side="bottom"),
        POSITION_DELTA_MM,
        ROTATION_DELTA_DEG,
    )
    assert tags == ["component-moved", "component-rotated", "side-changed"]


# --- classify_net_flow_impact ---------------------------------------------------


def test_flow_into_gnd_is_critical_and_ground():
    tags = classify_net_flow_impact(("+3.3V",), ("GND", "Net-(U1-ADJ)"))
    assert tags == ["critical-net-involved", "ground-net-involved"]


def test_flow_touching_vcc_is_critical_and_power():
    tags = classify_net_flow_impact(("VCC",), ("SIG_A",))
    assert tags == ["critical-net-involved", "power-net-involved"]


def test_flow_touching_analog_ground_is_ground_only():
    """AGND is not in the critical list nor a power fragment, but it is ground."""
    tags = classify_net_flow_impact(("AGND",), ("SIG_A",))
    assert tags == ["ground-net-involved"]


def test_flow_between_neutral_nets_has_no_tags():
    assert classify_net_flow_impact(("SIG_A",), ("SIG_B", "SIG_C")) == []
