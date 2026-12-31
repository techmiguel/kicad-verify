from kicadverify import partdata as pd
from kicadverify.checks import parts

DS_TEXT = """
Pin Functions

   Pin      Name      Description
    1           RO    Receiver output
    2           RE    Receiver output enable active LOW
    3           DE    Driver output enable active HIGH
    4           DI    Driver input
    5       GND       Ground connection
    6           A     Non-inverting driver output / receiver input
    7           B     Inverting driver output / receiver input
    8           VCC   Positive supply
"""
RS485 = {"1": "RO", "2": "RE", "3": "DE", "4": "DI", "5": "GND", "6": "A", "7": "B", "8": "VCC"}


def test_datasheet_agrees_and_finds_a_swap():
    maps = pd.pin_tables(DS_TEXT, RS485.values(), 8)
    assert pd.datasheet_verdict(pd.named_pins(RS485), maps) is None
    swapped = dict(RS485, **{"6": "B", "7": "A"})
    head, moved = pd.datasheet_verdict(pd.named_pins(swapped), maps)
    assert sorted(moved) == [("6", "B", "7"), ("7", "A", "6")]


def test_other_naming_style_is_not_a_finding():
    other = {"1": "R", "2": "~RE", "3": "DE", "4": "D", "5": "VSS", "6": "Y", "7": "Z", "8": "VDD"}
    assert pd.datasheet_verdict(pd.named_pins(other), pd.pin_tables(DS_TEXT, other.values(), 8)) is None


def test_compare_pinouts_needs_a_closed_permutation():
    moved = pd.compare_pinouts({"4": "VCC", "8": "GND"}, {"4": "V-", "8": "V+"})
    assert moved == [("4", "VCC", "8"), ("8", "GND", "4")]
    assert pd.compare_pinouts({"1": "VIN", "2": "GND", "3": "VOUT"}, {"1": "VIN", "2": "GND", "3": "VOUT"}) == []
    # a pin the reference does not name anywhere: not a swap
    assert pd.compare_pinouts({"1": "FOO", "2": "BAR"}, {"1": "BAR", "2": "BAZ"}) == []


def test_passive_size_codes():
    assert pd.passive_size("CL10B104KB8NNNC") == "0603"
    assert pd.passive_size("GRM155R71C104KA88D") == "0402"
    assert pd.passive_size("RC0402FR-0710KL") == "0402"
    assert pd.passive_size("CRCW06033K9FKECC") == "0603"
    assert pd.passive_size("0603WAF1002T5E") == "0603"
    assert pd.passive_size("ERJ-3EKF1001V") == "0603"
    assert pd.passive_size("STM32F103") is None
    assert pd.footprint_size("Capacitor_SMD:C_0805_2012Metric") == "0805"


def test_library_suffix_rules():
    lib = pd.Library({"Diode:BAV19": {"lib": "Diode", "name": "BAV19", "value": "BAV19", "pins": {}},
                      "LED:SK6812": {"lib": "LED", "name": "SK6812", "value": "SK6812", "pins": {}},
                      "Transistor_FET:AO3401A": {"lib": "Transistor_FET", "name": "AO3401A", "value": "AO3401A",
                                                 "pins": {}}})
    assert lib.find("BAV199LT1G") == []          # a different part, not BAV19 with a suffix
    assert lib.find("SK6812-SIDE") == []         # a different package
    assert lib.find("AO3401A-TR") == ["Transistor_FET:AO3401A"]


def _nl(comps, nets):
    pin_net = {(n["ref"], n["pin"]): name for name, nodes in nets.items() for n in nodes}
    for ref, c in comps.items():
        c.setdefault("ref", ref)
        c.setdefault("fields", {})
        c.setdefault("footprint", "")
        c.setdefault("lib", "")
        c.setdefault("part", "")
        c.setdefault("datasheet", "")
    return {"components": comps, "nets": nets, "pin_net": pin_net}


def node(ref, pin, name, t="bidirectional"):
    return {"ref": ref, "pin": pin, "name": name, "type": t}


