# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""
Hypothesis strategies and helpers shared across the testing kit.
Small value sets are used on purpose to reduce complexity when reviewing errors
"""

import hypothesis.strategies as st

from kigit.board_parser import (
    Board,
    ComponentCount,
    Components,
    KiCadBoardStats,
    Measurement,
    Metadata,
    Pads,
    Vias,
)
from kigit.schematics_parser import (
    Component,
    ConnectivityIndex,
    Net,
    Netlist,
    Node,
    Placement,
)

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


def connectivity_indexes(with_unconnected=False):
    """A ConnectivityIndex built from a drawn Netlist, exactly as production does.

    Going through `from_netlist` rather than constructing the mapping directly keeps
    the canonicalisation of auto-generated net names inside the property tests, so a
    regression there cannot hide behind a hand-built index.

    REFS and COMPONENT_REFS deliberately overlap (R1, C1, U1, J1), so a drawn index
    and a drawn component tuple usually talk about some of the same parts.
    """
    return netlists(with_unconnected=with_unconnected).map(
        ConnectivityIndex.from_netlist
    )


# --- board (pcb) stats strategies -----------------------------------------
# `extra` is always {} here: unknown-field capture is covered separately by a
# dedicated example-based test, not by the round-trip property.

_measurement_values = st.floats(
    min_value=0, max_value=10_000, allow_nan=False, allow_infinity=False
).map(lambda v: round(v, 3))
MEASUREMENT_UNITS = st.sampled_from(["mm", "mm2", ""])

measurements = st.builds(Measurement, value=_measurement_values, unit=MEASUREMENT_UNITS)
optional_measurements = st.one_of(st.none(), measurements)
optional_bool = st.one_of(st.none(), st.booleans())
optional_count = st.one_of(st.none(), st.integers(min_value=0, max_value=10_000))

component_counts = st.builds(
    ComponentCount,
    front=optional_count,
    back=optional_count,
    total=optional_count,
    extra=st.just({}),
)

boards = st.builds(
    Board,
    has_outline=optional_bool,
    width=optional_measurements,
    height=optional_measurements,
    area=optional_measurements,
    front_component_density=optional_measurements,
    back_component_density=optional_measurements,
    front_copper_area=optional_measurements,
    back_copper_area=optional_measurements,
    min_track_clearance=optional_measurements,
    min_track_width=optional_measurements,
    min_drill_diameter=optional_measurements,
    board_thickness=optional_measurements,
    front_footprint_area=optional_measurements,
    back_footprint_area=optional_measurements,
    front_footprint_density=optional_measurements,
    back_footprint_density=optional_measurements,
    extra=st.just({}),
)

pads = st.builds(
    Pads,
    through_hole=optional_count,
    smd=optional_count,
    connector=optional_count,
    npth=optional_count,
    castellated=optional_count,
    press_fit=optional_count,
    extra=st.just({}),
)

vias = st.builds(
    Vias,
    through=optional_count,
    blind=optional_count,
    buried=optional_count,
    micro=optional_count,
    extra=st.just({}),
)

components_stats = st.builds(
    Components,
    tht=component_counts,
    smd=component_counts,
    unspecified=component_counts,
    total=component_counts,
    extra=st.just({}),
)

metadata_stats = st.builds(
    Metadata,
    date=st.one_of(st.none(), st.just("2026-01-01 00:00:00")),
    generator=st.one_of(st.none(), st.just("pcbnew")),
    project=st.one_of(st.none(), st.just("my_project")),
    board_name=st.one_of(st.none(), st.just("my_project.kicad_pcb")),
    extra=st.just({}),
)

drill_hole_entries = st.fixed_dictionaries(
    {
        "x": st.floats(min_value=-100, max_value=100, allow_nan=False, allow_infinity=False),
        "y": st.floats(min_value=-100, max_value=100, allow_nan=False, allow_infinity=False),
    }
)

board_stats_snapshots = st.builds(
    KiCadBoardStats,
    metadata=metadata_stats,
    board=boards,
    pads=pads,
    vias=vias,
    components=components_stats,
    drill_holes=st.lists(drill_hole_entries, max_size=4),
    extra=st.just({}),
)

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
