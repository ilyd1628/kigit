import re

from hypothesis import given

from kigit.diff import NetlistDiff, diff_netlists
from kigit.output_generator import generate_output
from kigit.parser import Net
from kigit.constants import STATUS_MESSAGES

from strategies import netlists

_re_ANSI = re.compile(r"\x1b\[[0-9;]*m")

EMPTY_DIFF = NetlistDiff(added=frozenset(), removed=frozenset(), changed=frozenset())


def _strip_ansi(text):
    return _re_ANSI.sub("", text)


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
        added=frozenset({n1, n2}), removed=frozenset(), changed=frozenset()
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
