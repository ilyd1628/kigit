## Basics (05.05.26, Ilya)

- KiCad v10 was released in March 2026, and can still be running on >=Ubuntu 22.04 LTS with Python 3.10.
We should use Python >=v3.10.

- We should use: [uv](https://docs.astral.sh/uv/guides/projects/) for python packaging, [pytest](https://docs.pytest.org/en/stable/getting-started.html), [Typer](https://typer.tiangolo.com/) for CLI tooling.

- There is a kicad-cli tool that comes preinstalled with the full kicad installation for all OS.
The command [`kicad-cli sch export netlist --format kicadxml <proj_name.kicad_sch>`](https://docs.kicad.org/10.0/en/cli/cli.html#schematic_export_netlist) can generate the XML file of the entire netlist. This can easily be parsed with the python std.

- `git worktree add --detached <temp_path> <ref>` for diffing on an arbitrary provided commit.

## BUGS BUGS BUGS (23.06.26)

There are still 2 latent bugs that can bite us in the ass later:

1. `get_reference_file` always writes to one constant path (`.kigit_temp/schematic.kicad_sch`) no matter which ref it's given.
In a diff with 2 commits it's called twice and it only works because process_sch_file fully runs c1 before it extracts c2.

2. Hierarchical sheets & net classes: kicad‑cli auto‑resolving children only works from files on disk.
It reads the child .kicad_sch files (and the .kicad_pro, where net classes live) relative to the mother file's directory.
With `git show <ref>:<mother>.kicad_sch` we right now only the mother file into `.kigit_temp/` and the children and the PRO aren't there,
so on then kicad‑cli has nothing to resolve and net classes fall back to Default.
