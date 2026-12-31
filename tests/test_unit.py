"""Unit tests that need neither KiCad nor network."""

import json
from pathlib import Path

from kicadverify import cli, netlist, review, sexp, waivers
from kicadverify.checks import circuit, fab, parity
from kicadverify.report import FAIL, PASS, WARN, Result


def test_sexp_parses_strings_and_escapes():
    t = sexp.parse('(a "x y" (b 1 2) (c "q\\"r"))')
    assert t[0] == "a" and t[1] == "x y" and sexp.child(t, "b") == ["b", "1", "2"]
    assert sexp.child(t, "c")[1] == 'q"r'


def test_parse_value():
    assert netlist.parse_value("4k7") == 4700
    assert abs(netlist.parse_value("100nF") - 1e-7) < 1e-15
    assert netlist.parse_value("220") == 220
    assert netlist.parse_value("10M") == 10e6
    assert netlist.parse_value("R47") is None or abs(netlist.parse_value("R47") - 0.47) < 1e-9


def test_same_value():
    f = netlist.same_value
    assert f("4k7", "4.7k") and f("4700", "4k7") and f("100n", "100nF") and f("220", "220Ω") and f("10K", "10k")
    assert f("470uF 10V", "470uF  10v") and f("AMS1117-3.3", "AMS1117-3.3") and f("", "")
    assert f("10k 1%", "10k 1 %") and f("100nF/50V", "100n 50V") and f("2k2", "2.2k") and f("1µF", "1uF")
    assert not f("220", "330") and not f("1M", "1m") and not f("470uF 10V", "470uF 4V")
    assert not f("AMS1117-3.3", "AMS1117-1.8") and not f("10k", "")


def test_parity_compares_values():
    pins = {"1": {"name": "", "type": "passive"}, "2": {"name": "", "type": "passive"}}
    nl = {"components": {"R9": {"value": "220", "footprint": "R:R_0603", "pins": pins},
                         "R1": {"value": "10k", "footprint": "R:R_0603", "pins": pins}},
          "pin_net": {("R9", "1"): "A", ("R9", "2"): "B", ("R1", "1"): "A", ("R1", "2"): "C"}}

    def board(r9, r1):
        def fp(ref, val, n2):
            return {"ref": ref, "name": "R:R_0603", "value": val, "attr": [],
                    "pads": [{"number": "1", "net": "A", "type": "smd"}, {"number": "2", "net": n2, "type": "smd"}]}
        return {"footprints": [fp("R9", r9, "B"), fp("R1", r1, "C")]}

    ok = parity.run(board("220Ω", "10K"), nl, "t")[0]
    assert ok.status == PASS, ok.violations
    bad = parity.run(board("330", "10k"), nl, "t")[0]
    assert bad.status == FAIL and [v["text"] for v in bad.violations] == ["R9: value 330 on PCB vs 220 in schematic"]


def test_rated_voltage():
    assert netlist.rated_voltage({"value": "22uF 10V", "fields": {}}) == 10
    assert netlist.rated_voltage({"value": "100nF", "fields": {"Voltage": "50V"}}) == 50


def test_net_voltage_from_name():
    f = circuit.net_voltage_from_name
    assert f("+3V3") == 3.3 and f("/+5V") == 5 and f("GND") == 0 and f("AGND") == 0
    assert f("VBUS") == 5 and f("+1V8_RF") == 1.8 and f("/RELAY") is None and f("Net-(D2-K)") is None
    assert f("-12V") == -12 and f("/-5V") == -5 and f("-3V3") == -3.3  # read as positive before
    assert f("V-12V") == -12 and f("/pwr/V-3V3") == -3.3 and f("VCC_3V3") == 3.3 and f("VIN_12V") == 12


def test_fixed_regulator_vout():
    f = circuit.fixed_regulator_vout
    assert f("AMS1117-3.3") == 3.3 and f("AMS1117-1.8") == 1.8 and f("LM7805") == 5
    assert f("XC6206P332MR") == 3.3 and f("HT7333") == 3.3 and f("ESP-12F") is None
    assert f("HT7550-1") == 5.0 and f("HT7136") == 3.6  # megadesk: HT75 series, 50 = 5.0 V


def _nl(comps, nets):
    pin_net = {(n["ref"], n["pin"]): name for name, nodes in nets.items() for n in nodes}
    for r, c in comps.items():
        c.setdefault("ref", r)
        c.setdefault("fields", {})
        c.setdefault("description", "")
        c.setdefault("datasheet", "")
        c.setdefault("lib", "Device")
    return {"components": comps, "nets": nets, "pin_net": pin_net}


def _led_board(anode_net, cathode_net, r_value="1k"):
    comps = {
        "D1": {"value": "LED red", "part": "LED", "pins": {"1": {"name": "K", "type": "passive"},
                                                           "2": {"name": "A", "type": "passive"}}},
        "R1": {"value": r_value, "part": "R", "pins": {"1": {"name": "", "type": "passive"},
                                                       "2": {"name": "", "type": "passive"}}},
    }
    nets = {"+3V3": [{"ref": "R1", "pin": "1", "name": "", "type": "passive"}],
            "Net-(D1-A)": [{"ref": "R1", "pin": "2", "name": "", "type": "passive"}],
            "GND": []}
    nets[anode_net].append({"ref": "D1", "pin": "2", "name": "A", "type": "passive"})
    nets[cathode_net].append({"ref": "D1", "pin": "1", "name": "K", "type": "passive"})
    return _nl(comps, nets)


def _clamp_board(value):
    comps = {"D4": {"value": value, "part": "TVS", "pins": {"1": {"name": "K", "type": "passive"},
                                                           "2": {"name": "A", "type": "passive"}}}}
    nets = {"+5V": [{"ref": "D4", "pin": "2", "name": "A", "type": "passive"}],
            "GND": [{"ref": "D4", "pin": "1", "name": "K", "type": "passive"}]}
    return _nl(comps, nets)


def test_bidirectional_tvs_is_not_flagged_as_reversed():
    ok, _ = circuit.run(_clamp_board("SMBJ5.0CA"), "t", {})
    assert _status(ok, "CIR-POL-001") == PASS
    uni, _ = circuit.run(_clamp_board("SMBJ5.0A"), "t", {})
    assert _status(uni, "CIR-POL-001") == FAIL


def _status(results, cid):
    return next(r.status for r in results if r.check_id == cid)


def test_legacy_kicad5_project_gets_a_migration_hint(capsys, tmp_path):
    (tmp_path / "old-board.pro").write_text("[$Histograms]\n")
    assert cli.main(["verify", str(tmp_path)]) == cli.EXIT_NO_PROJECT
    err = capsys.readouterr().err
    assert "old-board.pro" in err and "KiCad 5" in err and "KiCad 6" in err


def test_led_polarity_and_current():
    ok, _ = circuit.run(_led_board("Net-(D1-A)", "GND"), "t", {})
    assert _status(ok, "CIR-POL-001") == PASS and _status(ok, "CIR-LED-001") == PASS
    rev, _ = circuit.run(_led_board("GND", "Net-(D1-A)"), "t", {})
    assert _status(rev, "CIR-POL-001") == FAIL
    hot, _ = circuit.run(_led_board("Net-(D1-A)", "GND", "10"), "t", {})
    assert _status(hot, "CIR-LED-001") == FAIL


def _rgb_board(r_value="1k"):
    """Common-anode RGB LED on +3V3, one resistor per cathode to a GPIO; a 10k pull-up also on +3V3."""
    pas = {"name": "", "type": "passive"}
    comps = {"D1": {"value": "LED_RGB_CA", "part": "LED_RGB", "description": "RGB LED, red/green/blue/anode",
                    "pins": {"1": {"name": "RK", "type": "passive"}, "2": {"name": "GK", "type": "passive"},
                             "3": {"name": "BK", "type": "passive"}, "4": {"name": "A", "type": "passive"}}},
             "R9": {"value": "10k", "part": "R", "pins": {"1": dict(pas), "2": dict(pas)}},
             "U1": {"value": "MCU", "part": "MCU", "pins": {str(i): {"name": f"IO{i}", "type": "bidirectional"}
                                                            for i in range(1, 5)}}}
    nets = {"+3V3": [{"ref": "D1", "pin": "4", "name": "A", "type": "passive"},
                     {"ref": "R9", "pin": "1", **pas}],
            "/EN": [{"ref": "R9", "pin": "2", **pas},
                    {"ref": "U1", "pin": "4", "name": "IO4", "type": "bidirectional"}]}
    for i, (col, ref) in enumerate((("R", "R10"), ("G", "R11"), ("B", "R12")), start=1):
        comps[ref] = {"value": r_value, "part": "R", "pins": {"1": dict(pas), "2": dict(pas)}}
        nets[f"/LED_{col}K"] = [{"ref": "D1", "pin": str(i), "name": f"{col}K", "type": "passive"},
                                {"ref": ref, "pin": "2", **pas}]
        nets[f"/LED_{col}"] = [{"ref": ref, "pin": "1", **pas},
                               {"ref": "U1", "pin": str(i), "name": f"IO{i}", "type": "bidirectional"}]
    return _nl(comps, nets)


def test_rgb_led_one_channel_per_cathode():
    res, _ = circuit.run(_rgb_board(), "t", {})
    led = next(r for r in res if r.check_id == "CIR-LED-001")
    assert led.coverage["total"] == 3 and not led.coverage["unchecked"]
    assert _status(res, "CIR-POL-001") == PASS and led.status in (PASS, WARN)
    assert not any("R9" in v["text"] for v in led.violations)  # the pull-up on the anode rail is not in series
    hot, _ = circuit.run(_rgb_board("10"), "t", {})
    assert _status(hot, "CIR-LED-001") == FAIL


def test_parity_ignores_artwork_and_mechanical_footprints():
    pins = {"1": {"name": "", "type": "passive"}, "2": {"name": "", "type": "passive"}}
    nl = {"components": {"R9": {"value": "220", "footprint": "R:R_0603", "pins": pins}},
          "pin_net": {("R9", "1"): "A", ("R9", "2"): "B"}}

    def fp(ref, name, pads):
        return {"ref": ref, "name": name, "value": "220" if ref == "R9" else "", "attr": [], "pads": pads}

    board = {"footprints": [
        fp("R9", "R:R_0603", [{"number": "1", "net": "A", "type": "smd"}, {"number": "2", "net": "B", "type": "smd"}]),
        fp("ART1", "Custom:logo", []),                                   # artwork: no pads at all
        fp("H1", "Custom:screw_hole", [{"number": "1", "net": "", "type": "np_thru_hole"}]),
        fp("X1", "Connector:USB", [{"number": "1", "net": "VBUS", "type": "smd"}]),
    ]}
    ok = parity.run(board, nl, "t")[0]
    assert ok.status == FAIL and [v["text"] for v in ok.violations] == ["X1: on the PCB, not in the schematic"]


def test_led_without_series_resistor_suggests_an_e12_value():
    pas = {"name": "", "type": "passive"}
    comps = {"D1": {"value": "LED red", "part": "LED",
                    "pins": {"1": {"name": "K", "type": "passive"}, "2": {"name": "A", "type": "passive"}}}}
    nets = {"+3V3": [{"ref": "D1", "pin": "2", "name": "A", **pas}],
            "GND": [{"ref": "D1", "pin": "1", "name": "K", **pas}]}
    res, _ = circuit.run(_nl(comps, nets), "t", {})
    led = next(r for r in res if r.check_id == "CIR-LED-001")
    assert _status(res, "CIR-POL-001") == PASS and _status(res, "CIR-LED-001") == WARN
    text = next(v["text"] for v in led.violations)
    assert "150 Ω" in text and "10 mA" in text and "3.3 V" in text  # (3.3 V - 2 V) / 10 mA = 130 Ω -> 150 Ω


def test_led_no_headroom_says_a_resistor_cannot_fix_it():
    pas = {"name": "", "type": "passive"}
    comps = {"D1": {"value": "LED red", "part": "LED",
                    "pins": {"1": {"name": "K", "type": "passive"}, "2": {"name": "A", "type": "passive"}}}}
    nets = {"+1V8": [{"ref": "D1", "pin": "2", "name": "A", **pas}],
            "GND": [{"ref": "D1", "pin": "1", "name": "K", **pas}]}
    res, _ = circuit.run(_nl(comps, nets), "t", {})
    text = next(r for r in res if r.check_id == "CIR-LED-001").violations[0]["text"]
    assert "none can work" in text

def test_routed_slots_are_not_round_holes(tmp_path):
    drl = tmp_path / "x-NPTH.drl"
    drl.write_text("M48\nMETRIC\nT1C0.580\nT2C0.660\n%\nG90\nG05\nT2\nX96.25Y-116.0\n"
                   "T1\nX103.54Y-116.0G85X103.96Y-116.0\nG05\nM30\n")
    holes, decimal = fab._drill_holes([drl])
    assert holes == [(0.66, 96.25, -116.0)] and decimal


def test_regulator_mismatch():
    comps = {"U1": {"value": "AMS1117-1.8", "part": "AMS1117", "pins": {
        "1": {"name": "GND", "type": "power_in"}, "2": {"name": "VO", "type": "power_out"},
        "3": {"name": "VI", "type": "power_in"}}}}
    nets = {"GND": [{"ref": "U1", "pin": "1", "name": "GND", "type": "power_in"}],
            "+3V3": [{"ref": "U1", "pin": "2", "name": "VO", "type": "power_out"}],
            "+5V": [{"ref": "U1", "pin": "3", "name": "VI", "type": "power_in"}]}
    res, _ = circuit.run(_nl(comps, nets), "t", {})
    assert _status(res, "CIR-REG-001") == FAIL


def test_waiver_silences_one_finding_only():
    r = Result("X", FAIL, "d", violations=[{"key": "a", "text": "A"}, {"key": "b", "text": "B"}])
    waivers.apply([r], [{"check": "X", "key": "a", "reason": "ok", "date": "2026-01-01"}])
    assert r.status == FAIL and [v["key"] for v in r.violations] == ["b"]
    waivers.apply([r], [{"check": "X", "key": "b", "reason": "ok", "date": "2026-01-01"}])
    assert r.status == PASS


def test_evidence_must_be_verbatim(tmp_path):
    (tmp_path / "f.txt").write_text('pin "EN" connected to\n  R1 pull-up', encoding="utf-8")
    ok, _ = review.check_evidence({"file": "f.txt", "quote": "EN connected to R1 pull-up"}, tmp_path, tmp_path)
    assert ok
    bad, why = review.check_evidence({"file": "f.txt", "quote": "EN connected to R2 pull-up"}, tmp_path, tmp_path)
    assert not bad and "not found" in why
    short, _ = review.check_evidence({"file": "f.txt", "quote": "EN"}, tmp_path, tmp_path)
    assert not short


