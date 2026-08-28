# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from collections import Counter
from enum import IntEnum
from typing import Optional

import typer

from kigit.board_parser import Measurement
from kigit.board_stats_diff import BoardStatsDiff, StatDelta
from kigit.constants import STATUS_MESSAGES
from kigit.git_operations import DiffHeader, RefInfo
from kigit.project_diff import ProjectDiff
from kigit.schematics_diff import (
    ComponentDiff,
    ComponentRename,
    NetDiff,
    NetlistDiff,
    NetRename,
    NetStructureChange,
    PlacementChange,
    PlacementDiff,
    SchematicDiff,
    get_net_changes,
)
from kigit.schematics_parser import Component, Net, Node, Placement
from kigit.semantic_categorization import (
    classify_component_properties,
    classify_net_properties,
    placement_distance_mm,
)

class Detail(IntEnum):
    """How much of the diff to render.

    Three levels rather than two, because the two 0.0.7 had were too far apart: the
    default answered "how much changed" and `--verbose` answered "show me every pin
    of every net", with nothing in between for the question actually asked most
    often, which is "*which* things changed".

    Each level is a superset of the one below it, and the section structure is
    identical at NAMES and FULL - FULL only adds the per-pin listings inside the
    sections. A reader moving between levels never has to relearn the layout.
    """

    #: Counters and the impact roll-up. Enough to decide whether to commit.
    SUMMARY = 0
    #: Which components, nets and fields changed, one line each.
    NAMES = 1
    #: Every pin, every flow, every placement delta.
    FULL = 2

    @classmethod
    def from_count(cls, count: int) -> "Detail":
        """Map a repeated `-v` count onto a level, clamping anything beyond `-vv`."""
        if count <= 0:
            return cls.SUMMARY
        if count == 1:
            return cls.NAMES
        return cls.FULL


def _format_ref_info(info: RefInfo) -> str:
    """The ref label, plus '(sha, date)' when that metadata is available."""
    details = [part for part in (info.short_sha, info.when) if part]
    return f"'{info.label}' ({', '.join(details)})" if details else f"'{info.label}'"


def generate_header(header: Optional[DiffHeader], verbose: bool) -> str:
    """One-line comparison anchor: which state is the base, which is the target.

    Arrows everywhere in the diff read base -> target, so the header spells that
    direction out with short SHAs and dates, and calls it out explicitly when the
    target predates the base (e.g. `-c1 HEAD -c2 HEAD~5`), where every arrow in the
    diff reads newer -> older.
    """
    if header is None:
        return ""

    lines = [
        typer.style(
            f"Comparing {_format_ref_info(header.old)} → {_format_ref_info(header.new)}",
            bold=True,
        )
    ]
    if header.reverse_chronological:
        lines.append(
            typer.style(
                f"\t(reverse-chronological: '{header.new.label}' is an ancestor of "
                f"'{header.old.label}', so arrows read newer → older)",
                fg=typer.colors.YELLOW,
            )
        )
    return "\n".join(lines) + "\n"


def _pin_function_base(pin_function: Optional[str]) -> str:
    """Strip the auto-numbered '_<pin>' suffix KiCad appends to pin functions.

    'GND_4' -> 'GND', '~{SHDN}_5' -> '~{SHDN}'; a function without a suffix is
    returned unchanged, and a missing function becomes ''.
    """
    if not pin_function:
        return ""
    if "_" in pin_function:
        return pin_function[: pin_function.rfind("_")]
    return pin_function


def _format_node(node: Node) -> str:
    """Canonical one-line node format: '<ref> pin <pin> (<function>, <type>)'.

    Every section that prints a node (added/removed nets and the changed-net node
    lists) uses this one formatter, so the same pad reads identically everywhere.
    The parenthetical is built from the fields that are present only: a pad with no
    pin function renders as 'R4 pin 2 (passive)' - no filler text and no dangling
    connectives.
    """
    details = [
        part for part in (_pin_function_base(node.pin_function), node.pintype) if part
    ]
    text = f"{node.ref} pin {node.pin}"
    return f"{text} ({', '.join(details)})" if details else text


def _format_section(lines: list[str]) -> str:
    """Join section lines into one block, ending with a single newline.

    Sections carry their own bold colored headers, so no ruler line is added;
    blocks are separated by one blank line where they are composed.
    """
    return "\n".join(lines) + "\n"


def _count(count: int, singular: str, plural: Optional[str] = None) -> str:
    """'1 net' / '2 nets' - real pluralization instead of a '(s)' suffix."""
    word = singular if count == 1 else (plural or f"{singular}s")
    return f"{count} {word}"


# Roll-up display order: electrical severity first, paperwork last. Tags not
# listed here (future additions) sort after the known ones, alphabetically.
_IMPACT_TAG_SEVERITY = (
    "critical-net-involved",
    "critical-net-change",
    "power-net-involved",
    "ground-net-involved",
    "connectivity-decreased",
    "connectivity-increased",
    "node-removed",
    "node-added",
    "rewired",
    "pin-function-changed",
    "pin-type-changed",
    "electrical-spec-change",
    "value-change",
    "footprint-change",
    "fitment-change",
    "sourcing-change",
    "symbol-change",
    "reference-change",
    "side-changed",
    "component-moved",
    "component-rotated",
    "sheet-moved",
    "documentation-change",
    "metadata-change",
)


