# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from typing import Optional

import typer

from kigit.board_parser import Measurement
from kigit.constants import STATUS_MESSAGES
from kigit.diff import (
    BoardStatsDiff,
    ComponentDiff,
    ComponentRename,
    NetDiff,
    NetlistDiff,
    NetRename,
    ProjectDiff,
    SchematicDiff,
    StatDelta,
    get_net_changes,
)
from kigit.schematics_parser import Component, Net, Node
from kigit.semantic_categorization import (
    classify_component_properties,
    classify_net_properties,
)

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


def _format_section(lines: list[str]) -> str:
    """Join section lines and terminate with one separator line. No padding blank lines."""
    return "\n".join(lines) + "\n" + SECTION_SEPARATOR + "\n"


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
    components: tuple[Component, ...], section_type: str
) -> str:
    """Generate an added/removed component section."""
    if not components:
        return ""

    color = typer.colors.GREEN if section_type == "added" else typer.colors.RED
    sign = "+" if section_type == "added" else "-"

    lines = [typer.style(f"{section_type.title()} Components:", fg=color, bold=True)]
    for component in sorted(components, key=lambda c: c.ref):
        lines.append(typer.style(f"\t{sign} {_format_component(component)}", fg=color))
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
        lines.append(
            typer.style(
                f"\t{rename.old.ref} -> {rename.new.ref} ({rename.new.value})",
                fg=typer.colors.BRIGHT_MAGENTA,
            )
        )

    return _format_section(lines)


def generate_schematic_output(schematic_diff: SchematicDiff, verbose: bool) -> str:
    """Human-readable output from component differences."""
    if not verbose:
        return _generate_brief_schematic_output(schematic_diff)

    sections = []
    for section in (
        generate_component_section(schematic_diff.added, "added"),
        generate_component_section(schematic_diff.removed, "removed"),
        generate_changed_components_section(schematic_diff.changed),
        generate_renamed_components_section(schematic_diff.renamed),
    ):
        if section:
            sections.append(section)

    return (
        "".join(sections) if sections else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def _generate_brief_schematic_output(schematic_diff: SchematicDiff) -> str:
    """Brief component change counts."""
    lines = []
    if schematic_diff.added:
        lines.append(
            typer.style(
                f"+ {len(schematic_diff.added)} component(s) added",
                fg=typer.colors.GREEN,
                bold=True,
            )
        )
    if schematic_diff.removed:
        lines.append(
            typer.style(
                f"- {len(schematic_diff.removed)} component(s) removed",
                fg=typer.colors.RED,
                bold=True,
            )
        )
    if schematic_diff.changed:
        lines.append(
            typer.style(
                f"~ {len(schematic_diff.changed)} component(s) changed",
                fg=typer.colors.YELLOW,
                bold=True,
            )
        )
    if schematic_diff.renamed:
        lines.append(
            typer.style(
                f"~ {len(schematic_diff.renamed)} component(s) renamed",
                fg=typer.colors.BRIGHT_MAGENTA,
                bold=True,
            )
        )
    return "\n".join(lines) if lines else STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]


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
    """Format one board-stat line: 'label: old → new (±delta)' when it changed.

    Falls back to a plain 'old → new' (no computed delta) for values that aren't a
    Measurement or a number - a stat field never crashes the run just because it
    can't be subtracted.
    """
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
    """Format a single board-stat line, colored yellow when it changed."""
    if not delta.changed:
        return f"\t{delta.label}: {_format_stat_value(delta.old)}"
    return typer.style(f"\t~ {_format_stat_delta(delta)}", fg=typer.colors.YELLOW)


def generate_board_stats_output(board_stats: BoardStatsDiff, verbose: bool) -> str:
    """Board-level summary diff (component count, board area, copper area, drill count, ...).

    Brief mode (default) suppresses fields that didn't change; verbose shows every
    comparable field, changed or not.
    """
    entries = (
        board_stats.stats if verbose else [d for d in board_stats.stats if d.changed]
    )
    if not entries:
        return STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]

    lines = [typer.style("Board:", fg=typer.colors.CYAN, bold=True)]
    lines.extend(_generate_board_stat_line(d) for d in entries)
    return "\n".join(lines)


def _netlist_has_changes(d: NetlistDiff) -> bool:
    return bool(d.added or d.removed or d.changed or d.renamed)


def _schematic_has_changes(d: SchematicDiff) -> bool:
    return bool(d.added or d.removed or d.changed or d.renamed)


def _board_stats_has_changes(d: Optional[BoardStatsDiff]) -> bool:
    return d is not None and d.has_changes


def generate_project_output(project_diff: ProjectDiff, verbose: bool) -> str:
    """Render the combined component + netlist + board-summary diff for `kigit diff`."""
    comp_changes = _schematic_has_changes(project_diff.schematic)
    net_changes = _netlist_has_changes(project_diff.netlist)
    board_changes = _board_stats_has_changes(project_diff.board_stats)

    if not comp_changes and not net_changes and not board_changes:
        return STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]

    parts = []
    if comp_changes:  # components first: "did a part change?" is the usual question
        parts.append(generate_schematic_output(project_diff.schematic, verbose))
    if net_changes:
        parts.append(generate_output(project_diff.netlist, verbose))
    if board_changes:
        parts.append(generate_board_stats_output(project_diff.board_stats, verbose))

    # Exactly one line break between blocks, regardless of whether each block ends with a
    # separator (verbose) or a bare counter line (brief).
    return "\n".join(part.rstrip("\n") for part in parts)
