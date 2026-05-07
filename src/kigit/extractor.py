import subprocess
import shutil
from pathlib import Path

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

    result = subprocess.run(
        [KICAD_CLI, "sch", "export", "netlist", "--format", "kicadxml", str(sch_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        errors="replace",
    ).stdout

    if not result:
        raise KicadCliError(f"{KICAD_CLI} did not produce any output.")
    else:
        return result