def _net_label(
    name: str,
    new_nets: frozenset = frozenset(),
    gone_nets: frozenset = frozenset(),
    pins: Optional[int] = None,
) -> str:
    """A quoted net name, annotated with pin count and lifecycle when relevant.

    "'GND' (3 pins, new)" carries what a separate Added Nets entry would have
    said, so a net whose every pad the flow narrative already tells needs no
    second listing.
    """
    status = "new" if name in new_nets else "removed" if name in gone_nets else None
    details = [
        detail
        for detail in (_count(pins, "pin") if pins is not None else None, status)
        if detail
    ]
    return f"'{name}' ({', '.join(details)})" if details else f"'{name}'"


def _flow_summary(
    structure: NetStructureChange,
    new_nets: frozenset = frozenset(),
    gone_nets: frozenset = frozenset(),
) -> str:
    """One-line narrative for a net structure change."""
    if structure.kind == "split":
        targets = ", ".join(
            _net_label(flow.to_net, new_nets, gone_nets, pins=len(flow.nodes))
            for flow in structure.flows
        )
        source = _net_label(structure.pivot, new_nets, gone_nets)
        return f"Net split: {source} → {targets}"
    if structure.kind == "merge":
        sources = ", ".join(
            _net_label(flow.from_net, new_nets, gone_nets, pins=len(flow.nodes))
            for flow in structure.flows
        )
        target = _net_label(structure.pivot, new_nets, gone_nets)
        return f"Net merge: {sources} → {target}"
    if structure.kind == "move":
        total = sum(len(flow.nodes) for flow in structure.flows)
        source = _net_label(structure.flows[0].from_net, new_nets, gone_nets)
        target = _net_label(structure.flows[0].to_net, new_nets, gone_nets, pins=total)
        return f"Nodes moved: {source} → {target}"
    involved = sorted(
        {flow.from_net for flow in structure.flows}
        | {flow.to_net for flow in structure.flows}
    )
    total = sum(len(flow.nodes) for flow in structure.flows)
    names = ", ".join(_net_label(name, new_nets, gone_nets) for name in involved)
    reconnected = _count(total, "pin")
    return f"Net reconnection: {names} ({reconnected} reconnected)"


def generate_flow_section(
    flows: tuple[NetStructureChange, ...],
    new_nets: frozenset = frozenset(),
    gone_nets: frozenset = frozenset(),
    detail: "Detail" = None,
) -> str:
    """Generate the net-structure section: splits, merges, moves and reconnections.

    Rendered before the raw added/removed/changed sections because it carries the
    narrative those sections refer to; every moved pad is listed exactly once, here.
    `new_nets`/`gone_nets` name the added/removed nets, so a flow endpoint can be
    annotated '(new)' or '(removed)' in place of a separate section entry.

    At `Detail.NAMES` the one-line narrative and its impact tags are kept and the
    per-pad bullets are dropped: the story of which nets fed which is exactly the
    "which nets changed" answer, while the pad list is the detail below it.
    """
    if not flows:
        return ""

    if detail is None:
        detail = Detail.FULL

    lines = [
        typer.style("Net Structure Changes:", fg=typer.colors.BRIGHT_CYAN, bold=True)
    ]
    for structure in flows:
        lines.append(
            typer.style(
                f"\t{_flow_summary(structure, new_nets, gone_nets)}",
                fg=typer.colors.BRIGHT_CYAN,
            )
        )
        if structure.impact_tags:
            lines.append(
                typer.style(
                    f"\t\t* impact: {', '.join(structure.impact_tags)}",
                    fg=typer.colors.CYAN,
                )
            )
        if detail < Detail.FULL:
            continue
        if structure.kind == "move":
            # A move has exactly one source and one target, both already named in
            # the summary line, so the pads are listed without repeating them.
            for flow in structure.flows:
                for node in flow.nodes:
                    lines.append(f"\t\t• {_format_node(node)}")
        else:
            for flow in structure.flows:
                lines.append(f"\t\t'{flow.from_net}' → '{flow.to_net}':")
                for node in flow.nodes:
                    lines.append(f"\t\t\t• {_format_node(node)}")

    return _format_section(lines)


