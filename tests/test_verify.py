"""Second-source verification: pours as copper, the sheet-pin consequence gate, symbol pins read
from the schematic's own library block, and the gate pass that tags what the engine also reports.
Each fixture reproduces a false-positive class seen on real boards; the test names the class."""
import json
import subprocess

import pytest

from kicadverify import config
from kicadverify.checks import board as board_mod
from kicadverify.checks import kicad_cli, verify
from kicadverify.report import FAIL, WARN, Result

PCB = """(kicad_pcb (version 20241229) (generator "pcbnew")
	(general (thickness 1.6))
	(layers (0 "F.Cu" signal) (31 "B.Cu" signal))
	(net 0 "") (net 1 "GND") (net 2 "+5V")
	(footprint "Connector_PinHeader_2.54mm:PinHeader_1x01_P2.54mm_Vertical" (layer "F.Cu") (at 10 10)
		(attr through_hole)
		(property "Reference" "J1")
		(property "Value" "Test")
		(pad "1" thru_hole circle (at 0 0) (size 1.6 1.6) (drill 0.8)
			(layers "*.Cu" "*.Mask") (net 1 "GND")))
	(gr_poly
		(pts (xy 5 5) (xy 15 5) (xy 15 15) (xy 5 15))
		(stroke (width 0) (type solid)) (fill yes) (layer "B.Cu") (net 1))
)
"""

SCH = """(kicad_sch (version 20250114) (generator "eeschema")
	(uuid "00000000-0000-0000-0000-000000000001")
	(paper "A4")
	(lib_symbols
		(symbol "Test_3pin" (in_bom yes) (on_board yes)
			(symbol "Test_3pin_0_1"
				(pin passive line (at -5.08 5.08 0) (length 2.54)
					(name "A" (effects (font (size 1.27 1.27))))
					(number "1" (effects (font (size 1.27 1.27)))))
				(pin passive line (at -5.08 2.54 0) (length 2.54)
					(name "B" (effects (font (size 1.27 1.27))))
					(number "2" (effects (font (size 1.27 1.27)))))
				(pin passive line (at -5.08 0 0) (length 2.54)
					(name "C" (effects (font (size 1.27 1.27))))
					(number "3" (effects (font (size 1.27 1.27)))))
			)
		)
	)
	(sheet (at 10 10) (size 20 20)
		(pin "MISMATCH" (at 30 15 0)
			(uuid "00000000-0000-0000-0000-000000000002"))
		(pin "WIRED" (at 30 40 0)
			(uuid "00000000-0000-0000-0000-000000000003"))
		(instances (project "" (path "/00000000-0000-0000-0000-000000000001" (page "2"))))
	)
	(wire (pts (xy 30 40) (xy 40 40)) (stroke (width 0) (type default)))
	(sheet_instances (path "/" (page "1")))
)
"""


def test_pour_routed_net_has_copper(tmp_path):
    # the PocketMage keyboard class: a power net whose only copper is a committed pour polygon
    p = tmp_path / "b.kicad_pcb"
    p.write_text(PCB)
    b = board_mod.load(p)
    cu = board_mod.net_copper(b, "GND")
    assert cu["has_copper"] is True
    assert cu["pour_layers"] == ["B.Cu"]
    assert cu["vias"] == 0 and not cu["tracks_mm"]


def test_power_width_reports_pour_only_net_as_examined(tmp_path):
    p = tmp_path / "b.kicad_pcb"
    p.write_text(PCB)
    b = board_mod.load(p)
    r = board_mod.power_width(b, "brd", {"min_power_width_mm": 0.25, "net_currents": {"GND": 1.0}})
    assert r.status == "PASS"
    assert r.coverage["total"] == 1
    # a pour has no trace to be too narrow: counted as examined and named in the detail, not a gap
    assert not r.coverage["unchecked"] and "copper pour only (GND)" in r.detail


def test_embedded_symbols_count_pins_from_the_schematic_copy(tmp_path):
    # the sergei class: a pin count taken from anywhere but the schematic's own symbol library
    sch = tmp_path / "a.kicad_sch"
    sch.write_text(SCH)
    syms = verify.embedded_symbols(sch)
    assert set(syms) == {"Test_3pin"}
    assert sorted(syms["Test_3pin"]) == ["1", "2", "3"]


def test_sheet_pin_wired_follows_the_parent_wires(tmp_path):
    # the eurorack class: an orphan sheet pin is drawing hygiene, a wired one a connection error
    sch = tmp_path / "a.kicad_sch"
    sch.write_text(SCH)
    assert verify.sheet_pin_wired(sch, "WIRED", 30, 40) is True
    assert verify.sheet_pin_wired(sch, "MISMATCH", 30, 15) is False
    assert verify.sheet_pin_wired(sch, "ABSENT", 50, 50) is True  # not found: keep the engine's word


def test_gate_tags_engine_confirmed_findings(tmp_path):
    ev = tmp_path / "evidence"
    ev.mkdir()
    (ev / "brd.drc.json").write_text(json.dumps({"violations": [
        {"type": "silk_over_copper", "severity": "warning",
         "items": [{"description": "Silkscreen overlaps copper of pad 'U2.1'"}]}]}))
    r = Result("PCB-SILK-001", FAIL, "brd: 1 silkscreen-over-pad finding",
               violations=[{"key": "k1", "text": "U2: F.SilkS line covers U2.1"}])
    verify.gate([r], "brd", {}, ev)
    assert "[confirmed by kicad-cli DRC]" in r.violations[0]["text"]
    assert r.violations[0]["key"] == "k1"  # waiver keys stay untouched


