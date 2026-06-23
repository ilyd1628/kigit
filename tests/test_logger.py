# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""
*Very light* tests for for kigit.logger.
Testing that the logger name, that the log directory is created on demand, and that
configure_logger runs without error and produces the log directory.
"""

import logging

import pytest

from kigit import logger
from kigit.constants import LOG_DIR, LOGGER_KEY


@pytest.fixture(autouse=True)
def _reset_logging():
    """
    Makes sure to close and detach every handler after each test in this module.
    configure_logger attaches a FileHandler (via basicConfig) to the root logger and leaves it open, which locks the file on Windows, which blocks pytest from cleaning up tmp_path.
    """
    yield
    for lg in (logging.getLogger(LOGGER_KEY), logging.getLogger()):
        for handler in lg.handlers[:]:
            handler.close()
            lg.removeHandler(handler)


def test_get_logger_uses_the_configured_key():
    """Tests if the logger uses the configurated key."""
    assert logger.get_logger().name == LOGGER_KEY
    assert logger.get_logger() is logger.get_logger()


def test_ensure_log_path_creates_directory(tmp_path, monkeypatch):
    """Tests if the log path creates a directory."""
    monkeypatch.chdir(tmp_path)
    logger.ensure_log_path_exists()
    assert (tmp_path / LOG_DIR).is_dir()


def test_ensure_calling_log_with_existing_directory_does_not_raise(
    tmp_path, monkeypatch
):
    """Tests if a log call with an existing directory does not raise an error."""
    monkeypatch.chdir(tmp_path)
    logger.ensure_log_path_exists()
    logger.ensure_log_path_exists()
    assert (tmp_path / LOG_DIR).is_dir()


def test_configure_logger_creates_log_dir_and_clears_handlers(tmp_path, monkeypatch):
    """Tests if configurating the logger creates a log directory and clears the handlers."""
    monkeypatch.chdir(tmp_path)
    logger.get_logger().addHandler(logging.NullHandler())
    logger.configure_logger()
    handlers = logger.get_logger().handlers
    assert (tmp_path / LOG_DIR).is_dir()
    assert len(handlers) == 1
    assert isinstance(handlers[0], logging.FileHandler)
