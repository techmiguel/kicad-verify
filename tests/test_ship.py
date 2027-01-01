"""`kicadverify ship`: the verdict, the package read back, the fab profiles. None of these needs
KiCad: the package is built by hand where kicad-cli would write it."""
import datetime
import zipfile

from kicadverify import requirements, ship
from kicadverify.checks import dfm


def _part(ref, x, y, layer="F.Cu", attr=(), dnp=False, value="1k", pads=None, props=None, body=None):
    return {"ref": ref, "name": "R:R_0603", "value": value, "attr": list(attr), "dnp": dnp, "dnp_value": False,
            "layer": layer, "x": x, "y": y, "props": props or {}, "body": body,
            "pads": pads if pads is not None else [{"number": "1", "net": "A", "type": "smd", "x": x - 0.7, "y": y,
                                                    "size": (0.8, 0.9)},
                                                   {"number": "2", "net": "B", "type": "smd", "x": x + 0.7, "y": y,
                                                    "size": (0.8, 0.9)}]}


def _board(*fps, copper=("F.Cu", "B.Cu"), outline=(0, 0, 50, 40)):
    return {"aux_origin": (0.0, 0.0), "grid_origin": (0.0, 0.0), "footprints": list(fps),
            "copper_layers": list(copper), "outline_bbox": list(outline)}


# ---------------------------------------------------------------- fab profiles
def test_builtin_jlcpcb_and_pcbway_profiles_are_confirmed_with_a_date():
    built = dfm.builtin_profiles()
    for name in ("jlcpcb-1-2-layer-standard", "jlcpcb-multilayer-standard", "pcbway-1-2-layer-standard",
                 "pcbway-multilayer-standard"):
        src = built[name]["source"]
        assert src["confirmed"] is True and src["checked"] and src["url"].startswith("https://"), name


def test_a_profile_checked_more_than_six_months_ago_is_unconfirmed_again():
    prof = {"name": "x", "source": {"ref": "page", "confirmed": True, "checked": "2026-01-01"}}
    old = dfm._aged(prof, today=datetime.date(2026, 12, 30))
    assert old["source"]["confirmed"] is False and "days ago" in old["source"]["note"]
    assert dfm._aged(prof, today=datetime.date(2026, 3, 1))["source"]["confirmed"] is True
    got, _ = dfm.resolve_profile({"fab": {"profile": "jlcpcb-1-2-layer-standard"}})
    assert isinstance(got["source"]["checked"], str)  # reports are JSON


def test_profile_for_picks_by_copper_layer_count():
    two, four = _board(), _board(copper=("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"))
    assert ship.profile_for("jlcpcb", two, {}) == "jlcpcb-1-2-layer-standard"
    assert ship.profile_for("jlcpcb", four, {}) == "jlcpcb-multilayer-standard"
    assert ship.profile_for("pcbway", four, {}) == "pcbway-multilayer-standard"
    assert ship.profile_for("jlcpcb", four, {"fab": {"profile": "mine"}}) == "mine"


# ---------------------------------------------------------------- the package
GERBER = "%TF.FileFunction,{func}*%\n%FSLAX46Y46*%\n%MOMM*%\nG04 body*\nX0Y0D02*\n{body}M02*\n"
OUTLINE = "X10000000Y-10000000D02*\nX60000000Y-10000000D01*\nX60000000Y-50000000D01*\n"


def _zip(path, skip=(), outline=OUTLINE, cut=None):
    files = {"b-F_Cu.gtl": ("Copper,L1,Top", ""), "b-B_Cu.gbl": ("Copper,L2,Bot", ""),
             "b-F_Mask.gts": ("Soldermask,Top", ""), "b-B_Mask.gbs": ("Soldermask,Bot", ""),
             "b-Edge_Cuts.gm1": ("Profile,NP", outline)}
    with zipfile.ZipFile(path, "w") as z:
        for n, (func, body) in files.items():
            if n not in skip:
                text = GERBER.format(func=func, body=body)
                z.writestr(n, text[:cut] if n == "b-F_Cu.gtl" and cut else text)
        z.writestr("b-PTH.drl", "M48\nMETRIC\n%\nT1C0.3\nX1.0Y1.0\nM30\n")
        z.writestr("b-job.gbrjob", '{"Header": {}}')


def _pkg(tmp_path, board, rows=(), cpl_rows=0, **kw):
    zp = tmp_path / "g.zip"
    _zip(zp, **kw)
    return {"board": board, "gerbers_zip": zp, "bom_rows": list(rows), "cpl_rows": cpl_rows, "bom": None, "cpl": None}


def test_complete_package_passes_and_the_outline_is_read_from_the_gerber(tmp_path):
    board = _board(outline=(10, 10, 60, 50))
    rows = [(["R1", "R2"], ("1k", "R_0603", "C21190"))]
    r = ship.check_package(_pkg(tmp_path, board, rows, cpl_rows=2), "jlcpcb", True)
    assert r.status == "PASS", [v["text"] for v in r.violations]
    assert "50.0 x 40.0 mm" in r.detail  # the X0Y0 move is not part of the outline


def test_package_problems_are_named(tmp_path):
    board = _board(outline=(10, 10, 70, 50))
    rows = [(["R1"], ("1k", "R_0603", "")), (["C1"], ("100n", "C_0603", "C14663"))]
    r = ship.check_package(_pkg(tmp_path, board, rows, cpl_rows=1, skip=("b-B_Mask.gbs",), cut=40), "jlcpcb", True)
    texts = " | ".join(v["text"] for v in r.violations)
    assert r.status == "FAIL"
    assert "no bottom solder mask" in texts and "M02" in texts
    assert "R1: no LCSC Part #" in texts and "outline in the Gerbers 50.00 x 40.00 mm" in texts
    assert "the CPL places 1 parts, the BOM orders 2" in texts
    bare = ship.check_package(_pkg(tmp_path, _board(outline=(10, 10, 60, 50))), "jlcpcb", False)
    assert bare.status == "PASS" and "bare board" in bare.detail


