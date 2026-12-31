"""False alarms found on the public bench's negative controls and boards (M2), one test each."""
from kicadverify.checks import board, circuit, fab, happy, kicad_cli, parity
from kicadverify.report import FAIL, PASS


def test_parity_same_part_with_more_said_is_a_warning():
    f = parity._same_part_more_said
    assert f("10uF 25V", "10uF") and f("100k 1%", "100k") and f("4.7k 1%", "4k7")
    assert f("Phoenix_MSTBA_2,5/3-G-5,08", "Phoenix_MSTBA_2,5/3-G-5,08 (24V input)")
    # a different part, or the same words in another order, stays a difference
    assert not f("2N7002", "BSS138") and not f("MB85RS64", "MB85RS16") and not f("1N5819WS", "1N5817")
    assert not f("JST SH SM04B-SRSS-TB", "JST SM04B-SRSS-TB") and not f("1812L075/33DR", "PTC 750mA / 33V")


def test_drc_near_miss_is_below_fab_resolution():
    near = {"description": "Board edge clearance violation (board setup constraints edge clearance "
                           "0.4750 mm; actual 0.4738 mm)"}
    touching = {"description": "Hole clearance violation (board setup constraints hole clearance 0.2000 mm; "
                               "actual 0.0000 mm)"}
    short = {"description": "Clearance violation (netclass 'Default' clearance 0.2000 mm; actual 0.1900 mm)"}
    assert kicad_cli._near_miss(near) and not kicad_cli._near_miss(touching) and not kicad_cli._near_miss(short)


def _nl(nets):
    pin_net = {(n["ref"], n["pin"]): name for name, nodes in nets.items() for n in nodes}
    return {"nets": nets, "pin_net": pin_net}


def test_erc_input_driven_by_an_unspecified_gpio_is_hygiene():
    v = {"type": "pin_not_driven", "severity": "error",
         "items": [{"description": "Symbol U6 Pin 2 [EN, Input, Line]"}]}
    gpio = _nl({"/EN": [{"ref": "U2", "pin": "9", "type": "unspecified"}, {"ref": "U6", "pin": "2", "type": "input"}]})
    cap = _nl({"/EN": [{"ref": "C1", "pin": "1", "type": "passive"}, {"ref": "U6", "pin": "2", "type": "input"}]})
    assert "U2 pin 9 (unspecified)" in kicad_cli._erc_hygiene_reason(v, gpio)
    assert kicad_cli._erc_hygiene_reason(v, cap) is None  # a capacitor alone does not drive an input


def test_erc_power_symbol_alone_on_its_net_is_hygiene():
    v = {"type": "power_pin_not_driven", "items": [{"description": "Symbol #PWR061 Pin 1 [Power input, Line]"}]}
    nl = _nl({"+5V": [{"ref": "U1", "pin": "1", "type": "power_in"}]})
    assert kicad_cli._orphan_power_symbol(v, nl, {"#PWR061": "+5V_BUCK"})
    assert not kicad_cli._orphan_power_symbol(v, nl, {"#PWR061": "+5V"})


def test_erc_hier_label_twinned_on_one_sheet_is_hygiene(tmp_path):
    (tmp_path / "top.kicad_sch").write_text('(kicad_sch (sheet (pin "OTHER" input)))', encoding="utf-8")
    (tmp_path / "per.kicad_sch").write_text('(kicad_sch (hierarchical_label "100MHz_CLK") '
                                            '(hierarchical_label "100MHz_CLK") (hierarchical_label "LONE"))',
                                            encoding="utf-8")
    sch = tmp_path / "top.kicad_sch"

    def v(name):
        return {"items": [{"description": f"Hierarchical Label '{name}'"}]}
    assert kicad_cli._label_twinned(sch, v("100MHz_CLK"), {})
    assert not kicad_cli._label_twinned(sch, v("LONE"), {})
    assert not kicad_cli._label_twinned(sch, v("OTHER"), {})


def test_negative_rail_with_a_one_letter_prefix():
    f = circuit.net_voltage_from_name
    assert f("/Power Supply/A-2V5") == -2.5 and f("D-5V") == -5.0 and f("AVSS_-5V") == -5.0
    assert f("/D+3V3") == 3.3 and f("MCU-3V3") == 3.3 and f("+12V") == 12.0


def _comp(value, pins, ref=""):
    return {"value": value, "footprint": "", "fields": {}, "lib": "Device", "part": "", "ref": ref,
            "pins": {num: {"name": name, "type": "passive"} for num, name in pins}}


def test_led_from_ground_to_a_negative_rail_is_not_reversed():
    nl = {"components": {"D5": _comp("Yellow", [("1", "K"), ("2", "A")], "D5"),
                         "R9": _comp("680", [("1", ""), ("2", "")], "R9")},
          "pin_net": {("D5", "1"): "Net-(D5-K)", ("D5", "2"): "GNDA", ("R9", "1"): "/A-2V5",
                      ("R9", "2"): "Net-(D5-K)"}}
    nl["nets"] = {}
    for (ref, pin), net in nl["pin_net"].items():
        nl["nets"].setdefault(net, []).append({"ref": ref, "pin": pin, "name": "", "type": "passive"})
    res = {r.check_id: r for r in circuit.run(nl, "t", {})[0]}
    assert not any("reversed" in v["text"] for v in res["CIR-POL-001"].violations)


