# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import re

from hypothesis import given
from strategies import component_tuples, connectivity_indexes, netlists

from kigit.board_parser import Measurement
from kigit.board_stats_diff import BoardStatsDiff, StatDelta
from kigit.constants import STATUS_MESSAGES
from kigit.output_generator import (
    Detail,
    _count,
    _format_node,
    generate_board_stats_output,
    generate_changed_section,
    generate_net_section,
    generate_output,
    generate_project_output,
    generate_schematic_output,
)
from kigit.project_diff import ProjectDiff
from kigit.schematics_diff import (
    NetDiff,
    NetlistDiff,
    NetRename,
    SchematicDiff,
    diff_components,
    diff_netlists,
)
from kigit.schematics_parser import ConnectivityIndex, Net, Node

from strategies import netlists, component_tuples, nodes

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
        generate_output(EMPTY_DIFF, Detail.SUMMARY)
        == STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def test_verbose_output_for_empty_diff():
    assert (
        generate_output(EMPTY_DIFF, Detail.FULL)
        == STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


@given(netlists(), netlists())
def test_generate_output_is_total(old, new):
    # For any diff, both outputs return a string and never raise
    result = diff_netlists(old, new)
    assert isinstance(generate_output(result, Detail.SUMMARY), str)
    assert isinstance(generate_output(result, Detail.FULL), str)


def test_brief_output_counts_added_nets():
    n1 = Net(code="1", name="GND", net_class="Default", nodes=())
    n2 = Net(code="2", name="VCC", net_class="Default", nodes=())
    diff = NetlistDiff(
        added=frozenset({n1, n2}),
        removed=frozenset(),
        changed=frozenset(),
        renamed=frozenset(),
    )
    assert "2 nets added" in _strip_ansi(generate_output(diff, Detail.SUMMARY))


@given(netlists(), netlists())
def test_brief_counts_match_diff_sizes(old, new):
    diff = diff_netlists(old, new)
    out = _strip_ansi(generate_output(diff, Detail.SUMMARY))
    if diff.added:
        assert f"{_count(len(diff.added), 'net')} added" in out
    if diff.removed:
        assert f"{_count(len(diff.removed), 'net')} removed" in out
    if diff.changed:
        assert f"{_count(len(diff.changed), 'net')} changed" in out


# --- canonical node formatting ------------------------------------------------


def test_format_node_with_function_and_type():
    """A pad with both fields renders '<ref> pin <pin> (<function>, <type>)'."""
    node = Node(ref="U1", pin="2", pin_function="ADJ_2", pintype="input")
    assert _format_node(node) == "U1 pin 2 (ADJ, input)"


def test_format_node_strips_kicad_pin_suffix():
    """KiCad's auto-numbered '_<pin>' suffix is stripped from the pin function."""
    node = Node(ref="U1", pin="5", pin_function="~{SHDN}_5", pintype="input")
    assert _format_node(node) == "U1 pin 5 (~{SHDN}, input)"


def test_format_node_without_function_has_no_filler_grammar():
    """The no-function case renders from present fields only (grammar regression
    guard: no 'no function' filler, no dangling 'and')."""
    node = Node(ref="R4", pin="2", pin_function=None, pintype="passive")
    assert _format_node(node) == "R4 pin 2 (passive)"


def test_format_node_without_function_and_type_is_bare():
    """With neither function nor type there is no empty parenthetical."""
    node = Node(ref="R4", pin="2", pin_function=None, pintype="")
    assert _format_node(node) == "R4 pin 2"


@given(nodes)
def test_format_node_never_emits_filler_or_dangling_connectives(node):
    """For any node the canonical format has no filler words or legacy phrasing."""
    text = _format_node(node)
    assert "no function" not in text
    assert " and " not in text
    assert "Element" not in text
    assert text.startswith(f"{node.ref} pin {node.pin}")


def test_added_net_and_changed_net_use_identical_node_format():
    """The same pad must read identically in every section of the output."""
    node = Node(ref="U2", pin="1", pin_function="GND_1", pintype="power_in")
    added_net = Net(code="1", name="GND", net_class="Default", nodes=(node,))
    added_out = _strip_ansi(generate_net_section(frozenset({added_net}), "added"))

    old = Net(code="1", name="X", net_class="Default", nodes=(node,))
    new = Net(code="1", name="X", net_class="Default", nodes=())
    changed_out = _strip_ansi(
        generate_changed_section(frozenset({NetDiff(old=old, new=new)}))
    )

    assert "+ U2 pin 1 (GND, power_in)" in added_out
    assert "- U2 pin 1 (GND, power_in)" in changed_out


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
    out = _strip_ansi(generate_output(_diff(renamed=renamed), Detail.FULL))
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
    out = _strip_ansi(generate_output(_diff(renamed=renamed), Detail.SUMMARY))
    assert "2 nets renamed" in out


def test_renamed_only_diff_is_not_no_changes():
    """A diff containing only renames must not report 'no changes' -- renames
    are real changes and must register in both output modes."""
    renamed = frozenset(
        {NetRename(old=_net("OLD", ("R1", "1")), new=_net("NEW", ("R1", "1")))}
    )
    diff = _diff(renamed=renamed)
    assert (
        generate_output(diff, Detail.FULL)
        != STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )
    assert (
        generate_output(diff, Detail.SUMMARY)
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
    out = _strip_ansi(generate_output(diff, Detail.FULL))
    assert "Added Nets:" in out
    assert "Renamed Nets:" in out
    assert "'X' -> 'Y'" in out


@given(component_tuples, component_tuples, connectivity_indexes(), connectivity_indexes())
def test_generate_schematic_output_is_total(old, new, old_conn, new_conn):
    diff = diff_components(old, new, old_conn, new_conn)
    assert isinstance(generate_schematic_output(diff, Detail.SUMMARY), str)
    assert isinstance(generate_schematic_output(diff, Detail.FULL), str)


@given(netlists(), netlists(), component_tuples, component_tuples)
def test_generate_project_output_is_total(old_nets, new_nets, old_comps, new_comps):
    project = ProjectDiff(
        netlist=diff_netlists(old_nets, new_nets),
        schematic=diff_components(
            old_comps,
            new_comps,
            ConnectivityIndex.from_netlist(old_nets),
            ConnectivityIndex.from_netlist(new_nets),
        ),
        board_stats=EMPTY_BOARD_STATS_DIFF,
    )
    assert isinstance(generate_project_output(project, Detail.SUMMARY), str)
    assert isinstance(generate_project_output(project, Detail.FULL), str)


EMPTY_SCHEMATIC_DIFF = SchematicDiff(added=(), removed=(), changed=())
EMPTY_BOARD_STATS_DIFF = BoardStatsDiff(stats=())


def test_generate_board_stats_output_identical_boards_shows_no_changes():
    """Given identical boards, the message matches the shared 'no changes' message."""
    diff = BoardStatsDiff(stats=(StatDelta(label="components", old=42, new=42),))
    assert (
        generate_board_stats_output(diff)
        == STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def test_generate_board_stats_output_suppresses_unchanged_fields():
    diff = BoardStatsDiff(
        stats=(
            StatDelta(label="components", old=42, new=45),
            StatDelta(label="drill holes", old=10, new=10),
        )
    )
    out = _strip_ansi(generate_board_stats_output(diff))
    assert "components: 42 → 45 (+3)" in out
    assert "drill holes" not in out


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
    out = _strip_ansi(generate_board_stats_output(diff))
    assert "board area: 1200.0 mm2 → 1180.0 mm2 (-20 mm2)" in out


def test_generate_project_output_includes_board_section_when_changed():
    """The verbose combined project output surfaces board-level changes as their own section."""
    project = ProjectDiff(
        netlist=EMPTY_DIFF,
        schematic=EMPTY_SCHEMATIC_DIFF,
        board_stats=BoardStatsDiff(
            stats=(StatDelta(label="components", old=42, new=45),)
        ),
    )
    out = _strip_ansi(generate_project_output(project, Detail.FULL))
    assert "Board:" in out
    assert "components: 42 → 45 (+3)" in out


def test_generate_project_output_brief_counts_board_stat_changes():
    """Brief mode (Detail.SUMMARY) shows just the grouped counter, like the other domains."""
    project = ProjectDiff(
        netlist=EMPTY_DIFF,
        schematic=EMPTY_SCHEMATIC_DIFF,
        board_stats=BoardStatsDiff(
            stats=(StatDelta(label="components", old=42, new=45),)
        ),
    )
    out = _strip_ansi(generate_project_output(project, Detail.SUMMARY))
    assert "~ 1 board stat changed" in out
    assert "Board:" not in out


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
        generate_project_output(project, Detail.SUMMARY)
        == STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


def test_generate_project_output_missing_board_stats_is_handled_gracefully():
    """Projects without a PCB file (board_stats=None) never crash the combined output."""
    project = ProjectDiff(
        netlist=EMPTY_DIFF,
        schematic=EMPTY_SCHEMATIC_DIFF,
        board_stats=EMPTY_BOARD_STATS_DIFF,
    )
    assert (
        generate_project_output(project, Detail.SUMMARY)
        == STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


# --- placement rendering ------------------------------------------------------

from kigit.schematics_diff import PlacementChange, PlacementDiff, diff_placements
from kigit.schematics_parser import Placement
from kigit.output_generator import generate_placement_output, generate_project_output
from kigit.constants import POSITION_DELTA_MM, ROTATION_DELTA_DEG

_EMPTY_NET = NetlistDiff(
    added=frozenset(), removed=frozenset(), changed=frozenset(), renamed=frozenset()
)
_EMPTY_SCH = SchematicDiff(added=(), removed=(), changed=())


def _pl(ref, **over):
    from dataclasses import replace

    base = Placement(ref=ref, val="10k", package="R_0603", x=0.0, y=0.0, rotation=0.0, side="top")
    return replace(base, **over)


def _placement_diff(old, new):
    return diff_placements(old, new, POSITION_DELTA_MM, ROTATION_DELTA_DEG)


def test_verbose_placement_output_shows_impact_and_delta():
    diff = _placement_diff((_pl("U1"),), (_pl("U1", x=2.0),))
    out = _strip_ansi(generate_placement_output(diff, Detail.FULL))
    assert "Placement Changes:" in out
    assert "U1" in out and "component-moved" in out
    assert "dist 2 mm" in out  # the delta is spelled out


def test_verbose_placement_output_shows_rotation_and_side():
    diff = _placement_diff(
        (_pl("C1", rotation=0.0), _pl("J1", side="top")),
        (_pl("C1", rotation=90.0), _pl("J1", side="bottom")),
    )
    out = _strip_ansi(generate_placement_output(diff, Detail.FULL))
    assert "0 deg → 90 deg" in out
    assert "top → bottom" in out


def test_brief_placement_output_counts_changes():
    diff = _placement_diff((_pl("U1"),), (_pl("U1", x=2.0),))
    out = _strip_ansi(generate_placement_output(diff, Detail.SUMMARY))
    assert out == "~ 1 placement changed"


def test_project_output_includes_placement_block():
    diff = _placement_diff((_pl("U1"),), (_pl("U1", side="bottom"),))
    project = ProjectDiff(netlist=_EMPTY_NET, schematic=_EMPTY_SCH, placement=diff)
    out = _strip_ansi(generate_project_output(project, Detail.FULL))
    assert "Placement Changes:" in out and "side-changed" in out


def test_project_output_empty_when_no_placement_and_no_other_changes():
    project = ProjectDiff(netlist=_EMPTY_NET, schematic=_EMPTY_SCH)
    assert generate_project_output(project, Detail.FULL) == STATUS_MESSAGES[
        "NO_CHANGES_TO_SHOW_MESSAGE"
    ]


# --- comparison header --------------------------------------------------------

from kigit.git_operations import DiffHeader, RefInfo
from kigit.output_generator import generate_header


def test_header_shows_base_arrow_target_with_metadata():
    """The header spells out base -> target with short SHAs and dates."""
    header = DiffHeader(
        old=RefInfo(label="HEAD", short_sha="c34c650", when="2026-07-12"),
        new=RefInfo(label="HEAD~5", short_sha="df28a37", when="2026-06-27"),
    )
    out = _strip_ansi(generate_header(header, Detail.FULL))
    assert (
        "Comparing 'HEAD' (c34c650, 2026-07-12) → 'HEAD~5' (df28a37, 2026-06-27)"
        in out
    )


def test_header_flags_reverse_chronological_comparison():
    """When the target predates the base the header says so explicitly."""
    header = DiffHeader(
        old=RefInfo(label="HEAD", short_sha="aaa1111"),
        new=RefInfo(label="HEAD~5", short_sha="bbb2222"),
        reverse_chronological=True,
    )
    out = _strip_ansi(generate_header(header, Detail.SUMMARY))
    assert "reverse-chronological" in out
    assert "'HEAD~5' is an ancestor of 'HEAD'" in out
    assert "newer → older" in out


def test_header_without_reverse_flag_has_no_note():
    header = DiffHeader(old=RefInfo(label="HEAD"), new=RefInfo(label="working tree"))
    out = _strip_ansi(generate_header(header, Detail.SUMMARY))
    assert "reverse-chronological" not in out


def test_header_for_working_tree_has_no_metadata_parenthetical():
    """The working tree has no SHA/date, so its label renders bare."""
    header = DiffHeader(
        old=RefInfo(label="HEAD", short_sha="aaa1111", when="2026-07-12"),
        new=RefInfo(label="working tree"),
    )
    out = _strip_ansi(generate_header(header, Detail.SUMMARY))
    assert "→ 'working tree'" in out
    assert "'working tree' (" not in out


def test_generate_header_none_is_blank():
    assert generate_header(None, Detail.FULL) == ""
    assert generate_header(None, Detail.SUMMARY) == ""


def test_project_output_prepends_header_even_without_changes():
    """The header tells the user what was compared, also when nothing changed."""
    header = DiffHeader(old=RefInfo(label="HEAD"), new=RefInfo(label="working tree"))
    project = ProjectDiff(netlist=_EMPTY_NET, schematic=_EMPTY_SCH)
    out = _strip_ansi(generate_project_output(project, Detail.FULL, header=header))
    assert out.startswith("Comparing 'HEAD' → 'working tree'")
    assert STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"] in out


def test_project_output_header_comes_before_sections():
    header = DiffHeader(old=RefInfo(label="A"), new=RefInfo(label="B"))
    diff = _placement_diff((_pl("U1"),), (_pl("U1", side="bottom"),))
    project = ProjectDiff(netlist=_EMPTY_NET, schematic=_EMPTY_SCH, placement=diff)
    out = _strip_ansi(generate_project_output(project, Detail.FULL, header=header))
    assert out.index("Comparing 'A' → 'B'") < out.index("Placement Changes:")


def test_project_output_without_header_is_unchanged():
    """Callers that pass no header get exactly the previous output."""
    project = ProjectDiff(netlist=_EMPTY_NET, schematic=_EMPTY_SCH)
    assert (
        generate_project_output(project, Detail.FULL)
        == STATUS_MESSAGES["NO_CHANGES_TO_SHOW_MESSAGE"]
    )


# --- net structure changes (flows) ---------------------------------------------

from kigit.schematics_diff import NetStructureChange, NodeFlow
from kigit.output_generator import generate_flow_section
from kigit.schematics_parser import Netlist


def _flow_node(ref, pin, pin_function=None, pintype="passive"):
    return Node(ref=ref, pin=pin, pin_function=pin_function, pintype=pintype)


def _flow_net(name, *nodes, code="1"):
    return Net(code=code, name=name, net_class="Default", nodes=tuple(nodes))


def _lt1762_split_diff():
    """The netlist diff of the regulator scenario; see `_lt1762_netlists`."""
    old, new = _lt1762_netlists()
    return diff_netlists(old, new, rename_map={"R42": "R14"})


def _lt1762_netlists():
    """Netlist-level replica of the real regulator scenario: '+3.3V' splits into
    'GND' and 'Net-(U1-ADJ)' while R42 is renamed to R14."""
    old = Netlist(
        nets=(
            _flow_net(
                "+3.3V",
                _flow_node("C1", "1"),
                _flow_node("R4", "2"),
                _flow_node("R42", "2"),
                _flow_node("U1", "1", "OUT_1", "power_out"),
                _flow_node("U1", "2", "ADJ_2", "input"),
                _flow_node("U1", "4", "GND_4", "power_in"),
                _flow_node("U1", "5", "~{SHDN}_5", "input"),
                _flow_node("U2", "1", "GND_1", "power_in"),
            ),
        )
    )
    new = Netlist(
        nets=(
            _flow_net("+3.3V", _flow_node("C1", "1"), _flow_node("U1", "1", "OUT_1", "power_out")),
            _flow_net(
                "GND",
                _flow_node("U1", "4", "GND_4", "power_in"),
                _flow_node("U1", "5", "~{SHDN}_5", "input"),
                _flow_node("U2", "1", "GND_1", "power_in"),
                code="2",
            ),
            _flow_net(
                "Net-(U1-ADJ)",
                _flow_node("R14", "2"),
                _flow_node("R4", "2"),
                _flow_node("U1", "2", "ADJ_2", "input"),
                code="3",
            ),
        )
    )
    return old, new


def test_verbose_output_narrates_the_split_and_lists_each_pad_exactly_once():
    diff = _lt1762_split_diff()
    out = _strip_ansi(generate_output(diff, Detail.FULL))

    assert "Net Structure Changes:" in out
    assert (
        "Net split: '+3.3V' → 'GND' (3 pins, new), 'Net-(U1-ADJ)' (3 pins, new)"
        in out
    )
    assert "* impact: critical-net-involved, ground-net-involved" in out

    # Every moved pad is told exactly once - in the flow narrative.
    for pad in (
        "U1 pin 4 (GND, power_in)",
        "U1 pin 5 (~{SHDN}, input)",
        "U2 pin 1 (GND, power_in)",
        "R14 pin 2 (passive)",
        "R4 pin 2 (passive)",
        "U1 pin 2 (ADJ, input)",
    ):
        assert out.count(pad) == 1, pad

    # Both raw sections are fully explained by the narrative: the '(new)'
    # annotations replace the Added Nets entries and the '+3.3V' entry folds
    # entirely, so nothing is told twice, not even as a pointer.
    assert "Added Nets:" not in out
    assert "Changed Nets:" not in out
    assert "see 'Net Structure Changes'" not in out


def test_brief_output_counts_the_split():
    diff = _lt1762_split_diff()
    out = _strip_ansi(generate_output(diff, Detail.SUMMARY))
    assert "⇄ 1 net split" in out
    assert "+ 2 nets added" in out
    assert "~ 1 net changed" in out


def test_partial_suppression_keeps_unexplained_pads_visible():
    """A net that loses one flowing pad and one vanished pad still shows the
    vanished pad; only the explained change is folded into the pointer."""
    old = Netlist(
        nets=(
            _flow_net(
                "A", _flow_node("R1", "1"), _flow_node("R2", "1"), _flow_node("R3", "1")
            ),
        )
    )
    new = Netlist(
        nets=(
            _flow_net("A", _flow_node("R3", "1")),
            _flow_net("C", _flow_node("R1", "1"), code="2"),
        )
    )
    diff = diff_netlists(old, new)
    assert [s.kind for s in diff.flows] == ["move"]

    out = _strip_ansi(generate_output(diff, Detail.FULL))
    assert "Nodes moved: 'A' → 'C' (1 pin, new)" in out
    assert "Added Nets:" not in out  # 'C' is fully told by the move line
    assert "- R2 pin 1 (passive)" in out  # the unexplained removal stays visible
    assert "(1 node change explained under 'Net Structure Changes')" in out
    assert out.count("R1 pin 1 (passive)") == 1


def test_merge_summary_reads_sources_into_pivot():
    structure = NetStructureChange(
        kind="merge",
        pivot="GND",
        flows=(
            NodeFlow("AGND", "GND", (_flow_node("R1", "1"),)),
            NodeFlow("DGND", "GND", (_flow_node("R2", "1"), _flow_node("R3", "1"))),
        ),
        impact_tags=("critical-net-involved",),
    )
    out = _strip_ansi(generate_flow_section((structure,)))
    assert "Net merge: 'AGND' (1 pin), 'DGND' (2 pins) → 'GND'" in out
    assert "'AGND' → 'GND':" in out
    assert "• R1 pin 1 (passive)" in out


def test_generate_flow_section_empty_is_blank():
    assert generate_flow_section(()) == ""


# --- summary block and impact roll-up -------------------------------------------

from kigit.output_generator import _collect_impact_tags, generate_summary_block
from kigit.schematics_parser import Component


def _summary_component(ref, uuid, value):
    return Component(
        ref=ref, value=value, footprint="Resistor_SMD:R_0402", datasheet="",
        description="", lib="Device", part="R", sheet="/", uuid=uuid, properties=(),
    )


def _lt1762_project_diff():
    """Component value change + rename on top of the netlist split fixture.

    R42 -> R14 keeps its UUID, because KiCad re-annotation preserves the symbol
    instance. The split moves that pin from '+3.3V' onto 'Net-(U1-ADJ)', so this is
    the rename-and-rewire case: it stays one rename and carries a `rewired` tag.
    """
    old_nets, new_nets = _lt1762_netlists()
    schematic = diff_components(
        (_summary_component("R4", "u-r4", "R_Big"), _summary_component("R42", "u-r42", "32k")),
        (_summary_component("R4", "u-r4", "R_Small"), _summary_component("R14", "u-r42", "32k")),
        ConnectivityIndex.from_netlist(old_nets),
        ConnectivityIndex.from_netlist(new_nets),
    )
    return ProjectDiff(netlist=_lt1762_split_diff(), schematic=schematic)


def test_renamed_component_section_flags_a_rewired_rename():
    """The caveat rides on the same line as the claim, so it cannot be missed."""
    from kigit.output_generator import generate_renamed_components_section
    from kigit.schematics_diff import ComponentRename

    renamed = (
        ComponentRename(
            old=_summary_component("R42", "u-r42", "32k"),
            new=_summary_component("R14", "u-r42", "32k"),
            impact_tags=("rewired",),
        ),
    )
    out = _strip_ansi(generate_renamed_components_section(renamed))
    assert "R42 -> R14 (32k)  [also rewired]" in out


def test_renamed_component_section_omits_the_flag_for_a_pure_rename():
    from kigit.output_generator import generate_renamed_components_section
    from kigit.schematics_diff import ComponentRename

    renamed = (
        ComponentRename(
            old=_summary_component("R42", "u-r42", "32k"),
            new=_summary_component("R14", "u-r42", "32k"),
        ),
    )
    out = _strip_ansi(generate_renamed_components_section(renamed))
    assert "R42 -> R14 (32k)" in out
    assert "rewired" not in out


def test_summary_block_groups_counters_per_domain():
    out = _strip_ansi(generate_summary_block(_lt1762_project_diff()))
    lines = out.splitlines()

    assert "~ 1 component changed   ~ 1 component renamed" in lines
    assert "⇄ 1 net split   + 2 nets added   ~ 1 net changed" in lines


def test_impact_rollup_is_deduplicated_and_severity_ordered():
    tags = _collect_impact_tags(_lt1762_project_diff())
    assert tags == (
        "critical-net-involved",
        "ground-net-involved",
        "connectivity-decreased",
        "node-removed",
        # R42 -> R14 kept its UUID but moved onto the split net; the roll-up must
        # surface that the rename was not a pure re-annotation.
        "rewired",
        "value-change",
    )


def test_summary_block_ends_with_the_impact_rollup():
    out = _strip_ansi(generate_summary_block(_lt1762_project_diff()))
    assert out.splitlines()[-1] == (
        "! impact: critical-net-involved, ground-net-involved,"
        " connectivity-decreased, node-removed, rewired, value-change"
    )


def test_brief_project_output_is_the_summary_block_plus_a_hint():
    """Summary level carries no detail sections, only a pointer to the next level."""
    project = _lt1762_project_diff()
    out = generate_project_output(project, Detail.SUMMARY)

    assert out.startswith(generate_summary_block(project))
    assert _strip_ansi(out).splitlines()[-1] == (
        "(run with -v to see which components and nets changed)"
    )
    assert "Changed Components:" not in out


def test_verbose_project_output_opens_with_the_summary_block():
    """Verbose = the brief block followed by the detail sections: severity is
    readable before any scrolling."""
    out = _strip_ansi(generate_project_output(_lt1762_project_diff(), Detail.FULL))
    assert out.index("! impact:") < out.index("Changed Components:")
    assert out.index("Changed Components:") < out.index("Net Structure Changes:")


def test_merge_annotates_removed_sources_and_folds_the_removed_section():
    """Sources that vanished into the merge are told once, as '(removed)'."""
    old = Netlist(
        nets=(
            _flow_net("AGND", _flow_node("R1", "1")),
            _flow_net("DGND", _flow_node("R2", "1"), code="2"),
            _flow_net("GND", _flow_node("U1", "4"), code="3"),
        )
    )
    new = Netlist(
        nets=(
            _flow_net(
                "GND", _flow_node("R1", "1"), _flow_node("R2", "1"), _flow_node("U1", "4")
            ),
        )
    )
    diff = diff_netlists(old, new)
    assert [s.kind for s in diff.flows] == ["merge"]

    out = _strip_ansi(generate_output(diff, Detail.FULL))
    assert "Net merge: 'AGND' (1 pin, removed), 'DGND' (1 pin, removed) → 'GND'" in out
    assert "Removed Nets:" not in out
    assert out.count("R1 pin 1 (passive)") == 1


def test_changed_net_with_a_field_change_is_not_folded():
    """A net whose net_class also changed keeps its entry: the flow explains the
    pad move, not the field edit."""
    old = Netlist(
        nets=(
            Net(
                code="1",
                name="A",
                net_class="Default",
                nodes=(_flow_node("R1", "1"), _flow_node("R2", "1")),
            ),
        )
    )
    new = Netlist(
        nets=(
            Net(code="1", name="A", net_class="Power", nodes=(_flow_node("R2", "1"),)),
            _flow_net("C", _flow_node("R1", "1"), code="2"),
        )
    )
    diff = diff_netlists(old, new)
    assert [s.kind for s in diff.flows] == ["move"]

    out = _strip_ansi(generate_output(diff, Detail.FULL))
    assert "Net 'A':" in out
    assert "* net_class: Default → Power" in out
    assert "(1 node change explained under 'Net Structure Changes')" in out
    assert out.count("R1 pin 1 (passive)") == 1


def test_empty_added_net_is_still_listed():
    """Folding only applies to nets the narrative explains; a genuinely empty
    added net has no flows and stays visible."""
    diff = diff_netlists(
        Netlist(nets=()), Netlist(nets=(_flow_net("SPARE"),))
    )
    out = _strip_ansi(generate_output(diff, Detail.FULL))
    assert "Added Nets:" in out
    assert "Net 'SPARE':" in out
