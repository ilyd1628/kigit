import typer
from typing import Annotated
from pathlib import Path

from kigit.extractor import export_netlist
from kigit.parser import parse_netlist_from_xml
from kigit.file_ops import find_first_file, cleanup_temp_data
from kigit.git_operations import get_reference_file
from kigit.diff import diff_netlists
from kigit.output_generator import generate_output

app = typer.Typer(no_args_is_help=True)


@app.command()
def diff(
    c1_ref: Annotated[str, typer.Argument()] = "HEAD",
    c2_ref: Annotated[str, typer.Argument()] | None = None,
    search_depth: Annotated[int, typer.Argument()] = 2,
    search_directory: Annotated[Path, typer.Argument()] | None = None,
):
    lookup_path = search_directory if search_directory is not None else Path(".")
    schematics_file_path = find_first_file(lookup_path, ".kicad_sch", search_depth)

    if schematics_file_path is None:
        print(
            "No schematics file (.kicad_sch) has been found with the current parameters."
            + "Try adjusting the search depth if the file is nested.\n"
            + f"Path used: {lookup_path}"
        )
        raise typer.Exit(code=1)

    current_netlist_xml = export_netlist(schematics_file_path)
    current_netlist = parse_netlist_from_xml(current_netlist_xml)

    ref_sch_path = get_reference_file(c1_ref, schematics_file_path)
    ref_netlist_xml = export_netlist(ref_sch_path)
    ref_netlist = parse_netlist_from_xml(ref_netlist_xml)

    netlist_diff = diff_netlists(ref_netlist, current_netlist)

    output = generate_output(netlist_diff)

    print(output)

    cleanup_temp_data()


@app.command()
def status():
    pass


if __name__ == "__main__":
    app()
