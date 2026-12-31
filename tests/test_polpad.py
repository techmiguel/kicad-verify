"""PCB-POLPAD-001: a symbol with the anode on pin 1 on a KiCad diode or LED footprint (pad 1 = cathode)."""
from kicadverify.checks.parity import polarity_pads


def _fp(lib, n=2):
    return {"name": lib, "pads": [{"number": str(i + 1)} for i in range(n)], "value": "x"}


def _c(p1, p2, value="SS14"):
    return {"value": value, "pins": {"1": {"name": p1}, "2": {"name": p2}}}


def test_anode_on_pin_1_of_a_stock_diode_or_led_is_reversed():
    comps = {"D1": _c("A", "K"), "D2": _c("K", "A"), "D3": _c("A", "K", "RED"), "D4": _c("ANODE", "CATHODE")}
    pcb = {"D1": _fp("Diode_SMD:D_SMA"), "D2": _fp("Diode_SMD:D_SMA"), "D3": _fp("LED_SMD:LED_0603_1608Metric"),
           "D4": _fp("Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal")}
    found, n = polarity_pads(comps, pcb)
    assert n == 4
    assert [f.split(" ")[0] for f in found] == ["D1", "D3", "D4"]


def test_other_libraries_multi_pad_parts_and_unnamed_pins_are_out_of_scope():
    comps = {"D1": _c("A", "K"), "D2": _c("A", "K"), "D3": _c("1", "2"), "#PWR1": _c("A", "K")}
    pcb = {"D1": _fp("MyLib:D_SMA"), "D2": _fp("LED_SMD:LED_RGB_5050-6", 6), "D3": _fp("Diode_SMD:D_SMA"),
           "#PWR1": _fp("Diode_SMD:D_SMA")}
    assert polarity_pads(comps, pcb) == ([], 0)


def test_polarized_capacitor_minus_on_pin_1():
    comps = {"C1": _c("-", "+", "100u"), "C2": _c("+", "-", "100u"), "C3": _c("", "", "100u")}
    pcb = {k: _fp("Capacitor_SMD:CP_Elec_6.3x5.4") for k in comps}
    found, n = polarity_pads(comps, pcb)
    assert n == 2 and [f.split(" ")[0] for f in found] == ["C1"]


def test_cc_pull_down_missing_fails_unless_an_ic_is_on_the_cc_line():
    from kicadverify.checks import happy

    class Cir:
        def __init__(self, extra):
            self.c = {"J1": {}, "U9": {}, "R3": {}}
            self.nets = {"CC1N": [{"ref": "J1"}] + [{"ref": r} for r in extra]}

        def pins(self, ref):
            return {"A5": ("CC1", "CC1N"), "A4": ("VBUS", "VBUS")}

        def others(self, net, exclude):
            return [n for n in self.nets.get(net, []) if n["ref"] != exclude]
    f = {"components": ["J1"]}
    assert happy._cc_controller(Cir([]), f) is None
    assert happy._cc_controller(Cir(["R3"]), f) is None
    assert happy._cc_controller(Cir(["U9"]), f) == "U9"
