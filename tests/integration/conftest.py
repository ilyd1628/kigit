# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""Fixtures for end-to-end runs of the real CLI against a real git repository.

Everything below the `kicad-cli` boundary is real: real `git worktree`, real file
discovery, real temp-directory lifecycle, real output rendering. Only KiCad itself is
faked, because its exports are deterministic functions of the input file and because
requiring a KiCad install would mean these tests never run in CI.

That boundary is deliberately drawn where 0.0.7's bugs lived. The unit suite mocks the
subprocess layer away entirely, which is exactly why defects in worktree cleanup,
shared temp paths and project discovery survived to release.
"""

import json
import logging
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

import kigit.cli as cli
from kigit.constants import LOGGER_KEY

# --- exported artefacts ----------------------------------------------------------
#
# Two schematic states of a small regulator, differing by exactly the edits the lead
# developer cares about: R4's value, and R104's LCSC part number.

_NETLIST_BASE = """<?xml version="1.0" encoding="UTF-8"?>
<export version="E">
  <components>
    <comp ref="U1">
      <value>LT1762</value>
      <footprint>Package_SO:MSOP-8</footprint>
      <libsource lib="Regulator_Linear" part="LT1762"/>
      <sheetpath names="/" tstamps="/"/>
      <tstamps>uuid-u1</tstamps>
    </comp>
    <comp ref="R4">
      <value>10k</value>
      <footprint>Resistor_SMD:R_0402</footprint>
      <libsource lib="Device" part="R"/>
      <sheetpath names="/" tstamps="/"/>
      <tstamps>uuid-r4</tstamps>
    </comp>
    <comp ref="R104">
      <value>100k</value>
      <footprint>Resistor_SMD:R_0402</footprint>
      <libsource lib="Device" part="R"/>
      <property name="LCSC" value="C25744"/>
      <sheetpath names="/" tstamps="/"/>
      <tstamps>uuid-r104</tstamps>
    </comp>
  </components>
  <nets>
    <net code="1" name="GND">
      <node ref="U1" pin="4" pintype="power_in"/>
      <node ref="R4" pin="1" pintype="passive"/>
      <node ref="R104" pin="1" pintype="passive"/>
    </net>
    <net code="2" name="+3V3">
      <node ref="U1" pin="1" pintype="power_out"/>
      <node ref="R4" pin="2" pintype="passive"/>
      <node ref="R104" pin="2" pintype="passive"/>
    </net>
  </nets>
