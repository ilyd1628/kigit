# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from typing import Literal

import typer


def print_message(
    formatted_message: str,
    type: Literal[
        "Error", "Success", "Warning", "Information", "Override"
    ] = "Override",
):
    """Sets color of printed messages, with Error(bright red), Warning(bright yellow), Success(bright green), Information(bright blue) and Override(custom)."""
    if type == "Error":
        color = typer.colors.BRIGHT_RED
    elif type == "Warning":
        color = typer.colors.BRIGHT_YELLOW
    elif type == "Success":
        color = typer.colors.BRIGHT_GREEN
    elif type == "Information":
        color = typer.colors.BRIGHT_BLUE
    else:
        color = typer.colors.WHITE

    if type == "Override":
        # Use the colors that are specified in the message
        typer.echo(typer.style(formatted_message))
    else:
        typer.echo(typer.style(formatted_message, color), err=type == "Error")
