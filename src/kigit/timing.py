# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""Where the wall clock went, for `kigit diff --timings`.

`kigit` spends nearly all of its time waiting on other people's processes, and which
process dominates depends on the machine: `kicad-cli` startup is far more expensive on
Windows than on Linux, and `git worktree add` scales with the size of the repository
rather than the size of the schematic. Optimising without measuring on the machine
that actually hurts is guesswork, so the measurement ships with the tool instead of
living in a benchmark script somebody has to find.

The collector is a module-level singleton. That is a deliberate trade: threading a
timing object through every layer would put an argument nobody reads into a dozen
signatures, and `kigit` is a single-shot command-line process, so there is exactly one
run to measure. It is disabled by default and records nothing until `enable()` is
called, and it is safe to call from the export threads.
"""

import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field


@dataclass
class Phase:
    """One measured span of work."""

    name: str
    seconds: float


@dataclass
class Timings:
    """Phase durations and free-form notes for one run."""

    enabled: bool = False
    phases: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def enable(self) -> None:
        self.enabled = True

    def reset(self) -> None:
        with self._lock:
            self.enabled = False
            self.phases = []
            self.notes = []

    @contextmanager
    def phase(self, name: str):
        """Time a span of work. A no-op, other than the yield, when disabled."""
        if not self.enabled:
            yield
            return
        started = time.perf_counter()
        try:
            yield
        finally:
            elapsed = time.perf_counter() - started
            with self._lock:
                self.phases.append(Phase(name=name, seconds=elapsed))

    def note(self, text: str) -> None:
        """Record something that is not a duration, e.g. how many exports were skipped."""
        if not self.enabled:
            return
        with self._lock:
            self.notes.append(text)

    def render(self) -> str:
        """A report in the order things happened, with the widest name column that fits."""
        if not self.phases and not self.notes:
            return ""

        lines = ["timings (wall clock):"]
        total_label = "(sum of phases)"
        if self.phases:
            width = max(max(len(p.name) for p in self.phases), len(total_label))
            for phase in self.phases:
                lines.append(f"  {phase.name.ljust(width)}  {phase.seconds * 1000:9.1f} ms")
            # Phases can overlap when exports run concurrently, so this is the sum of
            # the work done, not the elapsed time of the run. Labelled accordingly.
            total = sum(p.seconds for p in self.phases)
            lines.append(f"  {total_label.ljust(width)}  {total * 1000:9.1f} ms")
        lines.extend(f"  {note}" for note in self.notes)
        return "\n".join(lines)


#: The collector for the current run.
TIMINGS = Timings()


def enable() -> None:
    TIMINGS.enable()


def reset() -> None:
    TIMINGS.reset()


def phase(name: str):
    return TIMINGS.phase(name)


def note(text: str) -> None:
    TIMINGS.note(text)


def render() -> str:
    return TIMINGS.render()