def _fp(ref, name, pads, attr=(), value=""):
    return {"ref": ref, "name": name, "value": value, "attr": list(attr), "dnp": False, "models": [],
            "pads": [{"number": n, "net": net, "type": ty, "drill": 1.0 if "hole" in ty else None, "drill2": None,
                      "x": 0.0, "y": 0.0, "size": (1.0, 1.0), "layers": ["F.Cu"]} for n, net, ty in pads]}


def test_foot_001_ships_kicad_library_defaults(tmp_path):
    from kicadverify.checks import board
    b = {"footprints": [_fp("R1", "Resistor_SMD:R_0603_1608Metric", [("1", "A", "smd")]),
                        _fp("U2", "Vendor:X_Custom_Pack", [("1", "A", "smd")])], "tracks": [], "vias": []}
    res = {r.check_id: r for r in board.run(b, "t", {"root": tmp_path, "params": {}, "pins": {}})}
    foot = res["PCB-FOOT-001"]
    assert foot.status == WARN  # only the footprint beyond the shipped KiCad defaults is left
    assert [v["text"] for v in foot.violations] == ["Vendor:X_Custom_Pack"]
    d = tmp_path / "verification" / "pcb"
    d.mkdir(parents=True)
    (d / "approved_footprints.txt").write_text("Vendor:X_Custom_Pack\n", encoding="utf-8")
    res = {r.check_id: r for r in board.run(b, "t", {"root": tmp_path, "params": {}, "pins": {}})}
    assert res["PCB-FOOT-001"].status == PASS


def test_pinmap_accepts_symbol_pins_drawn_on_a_shared_pad():
    # a 4-pin push-button symbol (1/4 and 2/3 are the two contacts) on the 2-contact KMR2 footprint
    pins = {n: {"name": n, "type": "passive"} for n in "1234"}
    nl = {"components": {"SW1": {"value": "SW", "footprint": "B:KMR2", "pins": pins}},
          "pin_net": {("SW1", "1"): "GND", ("SW1", "4"): "GND", ("SW1", "2"): "/EN", ("SW1", "3"): "/EN"}}
    ok = {"footprints": [_fp("SW1", "B:KMR2", [("1", "GND", "smd"), ("1", "GND", "smd"),
                                                ("2", "/EN", "smd"), ("2", "/EN", "smd")], value="SW")]}
    r = parity.run(ok, nl, "t")[1]
    assert r.status == PASS, r.violations
    # a renumbered pad keeps its net but is no symbol pin: still a missing pad
    bad = {"footprints": [_fp("SW1", "B:KMR2", [("1", "GND", "smd"), ("2", "/EN", "smd"), ("9", "/EN", "smd")],
                              value="SW")]}
    nl["pin_net"] = {("SW1", "1"): "GND", ("SW1", "2"): "GND", ("SW1", "3"): "/EN", ("SW1", "4"): "/EN"}
    nl["components"]["SW1"]["pins"] = pins
    r = parity.run(bad, nl, "t")[1]
    assert r.status == FAIL
    # a QFN whose exposed pad (pin 33, GND) is missing from the footprint: pin 1 is GND too, on one pad
    qpins = {"1": {"name": "GND", "type": "power_in"}, "2": {"name": "IO", "type": "bidirectional"},
             "33": {"name": "GND", "type": "power_in"}}
    qnl = {"components": {"U1": {"value": "MCU", "footprint": "Q:QFN-32", "pins": qpins}},
           "pin_net": {("U1", "1"): "GND", ("U1", "2"): "/IO", ("U1", "33"): "GND"}}
    qfn = {"footprints": [_fp("U1", "Q:QFN-32", [("1", "GND", "smd"), ("2", "/IO", "smd")], value="MCU")]}
    r = parity.run(qfn, qnl, "t")[1]
    assert r.status == FAIL and "U1: symbol pin 33 (GND) has no pad" in r.violations[0]["text"]
    # a pin unconnected in the schematic without a pad (one header row of a module not used): a
    # warning to confirm, not a lost connection
    qnl["pin_net"][("U1", "33")] = "unconnected-(U1-GND-Pad33)"
    qfn["footprints"][0]["pads"][0]["net"] = "GND"
    r = parity.run(qfn, qnl, "t")[1]
    assert r.status == WARN and r.violations[0]["text"].endswith("(the pin is unconnected in the schematic)")


def test_parity_compares_kicad_derived_net_names_by_members():
    pins = {p: {"name": "VBUS", "type": "passive"} for p in ("A4", "A9", "B4", "B9")}
    pins["A1"] = {"name": "GND", "type": "passive"}
    nl = {"components": {"J3": {"value": "USB_C", "footprint": "C:USB", "pins": pins}},
          "pin_net": {**{("J3", p): "unconnected-(J3-VBUS-PadA4)" for p in ("A4", "A9", "B4", "B9")},
                      ("J3", "A1"): "GND"}}
    pads = [(p, "Net-(J3-VBUS-PadA4)", "smd") for p in ("A4", "A9", "B4", "B9")] + [("A1", "GND", "smd")]
    r = parity.run({"footprints": [_fp("J3", "C:USB", pads, value="USB_C")]}, nl, "t")[0]
    assert r.status == PASS, r.violations
    # the same name change with one pin moved to another net is a real difference
    pads[0] = ("A4", "GND", "smd")
    r = parity.run({"footprints": [_fp("J3", "C:USB", pads, value="USB_C")]}, nl, "t")[0]
    assert r.status == FAIL and len(r.violations) == 4


def test_parity_renamed_net_with_the_same_pins_is_one_warning():
    # DSP-ADAU1452: labels renamed in the schematic (/MAN_RESET) and the PCB never updated
    # (/ADAU1452/MAN_RST_IN). Same pins on both sides: one warning per net, not a FAIL per pin
    pins = {"1": {"name": "A", "type": "passive"}, "2": {"name": "B", "type": "passive"}}
    nl = {"components": {"R1": {"value": "10k", "footprint": "R:R_0603", "pins": pins},
                         "C1": {"value": "100n", "footprint": "C:C_0603", "pins": pins}},
          "pin_net": {("R1", "1"): "/MAN_RESET", ("C1", "1"): "/MAN_RESET",
                      ("R1", "2"): "GND", ("C1", "2"): "GND"}}
    fps = [_fp("R1", "R:R_0603", [("1", "/ADAU1452/MAN_RST_IN", "smd"), ("2", "GND", "smd")], value="10k"),
           _fp("C1", "C:C_0603", [("1", "/ADAU1452/MAN_RST_IN", "smd"), ("2", "GND", "smd")], value="100n")]
    r = parity.run({"footprints": fps}, nl, "t")[0]
    assert r.status == WARN and len(r.violations) == 1, r.violations
    assert "same pins" in r.violations[0]["text"] and "renamed net" in r.detail
    # the same rename with one pin moved to another net is a real difference
    fps[1]["pads"][0]["net"] = "GND"
    r = parity.run({"footprints": fps}, nl, "t")[0]
    assert r.status == FAIL, r.violations




def test_parity_project_library_fiducials_are_pcb_only():
    # DSP-ADAU1452 (FID-1MM-3MM) and OpenEVSE (FIDUCIAL-1X2.5): netless fiducials placed on the PCB only
    pins = {"1": {"name": "A", "type": "passive"}}
    nl = {"components": {"R1": {"value": "1k", "footprint": "R:R_0603", "pins": pins}},
          "pin_net": {("R1", "1"): "GND"}}
    fps = [_fp("R1", "R:R_0603", [("1", "GND", "smd")], value="1k"),
           _fp("FID1", "Lib:FID-1MM-3MM", [("1", None, "smd")]),
           _fp("X1", "Lib:FIDUCIAL-1X2.5", [("1", None, "smd")]),
           _fp("J9", "Lib:Header", [("1", None, "thru_hole")])]
    r = parity.run({"footprints": fps}, nl, "t")[0]
    assert [v["text"] for v in r.violations] == ["J9: on the PCB, not in the schematic"], r.violations

def test_parity_part_annotated_differently_is_one_warning():
    # OpenEVSE (an Eagle import): the schematic calls the relay DC_RELAY0, the PCB DC_RELAY. Same
    # footprint and value: one warning, and the nets on its pins compare by members, not as
    # differences on every pin it shares
    pins = {"1": {"name": "A", "type": "passive"}, "2": {"name": "B", "type": "passive"}}
    nl = {"components": {"K0": {"value": "RELAY", "footprint": "K:Relay", "pins": pins},
                         "R1": {"value": "1k", "footprint": "R:R_0603", "pins": pins}},
          "pin_net": {("K0", "1"): "Net-(K0-Pad1)", ("R1", "1"): "Net-(K0-Pad1)",
                      ("K0", "2"): "GND", ("R1", "2"): "GND"}}
    fps = [_fp("K", "K:Relay", [("1", "COIL", "thru_hole"), ("2", "GND", "thru_hole")], value="RELAY"),
           _fp("R1", "R:R_0603", [("1", "COIL", "smd"), ("2", "GND", "smd")], value="1k")]
    r = parity.run({"footprints": fps}, nl, "t")[0]
    assert r.status == WARN, r.violations
    assert [v["text"] for v in r.violations] == [
        "K on the PCB is K0 in the schematic (same footprint; annotation not applied to the PCB)"]
    assert r.violations[0]["status"] == WARN and "1 part annotated differently" in r.detail
    # another footprint is another part: both stay differences
    fps[0]["name"] = "K:Other"
    r = parity.run({"footprints": fps}, nl, "t")[0]
    assert r.status == FAIL and any("K0: in the schematic, missing on the PCB" in v["text"] for v in r.violations)

def test_model_and_padnet_skip_bodyless_and_mounting_footprints():
    from kicadverify.checks import board
    fps = [_fp("LOGO2", "LibreSolar:LIBRESOLAR_LOGO", [], ["through_hole"]),
           _fp("U1", "bitaxe:polarity", [], ["smd"]),
           _fp("J2", "bitaxe:Tag-Connect_TC2030-IDC-NL", [("1", "/EN", "connect")]),
           _fp("H1", "MountingHole:MountingHole_3.2mm_M3_Pad", [("1", None, "thru_hole")]),
           _fp("R1", "R:R_0603", [("1", "A", "smd"), ("2", None, "smd")])]
    b = {"footprints": fps, "tracks": [], "vias": []}
    res = {r.check_id: r for r in board.run(b, "t", {"root": ".", "params": {}, "pins": {}})}
    assert [v["text"] for v in res["PCB-MODEL-001"].violations] == ["R1 (R:R_0603)"]
    assert [v["text"] for v in res["PCB-PADNET-001"].violations] == ["R1.2"]


KICAD7_PCB = """(kicad_pcb (version 20221018) (generator pcbnew)
 (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (37 "F.SilkS" user "F.Silkscreen") (44 "Edge.Cuts" user))
 (net 0 "") (net 1 "GND")
 (footprint "Resistor_SMD:R_0603_1608Metric" (layer "F.Cu") (at 10 10)
  (fp_text reference "R7" (at 0 -1.4) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (fp_text value "4k7" (at 0 1.4) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (pad "1" smd roundrect (at -0.8 0) (size 0.8 0.95) (layers "F.Cu" "F.Paste" "F.Mask")
   (roundrect_rratio 0.25) (net 1 "GND"))
  (pad "2" smd roundrect (at 0.8 0) (size 0.8 0.95) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.25)))
)
"""


def test_kicad7_board_reads_reference_and_value_from_fp_text(tmp_path):
    # ulx3s is saved by KiCad 7: its footprints carry (fp_text reference ...), not (property "Reference"),
    # and every one of its 235 footprints was read as "?"
    from kicadverify.checks import board
    f = tmp_path / "k7.kicad_pcb"
    f.write_text(KICAD7_PCB, encoding="utf-8")
    fp = board.load(f)["footprints"][0]
    assert (fp["ref"], fp["value"]) == ("R7", "4k7")


KICAD9_PCB = """(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0")
 (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (4 "In1.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))
 (net 0 "")
 (net 1 "GND")
 (net 2 "+5V")
 (footprint "MountingHole:MountingHole_3.2mm_M3" (layer "F.Cu") (at 10 10) (property "Reference" "H1")
  (pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask")))
 (footprint "R:R_0603" (layer "F.Cu") (at 30 10) (property "Reference" "R1")
  (pad "1" smd rect (at 0 0) (size 0.8 0.8) (layers "F.Cu") (net 2 "+5V")))
 (segment (start 30 10) (end 40 10) (width 0.15) (layer "F.Cu") (net 2))
 (segment (start 8 12) (end 14 12) (width 0.3) (layer "In1.Cu") (net 1))
 (segment (start 8 11.5) (end 14 11.5) (width 0.3) (layer "B.Cu") (net 2))
 (via (at 10 13) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1)))"""


def test_kicad9_track_nets_resolve_through_the_net_table(tmp_path):
    from kicadverify.checks import board
    f = tmp_path / "k9.kicad_pcb"
    f.write_text(KICAD9_PCB, encoding="utf-8")
    b = board.load(f)
    assert [t["net"] for t in b["tracks"]] == ["+5V", "GND", "+5V"] and b["vias"][0]["net"] == "GND"
    res = {r.check_id: r for r in board.run(b, "t", {"root": tmp_path, "params": {"min_power_width_mm": 0.25},
                                                       "pins": {}})}
    # before: tracks were on nets "2" and "1", so no power net was found and the width check passed
    assert [v["text"] for v in res["PCB-WIDTH-001"].violations] == ["+5V: 0.15 mm (thin tracks reach R1.1)"]
    # the In1.Cu track under the screw head is not in the keep-out; the B.Cu track and the via are
    assert sorted(v["text"] for v in res["PCB-KEEPOUT-001"].violations) == [
        "H1: track +5V (B.Cu) inside the Ø6.0 mm keep-out [a track, under solder mask]",
        "H1: via GND inside the Ø6.0 mm keep-out"]
    # the GND via under the head of an unplated hole's screw warns; so does the +5V track, which the
    # solder mask covers: a review note, not a short until the mask wears through
    assert {v["text"].split(": ")[1].split()[1]: v.get("status", FAIL)
            for v in res["PCB-KEEPOUT-001"].violations} == {"+5V": WARN, "GND": WARN}
    assert res["PCB-KEEPOUT-001"].status == WARN


def test_padnet_leaves_pads_without_a_symbol_pin_to_pinmap():
    from kicadverify.checks import board
    # SCD41: the symbol has the used pins only; DNC pads 1-5 have no pin and no net
    fp = _fp("U5", "Sensor:SCD4x", [(str(n), None, "smd") for n in range(1, 6)] + [("6", "GND", "smd"),
                                                                                    ("7", None, "smd")])
    nl = {"components": {"U5": {"pins": {"6": {}, "7": {}}}}, "pin_net": {}}
    b = {"footprints": [fp], "tracks": [], "vias": []}
    res = {r.check_id: r for r in board.run(b, "t", {"root": ".", "params": {}, "pins": {}}, nl=nl)}
    assert [v["text"] for v in res["PCB-PADNET-001"].violations] == ["U5.7"]  # a pin of the symbol, no net
    res = {r.check_id: r for r in board.run(b, "t", {"root": ".", "params": {}, "pins": {}})}
    assert len(res["PCB-PADNET-001"].violations) == 6  # without the schematic every open pad is reported


