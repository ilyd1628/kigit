# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""Running `kicad-cli` exports: one job description, three kinds, run concurrently.

0.0.7 had three near-identical functions, each writing to one fixed path. Both sides
of a diff therefore shared `.kigit_netlist_temp/netlist.xml`, and it only worked
because each export was read back into memory before the next overwrote it. That is a
latent bug on its own and a hard blocker for running exports concurrently, which is
the single largest win available: the exports are independent, `kicad-cli` startup
dominates their cost, and `subprocess.run` releases the GIL while it waits, so
threads are the right tool.

Describing an export as data rather than as a function also gives the cache and the
timing report something to name, and gives an error message something to point at.
"""

import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from kigit import timing
from kigit.constants import MAX_EXPORT_WORKERS, NETLIST_TEMP_DIR, STATS_TEMP_DIR
from kigit.export_cache import ExportCache

KICAD_CLI = "kicad-cli"

#: kind -> (sub-command, flags, output suffix, temp directory).
#: The flags are part of the cache key, so they live in one place rather than being
#: spelled out at each call site: a flag changed here changes the key automatically.
_EXPORTS = {
    "netlist": (
        ("sch", "export", "netlist"),
        ("--format", "kicadxml"),
        "xml",
        NETLIST_TEMP_DIR,
    ),
    # CSV is the only cleanly parseable position format kicad-cli offers; the
    # alternatives are fixed-width ascii and machine-oriented gerber.
    "pos": (
        ("pcb", "export", "pos"),
        ("--format", "csv", "--units", "mm"),
        "csv",
        NETLIST_TEMP_DIR,
    ),
    "stats": (
        ("pcb", "export", "stats"),
        ("--format", "json", "--units", "mm"),
        "json",
        STATS_TEMP_DIR,
    ),
}


@dataclass(frozen=True)
class ExportJob:
    """One `kicad-cli` invocation.

    `label` distinguishes the two sides ('netlist:c1'), and is used for the output
    filename, the timing entry and any error message, so all three agree.

    `input_sha` is the content hash of the source file; when it is known the result
    can be cached against it. When it is not, the job simply runs.
    """

    kind: str
    source: Path
    label: str
    input_sha: str = ""

    @property
    def flags(self) -> tuple:
        return _EXPORTS[self.kind][1]

    def output_path(self) -> Path:
        _, _, suffix, directory = _EXPORTS[self.kind]
        safe_label = self.label.replace(":", "-")
        return Path(directory) / f"{self.kind}-{safe_label}.{suffix}"

    def command(self) -> list:
        subcommand, flags, _, _ = _EXPORTS[self.kind]
        return [
            KICAD_CLI,
            *subcommand,
            *flags,
            "--output",
            str(self.output_path()),
            self.source.as_posix(),
        ]


def _run_one(job: ExportJob, cache: ExportCache) -> str:
    if not job.source.is_file():
        raise FileNotFoundError(job.source)

    key = cache.key(job.kind, job.flags, job.input_sha) if job.input_sha else ""
    cached = cache.get(key)
    if cached is not None:
        timing.note(f"{job.label}: served from cache")
        return cached

    output_path = job.output_path()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with timing.phase(f"export:{job.label}"):
        try:
            subprocess.run(
                job.command(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
        except subprocess.CalledProcessError as e:
            raise RuntimeError(
                f"Got an invalid response when calling kicad-cli for {job.label}:"
                f"\n Error:\n {e.stderr}"
            )

    content = output_path.read_text(encoding="utf-8")
    cache.put(key, content)
    return content


def run_exports(jobs, cache: ExportCache = None, max_workers: int = None) -> dict:
    """Run every job and return `{label: exported text}`.

    Concurrency is capped by the number of jobs, by `max_workers`, and by
    MAX_EXPORT_WORKERS. `max_workers=1` runs them one at a time on the calling
    thread, which is both the escape hatch for a KiCad that dislikes being run
    twice at once and the shape the tests use when they want a deterministic order.
    """
    jobs = list(jobs)
    if cache is None:
        cache = ExportCache.disabled()
    if not jobs:
        return {}

    limit = MAX_EXPORT_WORKERS if max_workers is None else max_workers
    workers = max(1, min(limit, len(jobs)))

    if workers == 1:
        return {job.label: _run_one(job, cache) for job in jobs}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_run_one, job, cache): job for job in jobs}
        results = {}
        # Collect every result before re-raising, so one failure does not leave the
        # other exports orphaned mid-flight, and so the error reported is the first
        # in job order rather than whichever thread happened to finish first.
        failures = []
        for future, job in futures.items():
            try:
                results[job.label] = future.result()
            except Exception as error:  # re-raised below, in job order
                failures.append((job, error))

    if failures:
        raise failures[0][1]
    return results


def _single(kind: str, source: Path) -> str:
    job = ExportJob(kind=kind, source=Path(source), label=kind)
    return _run_one(job, ExportCache.disabled())


def export_netlist(sch_path: Path) -> str:
    """Runs `kicad-cli sch export netlist --format kicadxml` and returns the unparsed xml as str."""
    return _single("netlist", sch_path)


def export_pcb_stats(pcb_path: Path) -> str:
    """Runs `kicad-cli pcb export stats --format json` and returns the unparsed json as str."""
    return _single("stats", pcb_path)


def export_pcb_pos(pcb_path: Path) -> str:
    """Runs `kicad-cli pcb export pos --format csv --units mm` and returns the CSV as str."""
    return _single("pos", pcb_path)
