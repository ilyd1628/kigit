from pathlib import Path

from kigit.diff import diff_netlists
from kigit.extractor import export_netlist
from kigit.file_ops import find_project_files
from kigit.git_operations import add_worktree_detached
from kigit.output_generator import NetlistDiff
from kigit.parser import parse_netlist_from_xml


def process_sch_file(
    c1_ref: str, c2_ref: str | None, schematics_file_path: Path, depth: int
) -> NetlistDiff:
    # builds and parses xml through the KiCad cli of the sch.
    work_tree_1 = add_worktree_detached(c1_ref)
    project_files_in_work_tree_1 = find_project_files(work_tree_1, depth)

    if not project_files_in_work_tree_1:
        raise Exception("Project files weren't found in the detached work tree!")

    c1_sch_path = project_files_in_work_tree_1.get("SCH")

    if not c1_sch_path:
        raise Exception("Schematics file wasn't found in the detached work tree!")

    c1_netlist_xml = export_netlist(c1_sch_path)
    c1_netlist = parse_netlist_from_xml(c1_netlist_xml)

    # if the second file is none it takes the other path, else it gets the reference.
    if c2_ref is None:
        c2_sch_path = schematics_file_path
    else:
        work_tree_2 = add_worktree_detached(c2_ref)
        project_files_in_work_tree_2 = find_project_files(work_tree_2, depth)

        if not project_files_in_work_tree_2:
            raise Exception("Project files weren't found in the detached work tree!")

        c2_sch_path = project_files_in_work_tree_2.get("SCH")

        if not c2_sch_path:
            raise Exception("Schematics file wasn't found in the detached work tree!")

    # builds and parses xml through the KiCad cli of the sch.
    c2_netlist_xml = export_netlist(c2_sch_path)
    c2_netlist = parse_netlist_from_xml(c2_netlist_xml)

    return diff_netlists(c1_netlist, c2_netlist)