def test_evidence_paths_are_relative_also_beside_the_project(tmp_path):
    from kicadverify import evidence
    (tmp_path / "hardware" / "kicad").mkdir(parents=True)
    (tmp_path / "hardware" / "fab").mkdir()
    f = tmp_path / "hardware" / "fab" / "x.zip"
    f.write_bytes(b"x")
    root = tmp_path / "hardware" / "kicad"
    assert evidence.rel(f, root) == "../fab/x.zip"  # the same key on every checkout
    assert evidence.rel(root / "a.kicad_pcb", root) == "a.kicad_pcb"


def test_profile_from_fab_kicad_rules(tmp_path, capsys):
    from kicadverify import cli, fabimport
    # a KiCad 5 fab template (as the OSH Park 4-layer one): renamed copper layers, setup minima and the
    # fab minimum in a net class
    pcb = tmp_path / "Fab-4Layer.kicad_pcb"
    pcb.write_text("""(kicad_pcb (version 20171130)
 (layers (0 Front signal) (1 In1.Cu signal) (2 In2.Cu signal) (31 Back signal) (44 Edge.Cuts user))
 (setup (trace_min 0.127) (via_min_size 0.4572) (via_min_drill 0.254) (edge_clearance 0))
 (net_class Default "default" (clearance 0.2) (trace_width 0.25))
 (net_class Min "fab minimum" (clearance 0.127) (trace_width 0.127)))""")
    prof, notes = fabimport.profile_from(pcb, "fab-4")
    assert {k: v for k, v in prof.items() if k != "source"} == {
        "name": "fab-4", "layers_max": 4, "min_spacing_mm": 0.127, "min_track_mm": 0.127,
        "min_via_annular_mm": 0.1016, "min_via_diameter_mm": 0.4572, "min_via_drill_mm": 0.254}
    assert notes["min_via_annular_mm"].startswith("derived") and prof["source"]["confirmed"] is False
    # custom rules: only those without a condition are fab-wide minima; mil converted
    dru = tmp_path / "fab.kicad_dru"
    dru.write_text("""(version 1)
(rule "Fab min track" (constraint track_width (min 5mil)))
(rule "Fab holes" (constraint hole_size (min 0.3mm)) (constraint hole_to_hole (min 0.5mm)))
(rule "Power only" (condition "A.NetClass == 'PWR'") (constraint track_width (min 1mm)))""")
    prof, _ = fabimport.profile_from(dru)
    assert prof["min_track_mm"] == 0.127 and prof["min_via_drill_mm"] == 0.3 == prof["min_pth_drill_mm"]
    assert prof["min_hole_to_hole_mm"] == 0.5
    # a KiCad 6+ project: zeros mean "not set"
    pro = tmp_path / "fab.kicad_pro"
    pro.write_text('{"board": {"design_settings": {"rules": {"min_clearance": 0.1, "min_track_width": 0.09,'
                   ' "min_copper_edge_clearance": 0.0, "min_through_hole_diameter": 0.2}}}}')
    prof, _ = fabimport.profile_from(pro)
    assert "min_copper_to_edge_mm" not in prof and prof["min_spacing_mm"] == 0.1
    # a KiCad 6+ board keeps its rules in the .kicad_pro beside it
    new_pcb = tmp_path / "fab.kicad_pcb"
    new_pcb.write_text('(kicad_pcb (version 20240108) (generator "pcbnew"))')
    assert fabimport.profile_from(new_pcb)[0]["min_spacing_mm"] == 0.1
    lone = tmp_path / "lone" / "x.kicad_pcb"
    lone.parent.mkdir()
    lone.write_text('(kicad_pcb (version 20240108))')
    assert cli.main(["profiles", "--from", str(lone)]) == 2
    capsys.readouterr()
    assert cli.main(["profiles", "--from", str(pcb), "--name", "fab-4"]) == 0
    out = capsys.readouterr().out
    assert "name: fab-4" in out and "not in the file" in out and "min_copper_to_edge_mm" in out


def test_dfm_tolerance_of_a_tenth_of_a_mil():
    from kicadverify.checks import dfm
    prof = {"name": "t", "source": {"ref": "t"}, "min_via_annular_mm": 0.1016}  # 4 mil
    b = {"copper_layers": ["F.Cu", "B.Cu"], "thickness": 1.6, "outline_bbox": None, "tracks": [],
         "footprints": [], "edge_segments": [],
         "vias": [{"net": "A", "pos": (0, 0), "drill": 0.3, "size": 0.5},     # 0.1 mm ring: 1.6 µm short
                  {"net": "A", "pos": (5, 0), "drill": 0.3, "size": 0.49}]}   # 0.095 mm: really short
    r = dfm.geometry(b, "t", prof)[0]
    assert [v["text"].split(":")[1].strip() for v in r.violations] == ["annular ring 0.095 mm < 0.1016 mm"]


def _link_nl(conn, pins, extra):
    """Netlist of a board: connector `conn` with {pin: net}, plus (ref, pin, net, type) pins of other parts."""
    def comp(value, pins_):
        return {"ref": "", "value": value, "footprint": "", "lib": "", "part": value, "description": "",
                "datasheet": "", "fields": {}, "dnp": False, "pins": pins_}
    comps = {conn: comp("Conn", {p: {"name": p, "type": "passive"} for p in pins})}
    nets = {}
    for p, n in pins.items():
        if n:
            nets.setdefault(n, []).append({"ref": conn, "pin": p, "type": "passive"})
    for ref, p, n, ty in extra:
        comps.setdefault(ref, comp("IC", {}))["pins"][p] = {"name": p, "type": ty}
        nets.setdefault(n, []).append({"ref": ref, "pin": p, "type": ty})
    pin_net = {(x["ref"], x["pin"]): n for n, xs in nets.items() for x in xs}
    return {"components": comps, "nets": nets, "pin_net": pin_net}


def test_board_to_board_link(tmp_path, monkeypatch):
    from kicadverify.checks import interconnect
    (tmp_path / "sensor").mkdir()
    for ext in (".kicad_pro", ".kicad_sch"):
        (tmp_path / "sensor" / ("sensor" + ext)).write_text("{}")
    main = _link_nl("J3", {"1": "+5V", "2": "GND", "3": "/SDA", "4": "/TX", "5": "/INT", "6": None},
                    [("U1", "1", "+5V", "power_in"), ("U1", "2", "GND", "power_in"),
                     ("U1", "3", "/SDA", "bidirectional"), ("U1", "4", "/TX", "output"), ("U1", "5", "/INT", "input")])
    mate = _link_nl("P1", {"1": "+3V3", "2": "GND", "3": "/I2C_SCL", "4": "/TX", "5": None, "6": None},
                    [("U9", "1", "+3V3", "power_in"), ("U9", "2", "GND", "power_in"),
                     ("U9", "3", "/I2C_SCL", "bidirectional"), ("U9", "4", "/TX", "output")])
    monkeypatch.setattr(interconnect.netlist, "load", lambda sch, cache=None: mate)
    link = {"name": "sensor", "connector": "J3", "mate": {"board": "sensor/sensor.kicad_pro", "connector": "P1"}}
    r = interconnect.run(main, tmp_path, "t", {"interconnects": [link]}, tmp_path)[0]
    texts = [v["text"].split(": ", 2)[-1] for v in r.violations]
    assert r.status == FAIL and texts == [
        "5 V against 3.3 V",                                       # +5V into the sensor's 3.3 V rail
        "an output pin drives the net on each board",              # TX to TX: not crossed
        "net names differ",                                        # SDA against I2C_SCL
        "the mating pin is not connected"]                         # /INT ends on nothing
    assert r.coverage["total"] == 6
    # reversed connector: pin 1 meets pin 6 and so on
    link["mapping"] = "reverse"
    r = interconnect.run(main, tmp_path, "t", {"interconnects": [link]}, tmp_path)[0]
    assert any("J3.1 (+5V) mates sensor:P1.6" in v["text"] for v in r.violations)
    # different pin counts cannot be mapped straight
    mate["components"]["P1"]["pins"].pop("6")
    link["mapping"] = "straight"
    r = interconnect.run(main, tmp_path, "t", {"interconnects": [link]}, tmp_path)[0]
    assert "6 electrical pins against 5 on the mate" in r.violations[0]["text"]
    # a missing mate is a coverage gap, not a pass
    link["mate"]["board"] = "nope/nope.kicad_pro"
    r = interconnect.run(main, tmp_path, "t", {"interconnects": [link]}, tmp_path)[0]
    assert r.coverage["unchecked"] and "not an existing .kicad_pro" in r.coverage["unchecked"][0]["text"]
    # nothing declared: no result, and the requirement is excluded with its reason
    assert interconnect.run(main, tmp_path, "t", {}, tmp_path) == []


def test_board_to_board_link_on_carrier_boards(tmp_path, monkeypatch):
    """Carrier boards for modules: only connector (passive) pins on the nets, so roles come from the
    names. A reversed header puts ground on the I2C lines (HiveHub scale module and power module)."""
    from kicadverify.checks import interconnect
    (tmp_path / "pm").mkdir()
    for ext in (".kicad_pro", ".kicad_sch"):
        (tmp_path / "pm" / ("pm" + ext)).write_text("{}")
    scale = _link_nl("J19", {"1": "GND", "2": "GND", "3": "/3.3V", "4": "/3.3V", "5": "/D4", "6": "/D5"},
                     [("J15", "1", "/3.3V", "passive"), ("J15", "2", "GND", "passive"), ("J15", "3", "/D4", "passive"),
                      ("J15", "4", "/D5", "passive")])
    power = _link_nl("J20", {"1": "/BATneg", "2": "/BATneg", "3": "/3.3V", "4": "/3.3V", "5": "/SDA", "6": "/SCL"},
                     [("J21", "1", "/3.3V", "passive"), ("J21", "2", "/BATneg", "passive"),
                      ("J21", "3", "/SCL", "passive"), ("J21", "4", "/SDA", "passive")])
    monkeypatch.setattr(interconnect.netlist, "load", lambda sch, cache=None: power)
    link = {"name": "pm", "connector": "J19", "mate": {"board": "pm/pm.kicad_pro", "connector": "J20"}}
    r = interconnect.run(scale, tmp_path, "t", {"interconnects": [link]}, tmp_path)[0]
    # GND against /BATneg is ground on both sides; D4/SDA only differ by name (a warning to confirm)
    assert r.status == WARN and [v["text"].rsplit(": ", 1)[-1] for v in r.violations] == ["net names differ"] * 2
    link["mapping"] = "reverse"
    r = interconnect.run(scale, tmp_path, "t", {"interconnects": [link]}, tmp_path)[0]
    assert r.status == FAIL and [v["text"].rsplit(": ", 1)[-1] for v in r.violations] == [
        "a ground against a signal", "a ground against a signal", "a signal against a ground",
        "a signal against a ground"]


def test_board_to_board_link_edge_cases(tmp_path, monkeypatch):
    from kicadverify.checks import interconnect
    (tmp_path / "m").mkdir()
    for ext in (".kicad_pro", ".kicad_sch"):
        (tmp_path / "m" / ("m" + ext)).write_text("{}")
    # this board: +3V3 fed through J3 only; a shielded connector whose pin 5 is the shield; VNEG on an
    # op-amp V- pin
    here = _link_nl("J3", {"1": "+3V3", "2": "GND", "3": "/VNEG", "4": "/SIG", "5": "GND"},
                    [("U1", "1", "+3V3", "power_in"), ("U1", "2", "GND", "power_in"), ("U2", "4", "/VNEG", "power_in"),
                     ("U1", "3", "/SIG", "input")])
    here["components"]["J3"]["pins"]["5"]["name"] = "Shield"
    here["components"]["U2"]["pins"]["4"]["name"] = "V-"
    # the mate supplies the rail from an adjustable regulator (power output, net name without a voltage)
    mate = _link_nl("P1", {"1": "/VREG", "2": "GND", "3": "-12V", "4": "/SIG"},
                    [("U5", "5", "/VREG", "power_out"), ("U5", "2", "GND", "power_in"), ("U6", "1", "-12V", "power_in"),
                     ("U6", "2", "/SIG", "output")])
    monkeypatch.setattr(interconnect.netlist, "load", lambda sch, cache=None: mate)
    link = {"name": "m", "connector": "J3", "mate": {"board": "m/m.kicad_pro", "connector": "P1"}}
    r = interconnect.run(here, tmp_path, "t", {"interconnects": [link]}, tmp_path)[0]
    # 4 signal pins each (the shield is not one); the rail fed by a regulator, the negative rail on
    # V- and a driven signal into an input are all correct
    assert r.status == PASS, [v["text"] for v in r.violations]
    assert r.coverage["total"] == 4
    # a mapping table naming a pin the mate does not have
    link["mapping"] = {1: 1, 2: 2, 3: 3, 4: 21}
    r = interconnect.run(here, tmp_path, "t", {"interconnects": [link]}, tmp_path)[0]
    assert r.status == FAIL and "pins the connectors do not have: m:P1.21" in r.violations[0]["text"]


def test_padnet_clears_declared_nc_pads():
    from kicadverify.checks import board
    # LoadPilot J3: pins 9-12 are left open on purpose, and now the design says so once
    fp = _fp("J3", "Conn:CONN", [(str(n), None, "smd") for n in range(9, 13)])
    b = {"footprints": [fp], "tracks": [], "vias": []}
    res = {r.check_id: r for r in board.run(
        b, "t", {"root": ".", "params": {"pcb": {"nc_pads": ["J3.9", "J3.10", "J3.11", "J3.12"]}}, "pins": {}})}
    assert res["PCB-PADNET-001"].status == PASS, res["PCB-PADNET-001"].violations
    res = {r.check_id: r for r in board.run(b, "t", {"root": ".", "params": {}, "pins": {}})}
    assert [v["text"] for v in res["PCB-PADNET-001"].violations] == ["J3.9", "J3.10", "J3.11", "J3.12"]


