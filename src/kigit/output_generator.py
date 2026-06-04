# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import typer
from typing import Optional
from kigit.parser import Node, Net
from kigit.diff import NetRename, NetlistDiff, get_net_changes, NetDiff
from kigit.constants import STATUS_MESSAGES
from kigit.semantic_categorization import classify_net_properties

SECTION_SEPARATOR = "========================================="


def format_pin_function(pin_function: Optional[str]) -> str:
    """Extract and format pin function from KiCad format."""
    if not pin_function:
        return ""

    base_function = (
        pin_function[: pin_function.rfind("_")] if "_" in pin_function else pin_function
    )
    return f"with {base_function} function "


def format_node(node: Node, prefix: str = "") -> str:
    """Format a single node for display."""
    pin_func = format_pin_function(node.pin_function)
    return f"{prefix}Element {node.ref} on pin {node.pin} {pin_func}and {node.pintype} type."


def format_net_nodes(nodes: tuple[Node, ...], prefix: str = "") -> str:
    """Format all nodes in a net."""
    return "\n".join(format_node(node, prefix) for node in nodes)


def generate_net_section(nets: frozenset[Net], section_type: str) -> str:
    if not nets:
        return ""

    color_map = {
        "added": typer.colors.GREEN,
        "removed": typer.colors.RED,
    }
    color = color_map.get(section_type, typer.colors.WHITE)

    lines = []
    for net in nets:
        lines.append(typer.style(f"\tNet '{net.name}':", fg=color))
        for node in net.nodes:
            prefix = "+ " if section_type == "added" else "- "
            lines.append(f"\t\t{prefix}{format_node(node)}")

    header = typer.style(f"{section_type.title()} Nets:\n", fg=color, bold=True)
    body = "\n".join(lines) + "\n"
    return header + body + "\n" + SECTION_SEPARATOR + "\n\n"


def format_node_change(node_info: dict) -> str:
    """Format a single changed node."""
    old, new = node_info["old"], node_info["new"]
    changes = []

    if old.ref != new.ref:
        changes.append(f"ref {old.ref} → {new.ref}")
    if old.pin != new.pin:
        changes.append(f"pin {old.pin} → {new.pin}")
    if old.pin_function != new.pin_function:
        changes.append(f"pin_function {old.pin_function} → {new.pin_function}")
    if old.pintype != new.pintype:
        changes.append(f"pintype {old.pintype} → {new.pintype}")

    return ", ".join(changes) if changes else "no significant changes"


def generate_node_changes(node_changes: dict) -> str:
    """Generate output for node changes (added, removed, changed)."""
    lines = []

    if node_changes.get("added"):
        lines.append("\t\tAdded nodes:")
        for node in node_changes["added"]:
            lines.append(
                typer.style(
                    f"\t\t\t+ {node.ref} pin {node.pin} ({node.pin_function or 'no function'}, {node.pintype})",
                    fg=typer.colors.GREEN,
                )
            )

    if node_changes.get("changed"):
        lines.append("\t\tChanged nodes:")
        for change in node_changes["changed"]:
            lines.append(
                typer.style(
                    f"\t\t\t* {format_node_change(change)}", fg=typer.colors.YELLOW
                )
            )

    if node_changes.get("removed"):
        lines.append("\t\tRemoved nodes:")
        for node in node_changes["removed"]:
            lines.append(
                typer.style(
                    f"\t\t\t- {node.ref} pin {node.pin} ({node.pin_function or 'no function'}, {node.pintype})",
                    fg=typer.colors.RED,
                )
            )

    return "\n".join(lines)


def generate_changed_section(changed_diffs: frozenset[NetDiff]) -> str:
    """Generate output for changed nets."""
    if not changed_diffs:
        return ""

    lines = [typer.style("Changed Nets:", fg=typer.colors.YELLOW, bold=True)]

    for net_diff in sorted(changed_diffs, key=lambda nd: nd.old.name):
        old_net = net_diff.old
        new_net = net_diff.new

        changes = get_net_changes(old_net, new_net)
        if not changes:
            continue

        lines.append(
            typer.style(
                f"\tNet '{old_net.name}':",
                fg=typer.colors.YELLOW,
            )
        )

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

        for field_name, change_info in changes.items():
            if field_name == "nodes":
                lines.append(generate_node_changes(change_info))
            else:
                lines.append(
                    f"\t\t* {field_name}: {change_info['old']} → {change_info['new']}"
                )

    body = "\n".join(lines) + "\n"

    return body + "\n" + SECTION_SEPARATOR + "\n"


def generate_renamed_section(net_renames: frozenset[NetRename]) -> str:
    """Generate output for changed nets."""
    if not net_renames:
        return ""

    lines = [typer.style("Renamed Nets:", fg=typer.colors.BRIGHT_MAGENTA, bold=True)]

    for net_rename in net_renames:
        old_net = net_rename.old
        new_net = net_rename.new

        lines.append(
            typer.style(
                f"\tNet renamed: '{old_net.name}' -> '{new_net.name}'",  # dont need (code: {old_net.code}) - Ilya
                typer.colors.BRIGHT_MAGENTA,
            )
        )

    body = "\n".join(lines) + "\n"
    return body + "\n" + SECTION_SEPARATOR + "\n"


def generate_output(netlist_diff: NetlistDiff, verbose: bool) -> str:
    """Generate human-readable output from netlist differences."""

    if not verbose:
        return _generate_brief_output(netlist_diff)

    sections = []

    added_section = generate_net_section(netlist_diff.added, "added")
    removed_section = generate_net_section(netlist_diff.removed, "removed")
    changed_section = generate_changed_section(netlist_diff.changed)
    renamed_secion = generate_renamed_section(netlist_diff.renamed)

    if added_section:
        sections.append(added_section)
    if removed_section:
        sections.append(removed_section)
    if changed_section:
        sections.append(changed_section)
    if renamed_secion:
        sections.append(renamed_secion)

    return (
        "".join(sections) if sections else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def _generate_brief_output(netlist_diff: NetlistDiff) -> str:
    lines = []
    if netlist_diff.added:
        lines.append(
            typer.style(
                f"+ {len(netlist_diff.added)} net(s) added",
                fg=typer.colors.GREEN,
                bold=True,
            )
        )
    if netlist_diff.removed:
        lines.append(
            typer.style(
                f"- {len(netlist_diff.removed)} net(s) removed",
                fg=typer.colors.RED,
                bold=True,
            )
        )
    if netlist_diff.changed:
        lines.append(
            typer.style(
                f"~ {len(netlist_diff.changed)} net(s) changed",
                fg=typer.colors.YELLOW,
                bold=True,
            )
        )
    if netlist_diff.renamed:
        lines.append(
            typer.style(
                f"~ {len(netlist_diff.renamed)} net(s) renamed",
                fg=typer.colors.BRIGHT_MAGENTA,
                bold=True,
            )
        )
    return "\n".join(lines) if lines else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
