# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

SCHEMATICS_FILE_EXTENSION = ".kicad_sch"
PROJECT_FILE_EXTENSION = ".kicad_pro"
PCB_FILE_EXTENSION = ".kicad_pcb"
# Directory names never descended into when looking for a project. kigit's own
# temporary directories are on the list because a run that was killed leaves a
# checkout of the project behind, and finding *that* copy instead of the real one
# is a bug whose symptom is a diff that inexplicably reports nothing.
IGNORED_LOOKUP_PATHS = frozenset(
    {
        ".git",
        ".history",
        "kigit-log",
        ".kigit_temp",
        ".kigit_netlist_temp",
        ".kigit_stats_temp",
    }
)
NETLIST_TEMP_DIR = ".kigit_netlist_temp"
STATS_TEMP_DIR = ".kigit_stats_temp"
SUBDIR_FOR_DIFFS = ".kigit_temp"
# git learned sparse-checkout in 2.25; below that kigit checks out the whole tree.
MIN_GIT_VERSION_FOR_SPARSE = (2, 25)
# Where cached kicad-cli exports live, relative to the repository's git directory.
CACHE_DIR_NAME = "kigit-cache"
# Cached exports kept before the oldest are pruned.
MAX_CACHE_ENTRIES = 50
# Default cap on concurrent kicad-cli invocations.
MAX_EXPORT_WORKERS = 4
POSITION_DELTA_MM = 0.01
ROTATION_DELTA_DEG = 0.01
MAX_CLUSTER_NETS_FOR_NARRATIVE = 6
LOGGER_KEY = "c_logger"
LOG_DIR = "kigit-log"
LOG_FILE_NAME = "kigit.log"

STATUS_MESSAGES = {
    "NO_PROJECT_FILE_FOUND_MESSAGE": "No KiCad project has been found with the current parameters. Try adjusting the search depth if the file is nested.\nRoot path used: '{search_directory}'",
    "NO_SCHEMATICS_FILE_FOUND_MESSAGE": "No schematics file (.kicad_sch) has been found with the current parameters. Try adjusting the search depth if the file is nested.\nRoot path used: '{search_directory}'",
    "NO_BOARD_FILE_FOUND_MESSAGE": "No board file (.kicad_pcb) has been found with the current parameters. Try adjusting the search depth if the file is nested.\nRoot path used: '{search_directory}'",
    "GENERAL_EXCEPTION_MESSAGE": "App has exited with an exception. See the '{log_dir}' folder for app logs.",
    "NOT_A_REPOSITORY_MESSAGE": "This directory isn't inside a Git repository. kigit compares committed states, so run it from within your project's repository.",
    "GIT_NOT_FOUND_MESSAGE": "Couldn't find Git on your system. Git is required for this tool to work.",
    "KICAD_NOT_FOUND_MESSAGE": "Couldn't find KiCad on your system. KiCad is required for this tool to work.",
    "MULTIPLE_PROJECTS_MESSAGE": "Found more than one KiCad project; using '{chosen}'.\nAlso found: {others}\nUse --search-directory to pick a different one.",
    "NO_CHANGES_TO_SHOW_MESSAGE": "No semantically meaningful changes to show.\n\n (Hint: only added, removed, changed and renamed items are shown (i.e. code changes are discarded.))",
}

IGNORED_COMPONENT_PROPERTIES = frozenset(
    {
        "Sheetname",
        "Sheetfile",
        "ki_keywords",
        "ki_fp_filters",
        "ki_description",
        "ki_locked",
        "Reference",
        "Value",
        "Footprint",
        "Datasheet",
        "Description",
    }
)