def test_cpl_accepts_the_footprint_origin_as_well_as_the_pad_centre(tmp_path):
    # a USB-C mid-mount at the board edge and a module with asymmetric pads sit on a footprint
    # whose origin is not its pad centre; the placement file carries the origin by design
    # (seen on a real board: J1 1.50 mm, U1 3.62 mm off, both correct placements)
    board = {"aux_origin": (0.0, 0.0), "grid_origin": (0.0, 0.0),
             "footprints": [
                 {"ref": "J1", "name": "USB:USB_C", "value": "USB_C", "attr": [], "dnp": False,
                  "layer": "F.Cu", "x": 10.0, "y": 10.0,
                  "pads": [{"number": "1", "net": "VBUS", "type": "smd", "x": 12.0, "y": 10.0},
                           {"number": "2", "net": "GND", "type": "smd", "x": 10.0, "y": 12.0}]},
                 {"ref": "R1", "name": "R:R_0603", "value": "1k", "attr": [], "dnp": False,
                  "layer": "F.Cu", "x": 20.0, "y": 20.0,
                  "pads": [{"number": "1", "net": "A", "type": "smd", "x": 19.3, "y": 20.0},
                           {"number": "2", "net": "B", "type": "smd", "x": 20.7, "y": 20.0}]}]}
    f = tmp_path / "cpl.csv"
    f.write_text("Designator,Mid X,Mid Y,Layer\nJ1,10,10,top\nR1,20,20,top\n", encoding="utf-8")
    diffs, warns, n = fab._cpl_check(board, str(f), 0.5)
    assert not diffs and not warns and n == 2, diffs

    board["footprints"].append(
        {"ref": "U9", "name": "X:MODULE", "value": "MOD", "attr": [], "dnp": False,
         "layer": "F.Cu", "x": 30.0, "y": 30.0,
         "pads": [{"number": "1", "net": "C", "type": "smd", "x": 30.0, "y": 30.0}]})
    f.write_text("Designator,Mid X,Mid Y,Layer\nJ1,10,10,top\nR1,20,20,top\nU9,40,40,top\n",
                 encoding="utf-8")
    diffs, warns, n = fab._cpl_check(board, str(f), 0.5)
    assert len(diffs) == 1 and "footprint origin" in diffs[0] and "pad centre" in diffs[0], diffs


SILK_PCB = """(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0")
 (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (31 "F.SilkS" user) (32 "B.SilkS" user))
 (net 0 "")
 (net 1 "GND")
 (footprint "R:R_0603" (layer "F.Cu") (at 10 10) (property "Reference" "R1")
  (fp_line (start -0.4 0) (end 0.4 0) (stroke (width 0.12)) (layer "F.SilkS"))
  (fp_line (start 10 0) (end 11 0) (stroke (width 0.12)) (layer "F.SilkS"))
  (pad "1" smd rect (at -0.4 0) (size 0.8 0.8) (layers "F.Cu") (net 1 "GND"))
  (pad "2" smd roundrect (at 0.4 0) (size 0.8 0.8) (roundrect_rratio 0.25) (layers "F.Cu") (net 1 "GND")))
 (footprint "TestPoint:TestPoint" (layer "F.Cu") (at 30 10) (property "Reference" "TP1") (attr dnp)
  (fp_line (start -0.2 0) (end 0.2 0) (stroke (width 0.12)) (layer "F.SilkS"))
  (pad "1" smd circle (at 0 0) (size 1 1) (layers "F.Cu") (net 1 "GND")))
 (gr_line (start 40 10) (end 41 10) (stroke (width 0.15)) (layer "F.SilkS"))
 (footprint "Connector:J" (layer "F.Cu") (at 45 10) (property "Reference" "J1")
  (pad "1" thru_hole oval (at 0 0) (size 2.4 1.4) (drill 1.2) (layers "*.Cu" "*.Mask") (net 1 "GND")))
 (gr_line (start 45 10) (end 46 10) (stroke (width 0.15)) (layer "F.SilkS"))
 (footprint "R:R_0603" (layer "F.Cu") (at 55 20) (property "Reference" "R3")
  (pad "1" smd rect (at 0 0 90) (size 2 1) (layers "F.Cu") (net 1 "GND")))
 (gr_line (start 55 19) (end 55 21) (stroke (width 0.15)) (layer "F.SilkS"))
 (gr_line (start 55.8 19) (end 55.8 19.5) (stroke (width 0.15)) (layer "F.SilkS")))"""


ROTATED_PCB = """(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0")
 (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (31 "F.SilkS" user))
 (net 0 "")
 (net 1 "GND")
 (footprint "SOIC:SOIC-8" (layer "F.Cu") (at 20 30 90) (property "Reference" "U1")
  (pad "1" smd rect (at -2.7 0 90) (size 1.95 0.6) (layers "F.Cu") (net 1 "GND"))
  (pad "2" smd rect (at -2.7 0) (size 1.2 0.8) (layers "F.Cu") (net 1 "GND")))
"""


def test_pad_angle_keeps_the_orientation_the_file_stores(tmp_path):
    # a .kicad_pcb stores a pad's angle already including the footprint rotation:
    # the loader must not add the footprint rotation again (it used to turn every
    # non-square pad of a footprint at 90/270 by a further 90)
    from kicadverify.checks import board
    f = tmp_path / "r.kicad_pcb"
    f.write_text(ROTATED_PCB, encoding="utf-8")
    b = board.load(f)
    pads = b["footprints"][0]["pads"]
    assert pads[0]["board_angle"] == 90.0, pads[0]
    assert pads[0]["angle"] == 90.0
    assert pads[1]["board_angle"] == 90.0, pads[1]  # no angle stored: the footprint's


def test_silk_over_pads_flags_ink_on_exposed_copper(tmp_path):
    from kicadverify.checks import board
    f = tmp_path / "s.kicad_pcb"
    f.write_text(SILK_PCB, encoding="utf-8")
    b = board.load(f)
    res = {r.check_id: r for r in board.run(b, "t", {"root": tmp_path, "params": {}, "pins": {}})}
    silk = res["PCB-SILK-001"]
    assert silk.status == FAIL, silk.violations
    assert [v["text"] for v in silk.violations] == [
        "R1: F.SilkS line covers R1.1, R1.2",
        "F.SilkS line at (45.0, 10.0) covers J1.1",
        "F.SilkS line at (55.0, 19.0) covers R3.1",
    ], silk.violations
    assert silk.coverage["scope"] == "silkscreen items"
    # a deliberate overlap is accepted per pad or footprint; a DNP's silk is not checked
    res = {r.check_id: r for r in board.run(
        b, "t", {"root": tmp_path, "params": {"pcb": {"silk_pads_ok": ["R1*"]}}, "pins": {}})}
    assert [v["text"] for v in res["PCB-SILK-001"].violations] == [
        "F.SilkS line at (45.0, 10.0) covers J1.1",
        "F.SilkS line at (55.0, 19.0) covers R3.1",
    ]



SILK_EDGE_PCB = """(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0")
 (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (31 "F.SilkS" user))
 (net 0 "")
 (net 1 "GND")
 (footprint "SW:Button" (layer "F.Cu") (at 10 10) (property "Reference" "SW1")
  (fp_line (start -2 -1.5) (end -2 1.5) (stroke (width 0.12)) (layer "F.SilkS"))
  (pad "1" smd rect (at -2.5 0) (size 1 1.35) (layers "F.Cu") (net 1 "GND")))
 (footprint "C:USB" (layer "F.Cu") (at 30 10) (property "Reference" "J1")
  (fp_line (start -3 0) (end 3 0) (stroke (width 0.12)) (layer "F.SilkS"))
  (fp_line (start -3 0.2) (end 3 0.2) (stroke (width 0.12)) (layer "F.SilkS"))
  (fp_line (start -3 -0.2) (end 3 -0.2) (stroke (width 0.12)) (layer "F.SilkS"))
  (pad "S1" smd rect (at 0 0) (size 4 2) (layers "F.Cu") (net 1 "GND"))))"""


def test_silk_crossing_a_pad_between_its_corners_and_edge_grazes(tmp_path):
    # J1: lines cross a 4 mm pad with both ends outside and far from its corners (comparing only the
    # pad's corners with the line missed them); three such lines are one finding. SW1: a body line
    # drawn on the pad edge (blaustahl, einszeit) only reaches the copper with half its stroke:
    # the fab clips that at the mask opening, so it warns and does not gate
    from kicadverify.checks import board
    f = tmp_path / "e.kicad_pcb"
    f.write_text(SILK_EDGE_PCB, encoding="utf-8")
    b = board.load(f)
    res = {r.check_id: r for r in board.run(b, "t", {"root": tmp_path, "params": {}, "pins": {}})}
    silk = res["PCB-SILK-001"]
    texts = [v["text"] for v in silk.violations]
    assert silk.status == FAIL and texts == ["J1: 3 F.SilkS lines cover J1.S1"], texts
    assert "SW1: F.SilkS line covers SW1.1" in silk.detail and "which the fab clips" in silk.detail
    b["footprints"] = [fp for fp in b["footprints"] if fp["ref"] == "SW1"]
    res = {r.check_id: r for r in board.run(b, "t", {"root": tmp_path, "params": {}, "pins": {}})}
    assert res["PCB-SILK-001"].status == PASS and "only grazing a pad edge" in res["PCB-SILK-001"].detail

USB_PCB = """(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0")
 (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (1 "In1.Cu" signal) (2 "B.Cu" signal))
 (net 0 "")
 (net 1 "USB_DP") (net 2 "USB_DM") (net 3 "GND") (net 4 "USB_DP2")
 (footprint "R:R_0603" (layer "F.Cu") (at 10 10) (property "Reference" "R1")
  (pad "1" smd rect (at 0 0) (size 0.8 0.8) (layers "F.Cu") (net 1 "USB_DP"))
  (pad "2" smd rect (at 2 0) (size 0.8 0.8) (layers "F.Cu") (net 3 "GND")))
 (footprint "R:R_0603" (layer "F.Cu") (at 10 20) (property "Reference" "R2")
  (pad "1" smd rect (at 0 0) (size 0.8 0.8) (layers "F.Cu") (net 2 "USB_DM")))
 (footprint "R:R_0603" (layer "F.Cu") (at 60 20) (property "Reference" "R3")
  (pad "1" smd rect (at 0 0) (size 0.8 0.8) (layers "F.Cu") (net 4 "USB_DP2")))
 (segment (start 10 10) (end 40 10) (width 0.3) (layer "F.Cu") (net 1))
 (segment (start 10 20) (end 33 20) (width 0.3) (layer "F.Cu") (net 2))
 (segment (start 33 20) (end 33 21) (width 0.3) (layer "In1.Cu") (net 2))
 (via (at 33 20) (size 0.6) (drill 0.3) (layers "F.Cu" "In1.Cu") (net 2)))"""


def _usb_run(tmp_path, text, params=None):
    from kicadverify.checks import board
    f = tmp_path / "u.kicad_pcb"
    f.write_text(text, encoding="utf-8")
    b = board.load(f)
    return next(r for r in board.run(b, "t", {"root": tmp_path,
                                              "params": params or {}, "pins": {}})
                if r.check_id == "PCB-USB-001")


USB_CHIP = (' (footprint "P:QFN" (layer "F.Cu") (at 40 15) (property "Reference" "U1") (property "Value" "BRIDGE")\n'
            '  (pad "1" smd rect (at 0 -5) (size 0.3 0.3) (layers "F.Cu") (net 1 "USB_DP"))\n'
            '  (pad "2" smd rect (at 0 5) (size 0.3 0.3) (layers "F.Cu") (net 2 "USB_DM")))\n')


def test_usb_pair_skew_is_flagged(tmp_path):
    # a chip on the pair whose speed is not known: judged at high speed
    res = _usb_run(tmp_path, USB_PCB.replace(" (segment", USB_CHIP + " (segment", 1))
    assert res.status == FAIL, res.violations
    assert any("6.00 mm apart (limit 1.5 mm" in v["text"] for v in res.violations), res.violations
    # no chip at all (a socket to a DevKit's header): the speed is set on another board, a warning
    res = _usb_run(tmp_path, USB_PCB)
    assert res.status == WARN and any("no chip on the pair" in v["text"] for v in res.violations), res.violations


def test_usb_pair_matched_passes(tmp_path):
    ok = (USB_PCB.replace(' (segment (start 33 20) (end 33 21) (width 0.3) (layer "In1.Cu") (net 2))', "")
          .replace(' (via (at 33 20) (size 0.6) (drill 0.3) (layers "F.Cu" "In1.Cu") (net 2))', "")
          .replace("(end 33 20)", "(end 40 20)")
          .replace(' (footprint "R:R_0603" (layer "F.Cu") (at 60 20) (property "Reference" "R3")\n'
                   '  (pad "1" smd rect (at 0 0) (size 0.8 0.8) (layers "F.Cu") (net 4 "USB_DP2")))', ""))
    res = _usb_run(tmp_path, ok)
    assert res.status == PASS, res.violations


def test_usb_pair_unmatched_via_warns(tmp_path):
    even = USB_PCB.replace("(end 33 20)", "(end 40 20)")  # lengths equal, via only on USB_DM
    res = _usb_run(tmp_path, even)
    assert res.status == WARN, res.violations
    assert any("0 vias against 1 via" in v["text"] for v in res.violations), res.violations
    assert any("routed on F.Cu against F.Cu, In1.Cu" in v["text"] for v in res.violations), res.violations


def test_usb_line_without_partner_warns(tmp_path):
    res = _usb_run(tmp_path, USB_PCB)
    assert any("USB_DP2: no matching D- net" in v["text"] for v in res.violations), res.violations


def test_usb_declared_pair_with_a_missing_side(tmp_path):
    res = _usb_run(tmp_path, USB_PCB, {"pcb": {"usb_pairs": [["A_P", "A_M"]]}})
    assert res.status == FAIL and any("A_M not routed" in v["text"] for v in res.violations)


def test_usb_skew_budget_is_configurable(tmp_path):
    res = _usb_run(tmp_path, USB_PCB, {"pcb": {"usb_skew_mm": 10}})
    assert not any("mm apart" in v["text"] for v in res.violations), res.violations


def test_usb_absent_board_passes(tmp_path):
    from kicadverify.checks import board
    f = tmp_path / "g.kicad_pcb"
    f.write_text(SILK_PCB, encoding="utf-8")  # GND only: no USB nets at all
    b = board.load(f)
    res = next(r for r in board.run(b, "t", {"root": tmp_path, "params": {}, "pins": {}})
               if r.check_id == "PCB-USB-001")
    assert res.status == PASS and "no USB data pair found" in res.detail, res.violations

