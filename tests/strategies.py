# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""
Hypothesis strategies and helpers shared across the testing kit.
Small value sets are used on purpose to reduce complexity when reviewing errors
"""

import hypothesis.strategies as st

from kigit.parser import Node, Net, Netlist, Component, Placement

REFS = st.sampled_from(["R1", "R2", "C1", "U1", "U2", "J1"])
PINS = st.sampled_from(["1", "2", "3", "4"])
PINTYPES = st.sampled_from(["input", "output", "passive", "power_in", "bidirectional"])
PIN_FUNCTIONS = st.one_of(st.none(), st.sampled_from(["GND", "VCC", "CLK_1", "DATA_2"]))
NET_CLASSES = st.sampled_from(["Default", "Power", "HighSpeed"])
NET_NAMES = st.sampled_from(["GND", "VCC", "/SDA", "/SCL", "Net-1", "CLK", "D+", "D-"])
COMPONENT_REFS = st.sampled_from(["R1", "C1", "U1", "J1", "Q1", "L1"])
COMPONENT_VALUES = st.sampled_from(["10k", "100nF", "1uF", "LT1762", "TL072"])
FOOTPRINTS = st.sampled_from(
    ["Resistor_SMD:R_0402", "Capacitor_SMD:C_0603", "Package_SO:SOIC-8", ""]
)
LIBS = st.sampled_from(["Device", "Regulator_Linear", ""])
PARTS = st.sampled_from(["R", "C", "LT1762", ""])
SHEETS = st.sampled_from(["/", "/USB/", "/Power/"])
COMPONENT_UUIDS = st.sampled_from(["u1", "u2", "u3", "u4", "u5"])
PROPERTY_NAMES = st.sampled_from(
    ["Manufacturer Part Number", "Tolerance", "exclude_from_bom", "LCSC", "Author"]
)
PROPERTY_VALUES = st.sampled_from(["1%", "TI", "C123", "", "Yes"])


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

component_properties = st.lists(
    st.tuples(PROPERTY_NAMES, PROPERTY_VALUES), max_size=3
).map(lambda pairs: tuple(sorted(dict(pairs).items())))

components = st.builds(
    Component,
    ref=COMPONENT_REFS,
    value=COMPONENT_VALUES,
    footprint=FOOTPRINTS,
    datasheet=st.just(""),
    description=st.just(""),
    lib=LIBS,
    part=PARTS,
    sheet=SHEETS,
    uuid=COMPONENT_UUIDS,
    properties=component_properties,
)

component_tuples = st.lists(components, max_size=5, unique_by=lambda c: c.uuid).map(
    tuple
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


PLACEMENT_REFS = st.sampled_from(["U1", "R1", "C1", "J1", "Q1", "L1"])
PLACEMENT_VALS = st.sampled_from(["10k", "100nF", "LT1762", "Conn_01x02", ""])
PACKAGES = st.sampled_from(["R_0603", "C_0402", "MSOP-8", "PinHeader", ""])
SIDES = st.sampled_from(["top", "bottom"])
COORDS = st.floats(
    min_value=-1000.0, max_value=1000.0, allow_nan=False, allow_infinity=False
)
ROTATIONS = st.floats(
    min_value=0.0, max_value=360.0, allow_nan=False, allow_infinity=False
)

placements = st.builds(
    Placement,
    ref=PLACEMENT_REFS,
    val=PLACEMENT_VALS,
    package=PACKAGES,
    x=COORDS,
    y=COORDS,
    rotation=ROTATIONS,
    side=SIDES,
)

placement_tuples = st.lists(placements, max_size=5, unique_by=lambda p: p.ref).map(
    tuple
)


def net_names(net_set):
    """Returns the names of the nets in the given net_set."""
    return {n.name for n in net_set}


def changed_names(netlist_diff):
    """Returns the old name for each element where the name changed in the netlist_diff."""
    return {nd.old.name for nd in netlist_diff.changed}