def generate_net_section(
    nets: frozenset[Net],
    section_type: str,
    consumed: frozenset = frozenset(),
    detail: "Detail" = None,
) -> str:
    """Generate a formatted net section, with added or removed nodes, defined through the section_type.

    `consumed` holds (net_name, ref, pin) triples that are already narrated in the
    net-structure section; those pads are not re-listed here, only counted in a
    pointer line, so every moved pad appears exactly once in the whole output.

    At `Detail.NAMES` the net is named with a pin count instead of a pin listing.
    The folding rule is unchanged at both levels: a net whose every pad the
    narrative already explains is not repeated here at all.
    """
    # If no nets are given, it returns an empty string.
    if not nets:
        return ""

    if detail is None:
        detail = Detail.FULL

    # Else it maps a color to added (green) and removed (red) elements.
    color_map = {
        "added": typer.colors.GREEN,
        "removed": typer.colors.RED,
    }

    # If no right section type is given, the text appears white.
    color = color_map.get(section_type, typer.colors.WHITE)

    lines = []
    # lines gets appended with the (color) formatted net element name.
    for net in sorted(nets, key=lambda n: n.name):
        visible = [
            node for node in net.nodes if (net.name, node.ref, node.pin) not in consumed
        ]
        hidden = len(net.nodes) - len(visible)
        if hidden and not visible:
            # Every pad of this net is already told by the structure narrative,
            # where its name carries a '(new)'/'(removed)' annotation; a second
            # entry here would only repeat it. (An empty net still renders.)
            continue

        if detail < Detail.FULL:
            summary = _count(len(visible), "pin")
            if hidden:
                direction = "arrived from" if section_type == "added" else "moved to"
                summary += f", {hidden} {direction} other nets"
            lines.append(typer.style(f"\tNet '{net.name}': {summary}", fg=color))
            continue

        lines.append(typer.style(f"\tNet '{net.name}':", fg=color))
        # The list lines gets appended by each node and either + or - depending on the section type.
        for node in visible:
            prefix = "+ " if section_type == "added" else "- "
            lines.append(f"\t\t{prefix}{_format_node(node)}")
        if hidden:
            direction = "arrived from" if section_type == "added" else "moved to"
            lines.append(
                typer.style(
                    f"\t\t({_count(hidden, 'node')} {direction} other nets"
                    " — see 'Net Structure Changes')",
                    dim=True,
                )
            )

    if not lines:
        return ""

    # returns header title, body, the list lines and the section separator.
    header = typer.style(f"{section_type.title()} Nets:", fg=color, bold=True)
    return _format_section([header] + lines)


def format_node_change(node_info: dict) -> str:
    """Format a single changed node."""
    old, new = node_info["old"], node_info["new"]
    changes = []

    # looks what of the node exactly changed and appends the changes to the list of changes.
    if old.ref != new.ref:
        changes.append(f"ref {old.ref} → {new.ref}")
    if old.pin != new.pin:
        changes.append(f"pin {old.pin} → {new.pin}")
    if old.pin_function != new.pin_function:
        changes.append(f"pin_function {old.pin_function} → {new.pin_function}")
    if old.pintype != new.pintype:
        changes.append(f"pintype {old.pintype} → {new.pintype}")

    # If changes exist, they get returned.
    return ", ".join(changes) if changes else "no significant changes"


def generate_node_changes(node_changes: dict) -> str:
    """Generate output for node changes (added, removed, changed)."""
    lines = []

    # If the changes in the node has something added it appends the formatted nodes to the lines list.
    if node_changes.get("added"):
        lines.append("\t\tAdded nodes:")
        for node in node_changes["added"]:
            lines.append(
                typer.style(
                    f"\t\t\t+ {_format_node(node)}",
                    fg=typer.colors.GREEN,
                )
            )

    # If the changes in the node has something changed it appends the formatted nodes to the lines list.
    if node_changes.get("changed"):
        lines.append("\t\tChanged nodes:")
        for change in node_changes["changed"]:
            lines.append(
                typer.style(
                    f"\t\t\t* {format_node_change(change)}", fg=typer.colors.YELLOW
                )
            )

    # If the changes in the node has something removed it appends the formatted nodes to tle lines list.
    if node_changes.get("removed"):
        lines.append("\t\tRemoved nodes:")
        for node in node_changes["removed"]:
            lines.append(
                typer.style(
                    f"\t\t\t- {_format_node(node)}",
                    fg=typer.colors.RED,
                )
            )

    # returns the formatted changes.
    return "\n".join(lines)


def _without_consumed_node_changes(
    net_name: str,
    node_changes: dict,
    consumed_additions: frozenset,
    consumed_removals: frozenset,
) -> tuple[dict, int]:
    """Drop node adds/removals already narrated as flows; count what was dropped.

    Attribute-level node changes are never suppressed - a flow explains a pad's
    relocation, not a pin-type or pin-function edit.
    """
    added = [
        node
        for node in node_changes.get("added", [])
        if (net_name, node.ref, node.pin) not in consumed_additions
    ]
    removed = [
        node
        for node in node_changes.get("removed", [])
        if (net_name, node.ref, node.pin) not in consumed_removals
    ]
    hidden = (len(node_changes.get("added", [])) - len(added)) + (
        len(node_changes.get("removed", [])) - len(removed)
    )
    filtered = {
        "added": added,
        "removed": removed,
        "changed": node_changes.get("changed", []),
    }
    return filtered, hidden


