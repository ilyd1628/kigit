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
    # if no pin_function is existing it returns with an empty string.
    if not pin_function:
        return ""

    # Otherwise it looks if "_" is in the pin function.
    # If yes, it splits the pin function at the point and writes everything without the last segment splitted at "_" as pin function.
    # Else it uses the normal pin function.
    base_function = (
        pin_function[: pin_function.rfind("_")] if "_" in pin_function else pin_function
    )
    # returns the formatted pin function.
    return f"with {base_function} function "


def format_node(node: Node, prefix: str = "") -> str:
    """Format a single node for display."""
    pin_func = format_pin_function(node.pin_function)
    # returns a formatted form of a node, with reference, pin, pin function and pintype, pin function being optional.
    return f"{prefix}Element {node.ref} on pin {node.pin} {pin_func}and {node.pintype} type."


def format_net_nodes(nodes: tuple[Node, ...], prefix: str = "") -> str:
    """Format all nodes in a net."""
    return "\n".join(format_node(node, prefix) for node in nodes)


def generate_net_section(nets: frozenset[Net], section_type: str) -> str:
    """Generate a formatted net section, with added or removed nodes, defined through the section_type."""
    # If no nets are given, it returns an empty string.
    if not nets:
        return ""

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
        lines.append(typer.style(f"\tNet '{net.name}':", fg=color))
        # The list lines gets appended by each node and either + or - depending on the section type.
        for node in net.nodes:
            prefix = "+ " if section_type == "added" else "- "
            lines.append(f"\t\t{prefix}{format_node(node)}")

    # returns header title, body, the list lines and the section separator.
    header = typer.style(f"{section_type.title()} Nets:\n", fg=color, bold=True)
    body = "\n".join(lines) + "\n"
    return header + body + "\n" + SECTION_SEPARATOR + "\n\n"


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
                    f"\t\t\t+ {node.ref} pin {node.pin} ({node.pin_function or 'no function'}, {node.pintype})",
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
                    f"\t\t\t- {node.ref} pin {node.pin} ({node.pin_function or 'no function'}, {node.pintype})",
                    fg=typer.colors.RED,
                )
            )

    # returns the formatted changes.
    return "\n".join(lines)


def generate_changed_section(changed_diffs: frozenset[NetDiff]) -> str:
    """Generate output for changed nets."""
    # If nothing changed an empty string gets returned.
    if not changed_diffs:
        return ""

    lines = [typer.style("Changed Nets:", fg=typer.colors.YELLOW, bold=True)]

    # traverses through the changed diffs and looks for changed nets, if found, they get appended to lines.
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

        # if nodes changed, they get formatted added aswell.
        for field_name, change_info in changes.items():
            if field_name == "nodes":
                lines.append(generate_node_changes(change_info))
            else:
                lines.append(
                    f"\t\t* {field_name}: {change_info['old']} → {change_info['new']}"
                )

    # returns formatted the changed nets.
    body = "\n".join(lines) + "\n"

    return body + "\n" + SECTION_SEPARATOR + "\n"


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
    body = "\n".join(lines) + "\n"
    return body + "\n" + SECTION_SEPARATOR + "\n"


def generate_output(netlist_diff: NetlistDiff, verbose: bool) -> str:
    """Generate human-readable output from netlist differences."""

    # if no minimal output is wanted it returns the formatted diff.
    if not verbose:
        return _generate_brief_output(netlist_diff)

    sections = []

    # appends all changes together (added, removed, changed and renamed nets).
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

    # if something changed it outputs the formatted changes, else it exits with no changes status message.
    return (
        "".join(sections) if sections else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def _generate_brief_output(netlist_diff: NetlistDiff) -> str:
    """Generate a brief output of the netlist differences."""
    lines = []
    # It looks if something was added/removed/changed/renamed and counts the responding elements.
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
        # returns formatted counted element of added,removed,changed and renamed, else a status message of no changes.
    return "\n".join(lines) if lines else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
