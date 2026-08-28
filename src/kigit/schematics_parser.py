# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import csv
import io
import re
from dataclasses import dataclass, field
from typing import Mapping, Optional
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


def is_unconnected(net: "Net") -> bool:
    """True for KiCad's `unconnected-*` pseudo-nets, which carry no connectivity."""
    return net.name.startswith("unconnected-")


# Placeholder substituted for a component's own reference inside an auto-generated
# net name. NUL cannot occur in a KiCad net name, so it can never collide.
_OWN_REF_PLACEHOLDER = "\x00"


def canonical_net_name(name: str, own_ref: str) -> str:
    """Blank out `own_ref` where it is embedded in an auto-generated net name.

    KiCad names an unnamed net after a pin on it, so the name moves with the
    reference designator: the very same wire is called `Net-(R42-Pad2)` before a
    re-annotation and `Net-(R14-Pad2)` after it. Comparing raw names would
    therefore reject exactly the renames we most want to recognise. Replacing the
    component's *own* reference with a placeholder makes both spellings equal
    while leaving every other net name - including one named after a *different*
    component - untouched, so the comparison stays strict everywhere else.
    """
    if not own_ref:
        return name
    return re.sub(
        r"\(" + re.escape(own_ref) + r"-", "(" + _OWN_REF_PLACEHOLDER + "-", name
    )


class ConnectivityIndex:
    """Which nets each component's pins sit on: the evidence a rename claim needs.

    A component's signature is the set of `(pin, net)` pairs it participates in,
    with its own reference canonicalised out of auto-generated net names. Two
    components with equal signatures are wired identically; that is the property
    `diff_components` requires before it will call a delete-and-recreate a rename.

    `unconnected-*` pseudo-nets are excluded, so a pin that is simply not wired
    contributes nothing rather than contributing a name that moves with the ref.
    """

    __slots__ = ("_by_ref",)

    def __init__(self, by_ref: Mapping[str, frozenset[tuple[str, str]]]) -> None:
        self._by_ref = dict(by_ref)

    @classmethod
    def from_netlist(cls, netlist: Netlist) -> "ConnectivityIndex":
        """Build the index from a parsed netlist, canonicalising as it goes."""
        raw: dict[str, set[tuple[str, str]]] = {}
        for net in netlist.nets:
            if is_unconnected(net):
                continue
            for node in net.nodes:
                raw.setdefault(node.ref, set()).add((node.pin, net.name))
        return cls(
            {
                ref: frozenset(
                    (pin, canonical_net_name(net_name, ref)) for pin, net_name in pads
                )
                for ref, pads in raw.items()
            }
        )

    @classmethod
    def empty(cls) -> "ConnectivityIndex":
        """An index that knows nothing.

        Every signature is empty, which callers must read as "no evidence" rather
        than as "identically wired" - so a diff run without connectivity declines
        to promote heuristic matches to renames instead of guessing.
        """
        return cls({})

    @property
    def has_data(self) -> bool:
        """True when this index was built from a netlist that had connected nets.

        Distinguishes "we have no connectivity information" from "this particular
        part has no pins", which are the same empty signature but opposite verdicts:
        the first is missing evidence, the second is evidence of nothing to check.
        """
        return bool(self._by_ref)

    def signature(self, ref: str) -> frozenset[tuple[str, str]]:
        """Canonical `(pin, net)` pairs for `ref`; empty when it has no connections."""
        return self._by_ref.get(ref, frozenset())

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ConnectivityIndex):
            return NotImplemented
        return self._by_ref == other._by_ref

    def __repr__(self) -> str:
        return f"ConnectivityIndex({len(self._by_ref)} refs)"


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
    return _netlist_from_root(ET.fromstring(xml))


def _netlist_from_root(root: ET.Element) -> Netlist:
    """Read the `<nets>` section of an already-parsed netlist XML tree."""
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
    return _components_from_root(ET.fromstring(xml))


def _components_from_root(root: ET.Element) -> tuple["Component", ...]:
    """Read the `<components>` section of an already-parsed netlist XML tree."""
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


@dataclass(frozen=True)
class SchematicModel:
    """One side of a comparison, parsed exactly once.

    Components, nets and connectivity all come out of the same netlist export, so
    reading them together avoids building the element tree twice (each of the two
    public `parse_*_from_xml` helpers builds its own) and, more importantly, keeps
    the three views provably consistent with each other: the connectivity index a
    rename claim is checked against is the one derived from the very netlist that
    the net diff will report on.
    """

    components: tuple[Component, ...]
    netlist: Netlist
    connectivity: ConnectivityIndex


def parse_schematic_model(xml: str) -> SchematicModel:
    """Parse one netlist export into components, nets and a connectivity index."""
    root = ET.fromstring(xml)
    netlist = _netlist_from_root(root)
    return SchematicModel(
        components=_components_from_root(root),
        netlist=netlist,
        connectivity=ConnectivityIndex.from_netlist(netlist),
    )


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
