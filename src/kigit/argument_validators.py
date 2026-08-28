# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import shutil

import typer
from typer import Context
from pathlib import Path
from kigit.constants import STATUS_MESSAGES
from kigit.git_operations import (
    commit_exists_in_repo,
    in_repository,
    path_exists_in_repo,
)


def commit_ref_callback(ctx: Context, value: str):
    if ctx.resilient_parsing:
        return

    if shutil.which("git") is None:
        return value

    # The first ref is validated on every run, so this is where "you are not in a
    # repository" is cheapest to notice and least confusing to report.
    if not in_repository():
        raise typer.BadParameter(STATUS_MESSAGES["NOT_A_REPOSITORY_MESSAGE"])

    if not commit_exists_in_repo(value):
        raise typer.BadParameter(f"Commit {value} doesn't exist in this repository.")

    return value


def commit_2_ref_callback(ctx: Context, value: str):
    if ctx.resilient_parsing:
        return

    if shutil.which("git") is None:
        return value

    if value and not commit_exists_in_repo(value):
        raise typer.BadParameter(f"Commit {value} doesn't exist in this repository.")

    return value


def search_directory_callback(ctx: Context, value: Path):
    if ctx.resilient_parsing:
        return

    if shutil.which("git") is None:
        return value

    if not path_exists_in_repo(value):
        raise typer.BadParameter(f"Path {value} doesn't exist in this repository.")

    return value


def search_depth_callback(ctx: Context, value: int):
    if ctx.resilient_parsing:
        return

    if value < 0:
        raise typer.BadParameter(f"The value {value} is invalid as a search depth.")

    return value
