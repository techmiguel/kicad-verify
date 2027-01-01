"""Checks written from the fourth held-out errata set's misses, after its one first run: MOSFETs that
their body diode defeats, gates only a connector drives, a twin supply pin left open, an interrupt line
on a chip select, an AC-DC module's swapped outputs, rails carried through links."""
from kicadverify.checks import circuit, parts


def _n(comps, wires):
    """comps: {ref: (value, {pin: name}, part)}; wires: {net: [(ref, pin)]}."""
    nl = {"components": {}, "nets": {}, "pin_net": {}}
    for ref, (value, pins, part) in comps.items():
        nl["components"][ref] = {"ref": ref, "value": value, "footprint": "", "lib": "x", "part": part,
                                 "fields": {}, "datasheet": "", "description": "",
                                 "pins": {n: {"name": v, "type": "passive"} for n, v in pins.items()}}
    for net, nodes in wires.items():
        nl["nets"][net] = []
        for ref, pin in nodes:
            p = nl["components"][ref]["pins"][pin]
            nl["nets"][net].append({"ref": ref, "pin": pin, "name": p["name"], "type": p["type"]})
            nl["pin_net"][(ref, pin)] = net
    return nl


FET = {"1": "G", "2": "S", "3": "D"}
R = {"1": "", "2": ""}


def test_low_side_n_mosfet_with_drain_on_ground_is_reversed():
    bad = _n({"Q2": ("AO3400A", FET, "Q_NMOS_GSD"), "J1": ("Conn", {"5": "Pin_5", "1": "Pin_1"}, "Conn"),
              "R6": ("1k", R, "R"), "U1": ("MCU", {"1": "PA1", "2": "GND", "3": "VDD"}, "MCU")},
             {"Net-(Q2-G)": [("Q2", "1"), ("R6", "2")], "/CTRL": [("R6", "1"), ("U1", "1")],
              "Net-(J1-Pin_5)": [("J1", "5"), ("Q2", "2")], "GND": [("Q2", "3"), ("U1", "2")],
              "+5V": [("J1", "1"), ("U1", "3")]})
    found, n = circuit.fet_orientation(circuit.Circuit(bad, {}))
    assert n == 1 and len(found) == 1 and "drain on GND" in found[0]
    ok = _n({"Q2": ("AO3400A", FET, "Q_NMOS_GSD"), "J1": ("Conn", {"5": "Pin_5"}, "Conn")},
            {"Net-(J1-Pin_5)": [("J1", "5"), ("Q2", "3")], "GND": [("Q2", "2")], "Net-(Q2-G)": [("Q2", "1")]})
    assert circuit.fet_orientation(circuit.Circuit(ok, {}))[0] == []


def test_reverse_polarity_p_mosfet_with_its_source_on_the_input_is_reversed():
    def board(src_on_input):
        s, d = ("Net-(IN)", "Net-(OUT)") if src_on_input else ("Net-(OUT)", "Net-(IN)")
        return _n({"Q1": ("AO3401A", {"1": "G", "2": "S", "3": "D"}, "Q_PMOS_GSD"),
                   "J1": ("Conn", {"1": "Pin_1", "2": "Pin_2"}, "Conn"), "R4": ("100k", R, "R"),
                   "F1": ("1A", R, "Fuse")},
                  {"Net-(IN)": [("J1", "1"), ("Q1", "2" if src_on_input else "3")],
                   "Net-(OUT)": [("Q1", "3" if src_on_input else "2"), ("F1", "1")],
                   "Net-(Q1-G)": [("Q1", "1"), ("R4", "1")], "GND": [("R4", "2"), ("J1", "2")]}), s, d
    nl, _, _ = board(True)
    found, _ = circuit.fet_orientation(circuit.Circuit(nl, {}))
    assert len(found) == 1 and "source on the input" in found[0]
    nl, _, _ = board(False)
    assert circuit.fet_orientation(circuit.Circuit(nl, {}))[0] == []


