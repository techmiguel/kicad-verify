"""What a new user sees the first time: no question a board cannot answer, no warning dressed as a
defect, every blocker with its findings and the key to accept them, and `kicadverify accept`."""
import json
import types

import yaml

from kicadverify import cli, config, ship
from kicadverify.checks import board as board_mod
from kicadverify.checks import isolation, parity
from kicadverify.report import FAIL, PASS, WARN


def _fp(ref, name, pads, value="", layers=("F.Cu", "F.Mask")):
    return {"ref": ref, "name": name, "value": value, "attr": [], "dnp": False, "models": [],
            "pads": [{"number": n, "net": net, "type": ty, "drill": d, "drill2": None, "x": 0.0, "y": 0.0,
                      "size": (1.0, 1.0), "layers": list(layers)} for n, net, ty, d in pads]}


# ---------------------------------------------------------------- questions a board answers itself
def test_no_barrier_needed_when_nothing_points_to_more_than_60_v():
    b = {"footprints": [_fp("U1", "Package_SO:SOIC-8", [("1", "+5V", "smd", None)], "LM358"),
                        _fp("R1", "R:R_0603", [("1", "/LED_STRIP_L", "smd", None)], "1k")]}
    r = isolation.run(b, None, "t", {})[0]
    assert r.status == PASS and "no barrier needed" in r.detail


def test_mains_parts_or_nets_still_ask_for_the_barriers():
    relay = {"footprints": [_fp("K1", "Relay_THT:Relay_SPDT", [("1", "/COIL", "thru_hole", 1.0)], "G5RL")]}
    r = isolation.run(relay, None, "t", {})[0]
    assert r.status != PASS and "K1" in r.detail
    mains = {"footprints": [_fp("J1", "TerminalBlock:TB_1x2", [("1", "/L_IN", "thru_hole", 1.2),
                                                               ("2", "/N", "thru_hole", 1.2)])]}
    r = isolation.run(mains, None, "t", {})[0]
    assert r.status != PASS and "/L_IN" in r.detail
    hv = {"footprints": [_fp("C1", "C:C_1210", [("1", "+400V", "smd", None)], "100n")]}
    assert isolation.run(hv, None, "t", {})[0].status != PASS


def test_keepout_needs_no_input_on_a_board_without_mounting_holes(tmp_path):
    b = {"footprints": [_fp("R1", "Resistor_SMD:R_0603", [("1", "A", "smd", None)])], "tracks": [], "vias": []}
    res = {r.check_id: r for r in board_mod.run(b, "t", {"root": tmp_path, "params": {}, "pins": {}})}
    assert res["PCB-KEEPOUT-001"].status == PASS
    # a footprint made only of a screw-sized hole is a mounting hole under another name: still asked
    b["footprints"].append(_fp("X1", "Custom:M3", [("1", "", "np_thru_hole", 3.2)]))
    res = {r.check_id: r for r in board_mod.run(b, "t", {"root": tmp_path, "params": {}, "pins": {}})}
    assert res["PCB-KEEPOUT-001"].status != PASS


def test_logos_need_no_footprint_approval(tmp_path):
    b = {"footprints": [_fp("G1", "Board:CE_logo", []), _fp("U2", "Vendor:X_Custom", [("1", "A", "smd", None)]),
                        _fp("BT1", "Battery:BatteryHolder_X", [("1", "A", "thru_hole", 1.0)])],
         "tracks": [], "vias": []}
    res = {r.check_id: r for r in board_mod.run(b, "t", {"root": tmp_path, "params": {}, "pins": {}})}
    assert [v["text"] for v in res["PCB-FOOT-001"].violations] == ["Vendor:X_Custom"]


def test_requirements_with_nothing_declared_are_listed_as_not_checked(tmp_path):
    d = tmp_path / "verification" / "pcb"
    d.mkdir(parents=True)
    (d / "pins.yaml").write_text("# U1: {1: GND}\n", encoding="utf-8")
    proj = config.load_project(tmp_path)
    ids = {r["id"] for r in proj["requirements"]}
    assert "PCB-PINS-001" not in ids and "PCB-HOLE-001" not in ids
    why = {e["id"]: e["reason"] for e in proj["excluded"]}
    assert "PART-PINOUT-001" in why["PCB-PINS-001"] and "params.mounting_holes" in why["PCB-HOLE-001"]
    (d / "pins.yaml").write_text("U1: {1: GND}\n", encoding="utf-8")
    assert "PCB-PINS-001" in {r["id"] for r in config.load_project(tmp_path)["requirements"]}


# ---------------------------------------------------------------- pins a part does not use
def test_unused_pins_and_library_pairings_are_not_pin_map_findings():
    nc = {"1": {"name": "VDD", "type": "power_in"}, "2": {"name": "NC", "type": "no_connect"},
          "3": {"name": "SBU1", "type": "bidirectional"}}
    nl = {"components": {"U1": {"value": "X", "footprint": "P:X", "pins": nc}},
          "pin_net": {("U1", "1"): "+3V3", ("U1", "2"): "unconnected-(U1-NC-Pad2)",
                      ("U1", "3"): "unconnected-(U1-SBU1-Pad3)"}}
    b = {"footprints": [_fp("U1", "P:X", [("1", "+3V3", "smd", None)], "X")]}
    assert parity.run(b, nl, "t")[1].status == PASS
    # a sensor whose library symbol leaves its do-not-connect pads out, on the footprint it names
    pins = {"1": {"name": "VDD", "type": "power_in"}, "2": {"name": "GND", "type": "power_in"}}
    nl = {"components": {"U5": {"value": "S", "footprint": "Sensor:S", "pins": pins, "lib": "Sensor_Gas",
                                "part": "S"}},
          "pin_net": {("U5", "1"): "+3V3", ("U5", "2"): "GND"}}
    b = {"footprints": [_fp("U5", "Sensor:S", [("1", "+3V3", "smd", None), ("2", "GND", "smd", None),
                                               ("3", "", "smd", None)], "S")]}
    lib = types.SimpleNamespace(get=lambda lid: {"pins": pins, "footprint": "Sensor:S", "fp_filters": []}
                                if lid == "Sensor_Gas:S" else None)
    orig = parity._library
    try:
        parity._library = lambda params: lib
        assert parity.run(b, nl, "t")[1].status == PASS
        parity._library = lambda params: None
        assert parity.run(b, nl, "t")[1].status == WARN
    finally:
        parity._library = orig


