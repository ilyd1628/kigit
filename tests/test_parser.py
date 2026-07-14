# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import csv
import io
import xml.etree.ElementTree as ET

from hypothesis import given
import pytest

from kigit.schematics_parser import (
    Netlist,
    parse_netlist_from_xml,
    parse_components_from_xml,
    parse_placements_from_csv,
)

from strategies import netlists, placement_tuples


def _to_xml(netlist: Netlist):
    """Serialize a parsed netlist back into XML for testing"""

    root = ET.Element("export")
    nets_el = ET.SubElement(root, "nets")
    # adds the nets elements to an element tree.
    for net in netlist.nets:
        net_el = ET.SubElement(
            nets_el,
            "net",
            {"code": net.code, "name": net.name, "class": net.net_class},
        )
        # traverses through the nodes and looks if the pin function has text.
        for node in net.nodes:
            attrs = {"ref": node.ref, "pin": node.pin, "pintype": node.pintype}
            if node.pin_function is not None:
                attrs["pinfunction"] = node.pin_function
            ET.SubElement(net_el, "node", attrs)
    # returns string of element tree.
    return ET.tostring(root, encoding="unicode")


@given(netlists())
def test_parse_is_inverse_of_serialise(netlist: Netlist):
    """Tests if parse is the inverse of the original.."""
    assert parse_netlist_from_xml(_to_xml(netlist)) == netlist


def test_parse_empty_netlist():
    """Tests if an empty list gets parsed."""
    assert parse_netlist_from_xml("<export><nets></nets></export>") == Netlist(nets=())


def test_parse_missing_nets_tag_raises_value_error():
    """Tests if a missing tag in a net raises a value error."""
    with pytest.raises(ValueError):
        parse_netlist_from_xml("<export></export>")


def test_parse_malformed_xml_raises_parse_error():
    """Tests if parsing a broken xml raises an parse error."""
    with pytest.raises(ET.ParseError):
        parse_netlist_from_xml("some str")


def test_parse_node_without_pinfunction_yields_none():
    """Tests if a node without a pinfunction returns None."""
    xml = """
        <export><nets>
        <net code="1" name="GND" class="Default">
        <node ref="R1" pin="1" pintype="passive"/>
        </net></nets></export>
        """
    netlist = parse_netlist_from_xml(xml)
    assert netlist.nets[0].nodes[0].pin_function is None


def test_parse_node_missing_attributes_normalize_to_empty_string():
    """Tests if parsing a node with missing attributes will resort in an empty string."""
    xml = """
        <export><nets>
        <net code="1" name="GND" class="Default">
        <node ref="R1" pin="1"/>
        </net></nets></export>
        """
    node = parse_netlist_from_xml(xml).nets[0].nodes[0]
    assert node.pintype == ""
    assert node.pin_function is None


def test_parse_components_extracts_fields_and_drops_noise():
    xml = open("tests/fixtures/ai1_sample_project_netlist.xml").read()
    comps = parse_components_from_xml(xml)
    u1 = next(c for c in comps if c.ref == "U1")
    assert u1.value == "LT1762"
    assert u1.footprint.startswith("Package_SO:MSOP-8")
    names = {n for n, _ in u1.properties}
    assert "Sheetname" not in names and "ki_keywords" not in names


def _placements_to_csv(placements) -> str:
    """Serialise Placements back to KiCad-style position CSV for round-trip testing."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Ref", "Val", "Package", "PosX", "PosY", "Rot", "Side"])
    for p in placements:
        # str() on a float round-trips exactly through float(), like repr does.
        writer.writerow(
            [p.ref, p.val, p.package, str(p.x), str(p.y), str(p.rotation), p.side]
        )
    return buf.getvalue()


@given(placement_tuples)
def test_parse_placements_is_inverse_of_serialise(placements):
    """Tests that parsing a serialised placement set reproduces it exactly."""
    assert parse_placements_from_csv(_placements_to_csv(placements)) == placements


def test_parse_placements_reads_columns_by_name():
    """Tests that the CSV columns map onto the Placement fields with correct types."""
    csv_text = open("tests/fixtures/placement_v1.csv").read()
    placements = parse_placements_from_csv(csv_text)
    by_ref = {p.ref: p for p in placements}
    assert by_ref["C1"].val == "100nF"
    assert by_ref["C1"].rotation == 90.0
    assert by_ref["U1"].x == 10.0 and by_ref["U1"].y == 20.0
    assert by_ref["J1"].side == "bottom"


def test_parse_placements_skips_blank_rows_and_lowercases_side():
    """Tests that rows without a Ref are dropped and Side is normalised to lowercase."""
    csv_text = (
        "Ref,Val,Package,PosX,PosY,Rot,Side\n"
        '"R1","10k","R_0603",1.0,2.0,0.0,TOP\n'
        ",,,,,,\n"  # blank data row -> skipped
    )
    placements = parse_placements_from_csv(csv_text)
    assert len(placements) == 1
    assert placements[0].side == "top"
