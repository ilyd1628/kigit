#!/usr/bin/env python3
# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""Measure `kigit diff` against a throwaway repository built from the test fixtures.

    python scripts/bench.py                      # default scenarios, 5 runs each
    python scripts/bench.py -n 10                # more repetitions
    python scripts/bench.py --repo /path/to/hw   # your own project instead

Purpose is comparison, not absolute numbers. Run it before and after a change, on the
machine that actually hurts. `kicad-cli` startup dominates and is several times more
expensive on Windows than on Linux, which can reorder what is worth optimising, so a
Linux-only measurement is not a result.

Requires a real `kicad-cli` when pointed at a real project. Against the built-in
fixture repository it uses the same stub the integration tests use, which measures
everything *except* KiCad - useful for seeing git and parsing costs in isolation.
"""

import argparse
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tests"))

#: name -> arguments. Each is a question somebody actually asks.
SCENARIOS = {
    "unchanged": ["diff", "-c1", "HEAD", "-c2", "HEAD"],
    "schematic-only": ["diff", "-c1", "HEAD~1", "-c2", "HEAD"],
    "working-tree": ["diff"],
    "verbose": ["diff", "-c1", "HEAD~1", "-c2", "HEAD", "-vv"],
    "no-cache": ["diff", "-c1", "HEAD~1", "-c2", "HEAD", "--no-cache"],
    "serial": ["diff", "-c1", "HEAD~1", "-c2", "HEAD", "--no-cache", "-j", "1"],
}


def _build_fixture_repo(directory: Path) -> Path:
    """A two-commit repository with a nested KiCad project, plus the stub kicad-cli."""
    from integration.conftest import ARTEFACTS  # noqa: E402

    root = directory / "repo"
    (root / "hw" / "board").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for key, value in (("user.email", "b@e.com"), ("user.name", "bench")):
        subprocess.run(["git", "config", key, value], cwd=root, check=True)

    fixtures = directory / "fixtures"
    fixtures.mkdir()
    for stem, artefacts in ARTEFACTS.items():
        for suffix, content in artefacts.items():
            (fixtures / f"{stem}.{suffix}").write_text(content, encoding="utf-8")

    bin_dir = directory / "bin"
    bin_dir.mkdir()
    stub_module = REPO_ROOT / "tests" / "integration" / "fake_kicad_cli.py"
    stub = bin_dir / "kicad-cli"
    stub.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{stub_module}" "$@"\n')
    stub.chmod(0o755)

    (root / ".gitignore").write_text("kigit-log/\n.kigit_temp/\n", encoding="utf-8")
    (root / "hw" / "board" / "proj.kicad_pro").write_text("{}\n", encoding="utf-8")
    # Bulk, so the difference a sparse checkout makes is visible at all.
    for index in range(500):
        (root / f"src{index}.py").write_text("x" * 4000, encoding="utf-8")

    for sch, pcb, message in (("base", "base", "base"), ("edited", "base", "edit")):
        (root / "hw" / "board" / "proj.kicad_sch").write_text(sch + "\n", encoding="utf-8")
        (root / "hw" / "board" / "proj.kicad_pcb").write_text(pcb + "\n", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", message], cwd=root, check=True)

    os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ["PATH"]
    os.environ["KIGIT_FAKE_FIXTURES"] = str(fixtures)
    return root


def _time_once(root: Path, args: list) -> float:
    started = time.perf_counter()
    subprocess.run(
        [sys.executable, "-m", "kigit.cli", *args],
        cwd=root,
        capture_output=True,
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
    )
    return time.perf_counter() - started


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-n", type=int, default=5, help="runs per scenario")
    parser.add_argument("--repo", type=Path, help="measure a real project instead")
    parser.add_argument("--scenario", action="append", help="run only these")
    arguments = parser.parse_args()

    scenarios = {
        name: args
        for name, args in SCENARIOS.items()
        if not arguments.scenario or name in arguments.scenario
    }

    with tempfile.TemporaryDirectory() as directory:
        root = arguments.repo or _build_fixture_repo(Path(directory))
        if arguments.repo is None:
            print(f"fixture repository at {root} (kicad-cli is stubbed)\n")

        print(f"{'scenario':<16} {'median':>10} {'p90':>10} {'min':>10}")
        print("-" * 50)
        for name, args in scenarios.items():
            _time_once(root, args)  # warm caches; not measured
            samples = sorted(_time_once(root, args) for _ in range(arguments.n))
            index = min(len(samples) - 1, int(0.9 * len(samples)))
            print(
                f"{name:<16} "
                f"{statistics.median(samples) * 1000:>8.1f}ms "
                f"{samples[index] * 1000:>8.1f}ms "
                f"{samples[0] * 1000:>8.1f}ms"
            )

    print("\nPer-phase detail for one run: kigit diff --timings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