def _node_change_summary(node_changes: dict) -> str:
    """'2 added, 1 removed' - the shape of a net's node changes, without the pins."""
    parts = []
    for key in ("added", "removed", "changed"):
        count = len(node_changes.get(key) or ())
        if count:
            parts.append(f"{count} {key}")
    return ", ".join(parts)


def generate_changed_section(
    changed_diffs: frozenset[NetDiff],
    consumed_additions: frozenset = frozenset(),
    consumed_removals: frozenset = frozenset(),
    detail: "Detail" = None,
) -> str:
    """Generate output for changed nets.

    `consumed_additions`/`consumed_removals` hold (net_name, ref, pin) triples that
    are already narrated in the net-structure section; those node changes are not
    re-listed here, only counted in a pointer line.

    At `Detail.NAMES` the net is named with its impact tags and a count of what
    happened to its nodes; the per-pin listing is `Detail.FULL` only. The `properties`
    line is also FULL-only: it describes what the net *is*, which is context rather
    than an answer to "what changed".
    """
    # If nothing changed an empty string gets returned.
    if not changed_diffs:
        return ""

    if detail is None:
        detail = Detail.FULL

    lines = [typer.style("Changed Nets:", fg=typer.colors.YELLOW, bold=True)]

    # traverses through the changed diffs and looks for changed nets, if found, they get appended to lines.
    for net_diff in sorted(changed_diffs, key=lambda nd: nd.old.name):
        old_net = net_diff.old
        new_net = net_diff.new

        changes = get_net_changes(old_net, new_net)
        if not changes:
            continue

        node_changes = changes.get("nodes")
        filtered_nodes, hidden = (
            _without_consumed_node_changes(
                old_net.name, node_changes, consumed_additions, consumed_removals
            )
            if node_changes
            else ({}, 0)
        )
        if (
            hidden
            and set(changes) == {"nodes"}
            and not filtered_nodes["added"]
            and not filtered_nodes["removed"]
            and not filtered_nodes["changed"]
        ):
            # The structure narrative already tells this net's whole story
            # (its impact tags stay visible in the summary roll-up).
            continue

        lines.append(
            typer.style(
                f"\tNet '{old_net.name}':",
                fg=typer.colors.YELLOW,
            )
        )

        if detail >= Detail.FULL:
            properties = classify_net_properties(new_net)
            if properties:
                lines.append(f"\t\t* properties: {', '.join(properties)}")

        if net_diff.impact_tags:
            lines.append(
                typer.style(
                    f"\t\t* impact: {', '.join(net_diff.impact_tags)}",
                    fg=typer.colors.CYAN,
                )
            )

        # if nodes changed, they get formatted added aswell.
        for field_name, change_info in changes.items():
            if field_name == "nodes":
                if detail < Detail.FULL:
                    summary = _node_change_summary(filtered_nodes)
                    if summary:
                        lines.append(f"\t\t* nodes: {summary}")
                else:
                    node_lines = generate_node_changes(filtered_nodes)
                    if node_lines:
                        lines.append(node_lines)
                if hidden:
                    lines.append(
                        typer.style(
                            f"\t\t({_count(hidden, 'node change')} explained under"
                            " 'Net Structure Changes')",
                            dim=True,
                        )
                    )
            else:
                lines.append(
                    f"\t\t* {field_name}: {change_info['old']} → {change_info['new']}"
                )

    if len(lines) == 1:
        # Every entry was folded into the structure narrative.
        return ""

    # returns formatted the changed nets.
    return _format_section(lines)


def generate_renamed_section(net_renames: frozenset[NetRename]) -> str:
    """Generate output for renamed nets."""
    # If nothing was renamed an empty string gets returned.
    if not net_renames:
        return ""

    lines = [typer.style("Renamed Nets:", fg=typer.colors.BRIGHT_MAGENTA, bold=True)]

    # for each renamed element it appends a formatted form of the old and new name to the lines list.
    for net_rename in sorted(net_renames, key=lambda r: (r.old.name, r.new.name)):
        old_net = net_rename.old
        new_net = net_rename.new

        lines.append(
            typer.style(
                f"\tNet renamed: '{old_net.name}' -> '{new_net.name}'",  # dont need (code: {old_net.code}) - Ilya
                typer.colors.BRIGHT_MAGENTA,
            )
        )

    # returns renamed nets.
    return _format_section(lines)


def _format_component(component: Component) -> str:
    """One-line component summary for added/removed sections."""
    part = f"{component.lib}:{component.part}" if component.part else component.lib
    location = f" @ {component.sheet}" if component.sheet not in ("", "/") else ""
    return (
        f"{component.ref} ({component.value}) [{part}] {component.footprint}{location}"
    )


