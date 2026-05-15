# AutoIntern-1

This project is still a work in progress. Please report any bugs or major problems.

# Building the tool locally

1. First, clone the git repo.
2. In the git repo, run `uv build`.
3. In the /dist folder, find the .whl file. Run the command `uv tool install <file.whl>` to install. It will be globally installed on your system until you decide to remove it with `uv tool uninstall kigit`.

# How to call

To run the tool simply call:
`kigit diff` or `kigit status`

## Arguments (subject to change):

- `function`: can be `diff` or `status` (status is only for diffing the current working state against HEAD)
- `c1_ref` <u>(optional) (default: HEAD)</u>: Reference the commit to be used for comparison with the working directory.
- `c2_ref` <u>(optional) (default: None)</u>: Reference the commit to be used for comparison with the first reference commit.
- `search_depth` <u>(optional) (default: 2)</u>: Depth of lookup when automatically trying to locate the schematics file.
- `search_directory` <u>(optional) (default: Current directory)</u>: When specified, it'll be used to look up the schematics file.

## Further options:

- `--verbose` or `-v` <u>(optional) (default: False)</u>: Gives the possibility to see more information.