def test_bom_groups_parts_and_carries_the_fab_part_number(tmp_path):
    board = _board(_part("R2", 1, 1, props={"LCSC": "C21190"}), _part("R1", 2, 2, props={"LCSC": "C21190"}),
                   _part("R10", 3, 3, props={"LCSC": "C21190"}), _part("C1", 4, 4, value="100n"),
                   _part("R3", 5, 5, dnp=True))
    f = tmp_path / "bom.csv"
    rows = ship.write_bom(board, "jlcpcb", f)
    lines = f.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "Comment,Designator,Footprint,LCSC Part #"
    assert '1k,"R1,R2,R10",R_0603,C21190' in lines and "100n,C1,R_0603," in lines
    assert not any("R3" in ln for ln in lines)  # DNP: not ordered
    assert sum(len(refs) for refs, _ in rows) == 4


def test_verdict_needs_full_mode_a_confirmed_profile_and_a_passing_fab_gate():
    rep = {"verification": {"gates": {"fab": {"pass": True, "blockers": []}}}}
    prof = {"name": "p", "source": {"confirmed": True}}
    assert ship.verdict(rep, prof, "full") == (True, [])
    ready, why = ship.verdict(rep, {"name": "p", "source": {"confirmed": False}}, "full")
    assert not ready and "not confirmed" in why[0]
    assert not ship.verdict(rep, prof, "fast")[0]
    rep["verification"]["gates"]["fab"] = {"pass": False, "blockers": [
        {"id": "PCB-DRC-001", "status": "FAILED", "reason": "2 violations", "action": "fix them"}]}
    ready, why = ship.verdict(rep, prof, "full")
    assert not ready and why == ["PCB-DRC-001 FAILED: 2 violations -> fix them"]


def test_package_requirement_blocks_the_fab_gate():
    req = requirements.normalize(ship.PKG_REQUIREMENT, "ship")
    assert req["gate"] == "fab" and req["verified_by"] == ["FAB-PKG-001"]


def test_part_number_comes_from_the_schematic_when_the_footprint_lacks_it(tmp_path):
    """smartRele's reference board: LCSC numbers on the symbols, never synced to the footprints."""
    board = _board(_part("R1", 1, 1), _part("R2", 2, 2, props={"LCSC": "C1"}))
    rows = ship.write_bom(board, "jlcpcb", tmp_path / "b.csv", {"R1": {"LCSC Part #": "C25804"}})
    assert {tuple(refs): pn for refs, (_v, _f, pn) in rows} == {("R1",): "C25804", ("R2",): "C1"}
    assert ship.part_number(_part("R3", 0, 0, props={"LCSC": "~"}), "jlcpcb", {}) == ""


def test_parity_compares_do_not_populate():
    from kicadverify.checks import parity
    pins = {"1": {"name": "", "type": "passive"}, "2": {"name": "", "type": "passive"}}
    nl = {"components": {"C7": {"value": "100n", "footprint": "R:R_0603", "pins": pins, "dnp": False},
                         "C8": {"value": "100n", "footprint": "R:R_0603", "pins": pins, "dnp": True}},
          "pin_net": {("C7", "1"): "A", ("C7", "2"): "B", ("C8", "1"): "A", ("C8", "2"): "B"}}

    def fp(ref, dnp):
        return {"ref": ref, "name": "R:R_0603", "value": "100n", "attr": [], "dnp": dnp,
                "pads": [{"number": "1", "net": "A", "type": "smd"}, {"number": "2", "net": "B", "type": "smd"}]}
    res = parity.run({"footprints": [fp("C7", True), fp("C8", True)]}, nl, "t")[0]
    assert res.status == "FAIL" and [v["text"].split(":")[0] for v in res.violations] == ["C7"]
    res = parity.run({"footprints": [fp("C7", False), fp("C8", False)]}, nl, "t")[0]
    assert res.status == "WARN"  # no footprint flagged at all: a board from before the PCB had the flag


def test_gerber_extent_follows_an_arc_past_its_end_points():
    """open-ambient-sensor: a rounded top whose arc ends lie 30 mm below its highest point."""
    arc = ("%FSLAX46Y46*%\n%MOMM*%\nX107172750Y-148497798D02*\nG75*\nG02*\n"
           "X189827250Y-148497798I41327250J43497798D01*\nG01*\nX0Y0D02*\nM02*\n")
    x0, y0, x1, y1 = ship.gerber_extent(arc)
    assert abs(x0 - 88.5) < 0.01 and abs(x1 - 208.5) < 0.01 and abs(y1 - -45.0) < 0.01 and abs(y0 - -148.5) < 0.01


def test_text_separates_defects_from_decisions():
    from kicadverify import ship
    man = {"verdict": "NOT READY", "fab": "jlcpcb", "profile": None, "design_hash": "ab" * 32,
           "blocking": ["CIR-POL-001 FAILED: D2 reversed -> fix", "ISO-SEP-001 NOT_VERIFIABLE: no barriers -> decide"],
           "files": {}, "not_covered": ["that the circuit works"], "upload": ""}
    t = ship.text(man)
    assert "1 failed requirement to fix" in t and "1 check waiting on an input" in t
    assert t.index("CIR-POL-001") < t.index("waiting on an input") < t.index("ISO-SEP-001")
