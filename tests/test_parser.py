# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import xml.etree.ElementTree as ET

from hypothesis import given
import pytest

from kigit.parser import Netlist, parse_netlist_from_xml

from strategies import netlists


def _to_xml(netlist: Netlist):
    # Serialize a parsed netlist back into XML for testing

    root = ET.Element("export")
    nets_el = ET.SubElement(root, "nets")
    for net in netlist.nets:
        net_el = ET.SubElement(
            nets_el,
            "net",
            {"code": net.code, "name": net.name, "class": net.net_class},
        )
        for node in net.nodes:
            attrs = {"ref": node.ref, "pin": node.pin, "pintype": node.pintype}
            if node.pin_function is not None:
                attrs["pinfunction"] = node.pin_function
            ET.SubElement(net_el, "node", attrs)
    return ET.tostring(root, encoding="unicode")


@given(netlists())
def test_parse_is_inverse_of_serialise(netlist: Netlist):
    assert parse_netlist_from_xml(_to_xml(netlist)) == netlist


def test_parse_empty_netlist():
    assert parse_netlist_from_xml("<export><nets></nets></export>") == Netlist(nets=())


def test_parse_missing_nets_tag_raises_value_error():
    with pytest.raises(ValueError):
        parse_netlist_from_xml("<export></export>")


def test_parse_malformed_xml_raises_parse_error():
    with pytest.raises(ET.ParseError):
        parse_netlist_from_xml("some str")


def test_parse_node_without_pinfunction_yields_none():
    xml = """
        <export><nets>
        <net code="1" name="GND" class="Default">
        <node ref="R1" pin="1" pintype="passive"/>
        </net></nets></export>
        """
    netlist = parse_netlist_from_xml(xml)
    assert netlist.nets[0].nodes[0].pin_function is None


def test_parse_node_missing_attributes_normalize_to_empty_string():
    xml = """
        <export><nets>
        <net code="1" name="GND" class="Default">
        <node ref="R1" pin="1"/>
        </net></nets></export>
        """
    node = parse_netlist_from_xml(xml).nets[0].nodes[0]
    assert node.pintype == ""
    assert node.pin_function is None
