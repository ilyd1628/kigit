import typer
from typing import Annotated
from pathlib import Path

from kigit.extractor import export_netlist
from kigit.parser import parse_netlist_from_xml
from kigit.file_ops import find_first_file, cleanup_temp_data
from kigit.git_operations import get_reference_file
from kigit.diff import diff_netlists
from kigit.output_generator import generate_output
from kigit.logger import configure_logger, get_logger
from kigit.constants import LOG_DIR
from kigit.message_printer import print_message

logger = get_logger()
app = typer.Typer(no_args_is_help=True)


@app.callback()
def init():
    configure_logger()


@app.command()
def diff(
    c1_ref: Annotated[str, typer.Argument()] = "HEAD",
    c2_ref: Annotated[str | None, typer.Argument()] = None,
    search_depth: Annotated[int, typer.Option()] = 2,
    search_directory: Annotated[Path, typer.Option()] = Path("."),
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
):
    schematics_file_path = find_first_file(search_directory, ".kicad_sch", search_depth)

    if schematics_file_path is None:
        print_message(
            "No schematics file (.kicad_sch) has been found with the current parameters."
            + "Try adjusting the search depth if the file is nested.\n"
            + f"Path used: {search_directory}",
            "Error",
        )
        raise typer.Exit(code=1)

    try:
        c1_sch_path = get_reference_file(c1_ref, schematics_file_path)
        c1_netlist_xml = export_netlist(c1_sch_path)
        c1_netlist = parse_netlist_from_xml(c1_netlist_xml)

        if c2_ref is None:
            c2_sch_path = schematics_file_path
        else:
            c2_sch_path = get_reference_file(c2_ref, schematics_file_path)
        c2_netlist_xml = export_netlist(c2_sch_path)
        c2_netlist = parse_netlist_from_xml(c2_netlist_xml)

        netlist_diff = diff_netlists(c1_netlist, c2_netlist)
        typer.echo(generate_output(netlist_diff, verbose))
    except Exception as x:
        logger.error(x)
        print_message(
            f"App has exited with an exception. See the '{LOG_DIR}' folder for app logs.",
            "Error",
        )
    finally:
        cleanup_temp_data()


@app.command()
def status(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False):
    diff(verbose=verbose)


if __name__ == "__main__":
    app()
