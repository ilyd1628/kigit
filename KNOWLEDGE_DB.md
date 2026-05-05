## Basics (05.05.26, Ilya)

- KiCad v10 was released in March 2026, and can still be running on >=Ubuntu 22.04 LTS with Python 3.10.
We should use Python >=v3.10.

- We should use: [uv](https://docs.astral.sh/uv/guides/projects/) for python packaging, [pytest](https://docs.pytest.org/en/stable/getting-started.html), [Typer](https://typer.tiangolo.com/) for CLI tooling.

- There is a kicad-cli tool that comes preinstalled with the full kicad installation for all OS.
The command [`kigit-cli sch export netlist --format kicadxml <proj_name.kicad_sch>`](https://docs.kicad.org/10.0/en/cli/cli.html#schematic_export_netlist) can generate the XML file of the entire netlist. This can easily be parsed with the python std.

- `git worktree add --detached <temp_path> <ref>` for diffing on an arbitrary provided commit.
