# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""A stand-in for `kicad-cli` that serves fixtures and records every invocation.

Installed onto `PATH` by the `fake_kicad_cli` fixture. Two jobs:

* **Serve deterministic exports.** The `.kicad_sch` / `.kicad_pcb` files in the test
  repository contain nothing but a *stem*, e.g. `base`. The stub reads that stem and
  copies `$KIGIT_FAKE_FIXTURES/<stem>.<kind>` to whatever `--output` asked for. A test
  therefore controls exactly what each side of a diff sees by choosing which stem to
  commit, with no KiCad installed anywhere.
* **Record the call log.** Every invocation appends one tab-separated line to
  `$KIGIT_FAKE_LOG`. That turns "did we skip this export?" into a plain assertion,
  which is the only way to test the export-skipping and caching behaviour from the
  outside.

Configuration, all through the environment so the shim stays a one-liner:

| Variable | Meaning |
| --- | --- |
| `KIGIT_FAKE_FIXTURES` | directory holding `<stem>.<kind>` artefacts |
| `KIGIT_FAKE_LOG` | file to append the call log to |
| `KIGIT_FAKE_VERSION` | version string reported by `--version` (default `10.0.1`) |
| `KIGIT_FAKE_FAIL` | when set, every export exits non-zero with this message |
"""

import os
import sys
from pathlib import Path

#: Maps a `kicad-cli` sub-command path to the fixture suffix it produces.
_KINDS = {
    ("sch", "export", "netlist"): "netlist.xml",
    ("pcb", "export", "pos"): "pos.csv",
    ("pcb", "export", "stats"): "stats.json",
}


def _log(argv: list) -> None:
    log_path = os.environ.get("KIGIT_FAKE_LOG")
    if not log_path:
        return
    # Append-mode on a text file is atomic enough for single lines on both POSIX
    # and Windows, which matters because the exports may run concurrently.
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write("\t".join(argv) + "\n")


def _option(argv: list, name: str):
    """Value of `--name X`, or None."""
    if name not in argv:
        return None
    index = argv.index(name)
    return argv[index + 1] if index + 1 < len(argv) else None


def _kind(argv: list):
    for path, suffix in _KINDS.items():
        if all(word in argv for word in path):
            return suffix
    return None


def main(argv: list) -> int:
    _log(argv)

    if "--version" in argv:
        print(os.environ.get("KIGIT_FAKE_VERSION", "10.0.1"))
        return 0

    failure = os.environ.get("KIGIT_FAKE_FAIL")
    if failure:
        sys.stderr.write(failure + "\n")
        return 1

    suffix = _kind(argv)
    if suffix is None:
        sys.stderr.write(f"fake kicad-cli: unsupported command {argv}\n")
        return 2

    output = _option(argv, "--output")
    if output is None:
        sys.stderr.write("fake kicad-cli: no --output given\n")
        return 2

    # The input file is the only positional left once the options are stripped; the
    # real CLI takes it last, and so does every call site in kigit.
    source = Path(argv[-1])
    if not source.is_file():
        sys.stderr.write(f"fake kicad-cli: no such input file: {source}\n")
        return 1

    stem = source.read_text(encoding="utf-8").strip().splitlines()[0].strip()
    fixture = Path(os.environ["KIGIT_FAKE_FIXTURES"]) / f"{stem}.{suffix}"
    if not fixture.is_file():
        sys.stderr.write(f"fake kicad-cli: no fixture for '{stem}.{suffix}'\n")
        return 1

    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(fixture.read_text(encoding="utf-8"), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
