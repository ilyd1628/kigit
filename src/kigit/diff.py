# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from dataclasses import dataclass
from kigit.parser import Net, Node
from kigit.semantic_categorization import classify_change_impact


@dataclass(frozen=True)
class NetRename:
    """Lists the old and new name of a Net."""

    old: Net
    new: Net


@dataclass(frozen=True)
class NetDiff:
    """Lists the old and new version of a Net"""

    new: Net
    old: Net
    impact_tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class NetlistDiff:
    """Lists added, removed, changed and renamed parts of the NetList."""

    added: frozenset[Net]
    removed: frozenset[Net]
    changed: frozenset[NetDiff]
    renamed: frozenset[NetRename]


def _match_renames(removed, added):
    """Matches the renames to the changes tracked in removed and added."""
    # Sets a candidate if an element is in removed and added.
    candidates = [
        (r, a)
        for r in removed
        for a in added
        if r.nodes and set(r.nodes) == set(a.nodes)
    ]

    candidates.sort(key=lambda pair: (pair[0].name, pair[1].name))

    # sets used old and new  sets, aswell as the list of renames.
    used_old, used_new, renames = set(), set(), []
    # looks if a candidate is already in used, if not adds a NetRename to the list of renames and sets the old and new to the used.
    for r, a in candidates:
        if r.name in used_old or a.name in used_new:
            continue
        renames.append(NetRename(old=r, new=a))
        used_old.add(r.name)
        used_new.add(a.name)

    # returns the renames and the leftover of removed and added.
    leftover_removed = frozenset(r for r in removed if r.name not in used_old)
    leftover_added = frozenset(a for a in added if a.name not in used_new)
    return frozenset(renames), leftover_removed, leftover_added


def diff_netlists(old, new):
    """Returns the netlist of differences of old and new nets."""
    old_nets = {n.name: n for n in old.nets if not _is_unconnected(n)}
    new_nets = {n.name: n for n in new.nets if not _is_unconnected(n)}

    # Sort the changes to added and removed renamed and changed.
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

    # returns a NetListDiff of all the changes.
    return NetlistDiff(
        added=added, removed=removed, changed=frozenset(changed), renamed=renamed
    )


def _is_unconnected(net):
    """Looks if a net is not connected."""
    return net.name.startswith("unconnected-")


def get_net_changes(old: Net, new: Net) -> dict | None:
    """Returns if a net changed name, class or nodes."""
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
    """Compares node tuples and returns a dictonary with added, removed and changed."""

    # Assuming n.ref, n.pin can uniquely identify a node.
    # TODO: Might change later if criteria isn't enough

    old_dict = {(n.ref, n.pin): n for n in old_nodes}
    new_dict = {(n.ref, n.pin): n for n in new_nodes}

    return {
        "added": [new_dict[key] for key in sorted(new_dict.keys() - old_dict.keys())],
        "removed": [old_dict[key] for key in sorted(old_dict.keys() - new_dict.keys())],
        "changed": [
            {"old": old_dict[key], "new": new_dict[key]}
            for key in sorted(old_dict.keys() & new_dict.keys())
            if old_dict[key] != new_dict[key]
        ],
    }
