from pathlib import Path

from kigit.constants import (
    PCB_FILE_EXTENSION,
    POSITION_DELTA_MM,
    ROTATION_DELTA_DEG,
)
from kigit.diff import (
    diff_netlists,
    diff_components,
    diff_placements,
    ProjectDiff,
    PlacementDiff,
    _EMPTY_PLACEMENT_DIFF,
)
from kigit.extractor import export_netlist, export_pcb_pos
from kigit.file_ops import find_project_files
from kigit.git_operations import add_worktree_detached
from kigit.parser import (
    parse_netlist_from_xml,
    parse_components_from_xml,
    parse_placements_from_csv,
)


def _pcb_beside_sch(sch_path: Path) -> Path | None:
    """The board file co-located with a working-tree schematic (same project stem).

    The schematic path found for the working tree is `<project>.kicad_sch`; the board KiCad
    keeps beside it is `<project>.kicad_pcb`. Returns None when there is no such board file,
    since the board is optional and its absence must not break the diff.
    """
    candidate = sch_path.with_suffix(PCB_FILE_EXTENSION)
    return candidate if candidate.is_file() else None


def _diff_board_placements(
    c1_pcb_path: Path | None, c2_pcb_path: Path | None
) -> PlacementDiff:
    """Diff board placements when both sides have a board file; otherwise an empty diff.

    Each side is exported to a position CSV via kicad-cli, parsed, and diffed by reference
    designator so moved/rotated/flipped parts surface without any regression when a project
    has no PCB.
    """
    if c1_pcb_path is None or c2_pcb_path is None:
        return _EMPTY_PLACEMENT_DIFF

    return diff_placements(
        parse_placements_from_csv(export_pcb_pos(c1_pcb_path)),
        parse_placements_from_csv(export_pcb_pos(c2_pcb_path)),
        POSITION_DELTA_MM,
        ROTATION_DELTA_DEG,
    )


def process_sch_file(
    c1_ref: str, c2_ref: str | None, schematics_file_path: Path, depth: int
) -> ProjectDiff:
    # builds and parses xml through the KiCad cli of the sch.
    work_tree_1 = add_worktree_detached(c1_ref)
    project_files_in_work_tree_1 = find_project_files(work_tree_1, depth)

    if not project_files_in_work_tree_1:
        raise Exception("Project files weren't found in the detached work tree!")

    c1_sch_path = project_files_in_work_tree_1.get("SCH")

    if not c1_sch_path:
        raise Exception("Schematics file wasn't found in the detached work tree!")

    c1_pcb_path = project_files_in_work_tree_1.get("PCB")

    c1_netlist_xml = export_netlist(c1_sch_path)
    # c1_netlist = parse_netlist_from_xml(c1_netlist_xml)

    if c2_ref is None:
        c2_sch_path = schematics_file_path
        c2_pcb_path = _pcb_beside_sch(schematics_file_path)
    else:
        work_tree_2 = add_worktree_detached(c2_ref)
        project_files_in_work_tree_2 = find_project_files(work_tree_2, depth)

        if not project_files_in_work_tree_2:
            raise Exception("Project files weren't found in the detached work tree!")

        c2_sch_path = project_files_in_work_tree_2.get("SCH")

        if not c2_sch_path:
            raise Exception("Schematics file wasn't found in the detached work tree!")

        c2_pcb_path = project_files_in_work_tree_2.get("PCB")

    c2_netlist_xml = export_netlist(c2_sch_path)
    # c2_netlist = parse_netlist_from_xml(c2_netlist_xml)

    # Component diff first: its renames feed the netlist diff so a renamed component
    # does not read as spurious node add/remove on every net it touches.
    schematic_diff = diff_components(
        parse_components_from_xml(c1_netlist_xml),
        parse_components_from_xml(c2_netlist_xml),
    )
    rename_map = {r.old.ref: r.new.ref for r in schematic_diff.renamed}

    netlist_diff = diff_netlists(
        parse_netlist_from_xml(c1_netlist_xml),
        parse_netlist_from_xml(c2_netlist_xml),
        rename_map,
    )

    placement_diff = _diff_board_placements(c1_pcb_path, c2_pcb_path)

    return ProjectDiff(
        netlist=netlist_diff, schematic=schematic_diff, placement=placement_diff
    )