def _xtal_board(c2_net="GND", c1_value="18p", c2_present=True, cl=None, four_pad=False,
                fp="Crystal:Crystal_SMD_3215-2Pin_3.2x1.5mm"):
    """A 8 MHz crystal on an MCU with two 18 p load capacitors; failures seeded per argument."""
    pas = {"name": "", "type": "passive"}
    comps = {"Y1": {"value": "8 MHz", "part": "Crystal", "footprint": fp,
                    "pins": {"1": dict(pas), "2": dict(pas)}},
             "U1": {"value": "MCU", "part": "MCU", "pins": {"1": {"name": "OSC_IN", "type": "input"},
                                                            "2": {"name": "OSC_OUT", "type": "output"}}},
             "C1": {"value": c1_value, "part": "C", "pins": {"1": dict(pas), "2": dict(pas)}}}
    if four_pad:
        comps["Y1"]["pins"] = {"1": dict(pas), "3": dict(pas), "2": {"name": "", "type": "passive"},
                               "4": {"name": "", "type": "passive"}}
    if c2_present:
        comps["C2"] = {"value": c1_value, "part": "C", "pins": {"1": dict(pas), "2": dict(pas)}}
    nets = {"/OSC_IN": [{"ref": "Y1", "pin": "1", **pas}, {"ref": "C1", "pin": "1", **pas},
                        {"ref": "U1", "pin": "1", "name": "OSC_IN", "type": "input"}],
            "/OSC_OUT": [{"ref": "Y1", "pin": "2" if not four_pad else "3", **pas},
                         {"ref": "U1", "pin": "2", "name": "OSC_OUT", "type": "output"}],
            "GND": [{"ref": "C1", "pin": "2", **pas}]}
    if c2_present:
        nets["/OSC_OUT"].append({"ref": "C2", "pin": "1", **pas})
        nets.setdefault(c2_net, []).append({"ref": "C2", "pin": "2", **pas})
    if four_pad:
        nets["GND"] += [{"ref": "Y1", "pin": "2", **pas}, {"ref": "Y1", "pin": "4", **pas}]
    params = {"crystal_cl": cl} if cl else {}
    return _nl(comps, nets), params


def test_crystal_load_caps():
    res, _ = circuit.run(_xtal_board()[0], "t", {})
    x = _status(res, "CIR-XTAL-001")
    assert x == PASS
    cov = next(r for r in res if r.check_id == "CIR-XTAL-001").coverage
    assert cov["total"] == 1 and not cov["unchecked"]


def test_crystal_missing_load_cap_fails():
    res, _ = circuit.run(_xtal_board(c2_present=False)[0], "t", {})
    x = next(r for r in res if r.check_id == "CIR-XTAL-001")
    assert x.status == FAIL and "no load capacitor" in x.violations[0]["text"]


def test_crystal_load_cap_not_on_ground_fails():
    res, _ = circuit.run(_xtal_board(c2_net="/OTHER")[0], "t", {})
    x = next(r for r in res if r.check_id == "CIR-XTAL-001")
    assert x.status == FAIL and "does not reach ground" in x.violations[0]["text"]


def test_crystal_cl_declared_value_checked():
    nl, params = _xtal_board(cl={"Y1": 12})
    res, _ = circuit.run(nl, "t", params)
    assert _status(res, "CIR-XTAL-001") == PASS           # 18 p = 2 x (12 - 3)
    nl, params = _xtal_board(c1_value="100n", cl={"Y1": 12})
    bad, _ = circuit.run(nl, "t", params)
    x = next(r for r in bad if r.check_id == "CIR-XTAL-001")
    assert x.status == FAIL and "wants about" in x.violations[0]["text"]


def test_crystal_short_and_four_pad_and_escapes():
    nl, _ = _xtal_board()
    nl["pin_net"][("Y1", "2")] = "/OSC_IN"
    nl["nets"]["/OSC_IN"].append({"ref": "Y1", "pin": "2", "name": "", "type": "passive"})
    nl["nets"]["/OSC_OUT"] = [n for n in nl["nets"]["/OSC_OUT"] if n["ref"] != "Y1"]
    res, _ = circuit.run(nl, "t", {})
    assert _status(res, "CIR-XTAL-001") == FAIL
    res, _ = circuit.run(_xtal_board(four_pad=True)[0], "t", {})
    assert _status(res, "CIR-XTAL-001") == PASS           # 4-pad SMD crystal: half the pads are ground
    res, _ = circuit.run(_xtal_board(c2_present=False)[0], "t", {"xtal_no_caps": ["Y1"]})
    assert _status(res, "CIR-XTAL-001") == PASS



def test_ferrite_bead_rated_at_a_frequency_is_not_a_crystal():
    # DSP-ADAU1452's L301 "600R@100MHz" on an 0805: an impedance quoted at a frequency, not a crystal
    nl, _ = _xtal_board()
    pas = {"name": "", "type": "passive"}
    beads = {"L301": {"value": "600R@100MHz", "part": "FerriteBead", "footprint": "Lib:SMD-0805",
                      "pins": {"1": dict(pas), "2": dict(pas)}},
             "FB1": {"value": "120 ohm 100MHz", "part": "FB", "footprint": "Lib:0603",
                     "pins": {"1": dict(pas), "2": dict(pas)}}}
    nets = {"/VIN": [{"ref": r, "pin": "1", **pas} for r in beads],
            "/VOUT": [{"ref": r, "pin": "2", **pas} for r in beads]}
    extra = _nl(beads, nets)
    nl["components"].update(extra["components"])
    nl["nets"].update(nets)
    nl["pin_net"].update(extra["pin_net"])
    res, _ = circuit.run(nl, "t", {})
    x = next(r for r in res if r.check_id == "CIR-XTAL-001")
    assert x.status == PASS and x.coverage["total"] == 1, x.violations


def _mini_board(fp_pads=None, vias=None, zones=None, fills=None, tracks=None):
    """A board dict for the drill and zone checks, built by hand."""
    return {
        "footprints": [{"ref": "MH1", "name": "MountingHole:MountingHole_3.2mm_M3",
                        "pads": fp_pads or []}],
        "vias": vias or [], "zones": zones or [], "zone_fills": fills or [],
        "tracks": tracks or [], "copper_layers": ["F.Cu", "B.Cu"],
    }


def test_drill_fills_pad_is_flagged():
    from kicadverify.checks import board
    pads = [{"number": "1", "type": "thru_hole", "drill": 1.0, "drill2": None, "size": (1.0, 1.0),
             "net": "GND", "x": 0, "y": 0},
            {"number": "2", "type": "thru_hole", "drill": 0.8, "drill2": None, "size": (1.4, 1.4),
             "net": "GND", "x": 2, "y": 0},
            {"number": "3", "type": "np_thru_hole", "drill": 3.2, "drill2": None, "size": (3.2, 3.2),
             "net": "", "x": 5, "y": 0},
            {"number": "4", "type": "thru_hole", "drill": 2.2, "drill2": 1.0, "size": (2.6, 1.4),
             "net": "/BUS", "x": 8, "y": 0},
            # USB-C shell slot written short side first (HRO TYPE-C-31-M-12): 0.2 mm of ring
            {"number": "SH", "type": "thru_hole", "drill": 0.6, "drill2": 1.7, "size": (1.0, 2.1),
             "net": "GND", "x": 11, "y": 0}]
    r = board.drill_vs_pads(_mini_board(fp_pads=pads, vias=[
        {"net": "GND", "pos": (3.0, 3.0), "drill": 0.4, "size": 0.4},      # fills its annulus
        {"net": "GND", "pos": (4.0, 3.0), "drill": 0.3, "size": 0.6}]), "t")
    assert r.status == FAIL
    texts = " | ".join(v["text"] for v in r.violations)
    assert "MH1.1" in texts and "via" in texts and "MH1.2" not in texts and "MH1.3" not in texts
    assert "MH1.SH" not in texts
    assert r.coverage["total"] == 7 and not r.coverage["unchecked"]
    ok = board.drill_vs_pads(_mini_board(fp_pads=pads[1:], vias=[
        {"net": "GND", "pos": (4.0, 3.0), "drill": 0.3, "size": 0.6}]), "t")
    assert ok.status == PASS



def test_zone_net_fill_and_islands():
    from kicadverify.checks import board
    gnd_fill = {"net": "GND", "layer": "F.Cu", "pts": [(0, 0), (10, 0), (10, 10), (0, 10)]}
    r = board.zone_planes(_mini_board(
        zones=[{"net": "GND", "layers": ["F.Cu"], "keepout": False},
               {"net": "", "layers": ["F.Cu"], "keepout": False},
               {"net": "GND", "layers": ["F.Cu"], "keepout": True}],
        fills=[gnd_fill, {"net": "GND", "layer": "B.Cu", "pts": []}]), "t")   # empty pts: not a fill
    assert r.status == FAIL
    texts = " | ".join(v["text"] for v in r.violations)
    assert "no net assigned" in texts and "no copper fill" not in texts
    # netless zone: one finding, keepout skipped
    assert "unconnected island" in texts                                     # the GND fill touches nothing here
    island = board.zone_planes(_mini_board(
        zones=[{"net": "GND", "layers": ["F.Cu"], "keepout": False}],
        fills=[{"net": "GND", "layer": "F.Cu", "pts": [(20, 20), (30, 20), (30, 30), (20, 30)]}]), "t")
    assert island.status == WARN and "unconnected island" in island.violations[0]["text"]
    ok = board.zone_planes(_mini_board(
        fp_pads=[{"number": "1", "type": "smd", "drill": None, "drill2": None, "size": (1, 1),
                  "net": "GND", "x": 5, "y": 5}],
        zones=[{"net": "GND", "layers": ["F.Cu"], "keepout": False}],
        fills=[gnd_fill]), "t")
    assert ok.status == PASS
    spoke = board.zone_planes(_mini_board(
        fp_pads=[{"number": "1", "type": "smd", "drill": None, "drill2": None, "size": (1, 1),
                  "shape": "rect", "net": "GND", "x": 10.4, "y": 5}],
        zones=[{"net": "GND", "layers": ["F.Cu"], "keepout": False}],
        fills=[gnd_fill]), "t")
    assert spoke.status == PASS   # thermal relief: centre outside the fill, its copper reaches it



def test_zone_island_reached_by_a_via_ring_a_track_edge_or_a_sibling_fill():
    # blaustahl: a small GND pour whose only GND copper is a via whose ring, not centre, reaches
    # it; werkzeug and sergei: power pours split into fills of two zones meeting on a common edge.
    # KiCad's refill keeps all of these: they are not islands
    from kicadverify.checks import board
    zones = [{"net": "GND", "layers": ["F.Cu"], "keepout": False}]
    sq = {"net": "GND", "layer": "F.Cu", "pts": [(0, 0), (1, 0), (1, 1), (0, 1)]}
    ring = board.zone_planes(_mini_board(zones=zones, fills=[sq],
                                         vias=[{"net": "GND", "pos": (-0.15, 0.5), "drill": 0.2, "size": 0.45}]), "t")
    assert ring.status == PASS, ring.violations
    edge = board.zone_planes(_mini_board(zones=zones, fills=[sq], tracks=[
        {"net": "GND", "start": (-0.1, -1), "end": (-0.1, 2), "width": 0.25, "layer": "F.Cu"}]), "t")
    assert edge.status == PASS, edge.violations
    other_layer = board.zone_planes(_mini_board(zones=zones, fills=[sq], tracks=[
        {"net": "GND", "start": (0.5, -1), "end": (0.5, 2), "width": 0.25, "layer": "B.Cu"}]), "t")
    assert other_layer.status == WARN and other_layer.violations  # another layer does not reach an F.Cu pour
    sibling = {"net": "GND", "layer": "F.Cu", "pts": [(1, 0), (5, 0), (5, 1), (1, 1)]}
    pad = [{"number": "1", "type": "smd", "drill": None, "drill2": None, "size": (0.5, 0.5),
            "shape": "rect", "net": "GND", "x": 4, "y": 0.5, "layers": ["F.Cu"]}]
    joined = board.zone_planes(_mini_board(fp_pads=pad, zones=zones, fills=[sq, sibling]), "t")
    assert joined.status == PASS, joined.violations

def test_zone_refill_verdicts():
    from kicadverify.checks import board
    isl = {"net": "GND", "layer": "F.Cu", "pts": [(20, 20), (30, 20), (30, 30), (20, 30)]}
    zones = [{"net": "GND", "layers": ["F.Cu"], "keepout": False}]
    # an island the engine's own refill keeps is a note, not a FAIL
    kept = board.zone_planes(_mini_board(zones=zones, fills=[isl]), "t",
                             refilled=_mini_board(zones=zones, fills=[isl]))
    assert kept.status == WARN
    assert "[KiCad refill keeps it" in kept.violations[0]["text"]
    assert "refill keeps" in kept.detail
    # a structural problem (zone with no net) still FAILs beside a kept island
    bad = board.zone_planes(_mini_board(
        zones=zones + [{"net": "", "layers": ["F.Cu"], "keepout": False}],
        fills=[isl]), "t", refilled=_mini_board(zones=zones, fills=[isl]))
    assert bad.status == FAIL
    # an island the refill clears was stale fill: dropped, PASS
    stale = board.zone_planes(_mini_board(zones=zones, fills=[isl]), "t",
                              refilled=_mini_board(zones=zones, fills=[]))
    assert stale.status == PASS and stale.violations == []
    assert "refill clears" in stale.detail
    # without a refill the finding stands as drawn, as a warning the full mode decides
    plain = board.zone_planes(_mini_board(zones=zones, fills=[isl]), "t")
    assert plain.status == WARN and "full mode" in plain.violations[0]["text"]


def test_zone_refill_match_consumes():
    from kicadverify.checks import board
    assert board._islands_of(_mini_board(
        fills=[{"net": "GND", "layer": "F.Cu", "pts": [(20, 20), (30, 20), (30, 30), (20, 30)]}]))\
        == [("GND", "F.Cu", (20.0, 20.0))]
    # one partner only: a second nearby island must not claim the same match
    partner = [("GND", "F.Cu", (20.0, 20.0))]
    first = {"net": "GND", "layer": "F.Cu", "first": (20.2, 20.1)}
    second = {"net": "GND", "layer": "F.Cu", "first": (20.5, 20.2)}
    assert board._kept_island(first, partner) and not board._kept_island(second, [])
def test_yaml_int_pin_keys_stringified(tmp_path):
    from kicadverify import config, provenance
    d = tmp_path / "proj"
    (d / config.DIRNAME).mkdir(parents=True)
    (d / config.DIRNAME / "pins.yaml").write_text(
        "K1:\n  A1: '~/?COIL_N'\n  A2: '+5V'\n  13: '~/?L_IN'\n  14: '~/?L_OUT'\n")
    proj = config.load_project(d)
    pins = proj["pins"]["K1"]
    assert pins["13"] == "~/?L_IN" and pins["A1"] == "~/?COIL_N"
    assert all(isinstance(k, str) for k in pins)
    provenance.policy(proj)   # the policy digest must not crash on mixed key types


def test_same_net_name_variants():
    assert netlist.same_net_name("ACNIN", "/ACNIN")
    assert netlist.same_net_name("/Board/I2C_SDA", "/I2C_SDA")
    assert netlist.same_net_name("/I2C_SDA", "/Board/I2C_SDA")
    assert not netlist.same_net_name("MAN_RESET", "MAN_RST_IN")
    assert not netlist.same_net_name("/SheetA/GND", "/SheetB/GND")