def test_i2c_crossed_and_rp2040_functions():
    comps = {"U1": {"value": "BME280", "pins": {"3": {"name": "SDI"}, "4": {"name": "SCK"}}},
             "U2": {"value": "SHT40", "pins": {"1": {"name": "SDA"}, "2": {"name": "SCL"}}},
             "A1": {"value": "RaspberryPi_Pico", "pins": {"24": {"name": "GPIO18"}, "25": {"name": "GPIO19"}}}}
    nets = {"/SDA": [node("U2", "1", "SDA"), node("A1", "25", "GPIO19")],   # GPIO19 is I2C1 SCL
            "/SCL": [node("U2", "2", "SCL"), node("A1", "24", "GPIO18")]}
    f, _ = parts.roles(_nl(comps, nets))
    assert len(f) == 2 and all("cannot work together" in x["text"] for x in f)
    nets_ok = {"/SDA": [node("U2", "1", "SDA"), node("A1", "24", "GPIO18")],
               "/SCL": [node("U2", "2", "SCL"), node("A1", "25", "GPIO19")]}
    assert parts.roles(_nl(comps, nets_ok))[0] == []


def test_display_sda_scl_are_spi():
    comps = {"U1": {"value": "OLED", "pins": {"3": {"name": "SCL"}, "4": {"name": "SDA"}, "5": {"name": "DC"},
                                              "6": {"name": "CS"}}},
             "A1": {"value": "RaspberryPi_Pico", "pins": {"24": {"name": "GPIO18"}, "25": {"name": "GPIO19"}}}}
    nets = {"SCL": [node("U1", "3", "SCL"), node("A1", "24", "GPIO18")],
            "SDA": [node("U1", "4", "SDA"), node("A1", "25", "GPIO19")]}
    assert parts.roles(_nl(comps, nets))[0] == []


def test_usb_through_series_resistor_and_name_only():
    comps = {"U1": {"value": "RP2040", "pins": {"46": {"name": "USB_DM"}, "47": {"name": "USB_DP"}}},
             "J1": {"value": "USB_C", "pins": {"A6": {"name": "D+"}, "A7": {"name": "D-"}}},
             "R1": {"value": "27", "pins": {"1": {}, "2": {}}}, "R2": {"value": "27", "pins": {"1": {}, "2": {}}}}
    # crossed: the MCU's D+ reaches the receptacle's D- through R1
    nets = {"a": [node("U1", "47", "USB_DP"), node("R1", "1", "")], "USB_D+": [node("R1", "2", ""),
                                                                                node("J1", "A7", "D-")],
            "b": [node("U1", "46", "USB_DM"), node("R2", "1", "")], "USB_D-": [node("R2", "2", ""),
                                                                               node("J1", "A6", "D+")]}
    f, _ = parts.roles(_nl(comps, nets))
    assert any("cannot work together" in x["text"] for x in f)
    # right wiring, wrong names: only a warning
    nets2 = {"a": [node("U1", "47", "USB_DP"), node("R1", "1", "")], "USB_D-": [node("R1", "2", ""),
                                                                                 node("J1", "A6", "D+")],
             "b": [node("U1", "46", "USB_DM"), node("R2", "1", "")], "USB_D+": [node("R2", "2", ""),
                                                                                node("J1", "A7", "D-")]}
    f2, _ = parts.roles(_nl(comps, nets2))
    assert f2 and all(x.get("status") == "WARN" for x in f2)


def test_usb_charger_short_on_one_part_is_fine():
    comps = {"U3": {"value": "CH224K", "pins": {"4": {"name": "DP"}, "5": {"name": "DM"}}}}
    nets = {"Net-(U3-DM)": [node("U3", "4", "DP"), node("U3", "5", "DM")]}
    assert parts.roles(_nl(comps, nets))[0] == []


def test_esp32_input_only_pin_driving_led():
    comps = {"U1": {"value": "ESP32-WROOM-32", "part": "ESP32-WROOM-32", "pins": {"6": {"name": "IO34"}}},
             "R1": {"value": "1k", "pins": {"1": {}, "2": {}}},
             "D1": {"value": "LED", "pins": {"1": {"name": "K"}, "2": {"name": "A"}}}}
    nets = {"LED": [node("U1", "6", "IO34", "input"), node("R1", "1", "", "passive")],
            "n": [node("R1", "2", "", "passive"), node("D1", "2", "A", "passive")]}
    f, _ = parts.roles(_nl(comps, nets))
    assert f and "input-only" in f[0]["text"]


