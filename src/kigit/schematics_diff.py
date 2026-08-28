# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import re
from collections import defaultdict
from dataclasses import dataclass

from kigit.constants import MAX_CLUSTER_NETS_FOR_NARRATIVE
from kigit.schematics_parser import (
    Component,
    ConnectivityIndex,
    Net,
    Netlist,
    Node,
    Placement,
    is_unconnected,
)
from kigit.semantic_categorization import (
    classify_change_impact,
    classify_component_change_impact,
    classify_net_flow_impact,
    classify_placement_change_impact,
)

_COMPONENT_FIELDS: tuple[str, ...] = (
    "ref",
    "value",
    "footprint",
    "datasheet",
    "description",
    "lib",
    "part",
    "sheet",
)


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
class NodeFlow:
    """A set of pads that moved together from one net to another."""

    from_net: str
    to_net: str
    nodes: tuple[Node, ...]


@dataclass(frozen=True)
class NetStructureChange:
    """A cluster of correlated node flows, narrated as one structural change.

    `kind` is one of "split" (one source net feeding several targets), "merge"
    (several sources into one target), "move" (exactly one source and one target)
    or "reconnection" (a genuinely tangled many-to-many cluster that gets a neutral
    name instead of a fabricated story). `pivot` is the source of a split/move, the
    target of a merge, and the alphabetically first involved net of a reconnection.
    """

    kind: str
    pivot: str
    flows: tuple[NodeFlow, ...]
    impact_tags: tuple[str, ...] = ()

    def consumed_removals(self) -> frozenset[tuple[str, str, str]]:
        """(net_name, ref, pin) node removals on the old side that this explains."""
        return frozenset(
            (flow.from_net, node.ref, node.pin)
            for flow in self.flows
            for node in flow.nodes
        )

    def consumed_additions(self) -> frozenset[tuple[str, str, str]]:
        """(net_name, ref, pin) node additions on the new side that this explains."""
        return frozenset(
            (flow.to_net, node.ref, node.pin)
            for flow in self.flows
            for node in flow.nodes
        )


@dataclass(frozen=True)
class NetlistDiff:
    """Lists added, removed, changed and renamed parts of the NetList."""

    added: frozenset[Net]
    removed: frozenset[Net]
    changed: frozenset[NetDiff]
    renamed: frozenset[NetRename]
    flows: tuple[NetStructureChange, ...] = ()


@dataclass(frozen=True)
class ComponentFieldChange:
    """A single changed attribute or property of a component."""

    field: str
    old: str
    new: str


@dataclass(frozen=True)
class ComponentDiff:
    """Old and new version of a changed component plus its field-level changes."""

    old: Component
    new: Component
    changes: tuple[ComponentFieldChange, ...]
    impact_tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class ComponentRename:
    """A component whose reference designator changed but which is otherwise the same part.

    `impact_tags` carries `rewired` when the part kept its KiCad identity across the
    rename but no longer sits on the same nets. Demoting such a part to a plain
    add/remove would throw away the fact that it is the same instance, so the rename
    is reported and the caveat travels with it.
    """

    old: Component
    new: Component
    impact_tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class SchematicDiff:
    """Added, removed and changed components."""

    added: tuple[Component, ...]
    removed: tuple[Component, ...]
    changed: tuple[ComponentDiff, ...]
    renamed: tuple[ComponentRename, ...] = ()


@dataclass(frozen=True)
class PlacementChange:
    """Old and new placement of a component whose position/rotation/side changed."""

    old: Placement
    new: Placement
    impact_tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class PlacementDiff:
    """Added, removed and (moved/rotated/flipped) placements from the position file."""

    added: tuple[Placement, ...]
    removed: tuple[Placement, ...]
    changed: tuple[PlacementChange, ...]


# Shared immutable defaults, so a ProjectDiff assembled without one of its parts -
# no board file, or an export the run proved it did not need - is still well-formed.
_EMPTY_PLACEMENT_DIFF = PlacementDiff(added=(), removed=(), changed=())
_EMPTY_SCHEMATIC_DIFF = SchematicDiff(added=(), removed=(), changed=(), renamed=())
_EMPTY_NETLIST_DIFF = NetlistDiff(
    added=frozenset(),
    removed=frozenset(),
    changed=frozenset(),
    renamed=frozenset(),
    flows=(),
)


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


