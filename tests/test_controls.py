"""The fixes that took the public bench's negative controls (boards their owners report fabricated
and working) to zero false FAILs. None of these needs KiCad."""
from kicadverify.checks import fab, kicad_cli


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


# ---------------------------------------------------------------- placement files
def test_top_and_bottom_placement_files_are_one_cpl(tmp_path):
    """easyduino: KiCad's default export writes one file per side; J2 sits in the bottom one."""
    board = _board(_part("R1", 10, 10), _part("J2", 20, 20, layer="B.Cu"))
    top, bot = tmp_path / "board-top-pos.csv", tmp_path / "board-bottom-pos.csv"
    top.write_text('Ref,Val,Package,PosX,PosY,Rot,Side\n"R1","1k","R",10,-10,0,top\n', encoding="utf-8")
    bot.write_text('Ref,Val,Package,PosX,PosY,Rot,Side\n"J2","1k","R",20,-20,0,bottom\n', encoding="utf-8")
    cands = fab.cpl_candidates([top, bot])
    assert (top, bot) in cands
    [res] = fab.cpl(board, [top, bot], "t", 0.5)
    assert res.status == "PASS", [v["text"] for v in res.violations]
    assert "board-top-pos.csv + board-bottom-pos.csv" not in res.detail  # no "also found" for its own halves
    assert len(res.evidence) == 2


def test_cpl_line_for_a_part_the_bom_does_not_order_warns(tmp_path):
    """abn6502: the CPL lists parts the PCB marks DNP; the BOM leaves them out, so nothing is placed."""
    board = _board(_part("R1", 10, 10), _part("R13", 20, 20, dnp=True), _part("R14", 30, 20, dnp=True))
    f = tmp_path / "cpl.csv"
    f.write_text("Designator,Mid X,Mid Y,Layer\nR1,10,-10,top\nR13,20,-20,top\nR14,30,-20,top\n", encoding="utf-8")
    diffs, warns, _ = fab._cpl_check(board, str(f), 0.5, ordered={"R1", "R14"})
    assert [d.split(":")[0] for d in diffs] == ["R14"]  # the BOM orders R14: the fab would place it
    assert [w.split(":")[0] for w in warns] == ["R13"]
    diffs, _, _ = fab._cpl_check(board, str(f), 0.5)  # without a BOM both stay mismatches
    assert len(diffs) == 2


def test_bom_designators_skip_dnp_lines(tmp_path):
    board = _board(_part("R1", 10, 10), _part("R2", 20, 10))
    f = tmp_path / "bom.csv"
    f.write_text("Designator,Value,LCSC\nR1,1k,C1\nR2,DNP,\n", encoding="utf-8")
    assert fab.bom_designators(board, [f]) == {"R1"}


# ---------------------------------------------------------------- DRC placement notes
def _courtyard(a, b):
    return {"type": "courtyards_overlap", "severity": "error", "description": "Courtyards overlap",
            "items": [{"description": f"Footprint {a}"}, {"description": f"Footprint {b}"}]}


def test_courtyard_overlap_with_bodies_apart_is_a_note():
    """usb-lidar: C13 tucked against U5; the courtyards share their margin, the bodies do not meet."""
    fps = {"U5": [_part("U5", 10, 10, body=(9, 9, 11, 11))],
           "C13": [_part("C13", 12, 10, body=(11.3, 9.6, 12.7, 10.4))]}
    from kicadverify.checks.board import body_box
    assert "do not meet" in kicad_cli._placement_note(_courtyard("U5", "C13"), fps, body_box)
    fps["C13"] = [_part("C13", 11, 10, body=(10.5, 9.6, 11.5, 10.4))]  # bodies overlap: a real clash
    assert kicad_cli._placement_note(_courtyard("U5", "C13"), fps, body_box) is None


def test_courtyard_overlap_checks_every_footprint_of_a_shared_reference():
    """upsy-desky: three mounting holes are all REF**; one of them clashing keeps the error."""
    from kicadverify.checks.board import body_box
    hole = [{"number": "", "net": "", "type": "np_thru_hole", "x": 0, "y": 0, "size": (3.2, 3.2)}]
    far = _part("REF**", 40, 40, pads=[{**hole[0], "x": 40, "y": 40}])
    near = _part("REF**", 10, 10, pads=[{**hole[0], "x": 10, "y": 10}])
    u3 = [_part("U3", 10, 10, body=(5, 5, 15, 15))]
    assert kicad_cli._placement_note(_courtyard("U3", "REF**"), {"U3": u3, "REF**": [far]}, body_box)
    assert kicad_cli._placement_note(_courtyard("U3", "REF**"), {"U3": u3, "REF**": [far, near]}, body_box) is None


def test_keepout_hit_by_a_copperless_hole_is_a_note_and_by_copper_is_not():
    hole = _part("REF**", 40, 40, pads=[{"number": "", "net": "", "type": "np_thru_hole", "x": 40, "y": 40,
                                         "size": (3.2, 3.2)}])
    fps = {"REF**": [hole], "R1": [_part("R1", 1, 1)]}
    v = {"type": "items_not_allowed", "severity": "error", "description": "Items not allowed (keepout area of U3)",
         "items": [{"description": "NPTH pad of REF**"}]}
    assert "no copper" in kicad_cli._placement_note(v, fps, None)
    v["items"] = [{"description": "Footprint REF**"}]
    assert kicad_cli._placement_note(v, fps, None)
    v["items"] = [{"description": "Footprint R1"}]
    assert kicad_cli._placement_note(v, fps, None) is None
    v["items"] = [{"description": "Track [GND] on F.Cu, length 2 mm"}]
    assert kicad_cli._placement_note(v, fps, None) is None