def test_tab_must_be_drain():
    comps = {"Q1": {"value": "ZXMP10A17GTA", "pins": {"1": {"name": "G"}, "2": {"name": "S"}, "3": {"name": "D"}}}}
    board = {"footprints": [{"ref": "Q1", "name": "Package_TO_SOT_SMD:SOT-223-3_TabPin2", "pads": [
        {"number": "1", "size": (2.0, 1.5)}, {"number": "2", "size": (2.0, 1.5)}, {"number": "3", "size": (2.0, 1.5)},
        {"number": "2", "size": (2.0, 3.8)}]}]}
    bad, n = parts.tab_pins(_nl(comps, {}), board)
    assert n == 1 and bad and bad[0][0] == "Q1"
    comps["Q1"]["pins"] = {"1": {"name": "G"}, "2": {"name": "D"}, "3": {"name": "S"}}
    assert parts.tab_pins(_nl(comps, {}), board)[0] == []


def test_package_mismatch_in_any_part_number_field():
    comps = {"C1": {"value": "100n", "footprint": "Capacitor_SMD:C_0805_2012Metric", "pins": {},
                    "fields": {"MPN": "CL10B104KB8NNNC", "Manufacturer Part": "CL05B104KO5NNNC"}}}
    f, n = parts.package(_nl(comps, {}), None, None)
    assert n == 1 and "0603" in f[0]["text"] and "0402" in f[0]["text"]


# ------------------------------------------------------------------ package keys and library consensus

def _e(lib, name, pins, fp="", filters=(), extends=""):
    return {"lib": lib, "name": name, "value": name, "extends": extends,
            "pins": {n: {"name": v} for n, v in pins.items()},
            "footprint": fp, "fp_filters": list(filters), "datasheet": "", "description": ""}


def _c2(ref, value, fp, pins, lib="Simulation_SPICE", part="NPN"):
    return {"ref": ref, "value": value, "footprint": fp, "lib": lib, "part": part, "fields": {}, "datasheet": "",
            "pins": {n: {"name": v, "type": "passive"} for n, v in pins.items()}}


def test_package_names_from_footprints_filters_and_ipc():
    assert pd.pkg_base("Package_TO_SOT_SMD:SOT-23") == "SOT-23"
    assert pd.pkg_base("MMBT5088LT1G:SOT95P237X111-3N") == "SOT-23"
    assert pd.pkg_base("lib:SOT-23-3_L2.9-W1.3-P0.95-LS2.4-BR") == "SOT-23"
    assert pd.pkg_base("SOT?23*") == "SOT-23" and pd.pkg_base("TO?220*") == "TO-220"
    assert pd.pkg_base("Package_TO_SOT_SMD:SOT-223-3_TabPin2") == "SOT-223"
    assert pd.pkg_base("SOIC*3.9x8.7mm*P1.27mm*") == "SOIC" and pd.pkg_base("Package_SO:HTSSOP-56") == "TSSOP"
    assert pd.pkg_key("SOT?23*", 3) == "SOT-23/3"


BJTS = {f"Transistor_BJT:BC8{i}": _e("Transistor_BJT", f"BC8{i}", {"1": "B", "2": "E", "3": "C"},
                                      "Package_TO_SOT_SMD:SOT-23", ["SOT?23*"]) for i in range(10, 16)}


def test_simulation_bjt_on_sot23_is_caught_by_the_library_consensus():
    lib = pd.Library(dict(BJTS))
    q = _c2("Q1", "PNP", "Package_TO_SOT_SMD:SOT-23", {"1": "C", "2": "B", "3": "E"})
    kind, src, moved = parts._consensus(lib, q, None)
    assert kind == "consensus" and moved == [("1", "C", "B"), ("2", "B", "E"), ("3", "E", "C")]
    ok = _c2("Q2", "BC817", "Package_TO_SOT_SMD:SOT-23", {"1": "B", "2": "E", "3": "C"})
    assert parts._consensus(lib, ok, None) is None
    # TO-92 transistors come in EBC and CBE: no majority, no finding
    mixed = {f"Transistor_BJT:T{i}": _e("Transistor_BJT", f"T{i}", {"1": "EBC"[i % 2 * 2], "2": "B",
                                                                    "3": "CBE"[i % 2 * 2]}, "", ["TO?92*"])
             for i in range(8)}
    t = _c2("Q3", "X", "Package_TO_SOT_THT:TO-92", {"1": "C", "2": "E", "3": "B"})
    assert parts._consensus(pd.Library(mixed), t, None) is None


