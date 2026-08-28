# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import shutil
import subprocess

from kigit.constants import STATUS_MESSAGES
from kigit.message_printer import print_message

KICAD_CLI = "kicad-cli"
GIT = "git"


def _tool_present(tool: str) -> bool:
    """Whether `tool` is on PATH, without starting it."""
    return shutil.which(tool) is not None


def _tool_runs(tool: str) -> bool:
    """Whether `tool --version` actually succeeds."""
    try:
        subprocess.run(
            [tool, "--version"],
            capture_output=True,
            check=True,
            text=True,
            encoding="utf-8",
        )
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return False

    return True


def check_git() -> bool:
    """Checks if git is installed on the device."""
    return _tool_runs(GIT)


def check_kicad() -> bool:
    """Checks if the KiCad command line tool is installed on the device."""
    return _tool_runs(KICAD_CLI)


def verify_dependencies(silent: bool = True, probe_versions: bool = True) -> bool:
    """Verifies if all dependencies(KiCad cli, git) are existing.

    `probe_versions=False` checks PATH instead of starting each tool. `kicad-cli` is
    slow to start - it loads a large part of KiCad before printing anything - and
    `kigit diff` was paying that cost once per run purely to learn that the binary
    exists. If it is present but broken, the export fails moments later with a message
    that names the actual problem, so nothing is lost by not asking twice.

    `check-health` keeps the full probe: there, actually running the tool *is* the
    question being asked.
    """
    probe = _tool_runs if probe_versions else _tool_present

    has_git = probe(GIT)
    has_kicad = probe(KICAD_CLI)
    has_errors = False

    if not has_git:
        print_message(STATUS_MESSAGES["GIT_NOT_FOUND_MESSAGE"], type="Error")
        has_errors = True

    if not has_kicad:
        print_message(STATUS_MESSAGES["KICAD_NOT_FOUND_MESSAGE"], type="Error")
        has_errors = True

    if not silent and not has_errors:
        print_message("All dependencies OK. Ready to use kigit.", type="Success")

    return not has_errors


def kicad_cli_version() -> str:
    """The version string `kicad-cli` reports, or '' when it cannot be determined.

    Part of the export cache key: exports are not comparable across KiCad versions, so
    an upgrade must invalidate everything cached before it.
    """
    try:
        result = subprocess.run(
            [KICAD_CLI, "--version"],
            capture_output=True,
            check=True,
            text=True,
            encoding="utf-8",
        )
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return ""

    return result.stdout.strip()
