# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import re

from hypothesis import given
from strategies import component_tuples, netlists

from kigit.board_parser import Measurement
from kigit.constants import STATUS_MESSAGES
from kigit.diff import (
    BoardStatsDiff,
    NetlistDiff,
    NetRename,
    ProjectDiff,
    SchematicDiff,
    StatDelta,
    diff_components,
    diff_netlists,
)
from kigit.output_generator import (
    generate_board_stats_output,
    generate_output,
    generate_project_output,
    generate_schematic_output,
)
from kigit.schematics_parser import Net, Node

_re_ANSI = re.compile(r"\x1b\[[0-9;]*m")

EMPTY_DIFF = NetlistDiff(
    added=frozenset(), removed=frozenset(), changed=frozenset(), renamed=frozenset()
)


def _strip_ansi(text):
    return _re_ANSI.sub("", text)


def _net(name, *pins):
    """A Net named `name` connecting the given (ref, pin) pairs."""
    nodes = tuple(
        Node(ref=p[0], pin=p[1], pin_function=None, pintype="passive") for p in pins
    )
    return Net(code="1", name=name, net_class="Default", nodes=nodes)


def _diff(
    renamed=frozenset(), added=frozenset(), removed=frozenset(), changed=frozenset()
):
    return NetlistDiff(added=added, removed=removed, changed=changed, renamed=renamed)