def test_regulator_variant_in_another_package():
    lib = pd.Library({
        "Regulator_Linear:L7805": _e("Regulator_Linear", "L7805", {"1": "IN", "2": "GND", "3": "OUT"}, "",
                                     ["TO?220*", "TO?252*"]),
        "Regulator_Linear:L78L05_SOT89": _e("Regulator_Linear", "L78L05_SOT89", {"1": "OUT", "2": "GND", "3": "IN"},
                                            "Package_TO_SOT_SMD:SOT-89-3", ["SOT?89*"]),
        "Regulator_Linear:XY1": _e("Regulator_Linear", "XY1", {"1": "IN", "2": "GND", "3": "OUT"}, "", ["SOT?89*"])})
    u = _c2("U2", "L7805", "Package_TO_SOT_SMD:SOT-89-3", {"1": "IN", "2": "GND", "3": "OUT"},
              lib="Regulator_Linear", part="L7805")
    kind, src, moved = parts._consensus(lib, u, lib.get("Regulator_Linear:L7805"))
    assert "L78L05_SOT89" in src and ("1", "IN", "OUT") in moved


def test_power_part_on_a_small_footprint():
    lib = pd.Library({"Transistor_FET:IRF740": _e("Transistor_FET", "IRF740", {"1": "G", "2": "D", "3": "S"},
                                                  "Package_TO_SOT_THT:TO-220-3_Vertical", ["TO?220*"])})
    q = _c2("Q8", "IRF740", "Package_TO_SOT_THT:TO-92S", {"1": "G", "2": "D", "3": "S"}, "Transistor_FET", "IRF740")
    assert "TO-220" in parts._power_in_small(lib, q)["text"]
    q2 = dict(q, footprint="Package_TO_SOT_THT:TO-220-3_Vertical")
    assert parts._power_in_small(lib, q2) is None


# ------------------------------------------------------------------ buses, headers, relays, pull-ups, ESP

def _n2(comps, wires):
    """comps: {ref: (value, {pin: name})}; wires: {net: [(ref, pin)]}."""
    nl = {"components": {}, "nets": {}, "pin_net": {}}
    for ref, (value, pins) in comps.items():
        nl["components"][ref] = _c2(ref, value, "", pins, lib="x", part=value)
    for net, nodes in wires.items():
        nl["nets"][net] = []
        for ref, pin in nodes:
            p = nl["components"][ref]["pins"][pin]
            nl["nets"][net].append({"ref": ref, "pin": pin, "name": p["name"], "type": p.get("type", "passive")})
            nl["pin_net"][(ref, pin)] = net
    return nl


FLASH = {"1": "~{CS}", "2": "DO(IO1)", "3": "IO2", "4": "GND", "5": "DI(IO0)", "6": "CLK", "7": "IO3", "8": "VCC"}


def test_qspi_lines_crossed_at_the_flash():
    nl = _n2({"U5": ("W25Q128", FLASH)}, {"QSPI_SD0": [("U5", "5")], "QSPI_SD1": [("U5", "2")],
                                         "QSPI_SD3": [("U5", "3")], "QSPI_SD2": [("U5", "7")]})
    f, _ = parts.numbered_buses(nl)
    assert len(f) == 1 and "QSPI_SD3 on IO2" in f[0]["text"]
    ok = _n2({"U5": ("W25Q128", FLASH)}, {"QSPI_SD0": [("U5", "5")], "QSPI_SD1": [("U5", "2")],
                                         "QSPI_SD2": [("U5", "3")], "QSPI_SD3": [("U5", "7")]})
    assert parts.numbered_buses(ok)[0] == []


def test_word_addressed_rom_is_not_crossed():
    rom = {str(i + 1): f"A{i}" for i in range(8)}
    nl = _n2({"U1": ("27C256", rom)}, {f"A{i + 1}": [("U1", str(i + 1))] for i in range(8)})
    assert parts.numbered_buses(nl)[0] == []


def test_spi_peripheral_sdi_on_the_controller_miso():
    mcu = {str(i): f"PA{i}" for i in range(1, 17)}
    mcu["16"] = "PC11_SPI_MISO"
    nl = _n2({"U1": ("STM32", mcu), "U2": ("DRV8301", {"1": "nSCS", "2": "SDI", "3": "SDO", "4": "SCLK"})},
             {"SDI": [("U1", "16"), ("U2", "2")]})
    f, _ = parts.roles(nl)
    assert f and "MISO" in f[0]["text"] and "U2.SDI" in f[0]["text"]


