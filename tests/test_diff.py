# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""
Right now there are no good fixtures available, so for testing invariants are used and also mutation properties.
"""

from hypothesis import assume, given

from kigit.diff import compare_node_lists, diff_netlists, get_net_changes
from kigit.parser import Net, Netlist

from strategies import (
    changed_names,
    net_names,
    netlists,
    node_tuples,
    nodes,
    single_nets,
)


@given(netlists())
def test_diff_with_itself_is_empty(netlist):
    result = diff_netlists(netlist, netlist)
    assert not result.added
    assert not result.removed
    assert not result.changed


@given(netlists(), netlists())
def test_diff_categories_have_disjoint_names(old, new):
    # A net name cannot be added, removed and changed at the same time
    result = diff_netlists(old, new)
    added = net_names(result.added)
    removed = net_names(result.removed)
    changed = changed_names(result)
    assert added.isdisjoint(removed)
    assert added.isdisjoint(changed)
    assert removed.isdisjoint(changed)


@given(netlists(), netlists())
def test_diff_is_antisymmetric(old, new):
    forward = diff_netlists(old, new)
    backward = diff_netlists(new, old)
    assert forward.added == backward.removed
    assert forward.removed == backward.added
    assert changed_names(forward) == {nd.new.name for nd in backward.changed}


@given(netlists(), netlists())
def test_added_and_removed_respect_membership(old, new):
    # Every added net exists only in `new`, every removed net only in `old`
    result = diff_netlists(old, new)
    old_names = {n.name for n in old.nets}
    new_names = {n.name for n in new.nets}
    for net in result.added:
        assert net.name in new_names and net.name not in old_names
    for net in result.removed:
        assert net.name in old_names and net.name not in new_names


@given(netlists(with_unconnected=True), netlists(with_unconnected=True))
def test_unconnected_nets_are_never_reported(old, new):
    result = diff_netlists(old, new)
    reported = (
        net_names(result.added)
        | net_names(result.removed)
        | changed_names(result)
        | {nd.new.name for nd in result.changed}
    )
    assert not any(name.startswith("unconnected-") for name in reported)


def _fresh_name(existing):
    # A net name that is guaranteed not to be in `existing`
    return next(n for n in (f"FRESH{i}" for i in range(10_000)) if n not in existing)


@given(netlists(), single_nets)
def test_adding_a_net_is_reported_as_added(base, template):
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
    assert get_net_changes(net, net) is None


@given(single_nets, single_nets)
def test_get_net_changes_reports_only_known_fields(old, new):
    changes = get_net_changes(old, new)
    if old == new:
        assert changes is None
    else:
        assert changes is not None
        assert set(changes).issubset({"name", "net_class", "nodes"})


def test_get_net_changes_detects_renamed_field():
    old = Net(code="1", name="OLD", net_class="Default", nodes=())
    new = Net(code="1", name="NEW", net_class="Default", nodes=())
    changes = get_net_changes(old, new)
    assert changes is not None
    assert changes["name"] == {"old": "OLD", "new": "NEW"}


def test_get_net_changes_ignores_code_only_difference():
    old = Net(code="1", name="N", net_class="Default", nodes=())
    new = Net(code="7", name="N", net_class="Default", nodes=())
    assert get_net_changes(old, new) is None


@given(node_tuples)
def test_compare_node_lists_identity_is_empty(node_list):
    result = compare_node_lists(node_list, node_list)
    assert result == {"added": [], "removed": [], "changed": []}


@given(node_tuples, node_tuples)
def test_compare_node_lists_always_has_three_keys(old, new):
    result = compare_node_lists(old, new)
    assert set(result) == {"added", "removed", "changed"}


@given(node_tuples, node_tuples)
def test_compare_node_lists_categories_are_disjoint(old, new):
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
    assume((extra.ref, extra.pin) not in {(n.ref, n.pin) for n in old})
    result = compare_node_lists(old, old + (extra,))
    assert extra in result["added"]
    assert {(n.ref, n.pin) for n in result["added"]} == {(extra.ref, extra.pin)}
    assert not result["removed"]