def test_brief_output_for_empty_diff():
    assert (
        generate_output(EMPTY_DIFF, verbose=False)
        == STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def test_verbose_output_for_empty_diff():
    assert (
        generate_output(EMPTY_DIFF, verbose=True)
        == STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


@given(netlists(), netlists())
def test_generate_output_is_total(old, new):
    # For any diff, both outputs return a string and never raise
    result = diff_netlists(old, new)
    assert isinstance(generate_output(result, verbose=False), str)
    assert isinstance(generate_output(result, verbose=True), str)


def test_brief_output_counts_added_nets():
    n1 = Net(code="1", name="GND", net_class="Default", nodes=())
    n2 = Net(code="2", name="VCC", net_class="Default", nodes=())
    diff = NetlistDiff(
        added=frozenset({n1, n2}),
        removed=frozenset(),
        changed=frozenset(),
        renamed=frozenset(),
    )
    assert "2 net(s) added" in _strip_ansi(generate_output(diff, verbose=False))


@given(netlists(), netlists())
def test_brief_counts_match_diff_sizes(old, new):
    diff = diff_netlists(old, new)
    out = _strip_ansi(generate_output(diff, verbose=False))
    if diff.added:
        assert f"{len(diff.added)} net(s) added" in out
    if diff.removed:
        assert f"{len(diff.removed)} net(s) removed" in out
    if diff.changed:
        assert f"{len(diff.changed)} net(s) changed" in out


def test_renamed_section_empty_is_blank():
    """No renames produces an empty string (so no section is emitted)."""
    from kigit.output_generator import generate_renamed_section

    assert generate_renamed_section(frozenset()) == ""


def test_renamed_section_shows_old_to_new():
    """A rename is rendered as 'OLD' -> 'NEW' under a Renamed Nets header."""
    from kigit.output_generator import generate_renamed_section

    renamed = frozenset(
        {NetRename(old=_net("GND", ("R1", "1")), new=_net("GROUND", ("R1", "1")))}
    )
    out = _strip_ansi(generate_renamed_section(renamed))
    assert "Renamed Nets:" in out
    assert "'GND' -> 'GROUND'" in out


def test_renamed_section_lists_every_rename():
    """Multiple renames are all listed."""
    from kigit.output_generator import generate_renamed_section

    renamed = frozenset(
        {
            NetRename(old=_net("A", ("R1", "1")), new=_net("A2", ("R1", "1"))),
            NetRename(old=_net("B", ("R2", "2")), new=_net("B2", ("R2", "2"))),
        }
    )
    out = _strip_ansi(generate_renamed_section(renamed))
    assert "'A' -> 'A2'" in out
    assert "'B' -> 'B2'" in out


def test_verbose_output_includes_renamed_section():
    """Verbose output surfaces renames with the old -> new mapping."""
    renamed = frozenset(
        {NetRename(old=_net("OLD", ("R1", "1")), new=_net("NEW", ("R1", "1")))}
    )
    out = _strip_ansi(generate_output(_diff(renamed=renamed), verbose=True))
    assert "Renamed Nets:" in out
    assert "'OLD' -> 'NEW'" in out


def test_brief_output_counts_renamed_nets():
    """Brief output reports the number of renamed nets."""
    renamed = frozenset(
        {
            NetRename(old=_net("A", ("R1", "1")), new=_net("A2", ("R1", "1"))),
            NetRename(old=_net("B", ("R2", "2")), new=_net("B2", ("R2", "2"))),
        }
    )
    out = _strip_ansi(generate_output(_diff(renamed=renamed), verbose=False))
    assert "2 net(s) renamed" in out


def test_renamed_only_diff_is_not_no_changes():
    """A diff containing only renames must not report 'no changes' -- renames
    are real changes and must register in both output modes."""
    renamed = frozenset(
        {NetRename(old=_net("OLD", ("R1", "1")), new=_net("NEW", ("R1", "1")))}
    )
    diff = _diff(renamed=renamed)
    assert (
        generate_output(diff, verbose=True)
        != STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )
    assert (
        generate_output(diff, verbose=False)
        != STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def test_renamed_section_coexists_with_other_sections():
    """The renamed section appears alongside added/removed without clobbering them."""
    diff = _diff(
        renamed=frozenset(
            {NetRename(old=_net("X", ("R1", "1")), new=_net("Y", ("R1", "1")))}
        ),
        added=frozenset({_net("NEWNET", ("R5", "5"))}),
    )
    out = _strip_ansi(generate_output(diff, verbose=True))
    assert "Added Nets:" in out
    assert "Renamed Nets:" in out
    assert "'X' -> 'Y'" in out


@given(component_tuples, component_tuples)
def test_generate_schematic_output_is_total(old, new):
    diff = diff_components(old, new)
    assert isinstance(generate_schematic_output(diff, verbose=False), str)
    assert isinstance(generate_schematic_output(diff, verbose=True), str)


@given(netlists(), netlists(), component_tuples, component_tuples)
def test_generate_project_output_is_total(old_nets, new_nets, old_comps, new_comps):
    project = ProjectDiff(
        netlist=diff_netlists(old_nets, new_nets),
        schematic=diff_components(old_comps, new_comps),
        board_stats=None,
    )
    assert isinstance(generate_project_output(project, verbose=False), str)
    assert isinstance(generate_project_output(project, verbose=True), str)


EMPTY_SCHEMATIC_DIFF = SchematicDiff(added=(), removed=(), changed=())


def test_generate_board_stats_output_identical_boards_shows_no_changes():
    """Given identical boards, the message matches the shared 'no changes' message."""
    diff = BoardStatsDiff(
        stats=(StatDelta(label="components", old=42, new=42),)
    )
    assert (
        generate_board_stats_output(diff, verbose=False)
        == STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )
    assert (
        generate_board_stats_output(diff, verbose=True)
        != STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def test_generate_board_stats_output_brief_suppresses_unchanged_fields():
    """Brief mode only shows fields that actually changed."""
    diff = BoardStatsDiff(
        stats=(
            StatDelta(label="components", old=42, new=45),
            StatDelta(label="drill holes", old=10, new=10),
        )
    )
    out = _strip_ansi(generate_board_stats_output(diff, verbose=False))
    assert "components: 42 → 45 (+3)" in out
    assert "drill holes" not in out


def test_generate_board_stats_output_verbose_shows_all_fields():
    """Verbose mode shows unchanged fields too, alongside changed ones."""
    diff = BoardStatsDiff(
        stats=(
            StatDelta(label="components", old=42, new=45),
            StatDelta(label="drill holes", old=10, new=10),
        )
    )
    out = _strip_ansi(generate_board_stats_output(diff, verbose=True))
    assert "components: 42 → 45 (+3)" in out
    assert "drill holes: 10" in out


def test_generate_board_stats_output_non_numeric_delta_never_crashes():
    """A StatDelta holding non-numeric, non-Measurement values falls back to a plain
    'old → new' line instead of raising when the delta can't be computed."""
    diff = BoardStatsDiff(
        stats=(StatDelta(label="weird field", old="foo", new="bar"),)
    )
    out = _strip_ansi(generate_board_stats_output(diff, verbose=False))
    assert "weird field: foo → bar" in out
    assert "(" not in out


def test_generate_board_stats_output_formats_measurement_deltas():
    """A Measurement delta shows old, new and the numeric change with its unit."""
    diff = BoardStatsDiff(
        stats=(
            StatDelta(
                label="board area",
                old=Measurement(value=1200.0, unit="mm2"),
                new=Measurement(value=1180.0, unit="mm2"),
            ),
        )
    )
    out = _strip_ansi(generate_board_stats_output(diff, verbose=False))
    assert "board area: 1200.0 mm2 → 1180.0 mm2 (-20 mm2)" in out


def test_generate_project_output_includes_board_section_when_changed():
    """The combined project output surfaces board-level changes as their own section."""
    project = ProjectDiff(
        netlist=EMPTY_DIFF,
        schematic=EMPTY_SCHEMATIC_DIFF,
        board_stats=BoardStatsDiff(
            stats=(StatDelta(label="components", old=42, new=45),)
        ),
    )
    out = _strip_ansi(generate_project_output(project, verbose=False))
    assert "Board:" in out
    assert "components: 42 → 45 (+3)" in out


def test_generate_project_output_no_changes_when_board_also_unchanged():
    """If nothing changed anywhere - including the board - the shared message is shown."""
    project = ProjectDiff(
        netlist=EMPTY_DIFF,
        schematic=EMPTY_SCHEMATIC_DIFF,
        board_stats=BoardStatsDiff(
            stats=(StatDelta(label="components", old=42, new=42),)
        ),
    )
    assert (
        generate_project_output(project, verbose=False)
        == STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def test_generate_project_output_missing_board_stats_is_handled_gracefully():
    """Projects without a PCB file (board_stats=None) never crash the combined output."""
    project = ProjectDiff(
        netlist=EMPTY_DIFF, schematic=EMPTY_SCHEMATIC_DIFF, board_stats=None
    )
    assert (
        generate_project_output(project, verbose=False)
        == STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )
