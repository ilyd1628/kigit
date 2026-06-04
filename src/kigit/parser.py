# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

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
        nets.append(
            Net(
                code=code,
                name=a.get("name") or f"<net {code}>",
                net_class=a.get("class") or "",
                nodes=nodes,
            )
        )

    return Netlist(nets=tuple(nets))