def test_parity_leading_slash_imports_match():
    # Eagle / KiCad 5 imports carry a leading slash on the PCB side that the schematic lacks
    pins = {"1": {"name": "ACN", "type": "passive"}}
    nl = {"components": {"JP2": {"value": "HDR", "footprint": "C:HDR", "pins": pins}},
          "pin_net": {("JP2", "1"): "ACNIN"}}
    pads = [("1", "/ACNIN", "thru_hole")]
    r = parity.run({"footprints": [_fp("JP2", "C:HDR", pads, value="HDR")]}, nl, "t")[0]
    assert r.status == PASS, r.violations
    # a genuinely different net is still a finding
    pads = [("1", "/ACNIN2", "thru_hole")]
    r = parity.run({"footprints": [_fp("JP2", "C:HDR", pads, value="HDR")]}, nl, "t")[0]
    assert r.status == FAIL


def test_zone_skips_mask_only_zones():
    from kicadverify.checks import board
    r = board.zone_planes(_mini_board(
        zones=[{"net": "", "layers": ["F.Mask", "B.Mask"], "keepout": False}],
        fills=[{"net": "GND", "layer": "F.Mask", "pts": [(0, 0), (10, 0), (10, 10), (0, 10)]}]), "t")
    assert r.status == PASS and not r.violations


def test_evidence_norm_matches_dash_variants():
    assert review._norm("rail \u2014 3V3") == review._norm("rail - 3V3")
    assert review._norm("en \u2013 dash") == review._norm("en - dash")


def test_fab_outside_ignores_sibling_board_outputs(tmp_path):
    (tmp_path / ".git").mkdir()
    board = tmp_path / "floptini"
    board.mkdir()
    (board / "floptini.kicad_pro").write_text("{}", encoding="utf-8")
    (board / "floptini.kicad_pcb").write_text("(kicad_pcb)", encoding="utf-8")
    sibling = tmp_path / "ohmyomi" / "jlcpcb"
    sibling.mkdir(parents=True)
    (sibling / "ohmyomi.kicad_pro").write_text("{}", encoding="utf-8")
    (sibling / "omi-bom.csv").write_text("a,b\n1,2", encoding="utf-8")
    (sibling / "omi-cpl.csv").write_text("a,b\n1,2", encoding="utf-8")
    params = fab.detect_outside(board)
    assert "bom" not in params and "cpl" not in params
# --- spatial: differential pair skew, bypass placement, ground return ------------------------

def _sp_board(tracks=(), vias=(), fps=(), fills=(), layers=("F.Cu", "In1.Cu", "B.Cu")):
    return {"footprints": list(fps), "tracks": list(tracks), "vias": list(vias),
            "zones": [], "zone_fills": list(fills), "silk": [], "pours": [],
            "edge_segments": [], "aux_origin": (0.0, 0.0), "grid_origin": (0.0, 0.0),
            "plot_aux_origin": False, "copper_layers": list(layers),
            "thickness": 1.6, "copper_mm": {}, "outline_bbox": None}


def _sp_pad(net, x, y, number="1"):
    return {"number": number, "type": "smd", "shape": "rect", "net": net, "x": x, "y": y,
            "drill": None, "drill2": None, "size": (0.6, 0.6), "layers": ["F.Cu"],
            "angle": 0.0, "rratio": 0.0}


def _sp_fp(ref, pads, dnp=False):
    return {"edges": [], "name": "Test:Pad", "ref": ref, "value": "", "layer": "F.Cu",
            "x": 0.0, "y": 0.0, "rot": 0.0, "attr": ["dnp"] if dnp else [], "dnp": dnp,
            "models": [], "pads": pads, "silk": []}


def _sp_track(net, start, end, layer="F.Cu"):
    return {"net": net, "width": 0.2, "layer": layer, "start": start, "end": end}


def test_diff_skew_flags_pair_and_leaves_usb_to_its_own_check():
    from kicadverify.checks import spatial
    b = _sp_board(tracks=[_sp_track("ETH_TX_P", (0, 0), (10, 0)),
                          _sp_track("ETH_TX_N", (0, 1), (30, 1)),
                          _sp_track("USB_DP", (0, 5), (20, 5)),
                          _sp_track("USB_DM", (0, 6), (20, 6))])
    r = spatial.diff_skew(b, "T", {})
    assert r.status == FAIL
    text = " ".join(v["text"] for v in r.violations)
    assert "ETH_TX_P and ETH_TX_N" in text and "20.00 mm" in text
    assert "USB" not in text  # PCB-USB-001 owns the USB data pairs


def test_diff_skew_fast_budget_and_lone_partner():
    from kicadverify.checks import spatial
    b = _sp_board(tracks=[_sp_track("MIPI_DSI_D0_P", (0, 0), (10, 0)),
                          _sp_track("MIPI_DSI_D0_N", (0, 1), (11, 1)),
                          _sp_track("FOO_P", (0, 3), (10, 3)),
                          _sp_track("FOO_N", (0, 4), (11, 4)),
                          _sp_track("CLK_N", (0, 6), (5, 6))])
    r = spatial.diff_skew(b, "T", {})
    text = " ".join(v["text"] for v in r.violations)
    assert "diff_skew_fast_mm" in text
    # a lone polarity net is a naming guess: it shows in the detail, never in violations
    assert "CLK_N" in r.detail and "CLK_N" not in text
    lone_only = spatial.diff_skew(_sp_board(tracks=[_sp_track("COIL_N", (0, 0), (5, 0))]), "T", {})
    assert lone_only.status == PASS and "COIL_N" in lone_only.detail  # the rele gate regression
    assert "FOO_P and FOO_N" not in text  # 1 mm is inside the 3 mm slow-pair budget


def test_diff_skew_declared_pair_with_missing_side():
    from kicadverify.checks import spatial
    b = _sp_board(tracks=[_sp_track("A_PLUS", (0, 0), (5, 0))])
    r = spatial.diff_skew(b, "T", {"pcb": {"diff_pairs": [["A_PLUS", "A_MINUS"]]}})
    assert r.status == FAIL
    assert "A_MINUS not routed" in " ".join(v["text"] for v in r.violations)



def test_diff_pair_wired_to_one_pad_per_line_has_nothing_to_route():
    # sergei: the FPGA's spare outputs DS0_P/DS0_N are labelled at U2 and wired nowhere
    from kicadverify.checks import spatial
    u2 = _sp_fp("U2", [_sp_pad("/DS0_P", 0, 0, "52"), _sp_pad("/DS0_N", 0, 1, "50")])
    r = spatial.diff_skew(_sp_board(fps=[u2]), "T", {})
    assert r.status == PASS and "1 pair wired to one pad per line skipped" in r.detail, r.violations
    # with a second pad on a line there is a connection to make, and it is not routed
    j1 = _sp_fp("J1", [_sp_pad("/DS0_P", 5, 0, "1"), _sp_pad("/DS0_N", 5, 1, "2")])
    r = spatial.diff_skew(_sp_board(fps=[u2, j1]), "T", {})
    assert r.status == FAIL and "not routed" in r.violations[0]["text"]

def test_decoupling_distance_warns_only_when_far():
    from kicadverify.checks import spatial
    u1 = _sp_fp("U1", [_sp_pad("+3V3", 0, 0, "4"), _sp_pad("GND", 0, 2, "5")])
    near = _sp_fp("C1", [_sp_pad("+3V3", 1.5, 0, "1"), _sp_pad("GND", 2.5, 0, "2")])
    far = _sp_fp("C2", [_sp_pad("+3V3", 10, 0, "1"), _sp_pad("GND", 11, 0, "2")])
    r = spatial.decoupling(_sp_board(fps=[u1, near]), "T", {})
    assert r.status == PASS
    r2 = spatial.decoupling(_sp_board(fps=[u1, near, far]), "T", {})
    assert r2.status == WARN
    text = " ".join(v["text"] for v in r2.violations)
    assert "C2" in text and "U1.4 on +3V3" in text and "C1" not in text


def test_decoupling_bulk_caps_are_not_bypass():
    from kicadverify.checks import spatial
    u1 = _sp_fp("U1", [_sp_pad("+5V", 0, 0, "3")])
    bulk = _sp_fp("C1", [_sp_pad("+5V", 10, 0, "1"), _sp_pad("GND", 11, 0, "2")])
    bulk["value"] = "470uF 10V"
    r = spatial.decoupling(_sp_board(fps=[u1, bulk]), "T", {})
    assert r.status == PASS and "C1" not in " ".join(v["text"] for v in r.violations)
    small = _sp_fp("C2", [_sp_pad("+5V", 10, 0, "1"), _sp_pad("GND", 11, 0, "2")])
    small["value"] = "100nF"
    r2 = spatial.decoupling(_sp_board(fps=[u1, bulk, small]), "T", {})
    assert r2.status == WARN and "C2" in " ".join(v["text"] for v in r2.violations)


def test_decoupling_skips_dnp_and_non_bypass():
    from kicadverify.checks import spatial
    u1 = _sp_fp("U1", [_sp_pad("+3V3", 0, 0, "4")])
    dnp = _sp_fp("C4", [_sp_pad("+3V3", 50, 0, "1"), _sp_pad("GND", 51, 0, "2")], dnp=True)
    series = _sp_fp("C5", [_sp_pad("+3V3", 50, 0, "1"), _sp_pad("+5V", 51, 0, "2")])
    r = spatial.decoupling(_sp_board(fps=[u1, dnp, series]), "T", {})
    assert r.status == PASS and "C4" not in " ".join(v["text"] for v in r.violations)


def test_gnd_return_full_coverage_passes_and_gap_warns():
    from kicadverify.checks import spatial
    rect = [(0, 0), (20, 0), (20, 20), (0, 20)]
    fills = [{"net": "GND", "layer": "In1.Cu", "pts": rect}]
    b = _sp_board(tracks=[_sp_track("SENSOR_OUT", (2, 2), (18, 2)),
                          _sp_track("GND", (0, 40), (40, 40))], fills=fills)
    assert spatial.gnd_return(b, "T", {}).status == PASS
    b2 = _sp_board(tracks=[_sp_track("SENSOR_OUT", (2, 2), (30, 2)),
                           _sp_track("GND", (0, 40), (40, 40))], fills=fills)
    r2 = spatial.gnd_return(b2, "T", {})
    assert r2.status == WARN
    text = " ".join(v["text"] for v in r2.violations)
    assert "SENSOR_OUT" in text and "%" in text and "mm" in text
    assert "GND" not in text  # ground nets carry their own return


def test_gnd_return_skips_short_nets_and_single_layer():
    from kicadverify.checks import spatial
    rect = [(0, 0), (20, 0), (20, 20), (0, 20)]
    b = _sp_board(tracks=[_sp_track("SENSOR_OUT", (30, 2), (36, 2))],
                  fills=[{"net": "GND", "layer": "In1.Cu", "pts": rect}])
    assert spatial.gnd_return(b, "T", {}).status == PASS
    one = _sp_board(tracks=[_sp_track("SENSOR_OUT", (2, 2), (30, 2))],
                    fills=[{"net": "GND", "layer": "In1.Cu", "pts": rect}],
                    layers=("F.Cu",))
    assert spatial.gnd_return(one, "T", {}).status == PASS


# --- vision: renders and the recorded review (PCB-VIS-001) --------------------
def _vision_board():
    return {
        "copper_layers": ["F.Cu", "B.Cu"],
        "outline_bbox": [0, 0, 50, 40],
        "edge_segments": [[[0, 0], [50, 0]], [[50, 0], [50, 40]], [[50, 40], [0, 40]], [[0, 40], [0, 0]]],
        "tracks": [{"net": "/A", "width": 0.3, "layer": "F.Cu", "start": [5, 5], "end": [20, 5]},
                   {"net": "/B", "width": 0.3, "layer": "B.Cu", "start": [5, 20], "end": [20, 20]}],
        "vias": [{"net": "/A", "pos": [10, 10], "drill": 0.3, "size": 0.6}],
        "footprints": [{"ref": "U1", "name": "pkg", "value": "", "layer": "F.Cu", "x": 8, "y": 8,
                        "rot": 0.0, "attr": [], "dnp": False, "models": [], "edges": [], "silk": [],
                        "pads": [{"number": "1", "type": "smd", "shape": "roundrect", "angle": 0,
                                  "net": "/A", "x": 8, "y": 8, "drill": None, "drill2": None,
                                  "size": [1.0, 0.6], "layers": ["F.Cu"], "board_angle": 0.0,
                                  "rratio": 0.25}]}],
        "zone_fills": [{"net": "/A", "layer": "F.Cu", "pts": [[1, 1], [10, 1], [10, 10], [1, 10]]}],
        "pours": [],
        "silk": [{"layer": "F.SilkS", "kind": "line", "w": 0.15, "segs": [[[7.9, 7.9], [8.1, 8.1]]]}],
    }


def test_render_writes_wellformed_layer_svgs(tmp_path):
    import xml.dom.minidom as md

    from kicadverify.checks import render

    files = render.render(_vision_board(), tmp_path / "renders", name="t")
    assert [f.name for f in files] == ["t-top.svg", "t-bottom.svg"]
    for f in files:
        md.parseString(f.read_text(encoding="utf-8"))
    top = (tmp_path / "renders" / "t-top.svg").read_text(encoding="utf-8")
    assert "<line" in top and "<circle" in top and "<polygon" in top
    assert "F.SilkS" not in top  # silk renders as ink, never as a layer name


def test_visual_review_states(tmp_path):
    import json as _json

    from kicadverify.checks.vision import visual_review

    pcb = tmp_path / "demo.kicad_pcb"
    pcb.write_text("(kicad_pcb)", encoding="utf-8")
    assert visual_review({}, "demo", {}, pcb)[0].outcome == "NOT_VERIFIABLE"
    bdir = tmp_path / "vision_bundle"
    bdir.mkdir()
    (bdir / "findings.json").write_text("[]", encoding="utf-8")
    assert visual_review({}, "demo", {}, pcb)[0].status == "PASS"
    (bdir / "findings.json").write_text(_json.dumps(
        [{"layer": "t-top.svg", "where": "near U1", "what": "silk over pad", "severity": "quality"}]),
        encoding="utf-8")
    r = visual_review({}, "demo", {}, pcb)[0]
    assert r.status == "FAIL" and len(r.violations) == 1 and "silk over pad" in r.violations[0]["text"]


def test_vision_validate_normalizes():
    from kicadverify.checks.vision import validate

    fs, notes = validate({"findings": [{"layer": "t-top.svg", "where": "C3", "what": "x",
                                        "severity": "Bogus"}], "notes": "n"})
    assert fs[0]["severity"] == "advisory" and notes == "n"


SILK_TEXT_PCB = """(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0")
 (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (31 "F.SilkS" user))
 (net 0 "")
 (net 1 "GND")
 (footprint "R:R_0603" (layer "F.Cu") (at 10 10) (property "Reference" "R1")
  (fp_text reference "R1" (at 0 -1.5) (layer "F.SilkS")
   (effects (font (size 0.6 0.6) (thickness 0.1))))
  (pad "1" smd rect (at 0 0) (size 0.8 0.8) (layers "F.Cu") (net 1 "GND")))
 (gr_text "5V ONLY" (at 10 10) (layer "F.SilkS")
  (effects (font (size 1.2 1.2) (thickness 0.15))))
 (gr_text "HIDDEN" (at 10 10) (layer "F.SilkS" hide)))
"""