def test_ftdi_header_tx_rx():
    hdr = {str(i): f"Pin_{i}" for i in range(1, 7)}
    mcu = {"1": "PA2", "2": "PA3"}
    hw = {("U1", "1"): {("uart", "TX")}, ("U1", "2"): {("uart", "RX")}}
    crossed = _n2({"J1": ("Conn", hdr), "U1": ("STM32", mcu)},
                  {"GND": [("J1", "1")], "+5V": [("J1", "3")], "RXD": [("J1", "4"), ("U1", "1")],
                   "TXD": [("J1", "5"), ("U1", "2")]})
    assert parts.ftdi_headers(crossed, hw)[0]
    right = _n2({"J1": ("Conn", hdr), "U1": ("STM32", mcu)},
                {"GND": [("J1", "1")], "+5V": [("J1", "3")], "RXD": [("J1", "4"), ("U1", "2")],
                 "TXD": [("J1", "5"), ("U1", "1")]})
    assert parts.ftdi_headers(right, hw)[0] == []


def test_relay_poles_of_a_pair():
    pins = {"11": "P", "12": "S", "14": "O", "21": "P", "22": "S", "24": "O"}
    bad = _n2({"K3": ("RT424", pins)}, {"IN_NEG": [("K3", "11")], "OUT_NEG": [("K3", "12")], "X_NEG": [("K3", "14")],
                                       "OUT_POS": [("K3", "21")], "IN_POS": [("K3", "22")], "X_POS": [("K3", "24")]})
    assert parts.relay_poles(bad)[0]
    good = _n2({"K3": ("RT424", pins)}, {"IN_NEG": [("K3", "11")], "OUT_NEG": [("K3", "12")], "X_NEG": [("K3", "14")],
                                        "IN_POS": [("K3", "21")], "OUT_POS": [("K3", "22")], "X_POS": [("K3", "24")]})
    assert parts.relay_poles(good)[0] == []


def test_i2c_pullups():
    nl = _n2({"U1": ("TCA9554", {"1": "SDA", "2": "SCL"}), "U2": ("BME280", {"1": "SDA", "2": "SCL"}),
              "R1": ("4k7", {"1": "", "2": ""})},
             {"SDA": [("U1", "1"), ("U2", "1"), ("R1", "1")], "+3V3": [("R1", "2")], "SCL": [("U1", "2"), ("U2", "2")]})
    f, _ = parts.i2c_pullups(nl)
    assert len(f) == 1 and "SCL" in f[0]["text"] and f[0].get("status") is None


def test_esp8266_gpio15_needs_a_pull_down():
    esp = {"1": "GPIO15", "2": "GPIO0", "3": "EN"}
    nl = _n2({"U1": ("ESP-12F", esp), "R1": ("10k", {"1": "", "2": ""})},
             {"G15": [("U1", "1")], "EN": [("U1", "3"), ("R1", "1")], "+3V3": [("R1", "2")]})
    f, _ = parts.esp_pins(nl)
    assert len(f) == 1 and "GPIO15" in f[0]["text"]


def test_footprint_geometry_and_quoted_dimensions():
    pads = [{"number": str(i + 1), "size": (0.6, 1.5), "x": -1.905 + 1.27 * (i % 4), "y": 3.6 if i < 4 else -3.6}
            for i in range(8)]
    fp = {"ref": "U1", "x": 0.0, "y": 0.0, "rot": 0, "pads": pads}
    pitch, span = parts.footprint_geometry(fp)
    assert abs(pitch - 1.27) < 0.01 and abs(span - 7.2) < 0.01
    f = {"pitch_mm": 1.27, "span_mm": 6.0, "source": "ds.pdf, SOIC-8"}
    c = {"value": "FRAM", "footprint": "Package_SO:SOP-8_5.28x5.23mm_P1.27mm"}
    assert "leads 6 mm" in parts._geometry_finding("U1", c, f, {"footprints": [fp]})["text"]
    from kicadverify import partfacts
    text = "Package dimensions  e 1.27 BSC   E 6.00 typ"
    pk = {"pitch_mm": 1.27, "span_mm": 6.0, "dims_quote": "e 1.27 BSC   E 6.00 typ"}
    n = partfacts._norm(text)
    assert partfacts._dims(pk, n, n.replace(" ", "")) == {"pitch_mm": 1.27, "span_mm": 6.0}
    assert partfacts._dims(dict(pk, span_mm=7.9), n, n.replace(" ", "")) == {"pitch_mm": 1.27}