# Kept as a module-local alias: the predicate now lives beside the parser, so the
# connectivity index and the net diff cannot drift apart on what counts as wired.
_is_unconnected = is_unconnected


def _apply_ref_renames_to_net_name(name: str, rename_map: dict) -> str:
    """Rewrite a KiCad auto-generated net name that embeds a renamed component ref.

    One pass over the name, not one pass per rename. Applying the substitutions in
    sequence lets a later one rewrite what an earlier one produced, so a swap
    (R1 -> R2 alongside R2 -> R1) would turn both into the same reference.
    """
    if not rename_map:
        return name

    pattern = re.compile(
        r"\((" + "|".join(re.escape(ref) for ref in sorted(rename_map, key=len, reverse=True)) + r")-"
    )
    return pattern.sub(lambda match: "(" + rename_map[match.group(1)] + "-", name)


def _apply_ref_renames_to_netlist(netlist: Netlist, rename_map: dict) -> Netlist:
    """Rewrite node refs of renamed components so a pure rename isn't read as a net change."""
    if not rename_map:
        return netlist
    renamed_nets = []
    for net in netlist.nets:
        nodes = tuple(
            Node(
                ref=rename_map.get(node.ref, node.ref),
                pin=node.pin,
                pin_function=node.pin_function,
                pintype=node.pintype,
            )
            for node in net.nodes
        )
        renamed_nets.append(
            Net(
                code=net.code,
                name=_apply_ref_renames_to_net_name(net.name, rename_map),
                net_class=net.net_class,
                nodes=nodes,
            )
        )
    return Netlist(nets=tuple(renamed_nets))


def correlate_node_flows(
    old: Netlist, new: Netlist, renamed: frozenset = frozenset()
) -> tuple[NodeFlow, ...]:
    """Group pads that are present on both sides but sit on a different net.

    Membership is taken per pad key (ref, pin): the net it was on in `old` versus
    the net it is on in `new`; pads whose net differs are grouped by
    (from_net, to_net). Pads present on only one side are component add/remove,
    not reconnection, and are deliberately excluded. Unconnected-* pseudo-nets are
    ignored on both sides, so a pad that merely becomes unconnected stays a plain
    node removal. Nets already matched as a `NetRename` are folded (the new name is
    canonicalised to the old one) so a rename is not re-reported as a total flow.

    Expects `old` to already be component-rename-normalised, exactly as it is at
    the point diff_netlists calls this.
    """
    rename_new_to_old = {r.new.name: r.old.name for r in renamed}

    def _membership(netlist: Netlist, canonical) -> tuple[dict, dict]:
        net_of_pad: dict[tuple[str, str], str] = {}
        node_of_pad: dict[tuple[str, str], Node] = {}
        ambiguous: set[tuple[str, str]] = set()
        for net in netlist.nets:
            if _is_unconnected(net):
                continue
            name = canonical(net.name)
            for node in net.nodes:
                key = (node.ref, node.pin)
                if net_of_pad.get(key, name) != name:
                    # A pad on two nets at once is not a valid netlist; no flow
                    # narrative can be backed for it, so it is left to the raw
                    # sections rather than guessed at.
                    ambiguous.add(key)
                net_of_pad[key] = name
                node_of_pad[key] = node
        for key in ambiguous:
            del net_of_pad[key]
            del node_of_pad[key]
        return net_of_pad, node_of_pad

    membership_old, _ = _membership(old, lambda name: name)
    membership_new, new_node_of_pad = _membership(
        new, lambda name: rename_new_to_old.get(name, name)
    )

    moves: dict[tuple[str, str], list[Node]] = defaultdict(list)
    for pad_key, old_name in membership_old.items():
        new_name = membership_new.get(pad_key)
        if new_name is None or new_name == old_name:
            continue
        # Report the pad in its destination state (matches the added-nets view).
        moves[(old_name, new_name)].append(new_node_of_pad[pad_key])

    return tuple(
        NodeFlow(
            from_net=from_net,
            to_net=to_net,
            nodes=tuple(sorted(nodes, key=lambda n: (n.ref, n.pin))),
        )
        for (from_net, to_net), nodes in sorted(moves.items())
    )