def _i2c_cir(pull_net):
    comps = {"U1": _comp("SENSOR", [("1", "SDA"), ("2", "SCL")], "U1"), "J3": _comp("Conn", [("1", "")], "J3"),
             "J4": _comp("Conn", [("1", "")], "J4")}
    pin_net = {("U1", "1"): "/SDA", ("U1", "2"): "/SCL", ("J3", "1"): "/SDA", ("J4", "1"): "/SCL"}
    if pull_net:
        comps["R1"] = _comp("4.7k", [("1", ""), ("2", "")], "R1")
        comps["R2"] = _comp("4.7k", [("1", ""), ("2", "")], "R2")
        pin_net.update({("R1", "1"): pull_net, ("R1", "2"): "/SDA", ("R2", "1"): pull_net, ("R2", "2"): "/SCL"})
    nets = {}
    for (ref, pin), net in pin_net.items():
        nets.setdefault(net, []).append({"ref": ref, "pin": pin, "name": "", "type": "passive"})
    return circuit.Circuit({"components": comps, "pin_net": pin_net, "nets": nets}, {})


def test_i2c_pullups_to_a_rail_kicad_happy_misses_and_buses_that_leave_the_board():
    f = {"components": ["U1"], "summary": "I2C bus x/y: SDA missing pull-up [U1]"}
    assert happy._i2c_pullup_check(_i2c_cir("/MCU Controller/D+3V3"), f)[0] == "pulled"
    off = happy._i2c_pullup_check(_i2c_cir(None), f)
    assert off[0] == "offboard" and "J3" in off[1] and "J4" in off[1]


def test_tooling_hole_has_no_keepout_and_a_dnp_value_is_not_fitted(tmp_path):
    b = {"footprints": [{"ref": "TH1", "name": "MountingHole:ToolingHole_1.152mm",
                         "pads": [{"drill": 1.152, "x": 0, "y": 0, "net": None}]},
                        {"ref": "H1", "name": "MountingHole:MountingHole_3.2mm_M3",
                         "pads": [{"drill": 3.2, "x": 9, "y": 9, "net": None}]}]}
    assert [h["ref"] for h in board.mounting_holes(b, {})] == ["H1"]
    f = tmp_path / "d.kicad_pcb"
    f.write_text('(kicad_pcb (footprint "C:C" (layer "F.Cu") (at 0 0) (property "Reference" "C43") '
                 '(property "Value" "DNP") (attr smd) (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu"))) '
                 '(footprint "C:C" (layer "F.Cu") (at 5 0) (property "Reference" "C1") (property "Value" "100n") '
                 '(attr smd) (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu"))))', encoding="utf-8")
    fps = {fp["ref"]: fp for fp in board.load(f)["footprints"]}
    assert fps["C43"]["dnp_value"] and not fps["C1"]["dnp_value"] and not fps["C43"]["dnp"]
    assert set(fab._assembled({"footprints": list(fps.values())})) == {"C1"}


def test_bom_line_listing_several_footprints(tmp_path):
    f = tmp_path / "a.kicad_pcb"
    f.write_text('(kicad_pcb (footprint "Hdr:H20" (layer "F.Cu") (at 0 0) (property "Reference" "J1") '
                 '(attr through_hole) (pad "1" thru_hole circle (at 0 0) (size 1.7 1.7) (drill 1) (layers "*.Cu") '
                 '(net "A"))) (footprint "Pad:P" (layer "F.Cu") (at 5 0) (property "Reference" "JP1") (attr smd) '
                 '(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "A"))))', encoding="utf-8")
    b = board.load(f)
    bom = tmp_path / "BOM.csv"
    bom.write_text('"Reference","Value","Footprint"\n"J1,JP1","x","Hdr:H20,Pad:P"\n', encoding="utf-8")
    assert fab.bom(b, [bom], "t")[0].status == PASS
    bom.write_text('"Reference","Value","Footprint"\n"J1,JP1","x","Hdr:H40,Pad:P"\n', encoding="utf-8")
    r = fab.bom(b, [bom], "t")[0]
    assert r.status == FAIL and [v["text"] for v in r.violations] == [
        "J1: footprint H20 on the PCB is not among the BOM line's 2 footprints"]




def test_courtyard_overlap_follows_the_projects_drc_severity(tmp_path):
    import json
    pro = tmp_path / "b.kicad_pro"
    pro.write_text(json.dumps({"board": {"design_settings": {"rule_severities": {"courtyards_overlap": "warning"}}}}))
    sev = happy.project_severities(pro)
    finding = {"rule_id": "PM-001", "severity": "error", "components": ["U2", "C20"],
               "summary": "Courtyard overlap between U2 and C20"}
    data = {"_version": "t", "pcb": {"findings": [finding]}}
    soft = {r.check_id: r for r in happy.to_results(data, "t", {}, severities=sev)}
    hard = {r.check_id: r for r in happy.to_results(data, "t", {}, severities={})}
    assert hard["KH-PM-001"].status == FAIL and soft["KH-PM-001"].status != FAIL