def generate_component_section(
    components: tuple[Component, ...], section_type: str, detail: "Detail" = None
) -> str:
    """Generate an added/removed component section.

    The component line itself is identical at both detail levels - a part has no
    per-pin listing to fold away, and naming it *is* the answer. Only the
    `properties` line, which describes what the part is rather than what changed,
    is held back until `Detail.FULL`.
    """
    if not components:
        return ""

    if detail is None:
        detail = Detail.FULL

    color = typer.colors.GREEN if section_type == "added" else typer.colors.RED
    sign = "+" if section_type == "added" else "-"

    lines = [typer.style(f"{section_type.title()} Components:", fg=color, bold=True)]
    for component in sorted(components, key=lambda c: c.ref):
        lines.append(typer.style(f"\t{sign} {_format_component(component)}", fg=color))
        if detail < Detail.FULL:
            continue
        properties = classify_component_properties(component)
        if properties:
            lines.append(f"\t\t* properties: {', '.join(properties)}")

    return _format_section(lines)


def generate_changed_components_section(changed: tuple[ComponentDiff, ...]) -> str:
    """Generate the changed-component section with field-level changes and impact tags."""
    if not changed:
        return ""

    lines = [typer.style("Changed Components:", fg=typer.colors.YELLOW, bold=True)]
    for comp_diff in sorted(changed, key=lambda cd: cd.new.ref):
        component = comp_diff.new
        lines.append(
            typer.style(
                f"\t{component.ref} ({component.value}):", fg=typer.colors.YELLOW
            )
        )

        if comp_diff.impact_tags:
            lines.append(
                typer.style(
                    f"\t\t* impact: {', '.join(comp_diff.impact_tags)}",
                    fg=typer.colors.CYAN,
                )
            )

        for change in comp_diff.changes:
            old_value = change.old or "∅"  # show cleared/added fields explicitly
            new_value = change.new or "∅"
            lines.append(f"\t\t* {change.field}: {old_value} → {new_value}")

    return _format_section(lines)


def generate_renamed_components_section(renamed: tuple[ComponentRename, ...]) -> str:
    """Generate the renamed-component section (reference designator changed, same part)."""
    if not renamed:
        return ""

    lines = [
        typer.style("Renamed Components:", fg=typer.colors.BRIGHT_MAGENTA, bold=True)
    ]
    for rename in sorted(renamed, key=lambda r: (r.old.ref, r.new.ref)):
        # The caveat rides on the same line as the claim it qualifies: a reader who
        # sees the rename must not be able to miss that the part also moved nets.
        caveat = "  [also rewired]" if "rewired" in rename.impact_tags else ""
        lines.append(
            typer.style(
                f"\t{rename.old.ref} -> {rename.new.ref} ({rename.new.value}){caveat}",
                fg=typer.colors.BRIGHT_MAGENTA,
            )
        )

    return _format_section(lines)


