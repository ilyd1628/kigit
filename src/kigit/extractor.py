import subprocess
import shutil
from pathlib import Path
from kigit.constants import NETLIST_TEMP_DIR

KICAD_CLI = "kicad-cli"


class KicadCliError(RuntimeError):
    """Raised when kicad-cli is missing or doesn't return zero."""


def export_netlist(sch_path: Path) -> str:
    """Runs `kicad-cli sch export netlist --format kicadxml` and returns the unparsed xml as str."""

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
