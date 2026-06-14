# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import importlib.metadata
import sys
from pathlib import Path
from typing import Annotated

import typer
from typer import rich_utils

from kigit.argument_validators import (
    commit_2_ref_callback,
    commit_ref_callback,
    search_depth_callback,
    search_directory_callback,
)
from kigit.constants import LOG_DIR, STATUS_MESSAGES
from kigit.diff import diff_netlists
from kigit.extractor import export_netlist
from kigit.file_ops import cleanup_temp_data, find_project_files
from kigit.git_operations import get_reference_file
from kigit.health_checker import verify_dependencies
from kigit.logger import configure_logger, get_logger
from kigit.message_printer import print_message
from kigit.output_generator import generate_output
from kigit.parser import parse_netlist_from_xml

logger = get_logger()

# Override color of help subtext to white.
rich_utils.STYLE_HELPTEXT = ""

app = typer.Typer(
    no_args_is_help=True,
    rich_markup_mode="rich",
    help="""
    Welcome to kigit :sparkles:

    Use [bold bright_green]kigit[/bold bright_green] or [bold bright_green]kigit --help[/bold bright_green] for general help and [bold bright_green]kigit COMMAND --help[/bold bright_green] for help on a specific command.

    :warning:  [yellow]Important:[/yellow] In order for this tool to work, committing an initial schematics file to the git repository is expected. An untracked schematics file won't work.
    """,
)


# Runs before each command
@app.callback()
def init():
    configure_logger()


@app.command()
def version():
    """
    Gives app version.
    """
    version = importlib.metadata.version("kigit")
    print_message(f"kigit version {version}", type="Override")


@app.command()
def check_health():
    """
    Checks if all required dependencies to run kigit are present on the system.
    """

    verify_dependencies(silent=False)


@app.command()
def diff(
    c1_ref: Annotated[
        str,
        typer.Option(
            "--c1-ref",
            "-c1",
            callback=commit_ref_callback,
            help="Hash of reference commit for comparison.",
        ),
    ] = "HEAD",
    c2_ref: Annotated[
        str | None,
        typer.Option(
            "--c2-ref",
            "-c2",
            callback=commit_2_ref_callback,
            help="Hash of reference commit for comparison with the first reference commit.",
        ),
    ] = None,
    search_depth: Annotated[
        int,
        typer.Option(
            "--search-depth",
            "-p",
            callback=search_depth_callback,
            help="Search depth when looking up the schematics file.",
        ),
    ] = 2,
    search_directory: Annotated[
        Path,
        typer.Option(
            "--search-directory",
            "-d",
            callback=search_directory_callback,
            help="Root path for schematics file lookup.",
        ),
    ] = Path("."),
    verbose: Annotated[
        bool,
        typer.Option("--verbose", "-v", help="Shows a more detailed diffing output."),
    ] = False,
):
    """
    Summarizes differences between two KiCad project states in a structured and understandable way, filtering out noise from formatting, ordering, and tool-generated metadata.

    [deep_sky_blue1]Remarks:[/deep_sky_blue1]
    When omitting the second reference commit, the comparison will be done between the first reference commit (default: HEAD) and the file in the working directory.
    """

    try:
        # Looks if the schematic file is on given path.
        result = verify_dependencies()

        if not result:
            raise typer.Exit(code=1)

        project_files = find_project_files(search_directory, search_depth)

        if project_files is None:
            print_message(
                formatted_message=STATUS_MESSAGES["PROJECT_NOT_FOUND"].format(
                    search_directory=search_directory
                ),
                type="Error",
            )
            raise typer.Exit(code=1)

        schematics_file_path = project_files.get("SCH")

        if schematics_file_path is None:
            print_message(
                formatted_message=STATUS_MESSAGES[
                    "NO_SCHEMATICS_FILE_FOUND_MESSAGE"
                ].format(search_directory=search_directory),
                type="Error",
            )
            raise typer.Exit(code=1)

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

        netlist_diff = diff_netlists(c1_netlist, c2_netlist)

        print_message(generate_output(netlist_diff, verbose), type="Override")

    # error messages
    except typer.Exit as e:
        sys.exit(e.exit_code)
    except typer.BadParameter as e:
        logger.exception(e)
        print_message(e.message, type="Error")
    except Exception as e:
        logger.exception(e)
        print_message(
            formatted_message=STATUS_MESSAGES["GENERAL_EXCEPTION_MESSAGE"].format(
                log_dir=LOG_DIR
            ),
            type="Error",
        )
    # cleans temporal data.
    finally:
        cleanup_temp_data()


if __name__ == "__main__":
    app()