def test_gate_is_silent_without_the_engine_or_off(tmp_path):
    r = Result("PCB-SILK-001", FAIL, "brd: 1 silkscreen-over-pad finding",
               violations=[{"key": "k1", "text": "U2: F.SilkS line covers U2.1"}])
    verify.gate([r], "brd", {}, tmp_path)
    assert "[confirmed" not in r.violations[0]["text"]
    verify.gate([r], "brd", {"verify": {"second_source": "off"}}, tmp_path)
    assert "[confirmed" not in r.violations[0]["text"]


def test_disagreement_demotes_when_the_engine_says_routed(tmp_path):
    ev = tmp_path / "evidence"
    ev.mkdir()
    (ev / "brd.drc.json").write_text(json.dumps({"unconnected_items": []}))
    r = Result("KH-RT-001", FAIL, "brd: kicad-happy RT-001: 1 finding",
               violations=[{"key": "k1",
                            "text": "Unrouted net Net-(U7-FB) (4 pads) [C11, R12, R13, U7]"}])
    verify.gate([r], "brd", {}, ev)
    assert r.status == WARN
    assert "[kicad-cli DRC: net routed, contradicts]" in r.violations[0]["text"]
    assert r.violations[0]["key"] == "k1"  # waiver keys stay untouched


def test_disagreement_keeps_a_claim_the_engine_confirms(tmp_path):
    ev = tmp_path / "evidence"
    ev.mkdir()
    (ev / "brd.drc.json").write_text(json.dumps({"unconnected_items": [
        {"description": "Missing connection between items",
         "items": [{"description": "Track [row2] on F.Cu, length 2.27 mm"}]}]}))
    r = Result("KH-RT-001", FAIL, "brd: kicad-happy RT-001: 2 findings",
               violations=[{"key": "k1", "text": "Unrouted net row2 (2 pads) [SW2, U1]"},
                           {"key": "k2", "text": "Unrouted net Net-(U7-FB) (4 pads) [C11, U7]"}])
    verify.gate([r], "brd", {}, ev)
    assert r.status == FAIL
    assert "contradicts" not in r.violations[0]["text"]
    assert "contradicts" in r.violations[1]["text"]


def test_disagreement_is_silent_without_the_engine_or_off(tmp_path):
    ev = tmp_path / "evidence"
    ev.mkdir()
    (ev / "brd.drc.json").write_text(json.dumps({"unconnected_items": []}))
    r = Result("KH-RT-001", FAIL, "brd: kicad-happy RT-001: 1 finding",
               violations=[{"key": "k1", "text": "Unrouted net Net-(U7-FB) (4 pads) [C11, U7]"}])
    verify.gate([r], "brd", {"verify": {"second_source": "off"}}, ev)
    assert r.status == FAIL
    assert "contradicts" not in r.violations[0]["text"]
    other = Result("KH-RT-001", FAIL, "other: kicad-happy RT-001: 1 finding",
                   violations=[{"key": "k1", "text": "Unrouted net Net-(U7-FB) (4 pads) [C11, U7]"}])
    verify.gate([other], "brd", {}, ev)
    assert other.status == FAIL
    assert "contradicts" not in other.violations[0]["text"]


def _kicad_ok():
    try:
        subprocess.run([config.KICAD_CLI, "version"], capture_output=True, timeout=120, check=True)
        return True
    except Exception:
        return False


def _probe_project(tmp_path, wired):
    """The consequence gate needs a schematic the engine actually loads, so the probe rides on the
    real smartRele fixture: a sheet added to the root, whose file is a copy of the root itself. It
    has no hierarchical label named FO_MISSING, so the ERC mismatch class is reproduced on a real
    project; the only variable is whether the parent wires the pin."""
    import fixtures
    proj = fixtures.copy_of(fixtures.rele_board(), tmp_path / "rele")
    root = proj / "rele-esp12f.kicad_sch"
    src = root.read_text(encoding="utf-8")
    (proj / "probe.kicad_sch").write_text(src)
    sheet = "\t(sheet (at 300 200) (size 40 40)\n"
    sheet += "\t\t(pin \"FO_MISSING\" (at 340 220 0)\n"
    sheet += "\t\t\t(uuid f0f0f0f0-0000-0000-0000-0000000000aa))\n"
    sheet += "\t\t(property \"Sheetname\" \"probe\")\n"
    sheet += "\t\t(property \"Sheetfile\" \"probe.kicad_sch\")\n"
    sheet += "\t)\n"
    if wired:
        sheet += "\t(wire (pts (xy 340 220) (xy 350 220)) (stroke (width 0) (type default)))\n"
    assert "(sheet_instances" in src
    root.write_text(src.replace("(sheet_instances", sheet + "(sheet_instances", 1))
    return root


@pytest.mark.skipif(not _kicad_ok(), reason="kicad-cli not available")
def test_unwired_sheet_pin_becomes_hygiene(tmp_path):
    root = _probe_project(tmp_path, wired=False)
    res = kicad_cli.erc(root, "brd", None, {})
    erc = next(r for r in res if r.check_id == "PCB-ERC-001")
    if erc.outcome is not None:
        pytest.skip("ERC did not run")
    hyg = next(r for r in res if r.check_id == "PCB-HYGIENE-001")
    assert not any("hier_label_mismatch" in v["text"] for v in erc.violations)
    assert any("FO_MISSING" in v["text"] and "drawing hygiene" in v["text"] for v in hyg.violations)


@pytest.mark.skipif(not _kicad_ok(), reason="kicad-cli not available")
def test_wired_sheet_pin_stays_a_connection_error(tmp_path):
    root = _probe_project(tmp_path, wired=True)
    res = kicad_cli.erc(root, "brd", None, {})
    erc = next(r for r in res if r.check_id == "PCB-ERC-001")
    if erc.outcome is not None:
        pytest.skip("ERC did not run")
    assert any("hier_label_mismatch" in v["text"] for v in erc.violations)
