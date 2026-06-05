# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import subprocess

import pytest

from kigit import health_checker


def _mock_subprocess(available):
    """Immitates a subprocess run."""

    def fake_run(cmd, **kwargs):
        tool = cmd[0]
        if available.get(tool, False):
            return subprocess.CompletedProcess(cmd, 0, stdout="version 1", stderr="")
        raise FileNotFoundError(tool)

    return fake_run


@pytest.fixture
def captured_messages(monkeypatch):
    """Capture print_message calls so nothing is printed during tests."""
    messages = []
    monkeypatch.setattr(
        health_checker,
        "print_message",
        lambda msg, type="Override": messages.append((msg, type)),
    )
    return messages


def test_check_git_true_when_present(monkeypatch):
    """Tests if the git check is true when git is installed."""
    monkeypatch.setattr(
        health_checker.subprocess, "run", _mock_subprocess({"git": True})
    )
    assert health_checker.check_git() is True


def test_check_git_false_when_absent(monkeypatch):
    """Tests if the git check is false when git is not installed."""
    monkeypatch.setattr(
        health_checker.subprocess, "run", _mock_subprocess({"git": False})
    )
    assert health_checker.check_git() is False


def test_check_git_false_on_nonzero_exit(monkeypatch):
    """Tests if the git check is marked as false if the return has a non zero exit."""
    def fake_run(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd)

    monkeypatch.setattr(health_checker.subprocess, "run", fake_run)
    assert health_checker.check_git() is False


def test_check_kicad_true_when_present(monkeypatch):
    """Tests if the KiCad cli check is true when the KiCad cli is installed."""
    monkeypatch.setattr(
        health_checker.subprocess, "run", _mock_subprocess({"kicad-cli": True})
    )
    assert health_checker.check_kicad() is True


def test_check_kicad_false_when_absent(monkeypatch):
    """Tests if the KiCad cli check is false when the KiCad cli is not installed."""
    monkeypatch.setattr(
        health_checker.subprocess, "run", _mock_subprocess({"kicad-cli": False})
    )
    assert health_checker.check_kicad() is False


def test_verify_dependencies_true_when_all_present(monkeypatch, captured_messages):
    """Tests if the dependency check is true when all dependencies are installed."""
    monkeypatch.setattr(
        health_checker.subprocess,
        "run",
        _mock_subprocess({"git": True, "kicad-cli": True}),
    )
    assert health_checker.verify_dependencies() is True


def test_verify_dependencies_false_when_git_missing(monkeypatch, captured_messages):
    """Tests if the dependency check is false when git is not installed."""
    monkeypatch.setattr(
        health_checker.subprocess,
        "run",
        _mock_subprocess({"git": False, "kicad-cli": True}),
    )
    assert health_checker.verify_dependencies() is False
    assert any(t == "Error" for _, t in captured_messages)


def test_verify_dependencies_false_when_kicad_missing(monkeypatch, captured_messages):
    """Tests if the dependency check is false when the KiCad cli is not installed."""
    monkeypatch.setattr(
        health_checker.subprocess,
        "run",
        _mock_subprocess({"git": True, "kicad-cli": False}),
    )
    assert health_checker.verify_dependencies() is False


def test_verify_dependencies_success_message_when_not_silent(
    monkeypatch, captured_messages
):
    """Tests if the dependency check success message is shown when not on silent."""
    monkeypatch.setattr(
        health_checker.subprocess,
        "run",
        _mock_subprocess({"git": True, "kicad-cli": True}),
    )
    health_checker.verify_dependencies(silent=False)
    assert any(t == "Success" for _, t in captured_messages)


def test_verify_dependencies_silent_by_default(monkeypatch, captured_messages):
    """Tests if the dependency check is silent by default."""
    monkeypatch.setattr(
        health_checker.subprocess,
        "run",
        _mock_subprocess({"git": True, "kicad-cli": True}),
    )
    health_checker.verify_dependencies()
    assert captured_messages == []