</export>
"""

#: R4 retuned 10k -> 4k7, R104's LCSC part number changed. Wiring untouched.
_NETLIST_EDITED = _NETLIST_BASE.replace(
    "<value>10k</value>", "<value>4k7</value>"
).replace('value="C25744"', 'value="C999999"')

#: The lead's rename report, as data: R4 deleted, R9 created on different nets.
_NETLIST_MOVED_PART = (
    _NETLIST_BASE.replace('<comp ref="R4">', '<comp ref="R9">')
    .replace("<tstamps>uuid-r4</tstamps>", "<tstamps>uuid-r9</tstamps>")
    .replace('<node ref="R4" pin="1" pintype="passive"/>', "")
    .replace(
        '<node ref="R4" pin="2" pintype="passive"/>',
        '<node ref="R9" pin="2" pintype="passive"/>',
    )
)

_POS_BASE = 'Ref,Val,Package,PosX,PosY,Rot,Side\n"U1","LT1762","MSOP-8",10.0,20.0,0.0,top\n'
_POS_MOVED = 'Ref,Val,Package,PosX,PosY,Rot,Side\n"U1","LT1762","MSOP-8",13.5,20.0,0.0,top\n'

_STATS_BASE = json.dumps({"components": {"total": {"total": 3}}, "board": {"area": "1200.0 mm2"}})
_STATS_MOVED = json.dumps({"components": {"total": {"total": 4}}, "board": {"area": "1200.0 mm2"}})

#: stem -> {suffix: content}. Committing a stem into a .kicad_sch / .kicad_pcb file
#: is how a test chooses what that side of the diff will export.
ARTEFACTS = {
    "base": {
        "netlist.xml": _NETLIST_BASE,
        "pos.csv": _POS_BASE,
        "stats.json": _STATS_BASE,
    },
    "edited": {
        "netlist.xml": _NETLIST_EDITED,
        "pos.csv": _POS_BASE,
        "stats.json": _STATS_BASE,
    },
    "moved-part": {
        "netlist.xml": _NETLIST_MOVED_PART,
        "pos.csv": _POS_BASE,
        "stats.json": _STATS_BASE,
    },
    "reworked": {
        "netlist.xml": _NETLIST_BASE,
        "pos.csv": _POS_MOVED,
        "stats.json": _STATS_MOVED,
    },
}


# --- the fake kicad-cli ----------------------------------------------------------


class FakeKicad:
    """Handle on the installed stub: where its fixtures live, and what it was asked."""

    def __init__(self, bin_dir: Path, fixtures: Path, log: Path):
        self.bin_dir = bin_dir
        self.fixtures = fixtures
        self.log = log

    def calls(self) -> list:
        """Every invocation so far, as a list of argv lists."""
        if not self.log.is_file():
            return []
        return [
            line.split("\t")
            for line in self.log.read_text(encoding="utf-8").splitlines()
            if line
        ]

    def exports(self) -> list:
        """Just the export invocations, ignoring `--version` probes."""
        return [call for call in self.calls() if "--version" not in call]

    def export_count(self, *words: str) -> int:
        """How many exports matched every one of `words`, e.g. ('sch', 'netlist')."""
        return sum(
            1 for call in self.exports() if all(word in call for word in words)
        )

    def version_probes(self) -> int:
        return sum(1 for call in self.calls() if "--version" in call)

    def reset(self) -> None:
        self.log.write_text("", encoding="utf-8")


@pytest.fixture
def fake_kicad_cli(tmp_path_factory, monkeypatch) -> FakeKicad:
    """Put a stub `kicad-cli` at the front of PATH and hand back its call log."""
    root = tmp_path_factory.mktemp("fake-kicad")
    bin_dir = root / "bin"
    fixtures = root / "fixtures"
    bin_dir.mkdir()
    fixtures.mkdir()

    for stem, artefacts in ARTEFACTS.items():
        for suffix, content in artefacts.items():
            (fixtures / f"{stem}.{suffix}").write_text(content, encoding="utf-8")

    stub = Path(__file__).with_name("fake_kicad_cli.py")

    # A POSIX shim and a Windows one, both delegating to the same module so the
    # behaviour cannot drift between platforms.
    posix = bin_dir / "kicad-cli"
    posix.write_text(
        f'#!/bin/sh\nexec "{sys.executable}" "{stub}" "$@"\n', encoding="utf-8"
    )
    posix.chmod(posix.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    (bin_dir / "kicad-cli.bat").write_text(
        f'@echo off\r\n"{sys.executable}" "{stub}" %*\r\n', encoding="utf-8"
    )

    log = root / "calls.log"
    log.write_text("", encoding="utf-8")

    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("KIGIT_FAKE_FIXTURES", str(fixtures))
    monkeypatch.setenv("KIGIT_FAKE_LOG", str(log))
    monkeypatch.delenv("KIGIT_FAKE_FAIL", raising=False)

    fake = FakeKicad(bin_dir, fixtures, log)
    assert shutil.which("kicad-cli"), "stub kicad-cli is not on PATH"
    return fake


# --- the test repository ---------------------------------------------------------


class Project:
    """A throwaway git repository containing one KiCad project."""

    #: Where the project lives inside the repo. Nested on purpose: a project at the
    #: repository root would not exercise the search-depth logic at all.
    SUBDIR = Path("hw/board")

    def __init__(self, root: Path):
        self.root = root

    def git(self, *args: str) -> str:
        """Run git inside the repository and return its stdout."""
        result = subprocess.run(
            ["git", *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return result.stdout

    def write(self, sch: str = None, pcb: str = None) -> None:
        """Point the schematic and/or board at a different artefact stem."""
        directory = self.root / self.SUBDIR
        if sch is not None:
            (directory / "proj.kicad_sch").write_text(sch + "\n", encoding="utf-8")
        if pcb is not None:
            (directory / "proj.kicad_pcb").write_text(pcb + "\n", encoding="utf-8")

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").strip()


@pytest.fixture
def project(tmp_path, monkeypatch) -> Project:
    """A git repo with a nested KiCad project, two commits deep.

    `HEAD~1` exports the `base` artefacts, `HEAD` exports `edited` ones (R4 retuned,
    R104's LCSC changed). The working tree matches HEAD, so `kigit diff` with no
    arguments reports nothing until a test writes to it.
    """
    root = tmp_path / "repo"
    (root / Project.SUBDIR).mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for key, value in (("user.email", "t@example.com"), ("user.name", "kigit test")):
        subprocess.run(["git", "config", key, value], cwd=root, check=True)

    (root / ".gitignore").write_text(
        "kigit-log/\n.kigit_temp/\n.kigit_netlist_temp/\n.kigit_stats_temp/\n",
        encoding="utf-8",
    )
    (root / Project.SUBDIR / "proj.kicad_pro").write_text("{}\n", encoding="utf-8")
    (root / "unrelated.py").write_text("# not a hardware file\n", encoding="utf-8")

    proj = Project(root)
    proj.write(sch="base", pcb="base")
    proj.commit("base")
    proj.write(sch="edited")
    proj.commit("retune R4, update LCSC")

    monkeypatch.chdir(root)
    return proj


@pytest.fixture(autouse=True)
def _release_log_handlers():
    """Close kigit's file handler after each test.

    `configure_logger` opens `kigit-log/kigit.log` in the current directory on every
    invocation. Leaving the handle open leaks descriptors across a session and blocks
    tmp-directory cleanup on Windows.
    """
    yield
    logger = logging.getLogger(LOGGER_KEY)
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)


@pytest.fixture
def run():
    """Invoke the real CLI in-process and return the click Result."""
    runner = CliRunner()

    def _run(*args: str):
        return runner.invoke(cli.app, list(args))

    return _run
