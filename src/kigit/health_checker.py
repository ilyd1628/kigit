import subprocess
from kigit.constants import STATUS_MESSAGES
from kigit.message_printer import print_message


def check_git() -> bool:
    try:
        subprocess.run(
            ["git", "--version"],
            capture_output=True,
            check=True,
            text=True,
            encoding="utf-8",
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False

    return True


def check_kicad() -> bool:
    try:
        subprocess.run(
            ["kicad-cli", "--version"],
            capture_output=True,
            check=True,
            text=True,
            encoding="utf-8",
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False

    return True


def verify_dependencies(silent: bool = True) -> bool:
    has_git = check_git()
    has_kicad = check_kicad()
    has_errors = False

    if not has_git:
        print_message(STATUS_MESSAGES["GIT_NOT_FOUND_MESSAGE"], type="Error")
        has_errors = True

    if not has_kicad:
        print_message(STATUS_MESSAGES["KICAD_NOT_FOUND_MESSAGE"], type="Error")
        has_errors = True

    if silent == False and has_errors == False:
        print_message("All dependencies OK. Ready to use kigit.", type="Success")

    return not has_errors
