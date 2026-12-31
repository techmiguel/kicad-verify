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
