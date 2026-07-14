# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import csv
import io
from dataclasses import dataclass, field
from typing import Optional
import xml.etree.ElementTree as ET

from kigit.constants import IGNORED_COMPONENT_PROPERTIES


# The class 'Node' has the arguments ref, pin, pin_function and pintype. All of them are strings, with pin_function being optional.
@dataclass(frozen=True)
class Node:
    """Stores attributes of a node, being the reference, pin number, pintype and optional the pin function of a component."""

    ref: str
    pin: str
    pin_function: Optional[str]
    pintype: str


# The class 'Net' has 4 arguments. 3 of them being strings: code, name, net_class. The argument nodes is a tuple of elements of the class 'Node'.
@dataclass(frozen=True)
class Net:
    """Net contains the identifier, name and class, as well as the nodes it is connected to."""

    code: str = field(compare=False)
    name: str
    net_class: str
    nodes: tuple["Node", ...]


@dataclass(frozen=True)
class Component:
    """A placed schematic symbol and its semantically relevant metadata."""

    ref: str
    value: str
    footprint: str
    datasheet: str
    description: str
    lib: str
    part: str
    sheet: str
    uuid: str = field(compare=False)
    properties: tuple[tuple[str, str], ...] = ()


# 'Netlist' is a class with a tuple of elements of the class 'Net'.
@dataclass(frozen=True)
class Netlist:
    """A collection of Nets."""

    nets: tuple["Net", ...]


@dataclass(frozen=True)
class Placement:
    """A component's physical placement on the board, from the position (pick-and-place) file.

    `x`, `y` are in millimetres, `rotation` in degrees, `side` is 'top' or 'bottom'.
    """

    ref: str
    val: str
    package: str
    x: float
    y: float
    rotation: float
    side: str


def parse_netlist_from_xml(xml: str) -> Netlist:
    """parses the xml of a KiCad schematic file."""
    # root is an element tree from the given xml.
    root = ET.fromstring(xml)
    nets_tag = root.find("nets")
    # If no nets are found an error is raised.
    if nets_tag is None:
        raise ValueError("No <nets> tag found in netlist XML.")
    nets = []
    # for each "net" tag in nets_tags it generates a tuple of Nodes containing ref, pin, pinfunction and pintype of each.
    for net_el in nets_tag.findall("net"):
        a = net_el.attrib
        code = a.get("code") or ""
        nodes = tuple(
            Node(
                ref=ne.attrib.get("ref") or "",
                pin=ne.attrib.get("pin") or "",
                pin_function=ne.attrib.get("pinfunction"),
                pintype=ne.attrib.get("pintype") or "",
            )
            for ne in net_el.findall("node")
        )
        # The list nets gets appended by a Nets object with code, name and class attributes of the net element.
        nets.append(
            Net(
                code=code,
                name=a.get("name") or f"<net {code}>",
                net_class=a.get("class") or "",
                nodes=nodes,
            )
        )

    # returns a Netlist created from a tuple of the nets list.
    return Netlist(nets=tuple(nets))

def parse_components_from_xml(xml: str) -> tuple["Component", ...]:
    """Parses the <components> section of a KiCad netlist XML independently of nets."""
    root = ET.fromstring(xml)
    components_tag = root.find("components")
    if components_tag is None:
        return ()

    components: list[Component] = []
    for comp_el in components_tag.findall("comp"):
        libsource = comp_el.find("libsource")
        sheetpath = comp_el.find("sheetpath")

        props = {}
        for prop_el in comp_el.findall("property"):
            name = prop_el.attrib.get("name", "")
            if name in IGNORED_COMPONENT_PROPERTIES:
                continue
            # Keep empties - kicad emits flags by presence
            props[name] = (prop_el.attrib.get("value") or "").strip()

        components.append(
            Component(
                ref=comp_el.attrib.get("ref", "").strip(),
                value=(comp_el.findtext("value") or "").strip(),
                footprint=(comp_el.findtext("footprint") or "").strip(),
                datasheet=(comp_el.findtext("datasheet") or "").strip(),
                description=(comp_el.findtext("description") or "").strip(),
                lib=(
                    libsource.attrib.get("lib", "").strip()
                    if libsource is not None
                    else ""
                ),
                part=(
                    libsource.attrib.get("part", "").strip()
                    if libsource is not None
                    else ""
                ),
                sheet=(
                    sheetpath.attrib.get("names", "").strip()
                    if sheetpath is not None
                    else ""
                ),
                # collapse whitespace on multi-unit parts
                uuid=" ".join((comp_el.findtext("tstamps") or "").split()),
                properties=tuple(sorted(props.items())),
            )
        )

    return tuple(components)


def _to_float(value: str | None) -> float:
    """Parse a coordinate/angle cell; blank cells (a missing column) read as 0.0."""
    text = (value or "").strip()
    return float(text) if text else 0.0


def parse_placements_from_csv(csv_text: str) -> tuple["Placement", ...]:
    """Parse a KiCad position (pick-and-place) CSV export into Placements.

    Expects the header KiCad emits (`Ref, Val, Package, PosX, PosY, Rot, Side`) and reads
    by column name via csv.DictReader, so column order does not matter. Rows without a Ref
    (e.g. a trailing blank line) are skipped.
    """
    reader = csv.DictReader(io.StringIO(csv_text))
    placements: list[Placement] = []
    for row in reader:
        ref = (row.get("Ref") or "").strip()
        if not ref:
            continue
        placements.append(
            Placement(
                ref=ref,
                val=(row.get("Val") or "").strip(),
                package=(row.get("Package") or "").strip(),
                x=_to_float(row.get("PosX")),
                y=_to_float(row.get("PosY")),
                rotation=_to_float(row.get("Rot")),
                side=(row.get("Side") or "").strip().lower(),
            )
        )
    return tuple(placements)