def group_flows(flows: tuple[NodeFlow, ...]) -> tuple[NetStructureChange, ...]:
    """Cluster flows into independent reconnection groups and classify each one.

    Flows are the edges of a directed multigraph over net names; the connected
    components of its undirected view are independent clusters. One source feeding
    several targets is a "split", several sources into one target a "merge",
    exactly one source and one target a "move", and anything many-to-many a
    neutral "reconnection". A cluster touching more nets than
    MAX_CLUSTER_NETS_FOR_NARRATIVE is not narrated at all - the raw sections keep
    telling that story unabridged, so correlation never invents a narrative it
    cannot back.
    """
    if not flows:
        return ()

    adjacency: dict[str, set[str]] = defaultdict(set)
    for flow in flows:
        adjacency[flow.from_net].add(flow.to_net)
        adjacency[flow.to_net].add(flow.from_net)

    # Connected components over net names (deterministic: seeded in sorted order).
    component_of: dict[str, int] = {}
    for seed in sorted(adjacency):
        if seed in component_of:
            continue
        component_id = len(set(component_of.values()))
        stack = [seed]
        while stack:
            net_name = stack.pop()
            if net_name in component_of:
                continue
            component_of[net_name] = component_id
            stack.extend(adjacency[net_name] - component_of.keys())

    clustered: dict[int, list[NodeFlow]] = defaultdict(list)
    for flow in flows:
        clustered[component_of[flow.from_net]].append(flow)

    structures = []
    for cluster_flows in clustered.values():
        sources = {flow.from_net for flow in cluster_flows}
        targets = {flow.to_net for flow in cluster_flows}
        involved = sources | targets

        if len(involved) > MAX_CLUSTER_NETS_FOR_NARRATIVE:
            continue

        if len(sources) == 1 and len(targets) == 1:
            kind, pivot = "move", next(iter(sources))
        elif len(sources) == 1:
            # With a single source every edge emanates from it, so the departed
            # pads partition into the targets by construction: a clean star.
            kind, pivot = "split", next(iter(sources))
        elif len(targets) == 1:
            kind, pivot = "merge", next(iter(targets))
        else:
            kind, pivot = "reconnection", min(involved)

        impact_tags = tuple(
            classify_net_flow_impact(tuple(sorted(sources)), tuple(sorted(targets)))
        )
        structures.append(
            NetStructureChange(
                kind=kind,
                pivot=pivot,
                flows=tuple(
                    sorted(cluster_flows, key=lambda f: (f.from_net, f.to_net))
                ),
                impact_tags=impact_tags,
            )
        )

    # Clusters partition net names, so the pivot alone is a total, stable order.
    return tuple(sorted(structures, key=lambda s: s.pivot))


def diff_netlists(old, new, rename_map=None):
    """Returns the netlist of differences of old and new nets.

    `rename_map` maps old->new reference designators of components detected as renamed,
    so a rename does not surface as spurious node add/remove on the nets it touches.
    """
    old = _apply_ref_renames_to_netlist(old, rename_map or {})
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

    # Additive post-pass, same discipline as rename detection: correlate pads that
    # changed nets into split/merge narratives. It only adds a story on top of the
    # buckets above and can never make information disappear.
    flows = group_flows(correlate_node_flows(old, new, renamed))

    # returns a NetListDiff of all the changes.
    return NetlistDiff(
        added=added,
        removed=removed,
        changed=frozenset(changed),
        renamed=renamed,
        flows=flows,
    )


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

    # (ref, pin) identifies a node uniquely: a netlist places each component pin on
    # exactly one net, and the pins of a multi-unit part are numbered across the whole
    # part rather than per unit, so its units cannot collide with each other either.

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