def test_a_gate_only_a_connector_drives_needs_a_pull_down():
    def board(pull):
        comps = {"Q1": ("2N7002", FET, "Q_NMOS_GSD"), "J1": ("Conn", {"7": "Pin_7"}, "Conn"), "R1": ("100", R, "R")}
        wires = {"/PWM": [("J1", "7"), ("R1", "1")], "Net-(Q1-G)": [("R1", "2"), ("Q1", "1")],
                 "GND": [("Q1", "2")], "/LOAD": [("Q1", "3")]}
        if pull:
            comps["R2"] = ("100k", R, "R")
            wires["Net-(Q1-G)"].append(("R2", "1"))
            wires["GND"].append(("R2", "2"))
        return _n(comps, wires)
    found, _ = parts.must_connect(board(False))
    assert any("Q1" in f["text"] and "pull-down" in f["text"] for f in found)
    found, _ = parts.must_connect(board(True))
    assert not any("gate" in f["text"] for f in found)


def test_a_twin_supply_pin_left_open():
    pins = {"1": "GND", "2": "GND", "3": "VDD", "4": "PA1"}  # power_in below
    nl = _n({"U3": ("STM32", pins, "STM32"), "C1": ("100n", R, "C")},
            {"GND": [("U3", "1"), ("C1", "2")], "+3V3": [("U3", "3"), ("C1", "1")],
             "unconnected-(U3-GND-Pad2)": [("U3", "2")]})
    for n in ("1", "2"):
        nl["components"]["U3"]["pins"][n]["type"] = "power_in"
    found, _ = parts.must_connect(nl)
    hit = [f for f in found if "GND pin 2 left open" in f["text"]]
    assert hit and hit[0].get("status") is None  # a bare chip: FAIL
    nl["components"]["U3"]["value"] = "Teensy_4.0"
    hit = [f for f in parts.must_connect(nl)[0] if "GND pin 2" in f["text"]]
    assert hit and hit[0]["status"] == "WARN"  # a module joins its own ground pins
    nl["components"]["U3"]["value"] = "STM32"
    for n in ("1", "2"):
        nl["components"]["U3"]["pins"][n]["type"] = "passive"
    hit = [f for f in parts.must_connect(nl)[0] if "GND pin 2" in f["text"]]
    assert hit and hit[0]["status"] == "WARN"  # a passive ground pin (a filter's second GND) may be a duplicate


def test_back_to_back_mosfets_are_not_reversed():
    nl = _n({"Q1": ("AO3400A", FET, "Q_NMOS_GSD"), "Q3": ("AO3400A", FET, "Q_NMOS_GSD")},
            {"/LS1": [("Q1", "1"), ("Q3", "1")], "Net-(Q1-S)": [("Q1", "2"), ("Q3", "2")],
             "GND": [("Q3", "3")], "/LOAD": [("Q1", "3")]})
    assert circuit.fet_orientation(circuit.Circuit(nl, {}))[0] == []


def test_an_interrupt_net_on_a_chip_select_pin():
    nl = _n({"U4": ("E80-900M", {"6": "NSS", "7": "DIO1", "8": "SCK", "1": "GND"}, "LoRa"),
             "U2": ("Host", {str(i): f"P{i}" for i in range(1, 10)}, "Host")},
            {"LORA_IRQ": [("U4", "6"), ("U2", "3")], "LORA_CS": [("U2", "4")]})
    found, n = parts.control_names(nl)
    assert n == 1 and len(found) == 1 and "U4.NSS" in found[0]["text"] and found[0].get("status") is None
    nl2 = _n({"U4": ("E80-900M", {"6": "NSS", "7": "DIO1"}, "LoRa"),
              "U2": ("Host", {str(i): f"P{i}" for i in range(1, 10)}, "Host")},
             {"LORA_IRQ": [("U4", "7"), ("U2", "3")], "LORA_CS": [("U4", "6"), ("U2", "4")]})
    assert parts.control_names(nl2)[0] == []


