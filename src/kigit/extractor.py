# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import subprocess
from pathlib import Path

from kigit.constants import NETLIST_TEMP_DIR, STATS_TEMP_DIR

KICAD_CLI = "kicad-cli"


def export_netlist(sch_path: Path) -> str:
    """Runs `kicad-cli sch export netlist --format kicadxml` and returns the unparsed xml as str."""

    # if no schematic(sch) file is found it raises an error.
    if not sch_path.is_file():
        raise FileNotFoundError(sch_path)

    output_path = Path(NETLIST_TEMP_DIR) / "netlist.xml"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        # tries to output the xml of the sch file via KiCad cli.
        subprocess.run(
            [
                "kicad-cli",
                "sch",
                "export",
                "netlist",
                "--format",
                "kicadxml",
                "--output",
                output_path,
                sch_path.as_posix(),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        ).stdout

        with open(output_path, encoding="utf-8") as file:
            return file.read()
    # if something got returned which was not what called for.
    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            f"Got an invalid response when calling kicad-cli:\n Error:\n {e.stderr}"
        )


def export_pcb_stats(pcb_path: Path) -> str:
    """Runs `kicad-cli pcb export stats --format json` and returns the unparsed json as str."""

    # if no board(pcb) file is found it raises an error.
    if not pcb_path.is_file():
        raise FileNotFoundError(pcb_path)

    output_path = Path(STATS_TEMP_DIR) / "stats.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        # tries to output the stats json of the pcb file via KiCad cli.
        subprocess.run(
            [
                "kicad-cli",
                "pcb",
                "export",
                "stats",
                "--format",
                "json",
                "--units",
                "mm",
                "--output",
                output_path,
                pcb_path.as_posix(),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        ).stdout

        with open(output_path, encoding="utf-8") as file:
            return file.read()
    # if something got returned which was not what called for.
    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            f"Got an invalid response when calling kicad-cli:\n Error:\n {e.stderr}"
        )


def export_pcb_pos(pcb_path: Path) -> str:
    """Runs `kicad-cli pcb export pos --format csv --units mm` and returns the CSV as str.

    CSV is the only cleanly parseable position format kicad-cli offers (the alternatives are
    fixed-width ascii and machine-oriented gerber), so the placement diff parses CSV.
    """

    # if no board(pcb) file is found it raises an error.
    if not pcb_path.is_file():
        raise FileNotFoundError(pcb_path)

    output_path = Path(NETLIST_TEMP_DIR) / "pos.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        subprocess.run(
            [
                "kicad-cli",
                "pcb",
                "export",
                "pos",
                "--format",
                "csv",
                "--units",
                "mm",
                "--output",
                output_path,
                pcb_path.as_posix(),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        ).stdout

        with open(output_path, encoding="utf-8") as file:
            return file.read()
    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            f"Got an invalid response when calling kicad-cli:\n Error:\n {e.stderr}"
        )
