from pathlib import Path

from kigit.diff import diff_netlists, diff_components, ProjectDiff
from kigit.extractor import export_netlist
from kigit.git_operations import get_reference_file
from kigit.parser import parse_netlist_from_xml, parse_components_from_xml


def process_sch_file(
    c1_ref: str, c2_ref: str | None, schematics_file_path: Path
) -> ProjectDiff:
    # One kicad-cli export per ref -> the full netlist XML string.
    c1_sch_path = get_reference_file(c1_ref, schematics_file_path)
    c1_xml = export_netlist(c1_sch_path)

    if c2_ref is None:
        c2_sch_path = schematics_file_path
    else:
        c2_sch_path = get_reference_file(c2_ref, schematics_file_path)
    c2_xml = export_netlist(c2_sch_path)

    # Component diff first: its renames feed the netlist diff so a renamed component
    # does not read as spurious node add/remove on every net it touches.
    schematic_diff = diff_components(
        parse_components_from_xml(c1_xml), parse_components_from_xml(c2_xml)
    )
    rename_map = {r.old.ref: r.new.ref for r in schematic_diff.renamed}

    netlist_diff = diff_netlists(
        parse_netlist_from_xml(c1_xml), parse_netlist_from_xml(c2_xml), rename_map
    )
    return ProjectDiff(netlist=netlist_diff, schematic=schematic_diff)
