# Changelog

All notable changes to `kigit` are documented here.

From 1.0 this project follows [semantic versioning](https://semver.org/). The
command-line interface and the meaning of the output are the public contract: 1.x
releases may add to them, but anything that changes what an existing invocation does
waits for 2.0. The Python modules are internal and carry no such promise.

## [1.0.0]

> Packagers: `uv.lock` pins the project's own version, so run `uv lock` after taking
> this release to bring it in step with `pyproject.toml`.

First stable release. Everything below shipped in the 0.0.8 development series and is
listed here in full, because 0.0.8 was never released on its own.

The `--verbose` change under **Changed** is the last interface break; it is what 1.0
is drawing a line under.

### Changed

- **`--verbose` now selects a middle level of detail rather than the deepest one.**
  The flag is repeatable: `-v` names the components, nets and fields that changed,
  along with each changed field's old and new value; `-vv` is the per-pin output that
  `--verbose` used to produce. If you have `kigit diff --verbose` in a script and want
  the pin-level detail, change it to `kigit diff -vv`.
- The default output now ends with a one-line pointer to `-v`. Previously nothing in
  the output mentioned that a detail view existed.
- A component that was deleted and recreated is only reported as **renamed** when it
  is also wired identically — same nets, same pins. It previously needed only the same
  value, footprint, library, symbol and sheet, which reported an unrelated deletion
  and addition as one rename. Re-annotation of an existing symbol (unchanged KiCad
  UUID) is unaffected. See `docs/adr/001-rename-gating.md`.
- Temporary worktrees are named by resolved commit id instead of by the ref string.
  Nothing depends on the old names; they were removed at the end of every run.

### Added

- `-vv` for the per-pin detail level.
- `--jobs` / `-j` to cap how many `kicad-cli` exports run at once (default 4, `-j 1`
  for one at a time).
- `--no-cache` to bypass the export cache, and `kigit cache clear` to empty it.
- `--no-sparse` to check out the whole repository rather than just the project
  directory.
- `--timings` to print where the wall clock went, including which exports were skipped
  and why.
- `rewired` impact tag, on a re-annotated component that also changed nets. The rename
  is still reported; the tag says it was not only a rename.
- A warning when more than one KiCad project is found, naming the one that was used.
- `scripts/bench.py`, for comparing two builds on the machine that matters.

### Fixed

- **Exports are no longer skipped or duplicated incorrectly.** Every `kicad-cli`
  invocation now writes to its own file. Both sides of a diff previously wrote to the
  same path and only worked because each was read back before the next overwrote it.
- `--search-directory` and `--search-depth` are applied consistently to both compared
  states. The checked-out side used to search for the project again from its own root,
  so a project the working tree found could be missed there, failing with
  *"Project files weren't found in the detached work tree!"*.
- `--search-directory` combined with a shallow `--search-depth`, and running `kigit`
  from inside the project directory, both work. Paths are resolved relative to the
  repository root rather than the shell's working directory.
- Checking whether a path is in the repository no longer asks git to list every
  tracked file underneath it.
- A `.kigit_temp` directory left behind by an interrupted run is no longer a candidate
  when looking for the project. Which copy won depended on filesystem ordering.
- Ignored directories are matched by name at any depth, not only at the top level.
- Project discovery is deterministic: two equally valid candidates always resolve the
  same way.
- Failing to remove a worktree reports git's actual error instead of `None`, and no
  longer leaks git's raw output to the terminal. Cleanup can no longer raise and mask
  the failure it was cleaning up after.
- Cleanup removes worktrees git actually has registered, so it also tidies up after a
  run that was killed.
- Two components exchanging reference designators in one commit no longer collapse
  onto the same designator in auto-generated net names.
- Running `kigit` outside a git repository now says so, instead of reporting
  *"Commit HEAD doesn't exist in this repository"* and sending you after the wrong
  problem.
- A change to a custom field is classified by what the field means. `LCSC`, `MPN` and
  distributor part numbers are `sourcing-change`; `metadata-change` is now documented
  as the fallback for fields `kigit` does not recognise. (No behaviour change; the
  README previously did not say this, so `metadata-change` was a reasonable thing to
  go looking for and the wrong thing to find.)

### Performance

A run that previously started `kicad-cli` up to seven times now starts it only for
exports whose inputs actually differ, runs those concurrently, and reuses identical
results from earlier runs.

- Comparing two states whose project directory is byte-identical starts `kicad-cli`
  zero times.
- A schematic-only edit skips four board exports; a board-only edit skips two netlist
  exports.
- `kigit diff` no longer runs `kicad-cli --version` to check that `kicad-cli` exists.
  `kigit check-health` still does.
- Each side's netlist export is parsed once instead of twice.
- Project discovery walks the tree once rather than once per file type.

### Development

- End-to-end integration tests run the real CLI against a real git repository with a
  stubbed `kicad-cli`; `pytest -m integration`.
- Golden files for all three detail levels, regenerated with
  `python -m tests.regenerate_output_goldens`.
- `ruff` is configured with its default rule set, and the codebase passes it.
  Import sorting is deliberately left off; it flags around two dozen files, and is a
  follow-up of its own (`ruff check --select I --fix`). **`uv.lock` needs regenerating
  with `uv lock` before `uv run ruff check` will work.**
- Hypothesis profiles: `--hypothesis-profile=dev` for a fast inner loop, `ci` for a
  thorough run.

## [0.0.7]

First public preview. Schematic components, netlist, board placement and a board-level
statistics summary.