def test_silk_text_over_pads_flags_text_on_exposed_copper(tmp_path):
    from kicadverify.checks import board
    f = tmp_path / "s.kicad_pcb"
    f.write_text(SILK_TEXT_PCB, encoding="utf-8")
    b = board.load(f)
    res = {r.check_id: r for r in board.run(b, "t", {"root": tmp_path, "params": {}, "pins": {}})}
    silk = res["PCB-SILK-002"]
    assert silk.status == WARN, silk.violations
    texts = [v["text"] for v in silk.violations]
    # the hidden text is not collected at all
    assert not any("HIDDEN" in x for x in texts)
    # a deliberate overlap is accepted; with no text at all the check is clean
    res = {r.check_id: r for r in board.run(
        b, "t", {"root": tmp_path, "params": {"pcb": {"silk_pads_ok": ["R1*"]}}, "pins": {}})}
    assert res["PCB-SILK-002"].status == PASS


STACK_PCB = """(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0")
 (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (31 "F.SilkS" user))
 (net 0 "")
 (setup (stackup (layer "F.SilkS" (type "Top Silk") (thickness 0.031))
   (layer "F.Cu" (type "copper") (thickness 0.035))
   (layer "dielectric 1" (type "dielectric") (thickness 0.2) (epsilon_r 4.4))
   (layer "B.Cu" (type "copper") (thickness 0.035))))
 (footprint "R:R_0603" (layer "F.Cu") (at 10 10) (property "Reference" "R1")
  (pad "1" smd rect (at 0 0) (size 0.8 0.8) (layers "F.Cu") (net 1 "GND"))))
"""


def test_stackup_is_loaded_in_order():
    from kicadverify.checks import board
    from pathlib import Path
    f = Path("/tmp/stack_test.kicad_pcb")
    f.write_text(STACK_PCB, encoding="utf-8")
    b = board.load(f)
    kinds = [s["kind"] for s in b["stackup"]]
    assert kinds == ["copper", "dielectric", "copper"], b["stackup"]
    assert b["copper_mm"] == {"F.Cu": 0.035, "B.Cu": 0.035}
    assert b["stackup"][1]["er"] == 4.4 and b["stackup"][1]["thickness"] == 0.2


def test_usb_route_counts_a_segment_once():
    from kicadverify.checks import board
    segs = [((0, 0), (10, 0), "F.Cu"), ((0, 0), (10, 0), "F.Cu"), ((10, 0), (12, 0), "F.Cu")]
    b = {"tracks": [{"net": "SIG", "layer": ly, "width": 0.2, "start": s, "end": e}
                    for s, e, ly in segs],
         "vias": [],
         "footprints": [{"name": "f", "ref": "J1", "dnp": False, "edges": [], "silk": [],
                         "pads": [{"number": "1", "type": "smd", "net": "SIG",
                                   "x": 0.0, "y": 0.0, "size": (0.8, 0.8),
                                   "layers": ["F.Cu"], "angle": 0.0, "drill": 0.0},
                                  {"number": "2", "type": "smd", "net": "SIG",
                                   "x": 12.0, "y": 0.0, "size": (0.8, 0.8),
                                   "layers": ["F.Cu"], "angle": 0.0, "drill": 0.0}]}]}
    # a segment drawn twice with the same ends is one piece of copper
    assert board._usb_route(b, "SIG")[0] == 12.0
    # a detour counts fully: the length is what the signal travels, not a shortest path
    b["tracks"].append({"net": "SIG", "layer": "F.Cu", "width": 0.2,
                        "start": (0, 0), "end": (0, 10)})
    b["tracks"].append({"net": "SIG", "layer": "F.Cu", "width": 0.2,
                        "start": (0, 10), "end": (10, 10)})
    assert board._usb_route(b, "SIG")[0] == 32.0


def test_impedance_flags_width_mismatch():
    from kicadverify.checks import impedance

    def bd(w_p, w_m):
        def seg(s, e, w, n):
            return {"net": n, "layer": "F.Cu", "width": w, "start": s, "end": e}
        return {"tracks": [seg((0, 0), (20, 0), w_p, "USB_DP"), seg((0, 1), (20, 1), w_m, "USB_DM")],
                "vias": [], "stackup": [], "copper_mm": {},
                "footprints": [{"name": "f", "ref": "J1", "dnp": False, "edges": [],
                                "silk": [],
                                "pads": [{"number": "1", "type": "smd", "net": "USB_DP",
                                          "x": 0.0, "y": 0.0, "size": (0.8, 0.8),
                                          "layers": ["F.Cu"], "angle": 0.0, "drill": 0.0},
                                         {"number": "1", "type": "smd", "net": "USB_DM",
                                          "x": 0.0, "y": 1.0, "size": (0.8, 0.8),
                                          "layers": ["F.Cu"], "angle": 0.0, "drill": 0.0}]}]}

    # a 0.3 vs 0.25 width difference on the same layer is a FAIL, no stackup needed
    res = impedance.impedance(bd(0.3, 0.25), "t", {})
    assert res.status == FAIL, res.violations
    assert "trace widths" in res.violations[0]["text"], res.violations
    # the same widths pass, and report no estimate without a stackup
    res = impedance.impedance(bd(0.3, 0.3), "t", {})
    assert res.status == PASS and res.violations == [], res.violations
    assert any("impedance not estimated" in g["text"] for g in res.coverage["unchecked"]), res.coverage


def test_impedance_estimates_a_pair_from_the_stackup():
    from kicadverify.checks import impedance
    w, h, er = 0.35, 0.21, 4.4
    zse = impedance.z_microstrip(w, h, er, 0.035)
    z = impedance.z_diff(zse, 0.25, h)
    # a 0.35 mm pair on a 0.21 mm dielectric sits near 90 ohm with a 0.25 mm gap
    assert 40 < zse < 60, zse
    assert 70 < z < 95, z
    assert impedance.z_diff(zse, 3 * h + 0.01, h) == 2 * zse  # uncoupled at a wide gap
    assert impedance.z_microstrip(0, h, er) is None


def test_ercset_reads_the_project_file(tmp_path):
    from kicadverify.checks import ercset
    p = tmp_path / "b.kicad_pro"
    p.write_text(
        '{"erc": {"rule_severities": {"lib_symbol_issues": "ignore"},'
        ' "erc_exclusions": [{"comment": "waived by hand", "type": "x"}]},'
        ' "board": {"design_settings": {"rule_severities": {"silkscreen_overlap": "ignore"},'
        ' "drc_exclusions": [{"comment": "", "type": "y"}]}}}', encoding="utf-8")
    res = ercset.run(p, "t")
    assert res.status == WARN, res.violations
    texts = [v["text"] for v in res.violations]
    assert any("exclusion without a comment" in x for x in texts), texts
    # muted rules are recorded in the detail, not as findings (KiCad itself ships defaults muted)
    assert "muted to ignore" in res.detail and "lib_symbol_issues" in res.detail
    assert "silkscreen_overlap" in res.detail
    assert res.coverage["scope"] == "ERC and DRC severities and exclusions"

    p.write_text("{}", encoding="utf-8")
    res = ercset.run(p, "t")
    assert res.status == PASS and res.violations == []
    assert "defaults in use" in res.detail


def test_bom_package_shorthand_and_retired_export_folders(tmp_path):
    # ulx3s: a hand-made BOM writes the package as 603, SOD-323...; and the only BOMs in the
    # repository sit under old/plot/, exports of an older revision that are not this board's
    from kicadverify.checks import fab
    assert fab._same_package("603", "R_0603_1608Metric") and fab._same_package("SOD-323", "D_SOD-323")
    assert not fab._same_package("603", "C_0805_2012Metric") and not fab._same_package("SMD 2-pin", "Keystone_3000")
    (tmp_path / "old" / "plot").mkdir(parents=True)
    (tmp_path / "old" / "plot" / "board_bom.csv").write_text("Designator,Footprint\nR1,603\n", encoding="utf-8")
    (tmp_path / "fab").mkdir()
    (tmp_path / "fab" / "board_bom.csv").write_text("Designator,Footprint\nR1,603\n", encoding="utf-8")
    _g, _d, boms, _c = fab.find_outputs(tmp_path, {})
    assert [b.relative_to(tmp_path).as_posix() for b in boms] == ["fab/board_bom.csv"]


def _fake_kicad(monkeypatch, report):
    """kicad-cli stand-in that writes `report` where the -o argument asks for it."""
    from kicadverify.checks import kicad_cli

    def run(args, timeout=900):
        out = args[args.index("-o") + 1]
        Path(out).write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.setattr(kicad_cli, "_run", run)
    return kicad_cli


def test_erc_engine_warnings_and_fed_power_pins_do_not_block(tmp_path, monkeypatch):
    # werkzeug, sergei, blaustahl...: dozens of [warning] unconnected wire ends inside a failing ERC,
    # and power_pin_not_driven on rails a connector feeds (a missing PWR_FLAG). A rail whose every pin
    # is a power input stays an error: nothing feeds it
    sch = tmp_path / "b.kicad_sch"
    sch.write_text("(kicad_sch)", encoding="utf-8")
    report = {"sheets": [{"violations": [
        {"severity": "warning", "type": "unconnected_wire_endpoint", "description": "Unconnected wire endpoint",
         "items": [{"description": "Horizontal Wire, length 2 mm"}]},
        {"severity": "error", "type": "power_pin_not_driven", "description": "Input Power pin not driven",
         "items": [{"description": "Symbol U1 Pin 3 [VDD, Power input, Line]"}]},
        {"severity": "error", "type": "power_pin_not_driven", "description": "Input Power pin not driven",
         "items": [{"description": "Symbol U2 Pin 5 [VCC, Power input, Line]"}]}]}]}
    kc = _fake_kicad(monkeypatch, report)
    nl = {"pin_net": {("U1", "3"): "+5V", ("J1", "1"): "+5V", ("U2", "5"): "/VRAIL"},
          "nets": {"+5V": [{"ref": "U1", "pin": "3", "type": "power_in"}, {"ref": "J1", "pin": "1", "type": "passive"}],
                   "/VRAIL": [{"ref": "U2", "pin": "5", "type": "power_in"}]}}
    erc, hyg = kc.erc(sch, "t", params={}, nl=nl)
    assert erc.status == FAIL and len(erc.violations) == 2
    warn = [v for v in erc.violations if v.get("status") == WARN]
    assert len(warn) == 1 and "unconnected_wire_endpoint" in warn[0]["text"]
    assert any("U2 Pin 5" in v["text"] and "status" not in v for v in erc.violations)
    assert "fed through J1 pin 1 (passive)" in hyg.violations[0]["text"]


def test_drc_without_project_rules_judges_rule_checks_as_warnings(tmp_path, monkeypatch):
    # ulx3s: a KiCad 7 board whose .kicad_pro is a stub; DRC against KiCad's defaults reports
    # thousands of clearance and track-width errors that are not the designer's rules
    pcb = tmp_path / "b.kicad_pcb"
    pcb.write_text("(kicad_pcb)", encoding="utf-8")
    (tmp_path / "b.kicad_pro").write_text('{"meta": {"filename": "b.kicad_pro", "version": 3}}', encoding="utf-8")
    report = {"violations": [
        {"severity": "error", "type": "clearance", "description": "Clearance violation", "items": []},
        {"severity": "error", "type": "courtyards_overlap", "description": "Courtyards overlap", "items": []}],
        "unconnected_items": [{"severity": "error", "type": "unconnected_items", "description": "Missing",
                               "items": []}]}
    kc = _fake_kicad(monkeypatch, report)
    res = {r.check_id: r for r in kc.drc(pcb, "t")}
    drc = res["PCB-DRC-001"]
    assert drc.status == FAIL and "no design rules" in drc.detail  # the courtyard overlap does not depend on rules
    assert [v.get("status") for v in drc.violations] == [WARN, None]
    assert res["PCB-CONN-001"].status == WARN
    (tmp_path / "b.kicad_pro").write_text('{"board": {"design_settings": {"rules": {"min_clearance": 0.1}}}}',
                                          encoding="utf-8")
    res = {r.check_id: r for r in kc.drc(pcb, "t")}
    assert [v.get("status") for v in res["PCB-DRC-001"].violations] == [None, None]
    assert res["PCB-CONN-001"].status == FAIL


def test_erc_and_drc_self_conflicts_are_hygiene(tmp_path, monkeypatch):
    # sergei's U2 draws every GND pin as a power output; eurorack-pmod has two PWR_FLAGs on one rail;
    # an unconnected input is reported twice (pin_not_connected and pin_not_driven). Two outputs of
    # different names still conflict
    sch = tmp_path / "b.kicad_sch"
    sch.write_text("(kicad_sch)", encoding="utf-8")
    pin = "Symbol {} Pin {} [{}, {}, Line]"
    po = "Power output"
    viol = [("pin_to_pin", [pin.format("U2", 5, "GND", po), pin.format("U2", 39, "GND", po)]),
            ("pin_to_pin", [pin.format("#FLG01", 1, "pwr", po), pin.format("#FLG06", 1, "pwr", po)]),
            ("pin_to_pin", [pin.format("U3", 1, "VOUT", po), pin.format("U4", 1, "VOUT", po)]),
            ("pin_to_pin", [pin.format("#FLG03", 1, "pwr", po), pin.format("U8", 2, "VO", po)]),
            ("pin_to_pin", [pin.format("A2", 3, "GND", po), pin.format("A2", 33, "AGND", po)]),
            ("pin_not_driven", [pin.format("U4", 24, "SWCLK", "Input")])]
    report = {"sheets": [{"violations": [
        {"severity": "error", "type": t, "description": t, "items": [{"description": d} for d in items]}
        for t, items in viol]}]}
    kc = _fake_kicad(monkeypatch, report)
    nl = {"pin_net": {("U4", "24"): "unconnected-(U4-SWCLK-Pad24)"},
          "nets": {"unconnected-(U4-SWCLK-Pad24)": [{"ref": "U4", "pin": "24", "type": "input"}]}}
    erc, hyg = kc.erc(sch, "t", params={}, nl=nl)
    assert [v["text"].split(":")[0] for v in erc.violations] == ["[error] pin_to_pin"]
    assert "U3 Pin 1" in erc.violations[0]["text"] and len(hyg.violations) == 5
    pcb = tmp_path / "b.kicad_pcb"
    pcb.write_text("(kicad_pcb)", encoding="utf-8")
    (tmp_path / "b.kicad_pro").write_text('{"board": {"design_settings": {"rules": {"min_clearance": 0.1}}}}',
                                          encoding="utf-8")
    z = "Zone [{}] on F.Cu, priority 0"
    kc = _fake_kicad(monkeypatch, {"violations": [
        {"severity": "error", "type": "zones_intersect", "description": "Copper zones intersect",
         "items": [{"description": z.format("/PWR3V3")}, {"description": z.format("/PWR3V3")}]},
        {"severity": "error", "type": "zones_intersect", "description": "Copper zones intersect",
         "items": [{"description": z.format("/PWR3V3")}, {"description": z.format("GND")}]}],
        "unconnected_items": []})
    drc = {r.check_id: r for r in kc.drc(pcb, "t")}["PCB-DRC-001"]
    assert [v.get("status") for v in drc.violations] == [WARN, None] and drc.status == FAIL



