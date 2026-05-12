# AutoIntern-1

# How to call

Arguments (subject to change):
1- `function`: can be `diff` or `status` <u>(not yet implemented)</u>
2- `c1_ref` <u>(optional) (default: HEAD)</u>: Reference commit to be used for comparison with the file in the working directory.
3- `c2_ref` <u>(optional) (not yet used)</u>: Reference commit to be used for comparison with the first reference commit.
4- `search_depth` <u>(optional) (default: 2)</u>: Depth of lookup when automatically trying to locate the schematics file.
5- `search_directory` <u>(optional) (default: Current directory)</u>: When specified, it'll be used to look up the schematics file.

## Example Call

`python src/kigit/cli.py diff HEAD None 2 "tests/fixtures/"`