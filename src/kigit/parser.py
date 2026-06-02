# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from dataclasses import dataclass
from dataclasses import dataclass, field
from typing import Optional
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class Node:
    ref: str
    pin: str
    pin_function: Optional[str]
    pintype: str


@dataclass(frozen=True)
class Net:
    code: str = field(compare=False)
    name: str
    net_class: str
    nodes: tuple["Node", ...]


@dataclass(frozen=True)
class Netlist:
    nets: tuple["Net", ...]


def parse_netlist_from_xml(xml: str) -> Netlist:
    root = ET.fromstring(xml)

    nets_tag = root.find("nets")
    if nets_tag is None:
        raise ValueError("No <nets> tag found in netlist XML.")

    nets = []
    for net_el in nets_tag.findall("net"):
        nodes = tuple(
            Node(
                ref=node_el.attrib.get("ref"),
                pin=node_el.attrib.get("pin"),
                pin_function=node_el.attrib.get("pinfunction"),
                pintype=node_el.attrib.get("pintype"),
            )
            for node_el in net_el.findall("node")
        )
        nets.append(
            Net(
                code=net_el.attrib.get("code"),
                name=net_el.attrib.get("name"),
                net_class=net_el.attrib.get("class"),
                nodes=nodes,
            )
        )

    return Netlist(nets=tuple(nets))
