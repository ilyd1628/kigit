# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""
Right now there are no good fixtures available, so for testing invariants are used and also mutation properties.
"""

from dataclasses import replace

from hypothesis import assume, given

from kigit.constants import (
    MAX_CLUSTER_NETS_FOR_NARRATIVE,
    POSITION_DELTA_MM,
    ROTATION_DELTA_DEG,
)
from strategies import (
    changed_names,
    net_names,
    netlists,
    node_tuples,
    nodes,
    single_nets,
)

from kigit.schematics_diff import (
    NodeFlow,
    compare_node_lists,
    correlate_node_flows,
    diff_components,
    diff_netlists,
    diff_placements,
    get_net_changes,
    group_flows,
)
from kigit.schematics_parser import Component, Net, Netlist, Node, Placement


def _c(uuid: str, **over) -> Component:
    base = Component(
        ref="R1",
        value="10k",
        footprint="fp",
        datasheet="",
        description="",
        lib="Device",
        part="R",
        sheet="/",
        uuid=uuid,
        properties=(),
    )
    return replace(base, **over)


def test_value_change_is_tagged():
    old = (_c("u1"),)
    new = (_c("u1", value="22k"),)
    diff = diff_components(old, new)
    assert len(diff.changed) == 1
    assert "value-change" in diff.changed[0].impact_tags


def test_identical_components_produce_no_diff():
    same = (_c("u1"),)
    d = diff_components(same, same)
    assert not d.added and not d.removed and not d.changed


@given(netlists())
def test_diff_with_itself_is_empty(netlist):
    """Tests if diffing the same file will result in an empty diff."""
    result = diff_netlists(netlist, netlist)
    assert not result.added
    assert not result.removed
    assert not result.changed


@given(netlists(), netlists())
def test_diff_categories_have_disjoint_names(old, new):
    """Tests if a net name cannot be added, removed and changed at the same time"""
    result = diff_netlists(old, new)
    added = net_names(result.added)
    removed = net_names(result.removed)
    changed = changed_names(result)
    assert added.isdisjoint(removed)
    assert added.isdisjoint(changed)
    assert removed.isdisjoint(changed)


@given(netlists(), netlists())
def test_diff_is_antisymmetric(old, new):
    """Tests if the diff is antisymmetric. The old new diff should have the same things in added as the new old diff in removed."""
    forward = diff_netlists(old, new)
    backward = diff_netlists(new, old)
    assert forward.added == backward.removed
    assert forward.removed == backward.added
    assert changed_names(forward) == {nd.new.name for nd in backward.changed}


@given(netlists(), netlists())
def test_added_and_removed_respect_membership(old, new):
    """Tests if every added net exists only in `new`, every removed net only in `old`"""
    result = diff_netlists(old, new)
    old_names = {n.name for n in old.nets}
    new_names = {n.name for n in new.nets}
    for net in result.added:
        assert net.name in new_names and net.name not in old_names
    for net in result.removed:
        assert net.name in old_names and net.name not in new_names


@given(netlists(with_unconnected=True), netlists(with_unconnected=True))
def test_unconnected_nets_are_never_reported(old, new):
    """Tests if not connected nets are never reported."""
    result = diff_netlists(old, new)
    reported = (
        net_names(result.added)
        | net_names(result.removed)
        | changed_names(result)
        | {nd.new.name for nd in result.changed}
    )
    assert not any(name.startswith("unconnected-") for name in reported)


def _fresh_name(existing):
    """Tests if a net name is guaranteed not to be in `existing`."""
    return next(n for n in (f"FRESH{i}" for i in range(10_000)) if n not in existing)


@given(netlists(), single_nets)
def test_adding_a_net_is_reported_as_added(base, template):
    """Tests if an added net is reported as an added net."""
    extra = Net(
        code="999",
        name=_fresh_name({n.name for n in base.nets}),
        net_class=template.net_class,
        nodes=template.nodes,
    )
    new = Netlist(nets=base.nets + (extra,))
    result = diff_netlists(base, new)
    assert extra in result.added
    assert net_names(result.added) == {extra.name}
    assert not result.removed
    assert not result.changed


@given(netlists())
def test_removing_a_net_is_reported_as_removed(base):
    """Tests if a removed net is reported as a removed net."""
    assume(len(base.nets) > 0)
    victim = base.nets[0]
    new = Netlist(nets=base.nets[1:])
    result = diff_netlists(base, new)
    assert victim in result.removed
    assert net_names(result.removed) == {victim.name}
    assert not result.added
    assert not result.changed


@given(netlists())
def test_changing_net_class_is_reported_as_changed(base):
    """Tests if a changed net is reported as a changed net."""
    assume(len(base.nets) > 0)
    victim = base.nets[0]
    modified = Net(
        code=victim.code,
        name=victim.name,
        net_class=victim.net_class + "_MODIFIED",
        nodes=victim.nodes,
    )
    new = Netlist(nets=(modified,) + base.nets[1:])
    result = diff_netlists(base, new)
    assert changed_names(result) == {victim.name}
    assert not result.added
    assert not result.removed


@given(netlists(), nodes)
def test_changing_nodes_is_reported_as_changed(base, extra_node):
    """Tests if a changed node is reported as a changed node."""
    assume(len(base.nets) > 0)
    victim = base.nets[0]
    modified = Net(
        code=victim.code,
        name=victim.name,
        net_class=victim.net_class,
        nodes=victim.nodes + (extra_node,),
    )
    new = Netlist(nets=(modified,) + base.nets[1:])
    result = diff_netlists(base, new)
    assert changed_names(result) == {victim.name}
    assert not result.added
    assert not result.removed


@given(netlists())
def test_rename_is_reported(base):
    """Tests if a rename is reported as a rename."""
    assume(len(base.nets) > 0)
    victim = base.nets[0]
    assume(len(victim.nodes) > 0)
    renamed = Net(
        code=victim.code,
        name=victim.name + "_RENAMED",
        net_class=victim.net_class,
        nodes=victim.nodes,
    )
    new = Netlist(nets=(renamed,) + base.nets[1:])
    result = diff_netlists(base, new)
    assert result.renamed
    assert not result.added
    assert not result.removed
    assert not result.changed


@given(netlists())
def test_code_only_change_is_not_reported(base):
    """Tests if a change only in the code of a Net is not reported."""
    assume(len(base.nets) > 0)
    victim = base.nets[0]
    recoded = Net(
        code=victim.code + "00",
        name=victim.name,
        net_class=victim.net_class,
        nodes=victim.nodes,
    )
    new = Netlist(nets=(recoded,) + base.nets[1:])
    result = diff_netlists(base, new)
    assert victim.name not in changed_names(result)
    assert not result.added
    assert not result.removed


@given(netlists())
def test_code_renumbering_produces_empty_diff(base):
    """Tests if a renumbered code of a Net results in an empty diff."""
    renumbered = Netlist(
        nets=tuple(
            Net(
                code=str(i + 1000),
                name=n.name,
                net_class=n.net_class,
                nodes=n.nodes,
            )
            for i, n in enumerate(base.nets)
        )
    )
    result = diff_netlists(base, renumbered)
    assert not result.added
    assert not result.removed
    assert not result.changed


@given(single_nets)
def test_get_net_changes_identity_is_none(net):
    """Tests if a identical net returns None."""
    assert get_net_changes(net, net) is None


@given(single_nets, single_nets)
def test_get_net_changes_reports_only_known_fields(old, new):
    """Tests if get_net_changes only reports known fields (name, net_class, nodes)."""
    changes = get_net_changes(old, new)
    if old == new:
        assert changes is None
    else:
        assert changes is not None
        assert set(changes).issubset({"name", "net_class", "nodes"})


def test_get_net_changes_detects_renamed_field():
    """Tests if get_net_changes detects a renamed field."""
    old = Net(code="1", name="OLD", net_class="Default", nodes=())
    new = Net(code="1", name="NEW", net_class="Default", nodes=())
    changes = get_net_changes(old, new)
    assert changes is not None
    assert changes["name"] == {"old": "OLD", "new": "NEW"}


def test_get_net_changes_ignores_code_only_difference():
    """Tests if get_net_changes ignores the difference if it is only in the code of a Net."""
    old = Net(code="1", name="N", net_class="Default", nodes=())
    new = Net(code="7", name="N", net_class="Default", nodes=())
    assert get_net_changes(old, new) is None


@given(node_tuples)
def test_compare_node_lists_identity_is_empty(node_list):
    """Tests if compare_node_lists with a indentical list will result in an empty result."""
    result = compare_node_lists(node_list, node_list)
    assert result == {"added": [], "removed": [], "changed": []}


@given(node_tuples, node_tuples)
def test_compare_node_lists_always_has_three_keys(old, new):
    """Tests if compare_node_lists has always the three keys of added, removed and changed."""
    result = compare_node_lists(old, new)
    assert set(result) == {"added", "removed", "changed"}


@given(node_tuples, node_tuples)
def test_compare_node_lists_categories_are_disjoint(old, new):
    """Tests if compare_node_lists has never the same element in added, removed and changed."""
    result = compare_node_lists(old, new)

    def identity(node):
        return (node.ref, node.pin)

    added = {identity(n) for n in result["added"]}
    removed = {identity(n) for n in result["removed"]}
    changed = {identity(c["old"]) for c in result["changed"]}
    assert added.isdisjoint(removed)
    assert added.isdisjoint(changed)
    assert removed.isdisjoint(changed)


@given(node_tuples, nodes)
def test_compare_node_lists_detects_added_node(old, extra):
    """Tests if compare_node_lists detects if a node was added."""
    assume((extra.ref, extra.pin) not in {(n.ref, n.pin) for n in old})
    result = compare_node_lists(old, old + (extra,))
    assert extra in result["added"]
    assert {(n.ref, n.pin) for n in result["added"]} == {(extra.ref, extra.pin)}
    assert not result["removed"]


def _p(ref: str, **over) -> Placement:
    """Build a Placement with sensible defaults, overriding individual fields."""
    base = Placement(
        ref=ref, val="10k", package="R_0603", x=0.0, y=0.0, rotation=0.0, side="top"
    )
    return replace(base, **over)


def _diff(old, new):
    return diff_placements(old, new, POSITION_DELTA_MM, ROTATION_DELTA_DEG)


def test_placement_move_beyond_threshold_is_tagged_moved():
    """A shift larger than the position threshold is reported as component-moved."""
    diff = _diff((_p("U1"),), (_p("U1", x=2.0),))
    (change,) = diff.changed
    assert change.new.ref == "U1"
    assert "component-moved" in change.impact_tags


def test_placement_rotation_is_tagged_rotated():
    """A rotation change is reported as component-rotated."""
    diff = _diff((_p("C1", rotation=0.0),), (_p("C1", rotation=90.0),))
    (change,) = diff.changed
    assert change.impact_tags == ("component-rotated",)


def test_placement_side_flip_is_tagged_side_changed():
    """A top<->bottom flip is reported as side-changed."""
    diff = _diff((_p("J1", side="top"),), (_p("J1", side="bottom"),))
    (change,) = diff.changed
    assert change.impact_tags == ("side-changed",)


def test_placement_within_threshold_reports_nothing():
    """Sub-threshold jitter in position and rotation produces no change."""
    old = (_p("R1", x=1.0, y=1.0, rotation=90.0),)
    new = (
        _p(
            "R1",
            x=1.0 + POSITION_DELTA_MM / 2,
            y=1.0,
            rotation=90.0 + ROTATION_DELTA_DEG / 2,
        ),
    )
    diff = _diff(old, new)
    assert diff.changed == ()
    assert diff.added == () and diff.removed == ()


def test_placement_added_and_removed_are_keyed_by_ref():
    """A ref only on one side is reported as added or removed, not changed."""
    diff = _diff((_p("U1"),), (_p("U2"),))
    assert tuple(p.ref for p in diff.removed) == ("U1",)
    assert tuple(p.ref for p in diff.added) == ("U2",)
    assert diff.changed == ()


def test_placement_flip_can_carry_multiple_tags():
    """A flip that also moves and rotates carries all applicable tags."""
    old = (_p("U1", x=0.0, rotation=0.0, side="top"),)
    new = (_p("U1", x=5.0, rotation=180.0, side="bottom"),)
    (change,) = _diff(old, new).changed
    assert set(change.impact_tags) == {
        "component-moved",
        "component-rotated",
        "side-changed",
    }


# --- node flow correlation (net split / merge / move / reconnection) -----------


def _fn(ref: str, pin: str, pin_function=None, pintype="passive") -> Node:
    return Node(ref=ref, pin=pin, pin_function=pin_function, pintype=pintype)


def _net(name: str, *nodes: Node, code: str = "1") -> Net:
    return Net(code=code, name=name, net_class="Default", nodes=tuple(nodes))


def _lt1762_regulator_netlists() -> tuple[Netlist, Netlist]:
    """The real-world scenario from the design discussion: on the old side all
    regulator pads hang off '+3.3V'; on the new side they split away to 'GND' and
    'Net-(U1-ADJ)', and R42 is renamed to R14 along the way."""
    old = Netlist(
        nets=(
            _net(
                "+3.3V",
                _fn("C1", "1"),
                _fn("R4", "2"),
                _fn("R42", "2"),
                _fn("U1", "1", "OUT_1", "power_out"),
                _fn("U1", "2", "ADJ_2", "input"),
                _fn("U1", "4", "GND_4", "power_in"),
                _fn("U1", "5", "~{SHDN}_5", "input"),
                _fn("U2", "1", "GND_1", "power_in"),
            ),
        )
    )
    new = Netlist(
        nets=(
            _net("+3.3V", _fn("C1", "1"), _fn("U1", "1", "OUT_1", "power_out")),
            _net(
                "GND",
                _fn("U1", "4", "GND_4", "power_in"),
                _fn("U1", "5", "~{SHDN}_5", "input"),
                _fn("U2", "1", "GND_1", "power_in"),
                code="2",
            ),
            _net(
                "Net-(U1-ADJ)",
                _fn("R14", "2"),
                _fn("R4", "2"),
                _fn("U1", "2", "ADJ_2", "input"),
                code="3",
            ),
        )
    )
    return old, new


def test_net_split_is_detected_with_component_rename_in_play():
    """One source feeding two targets is narrated as a single split; the renamed
    pad (R42 -> R14) correlates instead of surfacing as an unrelated add/remove."""
    old, new = _lt1762_regulator_netlists()
    diff = diff_netlists(old, new, rename_map={"R42": "R14"})

    assert len(diff.flows) == 1
    structure = diff.flows[0]
    assert structure.kind == "split"
    assert structure.pivot == "+3.3V"
    assert {(f.from_net, f.to_net) for f in structure.flows} == {
        ("+3.3V", "GND"),
        ("+3.3V", "Net-(U1-ADJ)"),
    }
    by_target = {f.to_net: f for f in structure.flows}
    assert [(n.ref, n.pin) for n in by_target["GND"].nodes] == [
        ("U1", "4"),
        ("U1", "5"),
        ("U2", "1"),
    ]
    assert [(n.ref, n.pin) for n in by_target["Net-(U1-ADJ)"].nodes] == [
        ("R14", "2"),
        ("R4", "2"),
        ("U1", "2"),
    ]
    assert structure.impact_tags == ("critical-net-involved", "ground-net-involved")


def test_flows_are_additive_and_raw_buckets_are_untouched():
    """Correlation adds a narrative on top of the raw diff, it never edits it."""
    old, new = _lt1762_regulator_netlists()
    diff = diff_netlists(old, new, rename_map={"R42": "R14"})

    assert {net.name for net in diff.added} == {"GND", "Net-(U1-ADJ)"}
    assert diff.removed == frozenset()
    assert {nd.old.name for nd in diff.changed} == {"+3.3V"}

    structure = diff.flows[0]
    assert structure.consumed_additions() == frozenset(
        {
            ("GND", "U1", "4"),
            ("GND", "U1", "5"),
            ("GND", "U2", "1"),
            ("Net-(U1-ADJ)", "R14", "2"),
            ("Net-(U1-ADJ)", "R4", "2"),
            ("Net-(U1-ADJ)", "U1", "2"),
        }
    )
    assert structure.consumed_removals() == frozenset(
        {
            ("+3.3V", "U1", "4"),
            ("+3.3V", "U1", "5"),
            ("+3.3V", "U2", "1"),
            ("+3.3V", "R14", "2"),
            ("+3.3V", "R4", "2"),
            ("+3.3V", "U1", "2"),
        }
    )


def test_reversed_split_is_a_merge():
    """Swapping old and new turns the same edit into one merge back into '+3.3V'."""
    old, new = _lt1762_regulator_netlists()
    diff = diff_netlists(new, old, rename_map={"R14": "R42"})

    assert len(diff.flows) == 1
    structure = diff.flows[0]
    assert structure.kind == "merge"
    assert structure.pivot == "+3.3V"
    assert {f.from_net for f in structure.flows} == {"GND", "Net-(U1-ADJ)"}


def test_all_pads_moving_to_one_existing_net_is_a_move():
    old = Netlist(nets=(_net("A", _fn("R1", "1"), _fn("R2", "1")), _net("B", _fn("C1", "1"), code="2")))
    new = Netlist(nets=(_net("B", _fn("C1", "1"), _fn("R1", "1"), _fn("R2", "1")),))
    diff = diff_netlists(old, new)

    assert len(diff.flows) == 1
    structure = diff.flows[0]
    assert structure.kind == "move"
    assert structure.pivot == "A"
    assert [(n.ref, n.pin) for n in structure.flows[0].nodes] == [("R1", "1"), ("R2", "1")]


def test_two_sources_into_one_new_net_is_a_merge():
    old = Netlist(nets=(_net("A", _fn("R1", "1")), _net("B", _fn("R2", "1"), code="2")))
    new = Netlist(nets=(_net("C", _fn("R1", "1"), _fn("R2", "1")),))
    diff = diff_netlists(old, new)

    assert [s.kind for s in diff.flows] == ["merge"]
    assert diff.flows[0].pivot == "C"


def test_many_to_many_tangle_is_a_neutral_reconnection():
    """A genuine tangle gets the neutral name and the alphabetically first net as
    pivot, instead of a fabricated split or merge story."""
    old = Netlist(nets=(_net("A", _fn("R1", "1"), _fn("R2", "1")), _net("B", _fn("R3", "1"), code="2")))
    new = Netlist(
        nets=(_net("C", _fn("R1", "1"), _fn("R3", "1")), _net("D", _fn("R2", "1"), code="2"))
    )
    diff = diff_netlists(old, new)

    assert [s.kind for s in diff.flows] == ["reconnection"]
    assert diff.flows[0].pivot == "A"
    assert {(f.from_net, f.to_net) for f in diff.flows[0].flows} == {
        ("A", "C"),
        ("A", "D"),
        ("B", "C"),
    }


def test_net_rename_is_not_reported_as_a_flow():
    """A pure net rename (identical node set) is folded away, not re-told as a move."""
    nodes = (_fn("R1", "1"), _fn("R2", "1"))
    old = Netlist(nets=(_net("OLD_NAME", *nodes),))
    new = Netlist(nets=(_net("NEW_NAME", *nodes),))
    diff = diff_netlists(old, new)

    assert len(diff.renamed) == 1
    assert diff.flows == ()


def test_pads_on_one_side_only_are_not_flows():
    """Component add/remove is not reconnection: pads present on one side only."""
    old = Netlist(nets=(_net("A", _fn("R1", "1")),))
    new = Netlist(nets=(_net("A", _fn("R1", "1"), _fn("R9", "1")),))
    assert diff_netlists(old, new).flows == ()


def test_pad_becoming_unconnected_is_not_a_flow():
    """unconnected-* pseudo-nets are ignored: dropping a pad off a net stays a
    plain node removal."""
    old = Netlist(nets=(_net("A", _fn("R1", "1"), _fn("R2", "1")),))
    new = Netlist(
        nets=(
            _net("A", _fn("R1", "1")),
            _net("unconnected-(R2-Pad1)", _fn("R2", "1"), code="2"),
        )
    )
    assert diff_netlists(old, new).flows == ()


def test_oversized_cluster_is_not_narrated():
    """A star wider than MAX_CLUSTER_NETS_FOR_NARRATIVE is a rework, not a story:
    no structure is emitted and the raw sections keep the full detail."""
    fan_out = MAX_CLUSTER_NETS_FOR_NARRATIVE  # source + N targets > limit
    old_nodes = [_fn("R1", str(i)) for i in range(fan_out)]
    old = Netlist(nets=(_net("S", *old_nodes),))
    new = Netlist(
        nets=tuple(
            _net(f"T{i}", node, code=str(i + 1)) for i, node in enumerate(old_nodes)
        )
    )
    diff = diff_netlists(old, new)

    assert diff.flows == ()
    assert {net.name for net in diff.added} == {f"T{i}" for i in range(fan_out)}
    assert {net.name for net in diff.removed} == {"S"}


def test_pad_on_two_nets_at_once_is_left_to_the_raw_sections():
    """Invalid input (same pad on two nets in one netlist) is never guessed at."""
    old = Netlist(nets=(_net("A", _fn("R1", "1")), _net("B", _fn("R1", "1"), code="2")))
    new = Netlist(nets=(_net("C", _fn("R1", "1")),))
    assert correlate_node_flows(old, new) == ()


@given(netlists())
def test_identical_netlists_have_no_flows(netlist):
    assert diff_netlists(netlist, netlist).flows == ()


@given(netlists(), netlists())
def test_consumed_pairs_are_a_subset_of_the_raw_diff(old, new):
    """The suppression contract: every (net, ref, pin) a flow consumes must exist
    in the raw diff, so hiding consumed pads can never hide anything unexplained."""
    diff = diff_netlists(old, new)

    raw_removals = set()
    for net in diff.removed:
        raw_removals.update((net.name, n.ref, n.pin) for n in net.nodes)
    raw_additions = set()
    for net in diff.added:
        raw_additions.update((net.name, n.ref, n.pin) for n in net.nodes)
    for net_diff in diff.changed:
        node_changes = compare_node_lists(net_diff.old.nodes, net_diff.new.nodes)
        raw_removals.update(
            (net_diff.old.name, n.ref, n.pin) for n in node_changes["removed"]
        )
        raw_additions.update(
            (net_diff.new.name, n.ref, n.pin) for n in node_changes["added"]
        )

    for structure in diff.flows:
        assert structure.consumed_removals() <= raw_removals
        assert structure.consumed_additions() <= raw_additions


@given(netlists(), netlists())
def test_correlate_node_flows_is_antisymmetric(old, new):
    """Reversing the comparison reverses every flow (same pads, arrows flipped)."""

    def signature(flows, flipped: bool):
        return {
            (
                (flow.to_net, flow.from_net) if flipped else (flow.from_net, flow.to_net),
                frozenset((n.ref, n.pin) for n in flow.nodes),
            )
            for flow in flows
        }

    forward = correlate_node_flows(old, new)
    backward = correlate_node_flows(new, old)
    assert signature(forward, flipped=False) == signature(backward, flipped=True)


@given(netlists(), netlists())
def test_group_flows_partitions_all_flows(old, new):
    """Grouping keeps every correlated flow at most once and drops only whole
    oversized clusters, never single flows."""
    flows = correlate_node_flows(old, new)
    structures = group_flows(flows)

    narrated = [flow for structure in structures for flow in structure.flows]
    assert len(narrated) == len(set(narrated))
    assert set(narrated) <= set(flows)
    for structure in structures:
        involved = {f.from_net for f in structure.flows} | {
            f.to_net for f in structure.flows
        }
        assert len(involved) <= MAX_CLUSTER_NETS_FOR_NARRATIVE
        assert structure.kind in {"split", "merge", "move", "reconnection"}
