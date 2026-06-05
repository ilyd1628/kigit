# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from dataclasses import dataclass, field
from typing import Optional
import xml.etree.ElementTree as ET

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

# 'Netlist' is a class with a tuple of elements of the class 'Net'.
@dataclass(frozen=True)
class Netlist:
    """A collection of Nets."""
    nets: tuple["Net", ...]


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