def test_quoted_sheet_pin_name_is_found(tmp_path):
    # KiCad 10.0.9 writes "Hierarchical Sheet Pin '+3V0_AREF'": with the quotes kept, the pin was not
    # found, the engine's word was kept, and eurorack-pmod's unwired +3V0_AREF failed the ERC
    from kicadverify.checks import kicad_cli
    sch = tmp_path / "root.kicad_sch"
    sch.write_text('(kicad_sch (sheet (at 140 35) (size 20 10) (pin "+3V0_AREF" output (at 161.29 40.64 0))))',
                   encoding="utf-8")
    v = {"items": [{"description": "Hierarchical Sheet Pin '+3V0_AREF'", "pos": {"x": 161.29, "y": 40.64}}]}
    assert kicad_cli._sheet_pin_wired(sch, v, {}) is False


def test_orphan_sheet_pin_is_hygiene_but_a_labelled_one_is_not(tmp_path, monkeypatch):
    # eurorack-pmod's +3V0_AREF: no hierarchical label inside the sheet, no wire outside. KiCad reports
    # it twice (hier_label_mismatch and pin_not_connected); both are one orphan drawing. A sheet pin
    # with a label inside but no wire outside is an open signal and stays an error
    sch = tmp_path / "root.kicad_sch"
    sch.write_text('(kicad_sch (sheet (at 140 35) (size 20 10) (pin "+3V0_AREF" output (at 161.29 40.64 0))'
                   ' (pin "ADC_IN" input (at 161.29 43.18 0))))', encoding="utf-8")
    orphan = {"description": "Hierarchical Sheet Pin '+3V0_AREF'", "pos": {"x": 161.29, "y": 40.64}}
    labelled = {"description": "Hierarchical Sheet Pin 'ADC_IN'", "pos": {"x": 161.29, "y": 43.18}}
    report = {"sheets": [{"violations": [
        {"severity": "error", "type": "hier_label_mismatch", "description": "Sheet pin +3V0_AREF has no label",
         "items": [orphan]},
        {"severity": "error", "type": "pin_not_connected", "description": "Pin not connected", "items": [orphan]},
        {"severity": "error", "type": "pin_not_connected", "description": "Pin not connected", "items": [labelled]}]}]}
    kc = _fake_kicad(monkeypatch, report)
    erc, hyg = kc.erc(sch, "t", params={}, nl={"pin_net": {}, "nets": {}})
    assert len(erc.violations) == 1 and "ADC_IN" in erc.violations[0]["text"]
    assert len(hyg.violations) == 2 and all("+3V0_AREF" in v["text"] for v in hyg.violations)


def _usb_chip(text, value):
    # a chip on both lines of the pair, as the USB controller of the board
    chip = (f' (footprint "Package_DFN_QFN:QFN-24" (layer "F.Cu") (at 5 15) (property "Reference" "U1")'
            f' (property "Value" "{value}")'
            ' (pad "1" smd rect (at 0 0) (size 0.3 0.3) (layers "F.Cu") (net 1 "USB_DP"))'
            ' (pad "2" smd rect (at 0 1) (size 0.3 0.3) (layers "F.Cu") (net 2 "USB_DM")))\n'
            ' (segment (start 10 10)')
    return text.replace(" (segment (start 10 10)", chip, 1)


def test_usb_skew_on_a_full_speed_pair_is_judged_at_full_speed(tmp_path):
    # ups-to-esp32 ships with 24 mm of skew on the ESP32-S3's pair: at 12 Mb/s that is harmless. The
    # same 6 mm on a CH340C passes, 30 mm warns, and a high-speed hub still fails at 1.5 mm
    res = _usb_run(tmp_path, _usb_chip(USB_PCB, "CH340C"))
    assert res.status != FAIL and not any("apart" in v["text"] for v in res.violations), res.violations
    far = _usb_chip(USB_PCB, "ESP32-S3-WROOM-1").replace("(end 40 10)", "(end 64 10)")
    res = _usb_run(tmp_path, far)
    assert res.status == WARN and any("30.00 mm apart on a full-speed pair" in v["text"] for v in res.violations)
    res = _usb_run(tmp_path, _usb_chip(USB_PCB, "USB2514B"))
    assert res.status == FAIL and any("6.00 mm apart (limit 1.5 mm" in v["text"] for v in res.violations)
    # a design that sets its own budget gets it, whatever the chip
    res = _usb_run(tmp_path, _usb_chip(USB_PCB, "CH340C"), {"pcb": {"usb_skew_mm": 2}})
    assert res.status == FAIL


def test_zone_saved_without_fill_warns_and_the_refill_decides():
    # megadesk and upsy-desky ship with their GND zones saved unfilled: the plotted Gerbers are
    # refilled. Fast mode warns; with the engine's refill, a zone that fills is a warning and one that
    # still fills nothing is a FAIL
    from kicadverify.checks import board
    pad = [{"number": "1", "type": "smd", "drill": None, "drill2": None, "size": (1, 1),
            "net": "GND", "x": 5, "y": 5}]
    zones = [{"net": "GND", "layers": ["F.Cu"], "keepout": False}]
    saved = _mini_board(fp_pads=pad, zones=zones, fills=[])
    r = board.zone_planes(saved, "t")
    assert r.status == WARN and "saved without its fill" in r.violations[0]["text"]
    assert r.violations[0]["status"] == WARN
    filled = _mini_board(fp_pads=pad, zones=zones,
                         fills=[{"net": "GND", "layer": "F.Cu", "pts": [(0, 0), (10, 0), (10, 10), (0, 10)]}])
    assert board.zone_planes(saved, "t", refilled=filled).status == WARN
    r = board.zone_planes(saved, "t", refilled=saved)
    assert r.status == FAIL and "even after KiCad's refill" in r.violations[0]["text"]


def test_zone_on_f_and_b_cu_is_read_on_both_layers(tmp_path):
    # megadesk's planes are saved on "F&B.Cu": the fills on F.Cu and B.Cu belong to them
    from kicadverify.checks import board
    f = tmp_path / "z.kicad_pcb"
    f.write_text("""(kicad_pcb (version 20240108) (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (31 "B.Cu" signal))
 (net 0 "") (net 1 "GND")
 (zone (net 1) (net_name "GND") (layers "F&B.Cu")
  (filled_polygon (layer "F.Cu") (pts (xy 0 0) (xy 1 0) (xy 1 1)))
  (filled_polygon (layer "B.Cu") (pts (xy 0 0) (xy 1 0) (xy 1 1)))))""", encoding="utf-8")
    b = board.load(f)
    assert b["zones"][0]["layers"] == ["F.Cu", "B.Cu"]
    assert not any("saved without its fill" in v["text"] for v in board.zone_planes(b, "t").violations)


def test_power_symbol_on_a_rail_fed_by_a_connector_is_hygiene(tmp_path, monkeypatch):
    # KiCad 10 writes "Symbol #PWR02 Pin 1 [Power input, Line]" with no pin name: the rail is the power
    # symbol's Value, read from the schematic. GND fed by the connector's pin is a missing PWR_FLAG;
    # +3V3 with nothing that can feed it stays an error
    sch = tmp_path / "b.kicad_sch"
    sch.write_text('(kicad_sch (symbol (lib_id "power:GND") (at 1 1 0) (property "Reference" "#PWR02" (at 0 0 0))'
                   ' (property "Value" "GND" (at 0 0 0)))'
                   ' (symbol (lib_id "power:+3V3") (at 2 2 0) (property "Reference" "#PWR05" (at 0 0 0))'
                   ' (property "Value" "+3V3" (at 0 0 0))))', encoding="utf-8")
    item = "Symbol {} Pin 1 [Power input, Line]"
    kc = _fake_kicad(monkeypatch, {"sheets": [{"violations": [
        {"severity": "error", "type": "power_pin_not_driven", "description": "Input Power pin not driven",
         "items": [{"description": item.format(r)}]} for r in ("#PWR02", "#PWR05")]}]})
    nl = {"pin_net": {("J1", "2"): "GND", ("U1", "1"): "+3V3"},
          "nets": {"GND": [{"ref": "J1", "pin": "2", "type": "passive"}],
                   "+3V3": [{"ref": "U1", "pin": "1", "type": "power_in"}]}}
    erc, hyg = kc.erc(sch, "t", params={}, nl=nl)
    assert len(erc.violations) == 1 and "#PWR05" in erc.violations[0]["text"]
    assert len(hyg.violations) == 1 and "fed through J1 pin 2" in hyg.violations[0]["text"]


def test_drc_inside_one_footprint_warns(tmp_path, monkeypatch):
    # upsy-desky's USB-C receptacle: its pads sit 0.18 mm from its own NPTH pegs, under KiCad's 0.25 mm
    # hole clearance. Between two footprints, or a track and a footprint, the error stays
    pcb = tmp_path / "b.kicad_pcb"
    pcb.write_text("(kicad_pcb)", encoding="utf-8")
    (tmp_path / "b.kicad_pro").write_text('{"board": {"design_settings": {"rules": {"min_clearance": 0.1}}}}',
                                          encoding="utf-8")
    hc = "Hole clearance violation"
    kc = _fake_kicad(monkeypatch, {"violations": [
        {"severity": "error", "type": "hole_clearance", "description": hc,
         "items": [{"description": "Pad A1 [GND] of J3 on F.Cu"}, {"description": "NPTH pad of J3"}]},
        {"severity": "error", "type": "hole_clearance", "description": hc,
         "items": [{"description": "Pad 2 [Net-(D35-A)] of SW41 on F.Cu"}, {"description": "NPTH pad of SW34"}]}],
        "unconnected_items": []})
    res = {r.check_id: r for r in kc.drc(pcb, "t")}
    drc = res["PCB-DRC-001"]
    assert drc.status == FAIL and [v.get("status", FAIL) for v in drc.violations] == [WARN, FAIL]
    assert "the footprint's own geometry" in drc.violations[0]["text"]


def test_bridge_rectifier_is_not_a_reversed_diode():
    # Doorman's MB6S: its + output on +24V and its - output on GND is how a bridge is used
    comps = {"D2": {"value": "MB6S", "part": "D_Bridge_+-AA", "pins": {
        "1": {"name": "+", "type": "passive"}, "2": {"name": "-", "type": "passive"},
        "3": {"name": "~", "type": "passive"}, "4": {"name": "~", "type": "passive"}}}}
    nets = {"+24V": [{"ref": "D2", "pin": "1", "name": "+", "type": "passive"}],
            "GND": [{"ref": "D2", "pin": "2", "name": "-", "type": "passive"}],
            "/AC1": [{"ref": "D2", "pin": "3", "name": "~", "type": "passive"}],
            "/AC2": [{"ref": "D2", "pin": "4", "name": "~", "type": "passive"}]}
    res, _ = circuit.run(_nl(comps, nets), "t", {})
    assert _status(res, "CIR-POL-001") == PASS


def test_pinmap_merged_connector_contacts_and_unused_pads_warn():
    # a 16-pin USB-C receptacle: VBUS on pads A4 and A9, the 24-pin symbol's B4 and B9 have no pad of
    # their own; a tactile switch's second pad pair (3, 4) has no symbol pin and no net. Both warn,
    # each line carrying its own status, beside a lost connection that still fails
    vb = {"name": "VBUS", "type": "passive"}
    pins = {"A4": vb, "A9": vb, "B4": vb, "B9": vb}
    nl = {"components": {"J1": {"value": "USB_C", "footprint": "C:USB16", "pins": pins},
                         "SW1": {"value": "SW", "footprint": "B:TACT", "pins": {
                             "1": {"name": "1", "type": "passive"}, "2": {"name": "2", "type": "passive"}}},
                         "U1": {"value": "MCU", "footprint": "Q:QFN", "pins": {
                             "1": {"name": "GND", "type": "power_in"}, "33": {"name": "GND", "type": "power_in"}}}},
          "pin_net": {**{("J1", p): "VBUS" for p in pins}, ("SW1", "1"): "/EN", ("SW1", "2"): "GND",
                      ("U1", "1"): "GND", ("U1", "33"): "GND"}}
    b = {"footprints": [_fp("J1", "C:USB16", [("A4", "VBUS", "smd"), ("A9", "VBUS", "smd")], value="USB_C"),
                        _fp("SW1", "B:TACT", [("1", "/EN", "smd"), ("2", "GND", "smd"), ("3", "", "smd"),
                                               ("4", "", "smd")], value="SW"),
                        _fp("U1", "Q:QFN", [("1", "GND", "smd")], value="MCU")]}
    r = parity.run(b, nl, "t")[1]
    st = {v["text"].split(":")[0] + ":" + v["text"].split("pin ")[-1][:3]: v.get("status", FAIL) for v in r.violations}
    assert r.status == FAIL
    assert [v.get("status", FAIL) for v in r.violations if v["text"].startswith("U1")] == [FAIL]
    assert all(v.get("status") == WARN for v in r.violations if v["text"].startswith(("J1", "SW1"))), st
    assert any("contacts merged in the footprint" in v["text"] for v in r.violations)


def test_silk_over_a_pad_tented_on_that_side_is_not_flagged(tmp_path):
    # Doorman's back-side logo over the ESP32-S3 module's thermal-via pads (pad 41: *.Cu and F.Mask only,
    # tented on the back): ink on solder mask, not on copper. The same pad opened on both sides is flagged
    from kicadverify.checks import board
    def run(layers):
        f = tmp_path / "t.kicad_pcb"
        f.write_text(f"""(kicad_pcb (version 20241229) (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (37 "F.SilkS" user) (36 "B.SilkS" user))
 (net 0 "") (net 1 "GND")
 (footprint "RF_Module:ESP32-S3-WROOM-1" (layer "F.Cu") (at 10 10) (property "Reference" "U1")
  (pad "41" thru_hole circle (at 0 0) (size 0.6 0.6) (drill 0.3) (layers {layers}) (net 1 "GND")))
 (gr_line (start 8 10) (end 12 10) (stroke (width 0.2) (type solid)) (layer "B.SilkS")))""", encoding="utf-8")
        return board.silk_over_pads(board.load(f), {})[0]
    assert run('"*.Cu" "F.Mask"') == []
    assert run('"*.Cu" "*.Mask"')
