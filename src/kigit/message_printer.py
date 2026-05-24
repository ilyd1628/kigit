from typing import Literal

import typer


def print_message(
    formatted_message: str, type: Literal["Error", "Success", "Warning", "Information"]
):
    if type == "Error":
        color = typer.colors.BRIGHT_RED
    elif type == "Warning":
        color = typer.colors.BRIGHT_YELLOW
    elif type == "Success":
        color = typer.colors.BRIGHT_GREEN
    elif type == "Information":
        color = typer.colors.BRIGHT_BLUE
    else:
        color = typer.colors.BRIGHT_RED

    typer.echo(typer.style(formatted_message, color), err=type == "Error")
