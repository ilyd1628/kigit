# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from dataclasses import dataclass
from kigit.parser import Net, Node
from kigit.semantic_categorization import classify_change_impact


@dataclass(frozen=True)
class NetRename:
    old: Net
    new: Net


@dataclass(frozen=True)
class NetDiff:
    new: Net
    old: Net
    impact_tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class NetlistDiff:
    added: frozenset[Net]
    removed: frozenset[Net]
    changed: frozenset[NetDiff]
    renamed: frozenset[NetRename]


def _match_renames(removed, added):
    candidates = [
        (r, a)
        for r in removed
        for a in added
        if r.nodes and set(r.nodes) == set(a.nodes)
    ]

    candidates.sort(key=lambda pair: (pair[0].name, pair[1].name))

    used_old, used_new, renames = set(), set(), []
    for r, a in candidates:
        if r.name in used_old or a.name in used_new:
            continue
        renames.append(NetRename(old=r, new=a))
        used_old.add(r.name)
        used_new.add(a.name)

    leftover_removed = frozenset(r for r in removed if r.name not in used_old)
    leftover_added = frozenset(a for a in added if a.name not in used_new)
    return frozenset(renames), leftover_removed, leftover_added


def diff_netlists(old, new):
    old_nets = {n.name: n for n in old.nets if not _is_unconnected(n)}
    new_nets = {n.name: n for n in new.nets if not _is_unconnected(n)}

    added = frozenset(new_nets[name] for name in new_nets.keys() - old_nets.keys())
    removed = frozenset(old_nets[name] for name in old_nets.keys() - new_nets.keys())

    renamed, removed, added = _match_renames(removed, added)

    changed = set()
    for name in old_nets.keys() & new_nets.keys():
        old_net = old_nets[name]
        new_net = new_nets[name]

        changes = get_net_changes(old_net, new_net)
        if not changes:
            continue

        impact_tags = tuple(classify_change_impact(old_net, new_net, changes))
        changed.add(NetDiff(old=old_net, new=new_net, impact_tags=impact_tags))

    return NetlistDiff(
        added=added, removed=removed, changed=frozenset(changed), renamed=renamed
    )


def _is_unconnected(net):
    return net.name.startswith("unconnected-")


def get_net_changes(old: Net, new: Net) -> dict | None:
    if old == new:
        return None

    changes = {}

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
