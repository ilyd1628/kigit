# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from dataclasses import dataclass
from kigit.parser import Net, Netlist, Node


@dataclass(frozen=True)
class NetDiff:
    new: Net
    old: Net


@dataclass(frozen=True)
class NetlistDiff:
    added: frozenset[Net]
    removed: frozenset[Net]
    changed: frozenset[NetDiff]


def _is_unconnected(net):
    return net.name.startswith("unconnected-")


def diff_netlists(old: Netlist, new: Netlist) -> NetlistDiff:
    """Returns the NetlistDiff object from two Netlists."""

    old_nets = {net.name: net for net in old.nets if not _is_unconnected(net)}
    new_nets = {net.name: net for net in new.nets if not _is_unconnected(net)}

    added = frozenset(new_nets[name] for name in new_nets.keys() - old_nets.keys())
    removed = frozenset(old_nets[name] for name in old_nets.keys() - new_nets.keys())

    added_by_nodes = {frozenset(n.nodes): n for n in added}
    removed_by_nodes = {frozenset(n.nodes): n for n in removed}

    rename_keys = added_by_nodes.keys() & removed_by_nodes.keys()

    added = frozenset(n for k, n in added_by_nodes.items() if k not in rename_keys)
    removed = frozenset(n for k, n in removed_by_nodes.items() if k not in rename_keys)

    changed = frozenset(
        NetDiff(old=old_nets[name], new=new_nets[name])
        for name in old_nets.keys() & new_nets.keys()
        if old_nets[name] != new_nets[name]
        and get_net_changes(old_nets[name], new_nets[name]) is not None
    )

    return NetlistDiff(added=added, removed=removed, changed=changed)


def get_net_changes(old: Net, new: Net) -> dict | None:
    if old == new:
        return None

    changes = {}
    # if old.code != new.code:
    #     changes["code"] = {"old": old.code, "new": new.code}

    if old.name != new.name:
        changes["name"] = {"old": old.name, "new": new.name}

    if old.net_class != new.net_class:
        changes["net_class"] = {"old": old.net_class, "new": new.net_class}

    if old.nodes != new.nodes:
        changes["nodes"] = compare_node_lists(old.nodes, new.nodes)

    return changes


def compare_node_lists(
    old_nodes: tuple[Node, ...], new_nodes: tuple[Node, ...]
) -> dict:

    # Assuming n.ref, n.pin can uniquely identify a node.
    # TODO: Might change later if criteria isn't enough

    old_dict = {(n.ref, n.pin): n for n in old_nodes}
    new_dict = {(n.ref, n.pin): n for n in new_nodes}

    return {
        "added": [new_dict[key] for key in new_dict.keys() - old_dict.keys()],
        "removed": [old_dict[key] for key in old_dict.keys() - new_dict.keys()],
        "changed": [
            {"old": old_dict[key], "new": new_dict[key]}
            for key in old_dict.keys() & new_dict.keys()
            if old_dict[key] != new_dict[key]
        ],
    }
