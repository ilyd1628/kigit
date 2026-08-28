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
from kigit import export_cache, timing
from kigit.constants import LOG_DIR, MAX_EXPORT_WORKERS, STATUS_MESSAGES
from kigit.export_cache import ExportCache
from kigit.file_ops import cleanup_temp_data, find_project_files
from kigit.file_processor import process_project
from kigit.git_operations import build_diff_header
from kigit.health_checker import verify_dependencies
from kigit.logger import configure_logger, get_logger
from kigit.message_printer import print_message
from kigit.output_generator import Detail, generate_project_output

logger = get_logger()

# Override color of help subtext to white.
rich_utils.STYLE_HELPTEXT = ""

app = typer.Typer(
    no_args_is_help=True,
    rich_markup_mode="rich",
    help="""
    Welcome to kigit :sparkles:

    This version was written by group 1 within the SEL course.

    Use [bold bright_green]kigit[/bold bright_green] or [bold bright_green]kigit --help[/bold bright_green] for general help and [bold bright_green]kigit COMMAND --help[/bold bright_green] for help on a specific command.

    Run [bold bright_green]kigit diff[/bold bright_green] inside a KiCad project repository to see what changed since your last commit.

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
    Prints the installed kigit version.
    """
    version = importlib.metadata.version("kigit")
    print_message(f"kigit version {version}", type="Override")


@app.command()
def check_health():
    """
    Checks that all required dependencies to run kigit (Git and kicad-cli) are present on the system.
    """

    verify_dependencies(silent=False)


cache_app = typer.Typer(
    no_args_is_help=True,
    help="Manage the cache of kicad-cli exports.",
)
app.add_typer(cache_app, name="cache")


@cache_app.command("clear")
def cache_clear():
    """
    Deletes every cached kicad-cli export for this repository.

    Cached exports are addressed by content, so they cannot go stale on their own.
    This exists for the case where you want to measure a cold run, or to reclaim the
    space.
    """
    removed = export_cache.clear()
    print_message(
        f"Cleared {removed} cached export(s) from {export_cache.cache_directory()}.",
        type="Success",
    )


@app.command()
def diff(
    c1_ref: Annotated[
        str,
        typer.Option(
            "--c1-ref",
            "-c1",
            callback=commit_ref_callback,
            help="Base state for the comparison: any Git reference (commit hash, branch, or tag).",
        ),
    ] = "HEAD",
    c2_ref: Annotated[
        str | None,
        typer.Option(
            "--c2-ref",
            "-c2",
            callback=commit_2_ref_callback,
            help="Target state: any Git reference. When omitted, the base is compared against the working tree (your uncommitted changes).",
        ),
    ] = None,
    search_depth: Annotated[
        int,
        typer.Option(
            "--search-depth",
            "-p",
            callback=search_depth_callback,
            help="How many directory levels to descend when locating the project, schematic, and board files.",
        ),
    ] = 2,
    search_directory: Annotated[
        Path,
        typer.Option(
            "--search-directory",
            "-d",
            callback=search_directory_callback,
            help="Root directory for the project, schematic, and board file lookup.",
        ),
    ] = Path("."),
    verbose: Annotated[
        int,
        typer.Option(
            "--verbose",
            "-v",
            count=True,
            help="Repeatable. [bold]-v[/bold] names the components, nets and fields that changed; [bold]-vv[/bold] adds the per-pin detail.",
        ),
    ] = 0,
    jobs: Annotated[
        int,
        typer.Option(
            "--jobs",
            "-j",
            help="How many kicad-cli exports to run at once. Use 1 to run them one at a time.",
        ),
    ] = MAX_EXPORT_WORKERS,
    no_cache: Annotated[
        bool,
        typer.Option(
            "--no-cache",
            help="Re-export everything instead of reusing identical exports from previous runs.",
        ),
    ] = False,
    no_sparse: Annotated[
        bool,
        typer.Option(
            "--no-sparse",
            help="Check out the whole repository for each compared state instead of just the project directory.",
        ),
    ] = False,
    timings: Annotated[
        bool,
        typer.Option(
            "--timings",
            help="Print where the wall clock went, to stderr.",
        ),
    ] = False,
):
    """
    Summarizes differences between two KiCad project states in a structured and understandable way, filtering out noise from formatting, ordering, and tool-generated metadata. When the project has a PCB (.kicad_pcb) present in both states, a board-level summary (component count, board area, copper area, drill count) is included.

    Reports schematic (component) changes, netlist (connectivity) changes, and - when the project has a board file - [bold]placement[/bold] changes: components that were moved, rotated, or flipped to the other side of the board.

    Detail comes in three levels. By default it prints the comparison header and a summary block: one counter line per area, plus an [bold]! impact:[/bold] line collecting every impact tag found in the diff, most serious first - enough to decide whether a change is commit-ready. With [bold bright_green]-v[/bold bright_green] the detail sections follow, naming the components, nets and fields that changed - including the old and new value of every changed field, such as a sourcing part number. With [bold bright_green]-vv[/bold bright_green] those same sections are filled in with the per-pin detail: [bold]Net Structure Changes[/bold] narrates net splits, merges and pin moves so that every change is reported exactly once, and - when a board file is present - the [bold]Board[/bold] summary carries the per-stat deltas.

    [deep_sky_blue1]Remarks:[/deep_sky_blue1]
    When omitting the second reference commit, the comparison will be done between the first reference commit (default: HEAD) and the file in the working directory. There is deliberately no separate status command: plain [bold bright_green]kigit diff[/bold bright_green] is that view.
    """

    if timings:
        timing.enable()

    try:
        # Presence is enough here: starting kicad-cli just to learn that it exists
        # costs as much as a real export. check-health does the full probe.
        with timing.phase("verify"):
            result = verify_dependencies(probe_versions=False)

        if not result:
            raise typer.Exit(code=1)

        with timing.phase("locate"):
            project_files = find_project_files(search_directory, search_depth)

        if project_files is None:
            print_message(
                formatted_message=STATUS_MESSAGES[
                    "NO_PROJECT_FILE_FOUND_MESSAGE"
                ].format(search_directory=search_directory),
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

        board_file_path = project_files.get("PCB")

        cache = ExportCache.disabled() if no_cache else ExportCache.enabled_for()

        project_diff = process_project(
            c1_ref,
            c2_ref,
            schematics_file_path,
            board_file_path,
            search_depth,
            cache=cache,
            max_workers=jobs,
            sparse=not no_sparse,
        )

        with timing.phase("render"):
            header = build_diff_header(c1_ref, c2_ref)
            output = generate_project_output(
                project_diff, Detail.from_count(verbose), header=header
            )
        print_message(output, type="Override")

        timing.note(cache.describe())

    # error messages
    except typer.Exit as e:
        sys.exit(e.exit_code)
    except typer.BadParameter as e:
        logger.exception(e)
        print_message(e.message, type="Error")
        raise typer.Exit(code=1)
    except Exception as e:
        logger.exception(e)
        print_message(
            formatted_message=STATUS_MESSAGES["GENERAL_EXCEPTION_MESSAGE"].format(
                log_dir=LOG_DIR
            ),
            type="Error",
        )
        raise typer.Exit(code=1)
    # cleans temporal data.
    finally:
        cleanup_temp_data()
        report = timing.render()
        if report:
            typer.echo(report, err=True)


if __name__ == "__main__":
    app()
