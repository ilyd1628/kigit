# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""Reuse of `kicad-cli` exports across runs, keyed by content.

Running `kigit diff` repeatedly while editing is the normal way to use it, and every
one of those runs re-exports the *committed* side from inputs that by definition have
not changed. Caching removes that work.

The cache is content-addressed, so it cannot go stale in the usual way: an entry is
found only if the exact bytes that produced it are the exact bytes being asked about
again. The key covers three things, and getting any of them wrong would serve a wrong
answer rather than merely a slow one:

* the **input content hash**, so different inputs never collide;
* the **export kind and its exact flags**, because `--format csv` and `--format
  gerber` are different answers to the same file;
* the **`kicad-cli` version**, because exports are not comparable across KiCad
  releases and an upgrade must invalidate everything cached before it.

Entries live under the repository's git directory. That keeps them invisible to `git
status` without needing a `.gitignore` entry, and it means deleting a clone deletes
its cache.

Discovering the KiCad version costs a `kicad-cli --version`, which is exactly the
startup cost this is trying to avoid, so it is itself memoised against the binary's
path, size and modification time. Upgrading KiCad changes all three, which re-probes;
nothing else does.
"""

import hashlib
import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from kigit.constants import CACHE_DIR_NAME, MAX_CACHE_ENTRIES
from kigit.health_checker import KICAD_CLI, kicad_cli_version

_VERSION_STAMP = "kicad-cli.json"


def cache_directory(root_path: Path = Path(".")) -> Path:
    """`<git dir>/kigit-cache`, or a path under the working directory if git is absent."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--git-common-dir"],
            cwd=Path(root_path).as_posix(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        git_dir = Path(result.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return Path(root_path) / f".{CACHE_DIR_NAME}"

    if not git_dir.is_absolute():
        git_dir = Path(root_path) / git_dir
    return git_dir / CACHE_DIR_NAME


def _binary_stamp() -> dict:
    """Identity of the installed `kicad-cli`: path, size, mtime."""
    location = shutil.which(KICAD_CLI)
    if location is None:
        return {}
    try:
        info = Path(location).stat()
    except OSError:
        return {}
    return {"path": location, "size": info.st_size, "mtime": int(info.st_mtime)}


def resolve_kicad_version(directory: Path) -> str:
    """The `kicad-cli` version, probing it at most once per install.

    Returns '' when the version cannot be determined, which the cache treats as "do
    not cache": an entry whose key cannot name the producing version is not safe to
    reuse later.
    """
    stamp = _binary_stamp()
    if not stamp:
        return ""

    stamp_file = directory / _VERSION_STAMP
    try:
        cached = json.loads(stamp_file.read_text(encoding="utf-8"))
        if all(cached.get(key) == value for key, value in stamp.items()):
            return cached.get("version", "")
    except (OSError, ValueError):
        pass

    version = kicad_cli_version()
    if not version:
        return ""

    try:
        directory.mkdir(parents=True, exist_ok=True)
        stamp_file.write_text(
            json.dumps({**stamp, "version": version}), encoding="utf-8"
        )
    except OSError:
        # An unwritable cache directory must slow kigit down, never break it.
        pass
    return version


@dataclass
class ExportCache:
    """Content-addressed store of `kicad-cli` output.

    A cache with no directory, or one that could not determine the KiCad version, is
    inert: every lookup misses and every store is a no-op. That is how `--no-cache`
    is implemented, and it means no call site needs to branch on whether caching is on.
    """

    directory: Path = None
    kicad_version: str = ""
    hits: int = 0
    misses: int = 0

    @classmethod
    def enabled_for(cls, root_path: Path = Path(".")) -> "ExportCache":
        directory = cache_directory(root_path)
        return cls(directory=directory, kicad_version=resolve_kicad_version(directory))

    @classmethod
    def disabled(cls) -> "ExportCache":
        return cls(directory=None, kicad_version="")

    @property
    def active(self) -> bool:
        return self.directory is not None and bool(self.kicad_version)

    def key(self, kind: str, flags, input_sha: str) -> str:
        digest = hashlib.sha256()
        for part in (self.kicad_version, kind, *flags, input_sha):
            digest.update(str(part).encode("utf-8"))
            digest.update(b"\0")
        return digest.hexdigest()

    def _entry(self, key: str) -> Path:
        return self.directory / f"{key}.export"

    def get(self, key: str):
        if not self.active or not key:
            return None
        try:
            content = self._entry(key).read_text(encoding="utf-8")
        except OSError:
            self.misses += 1
            return None
        self.hits += 1
        return content

    def put(self, key: str, content: str) -> None:
        if not self.active or not key:
            return
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            # Write beside the target and rename, so a run interrupted mid-write
            # cannot leave a truncated entry that a later run would trust.
            temporary = self._entry(key).with_suffix(".partial")
            temporary.write_text(content, encoding="utf-8")
            temporary.replace(self._entry(key))
        except OSError:
            return
        self._prune()

    def _prune(self) -> None:
        try:
            entries = sorted(
                self.directory.glob("*.export"), key=lambda p: p.stat().st_mtime
            )
        except OSError:
            return
        for stale in entries[:-MAX_CACHE_ENTRIES]:
            try:
                stale.unlink()
            except OSError:
                pass

    def describe(self) -> str:
        if not self.active:
            return "export cache: off"
        return f"export cache: {self.hits} hit(s), {self.misses} miss(es)"


def clear(root_path: Path = Path(".")) -> int:
    """Delete every cached export. Returns how many entries were removed."""
    directory = cache_directory(root_path)
    if not directory.is_dir():
        return 0
    removed = 0
    for entry in directory.glob("*.export"):
        try:
            entry.unlink()
            removed += 1
        except OSError:
            pass
    return removed