def generate_schematic_output(schematic_diff: SchematicDiff, detail: "Detail") -> str:
    """Human-readable output from component differences."""
    if detail < Detail.NAMES:
        return _generate_brief_schematic_output(schematic_diff)

    sections = []
    for section in (
        generate_component_section(schematic_diff.added, "added", detail),
        generate_component_section(schematic_diff.removed, "removed", detail),
        generate_changed_components_section(schematic_diff.changed),
        generate_renamed_components_section(schematic_diff.renamed),
    ):
        if section:
            sections.append(section)

    return (
        "\n".join(sections)
        if sections
        else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def _generate_brief_schematic_output(schematic_diff: SchematicDiff) -> str:
    """One grouped counter line for components."""
    counters = []
    if schematic_diff.added:
        counters.append(
            typer.style(
                f"+ {_count(len(schematic_diff.added), 'component')} added",
                fg=typer.colors.GREEN,
                bold=True,
            )
        )
    if schematic_diff.removed:
        counters.append(
            typer.style(
                f"- {_count(len(schematic_diff.removed), 'component')} removed",
                fg=typer.colors.RED,
                bold=True,
            )
        )
    if schematic_diff.changed:
        counters.append(
            typer.style(
                f"~ {_count(len(schematic_diff.changed), 'component')} changed",
                fg=typer.colors.YELLOW,
                bold=True,
            )
        )
    if schematic_diff.renamed:
        counters.append(
            typer.style(
                f"~ {_count(len(schematic_diff.renamed), 'component')} renamed",
                fg=typer.colors.BRIGHT_MAGENTA,
                bold=True,
            )
        )
    return (
        _counter_line(counters)
        if counters
        else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def generate_output(netlist_diff: NetlistDiff, detail: "Detail") -> str:
    """Generate human-readable output from netlist differences."""

    # if no minimal output is wanted it returns the formatted diff.
    if detail < Detail.NAMES:
        return _generate_brief_output(netlist_diff)

    sections = []

    # Every pad a flow explains is listed once in the structure section and only
    # counted in the raw sections below.
    consumed_additions = frozenset().union(
        *(structure.consumed_additions() for structure in netlist_diff.flows)
    )
    consumed_removals = frozenset().union(
        *(structure.consumed_removals() for structure in netlist_diff.flows)
    )

    # appends all changes together (structure, added, removed, changed and renamed nets).
    flow_section = generate_flow_section(
        netlist_diff.flows,
        new_nets=frozenset(net.name for net in netlist_diff.added),
        gone_nets=frozenset(net.name for net in netlist_diff.removed),
        detail=detail,
    )
    added_section = generate_net_section(
        netlist_diff.added, "added", consumed=consumed_additions, detail=detail
    )
    removed_section = generate_net_section(
        netlist_diff.removed, "removed", consumed=consumed_removals, detail=detail
    )
    changed_section = generate_changed_section(
        netlist_diff.changed,
        consumed_additions=consumed_additions,
        consumed_removals=consumed_removals,
        detail=detail,
    )
    renamed_secion = generate_renamed_section(netlist_diff.renamed)

    # The structure section leads: it is the narrative the other sections refer to.
    if flow_section:
        sections.append(flow_section)
    if added_section:
        sections.append(added_section)
    if removed_section:
        sections.append(removed_section)
    if changed_section:
        sections.append(changed_section)
    if renamed_secion:
        sections.append(renamed_secion)

    # if something changed it outputs the formatted changes, else it exits with no changes status message.
    return (
        "\n".join(sections)
        if sections
        else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


_FLOW_KIND_BRIEF_LABELS = (
    ("split", "net split", "net splits"),
    ("merge", "net merge", "net merges"),
    ("move", "node move", "node moves"),
    ("reconnection", "net reconnection", "net reconnections"),
)


def _summarize_flows(flows: tuple[NetStructureChange, ...]) -> str:
    """'1 net split, 2 node moves' - counts per kind, in a stable order."""
    counts = Counter(structure.kind for structure in flows)
    return ", ".join(
        _count(counts[kind], singular, plural)
        for kind, singular, plural in _FLOW_KIND_BRIEF_LABELS
        if counts[kind]
    )


# Grouped counters within one summary line are separated by a fixed gap.
_COUNTER_GAP = "   "


def _counter_line(counters: list[str]) -> str:
    return _COUNTER_GAP.join(counters)


def _generate_brief_output(netlist_diff: NetlistDiff) -> str:
    """One grouped counter line for the netlist: '⇄ 1 net split   + 2 nets added'."""
    counters = []
    # The structure counter leads: it is the narrative the other counters refer to.
    if netlist_diff.flows:
        counters.append(
            typer.style(
                f"⇄ {_summarize_flows(netlist_diff.flows)}",
                fg=typer.colors.BRIGHT_CYAN,
                bold=True,
            )
        )
    if netlist_diff.added:
        counters.append(
            typer.style(
                f"+ {_count(len(netlist_diff.added), 'net')} added",
                fg=typer.colors.GREEN,
                bold=True,
            )
        )
    if netlist_diff.removed:
        counters.append(
            typer.style(
                f"- {_count(len(netlist_diff.removed), 'net')} removed",
                fg=typer.colors.RED,
                bold=True,
            )
        )
    if netlist_diff.changed:
        counters.append(
            typer.style(
                f"~ {_count(len(netlist_diff.changed), 'net')} changed",
                fg=typer.colors.YELLOW,
                bold=True,
            )
        )
    if netlist_diff.renamed:
        counters.append(
            typer.style(
                f"~ {_count(len(netlist_diff.renamed), 'net')} renamed",
                fg=typer.colors.BRIGHT_MAGENTA,
                bold=True,
            )
        )
    return (
        _counter_line(counters)
        if counters
        else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def _format_mm(value: float) -> str:
    """Compact number formatting for mm/degrees: fixed precision, trailing zeros trimmed."""
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def _format_placement(placement: Placement) -> str:
    """One-line placement summary for added/removed sections."""
    return (
        f"{placement.ref} ({placement.val}) @ "
        f"({_format_mm(placement.x)}, {_format_mm(placement.y)}) mm, "
        f"{_format_mm(placement.rotation)} deg, {placement.side}"
    )


def generate_placement_add_remove_section(
    placements: tuple[Placement, ...], section_type: str
) -> str:
    """Generate an added/removed placement section (footprints only on one side of the diff)."""
    if not placements:
        return ""

    color = typer.colors.GREEN if section_type == "added" else typer.colors.RED
    sign = "+" if section_type == "added" else "-"

    lines = [typer.style(f"{section_type.title()} Placements:", fg=color, bold=True)]
    for placement in sorted(placements, key=lambda p: p.ref):
        lines.append(typer.style(f"\t{sign} {_format_placement(placement)}", fg=color))

    return _format_section(lines)


def generate_changed_placements_section(
    changed: tuple[PlacementChange, ...], detail: "Detail" = None
) -> str:
    """Generate the placement-change section: moved/rotated/flipped parts with their deltas.

    At `Detail.NAMES` the part is named with what happened to it; the millimetre and
    degree deltas are `Detail.FULL`.
    """
    if not changed:
        return ""

    if detail is None:
        detail = Detail.FULL

    lines = [typer.style("Placement Changes:", fg=typer.colors.YELLOW, bold=True)]
    for change in sorted(changed, key=lambda c: c.new.ref):
        old_p, new_p = change.old, change.new
        lines.append(
            typer.style(f"\t{new_p.ref} ({new_p.val}):", fg=typer.colors.YELLOW)
        )
        lines.append(
            typer.style(
                f"\t\t* impact: {', '.join(change.impact_tags)}",
                fg=typer.colors.CYAN,
            )
        )

        if detail < Detail.FULL:
            continue

        # Only spell out the deltas for the dimensions that actually crossed the threshold.
        if "component-moved" in change.impact_tags:
            dx, dy = new_p.x - old_p.x, new_p.y - old_p.y
            dist = placement_distance_mm(old_p, new_p)
            lines.append(
                f"\t\t* position: ({_format_mm(old_p.x)}, {_format_mm(old_p.y)}) "
                f"→ ({_format_mm(new_p.x)}, {_format_mm(new_p.y)}) mm "
                f"[d=({_format_mm(dx)}, {_format_mm(dy)}), dist {_format_mm(dist)} mm]"
            )
        if "component-rotated" in change.impact_tags:
            lines.append(
                f"\t\t* rotation: {_format_mm(old_p.rotation)} deg "
                f"→ {_format_mm(new_p.rotation)} deg"
            )
        if "side-changed" in change.impact_tags:
            lines.append(f"\t\t* side: {old_p.side} → {new_p.side}")

    return _format_section(lines)


def generate_placement_output(placement_diff: PlacementDiff, detail: "Detail") -> str:
    """Human-readable output from placement differences."""
    if detail < Detail.NAMES:
        return _generate_brief_placement_output(placement_diff)

    sections = []
    for section in (
        generate_placement_add_remove_section(placement_diff.added, "added"),
        generate_placement_add_remove_section(placement_diff.removed, "removed"),
        generate_changed_placements_section(placement_diff.changed, detail),
    ):
        if section:
            sections.append(section)

    return (
        "\n".join(sections)
        if sections
        else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def _generate_brief_placement_output(placement_diff: PlacementDiff) -> str:
    """One grouped counter line for placements."""
    counters = []
    if placement_diff.added:
        counters.append(
            typer.style(
                f"+ {_count(len(placement_diff.added), 'placement')} added",
                fg=typer.colors.GREEN,
                bold=True,
            )
        )
    if placement_diff.removed:
        counters.append(
            typer.style(
                f"- {_count(len(placement_diff.removed), 'placement')} removed",
                fg=typer.colors.RED,
                bold=True,
            )
        )
    if placement_diff.changed:
        counters.append(
            typer.style(
                f"~ {_count(len(placement_diff.changed), 'placement')} changed",
                fg=typer.colors.YELLOW,
                bold=True,
            )
        )
    return (
        _counter_line(counters)
        if counters
        else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def _format_stat_value(value: object) -> str:
    """Format a single board-stat value (Measurement, int, bool, ...) for display."""
    return str(value)


def _format_signed_number(value: float | int) -> str:
    """Format a numeric delta with an explicit sign, e.g. '+3' or '-20.5'."""
    return f"{value:+g}" if isinstance(value, float) else f"{value:+d}"


def _is_numeric(value: object) -> bool:
    """True for int/float, excluding bool (a subclass of int with different semantics)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _format_stat_delta(delta: StatDelta) -> str:
    """Format one board-stat line: 'label: old → new (±delta)' when it changed."""
    old_str = _format_stat_value(delta.old)
    new_str = _format_stat_value(delta.new)

    if isinstance(delta.old, Measurement) and isinstance(delta.new, Measurement):
        change = delta.new.value - delta.old.value
        unit_suffix = f" {delta.new.unit}" if delta.new.unit else ""
    elif (
        isinstance(delta.new, (int, float))
        and not isinstance(delta.new, bool)
        and isinstance(delta.old, (int, float))
        and not isinstance(delta.old, bool)
    ):
        change = delta.new - delta.old
        unit_suffix = ""
    else:
        return f"{delta.label}: {old_str} → {new_str}"

    return f"{delta.label}: {old_str} → {new_str} ({_format_signed_number(change)}{unit_suffix})"


def _generate_board_stat_line(delta: StatDelta) -> str:
    """Format a single changed board-stat line, colored yellow."""
    return typer.style(f"\t~ {_format_stat_delta(delta)}", fg=typer.colors.YELLOW)


def generate_board_stats_output(board_stats: BoardStatsDiff) -> str:
    """Board-level summary diff (component count, board area, copper area, drill count, ...)."""
    changed = [d for d in board_stats.stats if d.changed]
    if not changed:
        return STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]

    lines = [typer.style("Board:", fg=typer.colors.CYAN, bold=True)]
    lines.extend(_generate_board_stat_line(d) for d in changed)
    return "\n".join(lines)


def _netlist_has_changes(d: NetlistDiff) -> bool:
    return bool(d.added or d.removed or d.changed or d.renamed or d.flows)


def _schematic_has_changes(d: SchematicDiff) -> bool:
    return bool(d.added or d.removed or d.changed or d.renamed)


def _placement_has_changes(d: PlacementDiff) -> bool:
    return bool(d.added or d.removed or d.changed)


def _board_stats_has_changes(d: BoardStatsDiff) -> bool:
    return d.has_changes


def _generate_brief_board_stats_output(board_stats: BoardStatsDiff) -> str:
    """One grouped counter line for board-level stats."""
    changed = [d for d in board_stats.stats if d.changed]
    counters = []
    if changed:
        counters.append(
            typer.style(
                f"~ {_count(len(changed), 'board stat')} changed",
                fg=typer.colors.YELLOW,
                bold=True,
            )
        )
    return (
        _counter_line(counters)
        if counters
        else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def _collect_impact_tags(project_diff: ProjectDiff) -> tuple[str, ...]:
    """Deduplicated union of every impact tag in the diff, most severe first.

    Pulls from changed components, net structure changes, changed nets and
    changed placements, so the roll-up reflects the whole diff even when a
    detail entry is folded away elsewhere.
    """
    seen: set = set()
    for tag_groups in (
        (diff.impact_tags for diff in project_diff.schematic.changed),
        (rename.impact_tags for rename in project_diff.schematic.renamed),
        (structure.impact_tags for structure in project_diff.netlist.flows),
        (diff.impact_tags for diff in project_diff.netlist.changed),
        (change.impact_tags for change in project_diff.placement.changed),
    ):
        for tags in tag_groups:
            seen.update(tags)

    known = [tag for tag in _IMPACT_TAG_SEVERITY if tag in seen]
    unknown = sorted(seen.difference(_IMPACT_TAG_SEVERITY))
    return tuple(known + unknown)


def generate_summary_block(project_diff: ProjectDiff) -> str:
    """Grouped one-line counters per domain, plus one impact roll-up line.

    This is the whole of brief mode and the opening block of verbose mode: it
    answers the commit decision (how much changed, and how severe) before any
    detail, so severity is never buried below the fold.
    """
    lines = []
    if _schematic_has_changes(project_diff.schematic):
        lines.append(_generate_brief_schematic_output(project_diff.schematic))
    if _netlist_has_changes(project_diff.netlist):
        lines.append(_generate_brief_output(project_diff.netlist))
    if _placement_has_changes(project_diff.placement):
        lines.append(_generate_brief_placement_output(project_diff.placement))
    if _board_stats_has_changes(project_diff.board_stats):
        lines.append(_generate_brief_board_stats_output(project_diff.board_stats))

    impact_tags = _collect_impact_tags(project_diff)
    if impact_tags:
        lines.append(
            typer.style(
                f"! impact: {', '.join(impact_tags)}",
                fg=typer.colors.CYAN,
                bold=True,
            )
        )
    return "\n".join(lines)


# One dimmed line telling the reader the next level exists. 0.0.7's default output
# never mentioned `--verbose`, so the lead developer asked for a flag that was
# already there; a report that does not point at its own detail view is incomplete.
_NEXT_LEVEL_HINT = {
    Detail.SUMMARY: "(run with -v to see which components and nets changed)",
    Detail.NAMES: "(run with -vv for per-pin detail)",
}


def generate_project_output(
    project_diff: ProjectDiff, detail: "Detail", header: Optional[DiffHeader] = None
) -> str:
    """Render the combined component + netlist + placement + board-summary diff for `kigit diff`.

    Every level opens with the same summary block (grouped counters and the impact
    roll-up). `Detail.NAMES` adds the detail sections naming what changed;
    `Detail.FULL` fills those same sections in with per-pin listings.
    """
    comp_changes = _schematic_has_changes(project_diff.schematic)
    net_changes = _netlist_has_changes(project_diff.netlist)
    placement_changes = _placement_has_changes(project_diff.placement)
    board_changes = _board_stats_has_changes(project_diff.board_stats)

    parts = []
    header_text = generate_header(header, detail)
    if header_text:
        parts.append(header_text)

    if not comp_changes and not net_changes and not placement_changes and not board_changes:
        parts.append(STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"])
        return "\n\n".join(part.rstrip("\n") for part in parts)

    parts.append(generate_summary_block(project_diff))

    if detail >= Detail.NAMES:
        if comp_changes:  # components first: "did a part change?" is the usual question
            parts.append(generate_schematic_output(project_diff.schematic, detail))
        if net_changes:
            parts.append(generate_output(project_diff.netlist, detail))
        if placement_changes:  # physical placement next: "did anything move on the board?"
            parts.append(generate_placement_output(project_diff.placement, detail))
        if board_changes:  # board-level summary last: aggregate numbers, not specific parts
            parts.append(generate_board_stats_output(project_diff.board_stats))

    hint = _NEXT_LEVEL_HINT.get(detail)
    if hint:
        parts.append(typer.style(hint, dim=True))

    # Exactly one blank line between blocks.
    return "\n\n".join(part.rstrip("\n") for part in parts)
