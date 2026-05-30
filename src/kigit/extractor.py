# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import subprocess
import shutil
from pathlib import Path
from kigit.constants import NETLIST_TEMP_DIR

KICAD_CLI = "kicad-cli"


class KicadCliError(RuntimeError):
    """Raised when kicad-cli is missing or doesn't return zero."""


def ensure_kicad_available() -> None:
    """Verify `kicad-cli` is on PATH."""

    if shutil.which(KICAD_CLI) is None:
        raise KicadCliError(
            f"{KICAD_CLI} is not found on PATH."
            "Make sure kicad-cli is installed and is on PATH."
        )


def export_netlist(sch_path: Path) -> str:
    """Runs `kicad-cli sch export netlist --format kicadxml` and returns the unparsed xml as str."""

    ensure_kicad_available()

    if not sch_path.is_file():
        raise FileNotFoundError(sch_path)

    ouput_path = Path(NETLIST_TEMP_DIR) / "netlist.xml"

    out = subprocess.run(
        [
            "kicad-cli",
            "sch",
            "export",
            "netlist",
            "--format",
            "kicadxml",
            "--output",
            ouput_path,
            str(sch_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        errors="replace",
    ).stdout

    if not out:
        file = open(ouput_path)
        return file.read()
    else:
        raise KicadCliError("Got an invalid response when calling kicad-cli")
