# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from kigit.constants import LOG_DIR, LOGGER_KEY, LOG_FILE_NAME
from pathlib import Path

import logging


def get_logger():
    """returns the logger."""
    return logging.getLogger(LOGGER_KEY)


def ensure_log_path_exists():
    """looks if the given path is existing."""
    path = Path(".") / LOG_DIR

    if not path.exists():
        path.mkdir(exist_ok=True)


def configure_logger():
    """Sets the configuration of the logger with the path."""
    ensure_log_path_exists()
    logger = get_logger()

    # Remove all present handlers to avoid duplicate logging messages
    logger.handlers.clear()

    path = Path(".") / LOG_DIR / LOG_FILE_NAME
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(
        logging.Formatter(
            "\n[%(levelname)s]\nDate: %(asctime)s\nFile: (%(filename)s)\nLine: %(lineno)d\nFunction: %(funcName)s\nLog Message: %(message)s\n"
        )
    )
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