def test_rails_keep_their_voltage_through_links_and_regulators_compare_across_them():
    nl = _n({"U5": ("AMS1117-3.3", {"1": "GND", "2": "VO", "3": "VI"}, "AMS1117"),
             "JP3": ("Jumper", {"1": "A", "2": "B"}, "SolderJumper_2_Bridged"),
             "C1": ("10u", {"1": "+", "2": "-"}, "CP")},
            {"Net-(JP3-A)": [("U5", "2"), ("JP3", "1")], "+5V": [("JP3", "2"), ("C1", "1")],
             "GND": [("U5", "1"), ("C1", "2")], "VIN": [("U5", "3")]})
    cir = circuit.Circuit(nl, {})
    assert cir.rail_name_voltage("Net-(JP3-A)") == (5.0, "+5V")
    res = {r.check_id: r for r in circuit.run(nl, "t", {})[0]}
    assert res["CIR-REG-001"].status == "FAIL" and "joined to +5V" in res["CIR-REG-001"].violations[0]["text"]
    nl["nets"]["+3V3"] = nl["nets"].pop("+5V")
    for k in list(nl["pin_net"]):
        if nl["pin_net"][k] == "+5V":
            nl["pin_net"][k] = "+3V3"
    res = {r.check_id: r for r in circuit.run(nl, "t", {})[0]}
    assert res["CIR-REG-001"].status == "PASS"


def test_addressable_leds_are_not_two_terminal_diodes():
    c = {"ref": "D3", "lib": "LED", "part": "WS2812B", "value": "WS2812B",
         "pins": {"1": {"name": "VDD"}, "2": {"name": "DOUT"}, "3": {"name": "VSS"}, "4": {"name": "DIN"}}}
    assert circuit._kind(c) == "other"


def test_isolated_converter_output_names_compare():
    from kicadverify import partdata as pd
    user = pd.named_pins({"1": {"name": "AC1"}, "2": {"name": "AC2"}, "3": {"name": "Vo+"}, "4": {"name": "Vo-"}})
    ref = pd.named_pins({"1": {"name": "AC/L"}, "2": {"name": "AC/N"}, "3": {"name": "-Vout"}, "4": {"name": "+Vout"}})
    assert {n for n, _, _ in pd.compare_pinouts(user, ref)} == {"3", "4"}


def test_clock_oscillator_on_crystal_footprint_is_not_a_crystal():
    from kicadverify.checks.circuit import _is_crystal
    xo = {"value": "KC2016K80.0000C1GE00", "footprint": "Crystal:Crystal_SMD_2016-4Pin_2.0x1.6mm",
          "lib": "Oscillator", "description": "programmable oscillator (with output enable pin)",
          "pins": {"1": {"name": "OE"}, "2": {"name": "GND"}, "3": {"name": "OUT"}, "4": {"name": "VDD"}}}
    assert not _is_crystal(xo, "Y1")
    xtal = {"value": "16MHz", "footprint": "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", "lib": "Device",
            "description": "Four pin crystal", "pins": {"1": {"name": "1"}, "2": {"name": "2"},
                                                        "3": {"name": "3"}, "4": {"name": "4"}}}
    assert _is_crystal(xtal, "Y2")


def test_ship_keeps_the_designers_cpl_rotation(tmp_path):
    from kicadverify import ship
    f = tmp_path / "CPL_JLCPCB.csv"
    f.write_text("Designator,Mid X,Mid Y,Layer,Rotation\nK1,130.9mm,-137.35mm,Top,180\n", encoding="utf-8")
    rots, src = ship.designer_rotations([f])
    assert rots["K1"] == (130.9, -137.35, "t", 180.0) and src == f


def test_decoupling_reads_values_without_farad_and_skips_filter_stages():
    from kicadverify.checks.spatial import decoupling

    def cap(ref, value, x):
        return {"ref": ref, "value": value, "dnp": False, "x": x, "y": 0.0,
                "pads": [{"number": "1", "net": "/+1V8_VCO", "x": x, "y": 0.0},
                         {"number": "2", "net": "/GND", "x": x, "y": 1.0}]}
    ic = {"ref": "U1", "value": "RADAR", "dnp": False, "x": 0.0, "y": 0.0,
          "pads": [{"number": "M6", "net": "/+1V8_VCO", "x": 0.0, "y": 0.0}]}
    board = {"footprints": [ic, cap("C1", "100n", 2.0), cap("C2", "1u", 7.0), cap("C3", "10u", 9.0)]}
    r = decoupling(board, "b", {})
    assert r.status == "PASS" and "C2 behind C1" in r.detail
    board = {"footprints": [ic, cap("C1", "100n", 7.0)]}
    assert decoupling(board, "b", {}).status == "WARN"