# ---------------------------------------------------------------- USB at full speed
def test_full_speed_pair_layer_changes_are_not_findings():
    def tr(net, layer, x):
        return {"net": net, "layer": layer, "start": (x, 0.0), "end": (x, 10.0), "width": 0.2}
    b = {"footprints": [_fp("U1", "P:QFN", [("1", "/USB_D+", "smd", None), ("2", "/USB_D-", "smd", None)],
                            "CP2102N")],
         "tracks": [tr("/USB_D+", "F.Cu", 0), tr("/USB_D-", "F.Cu", 1), tr("/USB_D-", "B.Cu", 1)],
         "vias": [{"net": "/USB_D-", "pos": (1.0, 5.0), "size": 0.6, "drill": 0.3}]}
    r = board_mod.usb_skew(b, "t", {})
    assert r.status in (PASS, WARN) and not any("via" in v["text"] or "routed on" in v["text"] for v in r.violations)


# ---------------------------------------------------------------- the ship text and accept
def _rep(design="d"):
    req = [{"id": "CIR-ROLE-001", "status": "FAILED", "severity": "warning",
            "findings": [{"check": "CIR-ROLE-001", "key": "k1", "status": "WARN", "text": "SDA has no pull-up"}]},
           {"id": "PCB-DRC-001", "status": "FAILED", "severity": "error",
            "findings": [{"check": "PCB-DRC-001", "key": "k2", "status": "FAIL", "text": "[error] clearance"}]},
           {"id": "CIR-POL-001", "status": "NOT_VERIFIABLE", "severity": None, "findings": [],
            "coverage": {"unchecked": [{"key": "k3", "text": "C1: voltage unknown"}]}}]
    blockers = [{"id": r["id"], "status": r["status"], "reason": r["id"] + " reason", "action": "do"} for r in req]
    return {"design_hash": design, "results": [{"check": "CIR-POL-001", "coverage": {"unchecked": [{"key": "k3"}]}}],
            "verification": {"requirements": req, "excluded": [{"id": "PCB-PINS-001", "reason": "none listed"}],
                             "gates": {"fab": {"pass": False, "blockers": blockers}}}}


def test_ship_text_groups_defects_warnings_and_inputs_with_their_keys():
    prof = {"name": "p", "source": {"confirmed": True}}
    ready, reasons, items = ship.verdict_items(_rep(), prof, "full")
    assert not ready and [b["kind"] for b in items] == ["warning", "defect", "input"]
    man = {"verdict": "NOT READY", "fab": "jlcpcb", "profile": prof, "design_hash": "ab" * 32,
           "blocking": reasons, "blockers": items, "files": {}, "not_covered": ["x"], "upload": "",
           "not_checked": [{"id": "PCB-PINS-001", "reason": "none listed"}]}
    t = ship.text(man)
    assert t.index("to fix") < t.index("PCB-DRC-001") < t.index("to review") < t.index("CIR-ROLE-001")
    assert "[k1]" in t and "[k2]" in t and "unchecked: C1" in t and "Not checked on this board: PCB-PINS-001" in t


def test_accept_writes_one_waiver_per_finding_and_never_bulk_accepts_a_fail(tmp_path, monkeypatch):
    d = tmp_path / "verification" / "pcb"
    (d / "reports").mkdir(parents=True)
    (d / "waivers.yaml").write_text("# comment\nwaivers: []\n", encoding="utf-8")
    monkeypatch.setattr(config, "design_hash", lambda root: "d")
    (d / "reports" / "verify_report.json").write_text(json.dumps(_rep()), encoding="utf-8")
    proj = config.load_project(tmp_path)

    def run(**kw):
        a = types.SimpleNamespace(keys=[], check=[], warnings=False, reason="fine", by="me", expires=None)
        a.__dict__.update(kw)
        return cli._accept(config.load_project(tmp_path), a)
    assert run(warnings=True) == 0
    got = yaml.safe_load((d / "waivers.yaml").read_text())["waivers"]
    assert [(w["check"], w["key"]) for w in got] == [("CIR-ROLE-001", "k1")]  # the FAIL stays
    assert run(keys=["k3"]) == 0 and run(keys=["k2"]) == 0
    got = yaml.safe_load((d / "waivers.yaml").read_text())["waivers"]
    assert {(w["check"], w["key"]) for w in got} == {("CIR-ROLE-001", "k1"), ("CIR-POL-001", "k3"),
                                                       ("PCB-DRC-001", "k2")}
    assert (d / "waivers.yaml").read_text().startswith("# comment")
    assert run(keys=["nope"]) != 0
    monkeypatch.setattr(config, "design_hash", lambda root: "changed")
    assert run(keys=["k1"]) != 0  # keys from an older design are not accepted
    assert proj["waivers"] == []