def get_component_changes(
    old: Component, new: Component
) -> tuple[ComponentFieldChange, ...]:
    """Return every attribute or property that differs between two components."""
    changes: list[ComponentFieldChange] = []

    for field_name in _COMPONENT_FIELDS:
        old_value = getattr(old, field_name)
        new_value = getattr(new, field_name)
        if old_value != new_value:
            changes.append(ComponentFieldChange(field_name, old_value, new_value))

    old_props = dict(old.properties)
    new_props = dict(new.properties)
    for name in sorted(old_props.keys() | new_props.keys()):
        old_value = old_props.get(name, "")
        new_value = new_props.get(name, "")
        if old_value != new_value:
            changes.append(ComponentFieldChange(name, old_value, new_value))

    return tuple(changes)


def diff_components(
    old: tuple[Component, ...],
    new: tuple[Component, ...],
    old_connectivity: ConnectivityIndex,
    new_connectivity: ConnectivityIndex,
) -> SchematicDiff:
    """Compare two component collections, keyed by UUID so re-annotation survives.

    Renames are found on two tracks with deliberately different standards of proof:

    * **Case A, identity-backed.** The same KiCad UUID with only its reference
      changed *is* the same symbol instance; no further evidence is needed or
      possible. If it also moved to different nets it stays a rename and is tagged
      `rewired` rather than being demoted, because demoting it would delete the
      one fact we know for certain.
    * **Case B, heuristic.** A part that was deleted on one side and created on the
      other has no shared identity, so a rename there is an inference. It must be
      an unambiguous 1:1 match *and* be wired identically before it is claimed;
      see `_match_component_renames`.

    The connectivity indexes are required rather than optional so that no caller can
    silently inherit the un-evidenced behaviour. Passing `ConnectivityIndex.empty()`
    is an explicit statement that no wiring is known, and it makes Case B decline.
    """
    old_map = {c.uuid: c for c in old}
    new_map = {c.uuid: c for c in new}

    removed = tuple(old_map[u] for u in sorted(old_map.keys() - new_map.keys()))
    added = tuple(new_map[u] for u in sorted(new_map.keys() - old_map.keys()))

    changed: list[ComponentDiff] = []
    for uuid in sorted(old_map.keys() & new_map.keys()):
        old_c, new_c = old_map[uuid], new_map[uuid]
        field_changes = get_component_changes(old_c, new_c)
        if not field_changes:
            continue
        impact_tags = tuple(
            classify_component_change_impact(tuple(fc.field for fc in field_changes))
        )
        changed.append(
            ComponentDiff(
                old=old_c, new=new_c, changes=field_changes, impact_tags=impact_tags
            )
        )

    # Case A - a pure rename, backed by a stable UUID.
    uuid_stable_renames = tuple(
        ComponentRename(
            old=cd.old,
            new=cd.new,
            impact_tags=_rename_impact_tags(
                cd.old, cd.new, old_connectivity, new_connectivity
            ),
        )
        for cd in changed
        if tuple(fc.field for fc in cd.changes) == ("ref",)
    )
    changed = [cd for cd in changed if tuple(fc.field for fc in cd.changes) != ("ref",)]

    # Case B - UUID churned (delete + recreate), so the match must be earned.
    churn_renames, removed, added = _match_component_renames(
        removed, added, old_connectivity, new_connectivity
    )

    return SchematicDiff(
        added=added,
        removed=removed,
        changed=tuple(changed),
        renamed=uuid_stable_renames + churn_renames,
    )


def _component_identity_signature(component: Component) -> tuple:
    """Fingerprint that survives a pure reference-designator rename.

    Excludes `ref` (the field that changes) and `uuid` (which churns on delete+recreate).
    """
    return (
        component.value,
        component.footprint,
        component.lib,
        component.part,
        component.sheet,
    )


def _wiring_matches(
    old: Component,
    new: Component,
    old_connectivity: ConnectivityIndex,
    new_connectivity: ConnectivityIndex,
) -> bool:
    """True when two components sit on the same nets, on the same pins.

    Three cases, in order:

    * **No index at all.** Nothing can be substantiated, so nothing is claimed.
    * **A part with no pads** (mounting hole, fiducial, logo). Connectivity has no
      opinion about it, so the caller's own 1:1 rule is left to decide. Comparing
      "empty equals empty" here would let every such part rename freely.
    * **Everything else.** The canonical `(pin, net)` sets must be equal. Pin-level
      rather than net-level: a polarised part reconnected end-for-end sits on the
      same two nets but is a different circuit, and reads as add + remove.
    """
    if not (old_connectivity.has_data or new_connectivity.has_data):
        return False

    old_signature = old_connectivity.signature(old.ref)
    new_signature = new_connectivity.signature(new.ref)
    if not old_signature and not new_signature:
        return True

    return old_signature == new_signature


