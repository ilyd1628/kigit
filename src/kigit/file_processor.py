from pathlib import Path

from kigit.diff import diff_netlists
from kigit.extractor import export_netlist
from kigit.git_operations import get_reference_file
from kigit.output_generator import NetlistDiff
from kigit.parser import parse_netlist_from_xml


def process_sch_file(
    c1_ref: str, c2_ref: str | None, schematics_file_path: Path
) -> NetlistDiff:
    # builds and parses xml through the KiCad cli of the sch.
    c1_sch_path = get_reference_file(c1_ref, schematics_file_path)
    c1_netlist_xml = export_netlist(c1_sch_path)
    c1_netlist = parse_netlist_from_xml(c1_netlist_xml)

    # if the second file is none it takes the other path, else it gets the reference.
    if c2_ref is None:
        c2_sch_path = schematics_file_path
    else:
        c2_sch_path = get_reference_file(c2_ref, schematics_file_path)

    # builds and parses xml through the KiCad cli of the sch.
    c2_netlist_xml = export_netlist(c2_sch_path)
    c2_netlist = parse_netlist_from_xml(c2_netlist_xml)

    return diff_netlists(c1_netlist, c2_netlist)