def test_dimension_between_min_and_max():
    from kicadverify import partfacts
    q = "E 5.80 6.20"
    n = partfacts._norm(q)
    assert partfacts._dims({"span_mm": 6.0, "dims_quote": q}, n, n.replace(" ", "")) == {"span_mm": 6.0}


# ------------------------------------------------------------------ pins that must be set, package fit

def test_regulator_enable_crystal_and_usb_c_cc():
    nl = _n2({"U1": ("AP2112K-3.3", {"1": "VIN", "2": "GND", "3": "EN", "5": "VOUT"}),
              "U2": ("CH340T", {"9": "XI", "10": "XO", "3": "TXD"}),
              "J1": ("USB_C_Receptacle", {"A5": "CC1", "B5": "CC2"}),
              "R1": ("510", {"1": "", "2": ""}), "R2": ("5.1k", {"1": "", "2": ""})},
             {"VIN": [("U1", "1")], "GND": [("U1", "2"), ("R1", "2"), ("R2", "2")], "3V3": [("U1", "5")],
              "CC1": [("J1", "A5"), ("R1", "1")], "CC2": [("J1", "B5"), ("R2", "1")]})
    texts = [f["text"] for f in parts.must_connect(nl)[0]]
    assert any("U1" in t and "enable" in t for t in texts)
    assert any("U2" in t and "XI" in t for t in texts)
    assert any("CC1" in t and "R1" in t for t in texts) and not any("R2" in t for t in texts)
    nl["components"]["U2"]["value"] = "CH340C"  # has its own oscillator
    assert not any("U2" in f["text"] for f in parts.must_connect(nl)[0])


def test_dsub_gender_mismatch():
    c = {"ref": "J8", "value": "DB9_Female", "part": "DB9_Female_MountingHoles",
         "footprint": "Library:Assman_A-DS_09_AKG-T2_Male_RA_TH_DB9"}
    assert "mirrored" in parts._dsub_gender(c)["text"]
    assert parts._dsub_gender(dict(c, footprint="Connector_Dsub:DSUB-9_Female_Horizontal")) is None


def _soic(layer, mirror):
    pads = []
    for i in range(8):
        x = -2.7 if i < 4 else 2.7
        y = -1.905 + 1.27 * (i if i < 4 else 7 - i)
        pads.append({"number": str(i + 1), "size": (1.5, 0.6), "x": -x if mirror else x, "y": y,
                     "layers": ["B.Cu"] if layer == "B.Cu" else ["F.Cu"]})
    return {"ref": "U1", "value": "X", "name": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "layer": layer, "pads": pads}


def test_unmirrored_footprint_on_the_back():
    assert parts._winding(_soic("F.Cu", False)) < 0
    assert parts.unmirrored({"footprints": [_soic("B.Cu", False)]})
    assert parts.unmirrored({"footprints": [_soic("B.Cu", True)]}) == []


def test_thermal_via_pads_without_a_net():
    pads = [{"number": "9", "size": (3.0, 3.0), "x": 0, "y": 0, "net": "GND"}] + \
        [{"number": str(10 + i), "size": (0.3, 0.3), "x": -1 + i, "y": 0, "net": None} for i in range(3)]
    nl = {"components": {"U3": {"value": "TPS5450", "pins": {"9": {"name": "GND"}}}}}
    f = parts.via_pads(nl, {"footprints": [{"ref": "U3", "pads": pads}]})
    assert f and "10, 11, 12" in f[0]["text"]


def test_esp32c3_adc2_on_a_battery_divider():
    nl = _n2({"U1": ("ESP32-C3-WROOM-02", {"4": "GPIO5/ADC2_CH0", "3": "GPIO4/ADC1_CH4"}),
              "R1": ("100k", {"1": "", "2": ""}), "R2": ("100k", {"1": "", "2": ""})},
             {"BATT": [("U1", "4"), ("R1", "1"), ("R2", "1")], "VBAT": [("R1", "2")], "GND": [("R2", "2")]})
    f, _ = parts.adc_inputs(nl, {})
    assert f and "ADC2" in f[0]["text"]