def _rename_impact_tags(
    old: Component,
    new: Component,
    old_connectivity: ConnectivityIndex,
    new_connectivity: ConnectivityIndex,
) -> tuple[str, ...]:
    """`('rewired',)` when an identity-backed rename also changed the part's nets."""
    if not (old_connectivity.has_data or new_connectivity.has_data):
        return ()

    old_signature = old_connectivity.signature(old.ref)
    new_signature = new_connectivity.signature(new.ref)
    if not old_signature and not new_signature:
        return ()

    return () if old_signature == new_signature else ("rewired",)


def _match_component_renames(
    removed,
    added,
    old_connectivity: ConnectivityIndex,
    new_connectivity: ConnectivityIndex,
):
    """Pair leftover removed+added components 1:1 by identity and by wiring.

    Two independent conditions, both required:

    1. **Unambiguous identity match.** Exactly one candidate on each side shares the
       identity signature (value, footprint, library, part, sheet), so two identical
       parts are never mis-paired.
    2. **Identical wiring.** The pair sits on the same nets, on the same pins.

    Condition 2 is what stops a part deleted in one corner of the sheet and a
    same-valued part created in another - on different nets - from being narrated as
    one rename. Without shared identity, "same part number" is far too weak a signal
    on a board where a dozen 100n capacitors are interchangeable; being on the same
    nets is what makes it the *same* capacitor rather than merely a similar one.

    Anything rejected here falls back into the returned add/remove tuples, so the
    counters correct themselves with no further bookkeeping.
    """
    removed_by_sig = defaultdict(list)
    for component in removed:
        removed_by_sig[_component_identity_signature(component)].append(component)
    added_by_sig = defaultdict(list)
    for component in added:
        added_by_sig[_component_identity_signature(component)].append(component)

    renames = []
    matched_old, matched_new = set(), set()
    for signature, olds in removed_by_sig.items():
        news = added_by_sig.get(signature, [])
        if len(olds) != 1 or len(news) != 1 or olds[0].ref == news[0].ref:
            continue
        if not _wiring_matches(olds[0], news[0], old_connectivity, new_connectivity):
            continue
        renames.append(ComponentRename(old=olds[0], new=news[0]))
        matched_old.add(olds[0].uuid)
        matched_new.add(news[0].uuid)

    leftover_removed = tuple(c for c in removed if c.uuid not in matched_old)
    leftover_added = tuple(c for c in added if c.uuid not in matched_new)

    return tuple(renames), leftover_removed, leftover_added


def diff_placements(
    old: tuple[Placement, ...],
    new: tuple[Placement, ...],
    position_threshold: float,
    rotation_threshold: float,
) -> PlacementDiff:
    """Compare two sets of board placements, keyed by reference designator.

    A component present in both is reported as changed only when it moved past
    `position_threshold`, rotated past `rotation_threshold`, or flipped sides - sub-threshold
    jitter produces no tags and is dropped. Placements only in one side are added/removed.
    """
    old_map = {p.ref: p for p in old}
    new_map = {p.ref: p for p in new}

    removed = tuple(old_map[r] for r in sorted(old_map.keys() - new_map.keys()))
    added = tuple(new_map[r] for r in sorted(new_map.keys() - old_map.keys()))

    changed: list[PlacementChange] = []
    for ref in sorted(old_map.keys() & new_map.keys()):
        old_p, new_p = old_map[ref], new_map[ref]
        impact_tags = tuple(
            classify_placement_change_impact(
                old_p, new_p, position_threshold, rotation_threshold
            )
        )
        if not impact_tags:
            continue
        changed.append(PlacementChange(old=old_p, new=new_p, impact_tags=impact_tags))

    return PlacementDiff(added=added, removed=removed, changed=tuple(changed))
