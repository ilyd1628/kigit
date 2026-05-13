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
    search_depth: Annotated[int, typer.Option()] = 2,
    search_directory: Annotated[Path, typer.Option()] = Path("."),
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
):
    schematics_file_path = find_first_file(search_directory, ".kicad_sch", search_depth)

    if schematics_file_path is None:
        typer.echo(
            "No schematics file (.kicad_sch) has been found with the current parameters."
            + "Try adjusting the search depth if the file is nested.\n"
            + f"Path used: {search_directory}",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        current_netlist_xml = export_netlist(schematics_file_path)
        current_netlist = parse_netlist_from_xml(current_netlist_xml)

        ref_sch_path = get_reference_file(c1_ref, schematics_file_path)
        ref_netlist_xml = export_netlist(ref_sch_path)
        ref_netlist = parse_netlist_from_xml(ref_netlist_xml)

        netlist_diff = diff_netlists(ref_netlist, current_netlist)

        output = generate_output(netlist_diff, verbose)

        typer.echo(output)

    finally:
        cleanup_temp_data()


@app.command()
def status(
    c1_ref: Annotated[str, typer.Argument()] = "HEAD",
    c2_ref: Annotated[str, typer.Argument()] | None = None,
    search_depth: Annotated[int, typer.Option()] = 2,
    search_directory: Annotated[Path, typer.Option()] = Path("."),
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
):
    diff(c1_ref, c2_ref, search_depth, search_directory, verbose)


if __name__ == "__main__":
    app()
