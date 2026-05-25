NETLIST_TEMP_DIR = ".kigit_netlist_temp"
SUBDIR_FOR_DIFFS = ".kigit_temp"
REF_SCH_FILENAME = "schematic.kicad_sch"
LOGGER_KEY = "c_logger"
LOG_DIR = "log"
LOG_FILE_NAME = "kigit.log"


# Status Messages
STATUS_MESSAGES = {
    "NO_SCHEMATICS_FILE_FOUND_MESSAGE": "No schematics file (.kicad_sch) has been found with the current parameters."
    + "Try adjusting the search depth if the file is nested.\n"
    + "Path used: '{search_directory}'",
    "GENERAL_EXCEPTION_MESSAGE": "App has exited with an exception. See the '{log_dir}' folder for app logs.",
}
