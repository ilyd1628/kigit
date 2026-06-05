# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""
Hypothesis strategies and helpers shared across the testing kit.
Small value sets are used on purpose to reduce complexity when reviewing errors
"""

import hypothesis.strategies as st

from kigit.parser import Node, Net, Netlist

REFS = st.sampled_from(["R1", "R2", "C1", "U1", "U2", "J1"])
PINS = st.sampled_from(["1", "2", "3", "4"])
PINTYPES = st.sampled_from(["input", "output", "passive", "power_in", "bidirectional"])
PIN_FUNCTIONS = st.one_of(st.none(), st.sampled_from(["GND", "VCC", "CLK_1", "DATA_2"]))
NET_CLASSES = st.sampled_from(["Default", "Power", "HighSpeed"])

# Deliberately exclude "unconnected-" prefixes; filtering of unconnected nets is covered in NETLISTS_WITH_UNCONNECTED
NET_NAMES = st.sampled_from(["GND", "VCC", "/SDA", "/SCL", "Net-1", "CLK", "D+", "D-"])

nodes = st.builds(
    Node, ref=REFS, pin=PINS, pin_function=PIN_FUNCTIONS, pintype=PINTYPES
)

node_tuples = st.lists(nodes, max_size=5).map(tuple)

single_nets = st.builds(
    Net,
    code=st.sampled_from(["1", "2", "3", "4"]),
    name=NET_NAMES,
    net_class=NET_CLASSES,
    nodes=node_tuples,
)


@st.composite
def netlists(draw, with_unconnected=False):
    """Returns a Netlist with randomly drawn Nets."""
    names = draw(st.lists(NET_NAMES, max_size=6, unique=True))
    # If a Net has unconnected Nets it lists them in names with a corresponding text.
    if with_unconnected:
        names = names + draw(
            st.lists(
                st.sampled_from(["unconnected-(R1-Pad1)", "unconnected-(U2-Pad3)"]),
                max_size=2,
                unique=True,
            )
        )
    # Creates a tuple of Nets(code, name, net_class, nodes) from the names.
    nets = tuple(
        Net(
            code=str(i + 1),
            name=name,
            net_class=draw(NET_CLASSES),
            nodes=draw(node_tuples),
        )
        for i, name in enumerate(names)
    )
    return Netlist(nets=nets)


def net_names(net_set):
    """Returns the names of the nets in the given net_set."""
    return {n.name for n in net_set}


def changed_names(netlist_diff):
    """Returns the old name for each element where the name changed in the netlist_diff."""
    return {nd.old.name for nd in netlist_diff.changed}
