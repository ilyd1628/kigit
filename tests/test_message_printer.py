# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import typer

from kigit import message_printer


def _capture(monkeypatch):
    """Monkeypatch the typer.style and typer.echo and return a dict recording fg color and err flag"""
    rec = {}
    monkeypatch.setattr(
        message_printer.typer,
        "style",
        lambda msg, fg=None, **kw: rec.update(fg=fg) or msg,
    )
    monkeypatch.setattr(
        message_printer.typer,
        "echo",
        lambda msg, err=False: rec.update(echoed=msg, err=err),
    )
    return rec


def test_error_uses_bright_red(monkeypatch):
    """Tests if error messages have the color bright red."""
    rec = _capture(monkeypatch)
    message_printer.print_message("boom", type="Error")
    assert rec["fg"] == typer.colors.BRIGHT_RED
    assert rec["err"] is True


def test_success_uses_bright_green(monkeypatch):
    """Tests if success messages have the color bright green."""
    rec = _capture(monkeypatch)
    message_printer.print_message("pow", type="Success")
    assert rec["fg"] == typer.colors.BRIGHT_GREEN
    assert rec["err"] is False


def test_warning_uses_bright_yellow(monkeypatch):
    """Tests if warning messages have the color bright yellow."""
    rec = _capture(monkeypatch)
    message_printer.print_message("rrrratatatata", type="Warning")
    assert rec["fg"] == typer.colors.BRIGHT_YELLOW
    assert rec["err"] is False


def test_information_uses_bright_blue(monkeypatch):
    """Tests if information messages have the color bright blue."""
    rec = _capture(monkeypatch)
    message_printer.print_message("fyi", type="Information")
    assert rec["fg"] == typer.colors.BRIGHT_BLUE


def test_override_forces_no_colour_and_stdout(monkeypatch):
    """Assert that override keeps whatever colors the message already carries"""
    rec = {}

    def fake_style(msg, **kw):
        rec["style_kwargs"] = kw
        return msg

    def fake_echo(msg):
        rec["echoed"] = msg

    monkeypatch.setattr(message_printer.typer, "style", fake_style)
    monkeypatch.setattr(message_printer.typer, "echo", fake_echo)
    message_printer.print_message("plain", type="Override")
    assert rec["style_kwargs"] == {}
    assert rec["echoed"] == "plain"
