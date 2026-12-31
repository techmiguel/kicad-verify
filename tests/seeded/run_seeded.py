"""Seeded-error bank: injects known defects into COPIES of a real fabricated board and measures which
layer catches each one. Requires KiCad (kicad-cli) and, for --reviewer, the `claude` CLI.

  python tests/seeded/run_seeded.py                      # deterministic layer (~10 min)
  python tests/seeded/run_seeded.py --reviewer opus sonnet --only circuit

A defect counts as detected by a layer when that layer reports a new FAIL/WARN finding for the
expected check that was not present on the unmodified board.
"""
import argparse
import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent))

import fixtures  # noqa: E402

from kicadverify.cli import analyse, do_review  # noqa: E402

PCB, SCH = "rele-esp12f.kicad_pcb", "rele-esp12f.kicad_sch"
REFERENCE = HERE.parent / "reference" / "rele" / "verification"
FP_SPLIT = re.compile(r"(?m)^(?=\t\(footprint )")


# ------------------------------------------------------------------ text helpers
def fp_edit(text, ref, fn):
    bl = FP_SPLIT.split(text)
    for i, b in enumerate(bl):
        if f'(property "Reference" "{ref}"' in b:
            nb = fn(b)
            if nb is None or nb == b:
                return None
            bl[i] = nb
            return "".join(bl)
    return None


def fp_move(ref, dx, dy):
    def fn(b):
        m = re.search(r"\n\t\t\(at ([-\d.]+) ([-\d.]+)", b)
        return b.replace(m.group(0), f"\n\t\t(at {float(m.group(1)) + dx:.4f} {float(m.group(2)) + dy:.4f}", 1)
    return lambda t: fp_edit(t, ref, fn)


def fp_swap_pad_nets(ref, a, b):
    def fn(blk):
        def net_of(pad):
            return re.search(rf'\(pad "{pad}".*?\(net "([^"]*)"\)', blk, re.S)
        ma, mb = net_of(a), net_of(b)
        if not ma or not mb:
            return None
        na, nb = ma.group(1), mb.group(1)
        def set_net(text, pad, net):
            return re.sub(rf'(\(pad "{pad}".*?\(net ")([^"]*)("\))', lambda m: m.group(1) + net + m.group(3), text,
                          count=1, flags=re.S)
        out = set_net(set_net(blk, a, "@@A"), b, na)
        return out.replace('(net "@@A")', f'(net "{nb}")', 1)
    return lambda t: fp_edit(t, ref, fn)


def sch_block(t, ref):
    for m in re.finditer(r"\n\t\(symbol\n", t):
        i, depth = m.start() + 1, 0
        for j in range(i, len(t)):
            if t[j] == "(":
                depth += 1
            elif t[j] == ")":
                depth -= 1
                if depth == 0:
                    break
        if f'(property "Reference" "{ref}"' in t[i:j + 1]:
            return i, j + 1
    raise KeyError(ref)


def sch_value(ref, old, new, also_pcb=True):
    def sch(t):
        i, j = sch_block(t, ref)
        blk = t[i:j]
        assert f'(property "Value" "{old}"' in blk, (ref, old)
        return t[:i] + blk.replace(f'(property "Value" "{old}"', f'(property "Value" "{new}"', 1) + t[j:]

    def pcb(t):
        return fp_edit(t, ref, lambda b: b.replace(f'(property "Value" "{old}"', f'(property "Value" "{new}"', 1))
    return {SCH: sch, PCB: pcb if also_pcb else None}


def sch_rotate(ref):
    """Rotating a 2-pin symbol by 180 deg swaps its pins on the same wires (verified on D1/D2).
    The PCB is updated consistently, as 'Update PCB from schematic' would do."""
    def sch(t):
        i, j = sch_block(t, ref)
        blk = t[i:j]
        m = re.search(r"\n\t\t\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\)", blk)
        ang = (float(m.group(3)) + 180) % 360
        return t[:i] + blk.replace(m.group(0), f"\n\t\t(at {m.group(1)} {m.group(2)} {ang:g})", 1) + t[j:]
    return {SCH: sch, PCB: fp_swap_pad_nets(ref, "1", "2")}


def csv_edit(fname, fn):
    return {("csv", fname): fn}


def cpl_offset(lines):
    for i, line in enumerate(lines):
        if line.startswith("U2,"):
            p = line.split(",")
            p[1] = f"{float(p[1].replace('mm', '')) + 3.8:.3f}mm"
            lines[i] = ",".join(p)
            return lines


def drop_line(prefix):
    return lambda lines: [ln for ln in lines if not ln.startswith(prefix) and f",{prefix[:-1]}," not in ln]


def add_segment(t):
    seg = ('\t(segment\n\t\t(start 149.0 141.6)\n\t\t(end 153.0 141.6)\n\t\t(width 0.25)\n\t\t(layer "F.Cu")\n'
           '\t\t(net "/RST")\n\t\t(uuid "00000000-0000-4000-8000-000000000001")\n\t)\n')
    i = t.rfind("\t(embedded_fonts")
    return t[:i] + seg + t[i:]


def relax_rules(t):
    """Board rules below the fab's minimum spacing (JLCPCB's page: 0.10 mm on two layers): the DRC
    stays clean, it just stops guaranteeing it."""
    data = json.loads(t)
    data["board"]["design_settings"]["rules"]["min_clearance"] = 0.08
    for c in data["net_settings"]["classes"]:
        if c["name"] == "Default":
            c["clearance"] = 0.08
    return json.dumps(data, indent=2)


def thin_track(t):
    return t.replace("(width 0.25)", "(width 0.08)", 1)  # below JLCPCB's 0.10 mm


def gnd_near_mains(t):
    """A GND track grown out of the B.Cu ground pour to 2.8 mm from L_IN: above the 2 mm MAINS net-class
    clearance, below the 4 mm mains-to-low-voltage barrier."""
    seg = ('\t(segment\n\t\t(start 129.6 141.0)\n\t\t(end 127.6 141.0)\n\t\t(width 0.25)\n\t\t(layer "B.Cu")\n'
           '\t\t(net "GND")\n\t\t(uuid "00000000-0000-4000-8000-000000000002")\n\t)\n')
    i = t.rfind("\t(embedded_fonts")
    return t[:i] + seg + t[i:]



# ------------------------------------------------------------------ RGB LED seeded circuit
def _span(t, start):
    """End index of the balanced s-expression that opens at `start` (parens inside quoted
    strings, backslash-escaped quotes included, do not count)."""
    depth, j, inq = 0, start, False
    while j < len(t):
        c = t[j]
        if inq:
            if c == "\\" and j + 1 < len(t) and t[j + 1] == '"':
                j += 1
            elif c == '"':
                inq = False
        elif c == '"':
            inq = True
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    raise ValueError("unbalanced")


_PIN = ('\t\t\t\t(pin {ty} line\n\t\t\t\t\t(at {x} {y} {a})\n\t\t\t\t\t(length 2.54)\n'
        '\t\t\t\t\t(name "{nm}"\n\t\t\t\t\t\t(effects\n\t\t\t\t\t\t\t(font\n'
        '\t\t\t\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t\t\t\t)\n\t\t\t\t\t\t)\n\t\t\t\t\t)\n'
        '\t\t\t\t\t(number "{num}"\n\t\t\t\t\t\t(effects\n\t\t\t\t\t\t\t(font\n'
        '\t\t\t\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t\t\t\t)\n\t\t\t\t\t\t)\n\t\t\t\t\t)\n'
        '\t\t\t\t)\n')


def _clone_libpart(t, part, new_name, pins):
    """Copy an embedded libpart and give it `pins`: [(type, x, y, angle, name, number)]."""
    i = t.find(f'\t\t(symbol "{part}"')
    e = _span(t, i)
    blk = t[i:e]
    import re as _re
    short, nshort = part.split(":")[1], new_name.split(":")[1]
    blk = blk.replace(f'"{part}"', f'"{new_name}"', 1)
    blk = _re.sub(r'\(symbol "' + _re.escape(short) + r'_(\d+_\d+)"', f'(symbol "{nshort}_\\1"', blk)
    a = blk.find(f'(symbol "{nshort}_1_1"')
    a = blk.find('(', a + 1)  # first child of the unit symbol: the first pin
    # find the end of the last pin: the closing of the unit symbol block
    unit_close = blk.rfind('\t\t\t)\n')
    pins_txt = ''.join(_PIN.format(ty=ty, x=x, y=y, a=a, nm=nm, num=num) for ty, x, y, a, nm, num in pins)
    return blk[:a] + pins_txt + blk[unit_close:], e


def _inst(lib_id, ref, value, fp, x, y, pins):
    import uuid as _u
    root = "/2bc7fdd5-e0b8-5177-947a-0cf10754cfba"
    puids = ''.join(f'\t\t(pin "{n}"\n\t\t\t(uuid "{_u.uuid4()}")\n\t\t)\n' for n in pins)
    props = ''
    for name, val, hide in (("Reference", ref, False), ("Value", value, False),
                            ("Footprint", fp, True), ("Datasheet", "", True), ("Description", "", True)):
        props += (f'\t\t(property "{name}" "{val}"\n\t\t\t(at {x} {y if hide else y - 2.54} 0)\n'
                  + ('\t\t\t(hide yes)\n' if hide else '')
                  + '\t\t\t(show_name no)\n\t\t\t(do_not_autoplace no)\n\t\t\t(effects\n'
                    '\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n')
    return (f'\t(symbol\n\t\t(lib_id "{lib_id}")\n\t\t(at {x} {y} 0)\n\t\t(unit 1)\n'
            f'\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n\t\t(dnp no)\n'
            f'\t\t(uuid "{_u.uuid4()}")\n{props}\t\t(body_style 1)\n\t\t(in_pos_files yes)\n'
            f'{puids}\t\t(instances\n\t\t\t(project "rele-esp12f"\n\t\t\t\t(path "{root}"\n'
            f'\t\t\t\t\t(reference "{ref}")\n\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)\n')


def _wire(x1, y1, x2, y2):
    import uuid as _u
    return (f'\t(wire\n\t\t(pts\n\t\t\t(xy {x1} {y1})\n\t\t\t(xy {x2} {y2})\n\t\t)\n'
            f'\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n'
            f'\t\t(uuid "{_u.uuid4()}")\n\t)\n')


def _label(text, x, y):
    import uuid as _u
    return (f'\t(label "{text}"\n\t\t(at {x} {y} 0)\n\t\t(effects\n\t\t\t(font\n'
            f'\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify left)\n\t\t)\n'
            f'\t\t(uuid "{_u.uuid4()}")\n\t)\n')


def sch_add_rgb_led(missing_channel=False):
    """A common-anode RGB LED (D100) with one series resistor per colour channel, each channel
    driven from a one-pin output driver (U100-U102), wired into a free corner of the sheet.
    Schematic only: PCB-PARITY findings on the new refs are expected noise, the row only reads
    the LR check. With missing_channel the blue channel has no resistor: a real defect."""
    def sch(t):
        led_part, after_led = _clone_libpart(t, "Device:LED", "Device:LED_ARGB", [
            ("passive", -3.81, 2.54, 0, "RK", "1"), ("passive", -3.81, 0, 0, "GK", "2"),
            ("passive", -3.81, -2.54, 0, "BK", "3"), ("passive", 3.81, 0, 180, "A", "4")])
        drv_part, _ = _clone_libpart(t, "Device:R", "Device:DRV_OUT", [("output", 0, 0, 0, "OUT", "1")])
        t = t[:after_led] + led_part + drv_part + t[after_led:]
        DX, DY = 196.0, 55.0
        blocks = [_inst("Device:LED_ARGB", "D100", "RGB", "LED_SMD:LED_0603_1608Metric", DX, DY, "1234")]
        blocks.append(_wire(DX + 3.81, DY, DX + 7.0, DY))
        blocks.append(_label("+3V3", DX + 7.0, DY))
        for k, (dx, colour) in enumerate(((0.0, "R"), (-7.19, "G"), (-14.38, "B"))):
            cx = DX - 3.81 + dx  # cathode pin x
            cy = DY + (2.54 - 2.54 * k)  # RK +2.54, GK 0, BK -2.54
            rx = cx
            if dx:
                blocks.append(_wire(DX - 3.81, cy, cx, cy))
            ry = cy + 6.19  # resistor centre: pin2 at cy, pin1 at cy + 7.62
            ux = rx
            if not missing_channel or colour != "B":
                blocks.append(_inst("Device:R", f"R10{k + 1}", "1k", "Resistor_SMD:R_0603_1608Metric", rx, ry, "12"))
                blocks.append(_wire(rx, cy, rx, ry - 3.81))
                blocks.append(_inst("Device:DRV_OUT", f"U10{k + 1}", "DRV", "", ux, ry + 7.62, "1"))
                blocks.append(_wire(rx, ry + 3.81, ux, ry + 7.62))
        anchor = t.find('\t(symbol\n\t\t(lib_id "Device:LED")')
        start = t.rfind('\n\t(symbol\n', 0, anchor) + 1
        end = _span(t, start)
        return t[:end] + '\n' + ''.join(blocks) + t[end:]
    return {SCH: sch}

PRO = "rele-esp12f.kicad_pro"
# (files to edit, expected check, layer group)
MUTATIONS = {
    # layout and fabrication
    "pcb_pin_swap_U1": ({PCB: fp_swap_pad_nets("U1", "2", "3")}, "PCB-PARITY-001", "layout"),
    "footprint_swapped": ({PCB: lambda t: t.replace('"Package_TO_SOT_SMD:SOT-23"', '"Package_TO_SOT_SMD:SOT-23-5"', 1)},
                          "PCB-PARITY-001", "layout"),
    "value_R9_schematic_only": (sch_value("R9", "220", "330", also_pcb=False), "PCB-PARITY-001", "layout"),
    "pinmap_pad_renumbered": ({PCB: lambda t: fp_edit(t, "U1", lambda b: b.replace('(pad "3"', '(pad "4"', 1))},
                              "PCB-PINMAP-001", "layout"),
    "track_in_MH1_keepout": ({PCB: add_segment}, "PCB-KEEPOUT-001", "layout"),
    "gerbers_stale": ({PCB: lambda t: t.replace("(end 156.4 111.6)", "(end 156.4 112.6)", 1)}, "FAB-STALE-001", "fab"),
    "drill_J1_1.3mm": ({PCB: lambda t: fp_edit(t, "J1", lambda b: b.replace("(drill 1.5)", "(drill 1.3)"))},
                       "FAB-DRILL-001", "fab"),
    "MH1_moved_1mm": ({PCB: fp_move("MH1", 1.0, 0)}, "FAB-DRILL-001", "fab"),
    "cpl_body_centre_U2": (csv_edit("CPL_JLCPCB.csv", cpl_offset), "FAB-CPL-001", "fab"),
    "cpl_missing_K1": (csv_edit("CPL_JLCPCB.csv", drop_line("K1,")), "FAB-CPL-001", "fab"),
    "rules_clearance_relaxed": ({PRO: relax_rules}, "FAB-RULES-001", "fab"),
    "track_0.08mm": ({PCB: thin_track}, "FAB-DFM-001", "fab"),
    "gnd_track_near_mains": ({PCB: gnd_near_mains}, "ISO-SEP-001", "layout"),
    # the same track on a board whose .kicad_dru has no mains rule (the usual case): DRC is clean
    "gnd_near_mains_no_dru_rule": ({PCB: gnd_near_mains, "rele-esp12f.kicad_dru": lambda t: "(version 1)\n"},
                                   "ISO-SEP-001", "layout"),
    "bom_missing_C9": (csv_edit("BOM_JLCPCB.csv", lambda ls: [ln for ln in ls if ",C9," not in ln]),
                       "FAB-BOM-001", "fab"),
    # circuit (schematic and PCB updated consistently; parity cannot see them)
    "led_D2_reversed": (sch_rotate("D2"), "CIR-POL-001", "circuit"),
    "flyback_D1_reversed": (sch_rotate("D1"), "CIR-POL-001", "circuit"),
    "regulator_U1_1V8": (sch_value("U1", "AMS1117-3.3", "AMS1117-1.8"), "CIR-REG-001", "circuit"),
    "led_resistor_R9_10R": (sch_value("R9", "220", "10"), "CIR-LED-001", "circuit"),
    "base_resistor_R6_10R": (sch_value("R6", "1k", "10"), "CIR-BJT-001", "circuit"),
    "cap_C1_rated_4V": (sch_value("C1", "470uF 10V", "470uF 4V"), "KH-VD-001", "circuit"),
    "en_pullup_R1_10M": (sch_value("R1", "10k", "10M"), "MOD-VALUE-001", "circuit"),
    "fuse_F1_50A": (sch_value("F1", "T500mA 250V", "T50A 250V"), "MOD-PROT-001", "circuit"),
    "rgb_led_channel_resistor_missing": (sch_add_rgb_led(missing_channel=True), "KH-LR-001", "circuit"),
}

# variants that add a CORRECT circuit: the check must stay quiet (the adapter cross-checks
# kicad-happy's LR-001 against the netlist before believing it)
CLEAN_VARIANTS = {
    "rgb_led_per_channel_resistors": (sch_add_rgb_led(), "KH-LR-001", "circuit"),
}


def apply(d, edits):
    for target, fn in edits.items():
        if fn is None:
            continue
        if isinstance(target, tuple):
            f = next(d.rglob(target[1]))
            lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
            new = fn(list(lines))
            if new is None or new == lines:
                return False
            f.write_text("".join(new), encoding="utf-8")
        else:
            f = d / target
            new = fn(f.read_text(encoding="utf-8"))
            if new is None:
                return False
            f.write_text(new, encoding="utf-8")
    return True


def configure(d):
    """Reference verification config (tests/reference/rele): the unmodified board passes the fab gate."""
    shutil.rmtree(d / "verification", ignore_errors=True)
    shutil.copytree(REFERENCE, d / "verification")


def failed_reqs(rep):
    return {v["id"] for v in rep["verification"]["requirements"] if v["status"] == "FAILED"}


def keys(results):
    out = set()
    for r in results:
        st = r["status"] if isinstance(r, dict) else r.status
        cid = r["check"] if isinstance(r, dict) else r.check_id
        vio = r["violations"] if isinstance(r, dict) else r.violations
        if st in ("FAIL", "WARN"):
            out |= {(cid, v["key"]) for v in vio} or {(cid, "*")}
    return out


# what a reviewer finding must mention to count as catching each circuit defect
TARGET = {
    "led_D2_reversed": r"\bD2\b", "flyback_D1_reversed": r"\bD1\b", "regulator_U1_1V8": r"\bU1\b|1\.8 ?V",
    "led_resistor_R9_10R": r"\bR9\b", "base_resistor_R6_10R": r"\bR6\b", "cap_C1_rated_4V": r"\bC1\b",
    "en_pullup_R1_10M": r"\bR1\b|10 ?M", "fuse_F1_50A": r"\bF1\b|50 ?A",
}


def review_texts(results):
    out = []
    for r in results:
        if r.status in ("FAIL", "WARN"):
            out.append((r.status, r.check_id, " ".join([r.detail] + [v["text"] for v in r.violations])))
    return out


def reviewer_hit(name, texts, base_texts):
    pat = re.compile(TARGET.get(name, r"$^"))
    fails = [t for t in texts if t[0] == "FAIL" and pat.search(t[2])]
    if fails and not any(b[0] == "FAIL" and pat.search(b[2]) for b in base_texts):
        return "FAIL", fails[0][1]
    warns = [t for t in texts if pat.search(t[2])]
    if warns and not any(pat.search(b[2]) for b in base_texts):
        return "WARN", warns[0][1]
    return "miss", None


def _texts_from_saved(d):
    t = [(x["status"], x["id"], x.get("summary", "")) for x in d.get("requirements", []) if x["status"] != "PASS"]
    return t + [(e["status"], "REV-EXTRA", e["text"]) for e in d.get("extra_findings", [])]


def rescore(models):
    rev_dir = HERE / "reviews"
    out = HERE / "results.json"
    data = json.loads(out.read_text(encoding="utf-8"))
    for row in data["rows"]:
        for m in models:
            f = rev_dir / f"{row['mutation']}_{m}.json"
            b = rev_dir / f"baseline_{m}.json"
            if f.exists() and b.exists():
                cur = json.loads(f.read_text(encoding="utf-8"))
                base = json.loads(b.read_text(encoding="utf-8"))
                row[f"reviewer_{m}"] = reviewer_hit(row["mutation"], _texts_from_saved(cur), _texts_from_saved(base))
                row[f"reviewer_{m}_cost"] = (cur.get("reviewer") or {}).get("cost_usd")
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    for row in data["rows"]:
        print(f"  {row['mutation']:<24} det={'Y' if row.get('deterministic') else 'n'}"
              + "".join(f" | {m}: {row.get(f'reviewer_{m}')}" for m in models))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reviewer", nargs="*", default=[], help="reviewer models to measure")
    ap.add_argument("--only", choices=["layout", "fab", "circuit"])
    ap.add_argument("--mutations", nargs="*")
    ap.add_argument("--rescore", action="store_true", help="recompute reviewer hits from saved reviews")
    a = ap.parse_args()
    if a.rescore:
        return rescore(a.reviewer or ["opus", "sonnet"])
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    src = fixtures.rele_board()
    rows = []
    out = HERE / "results.json"
    prev = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    with tempfile.TemporaryDirectory() as td:
        base = fixtures.copy_of(src, Path(td) / "base")
        configure(base)
        t0 = time.time()
        rep0, _ = analyse(base, "full")
        k0 = keys(rep0["results"])
        f0 = failed_reqs(rep0)
        fab0 = rep0["verification"]["gates"]["fab"]["pass"]
        print(f"baseline: {rep0['overall']}, fab gate {'PASS' if fab0 else 'BLOCKED'}, FAILED {sorted(f0)} "
              f"in {time.time() - t0:.0f} s", flush=True)
        rev_dir = HERE / "reviews"
        rbase = {}
        rev_dir = HERE / "reviews"
        rev_dir.mkdir(exist_ok=True)
        for m in a.reviewer:
            res, rr, _ = do_review(base, m, rep=rep0, ctx=analyse(base, "full")[1])
            rbase[m] = review_texts(res)
            (rev_dir / f"baseline_{m}.json").write_text(json.dumps(rr, indent=1, ensure_ascii=False), encoding="utf-8")
            print(f"baseline review {m}: {[(r.check_id, r.status) for r in res if r.status != 'PASS']} "
                  f"${(rr or {}).get('reviewer', {}).get('cost_usd')}", flush=True)
        for name, (edits, expect, group) in MUTATIONS.items():
            if (a.only and group != a.only) or (a.mutations and name not in a.mutations):
                continue
            d = fixtures.copy_of(base, Path(td) / name)
            configure(d)
            if not apply(d, edits):
                rows.append({"mutation": name, "group": group, "expected": expect, "applied": False})
                continue
            rep, ctx = analyse(d, "full")
            found = sorted({c for c, _ in keys(rep["results"]) - k0})
            row = {"mutation": name, "group": group, "expected": expect, "applied": True,
                   "deterministic": expect in found, "deterministic_checks": found,
                   "requirements_failed": sorted(failed_reqs(rep) - f0),
                   "fab_gate_blocked": not rep["verification"]["gates"]["fab"]["pass"]}
            for m in a.reviewer:
                res, rr, _ = do_review(d, m, rep=rep, ctx=ctx)
                (rev_dir / f"{name}_{m}.json").write_text(json.dumps(rr, indent=1, ensure_ascii=False),
                                                          encoding="utf-8")
                rf = reviewer_hit(name, review_texts(res), rbase[m])
                row[f"reviewer_{m}"] = rf
                row[f"reviewer_{m}_cost"] = (rr or {}).get("reviewer", {}).get("cost_usd")
            rows.append(row)
            print(f"  {name:<24} {expect:<15} det={'Y' if row['deterministic'] else 'n'} "
                  f"fab={'BLOCKED' if row['fab_gate_blocked'] else 'pass'} {row['requirements_failed']} {found}"
                  + "".join(f" | {m}: {row[f'reviewer_{m}']}" for m in a.reviewer), flush=True)
        for name, (edits, expect, group) in CLEAN_VARIANTS.items():
            if (a.only and group != a.only) or (a.mutations and name not in a.mutations):
                continue
            d = fixtures.copy_of(base, Path(td) / name)
            configure(d)
            if not apply(d, edits):
                rows.append({"mutation": name, "group": group, "clean_variant": True, "applied": False})
                continue
            rep, ctx = analyse(d, "full")
            quiet = expect not in {c for c, _ in keys(rep["results"]) - k0}
            row = {"mutation": name, "group": group, "clean_variant": True, "applied": True,
                   "quiet": quiet, "fab_gate_blocked": not rep["verification"]["gates"]["fab"]["pass"]}
            for m in a.reviewer:
                res, rr, _ = do_review(d, m, rep=rep, ctx=ctx)
                (rev_dir / f"{name}_{m}.json").write_text(json.dumps(rr, indent=1, ensure_ascii=False),
                                                          encoding="utf-8")
                row[f"reviewer_{m}"] = reviewer_hit(name, review_texts(res), rbase[m])
                row[f"reviewer_{m}_cost"] = (rr or {}).get("reviewer", {}).get("cost_usd")
            rows.append(row)
            print(f"  {name:<34} clean={'quiet' if quiet else 'FLAGGED'}"
                  + "".join(f" | {m}: {row[f'reviewer_{m}']}" for m in a.reviewer), flush=True)

    merged = {r["mutation"]: r for r in prev.get("rows", [])} if isinstance(prev, dict) else {}
    for r in rows:
        merged[r["mutation"]] = {**merged.get(r["mutation"], {}), **r}
    out.write_text(json.dumps({"fixture": f"smartRele@{fixtures.COMMIT[:8]}", "baseline_fab_gate": fab0,
                               "baseline_failed": sorted(f0), "rows": list(merged.values())},
                              indent=2, ensure_ascii=False), encoding="utf-8")
    applied = [r for r in rows if r.get("applied") and not r.get("clean_variant")]
    cleans = [r for r in rows if r.get("clean_variant") and r.get("applied")]
    print(f"deterministic: {sum(r['deterministic'] for r in applied)}/{len(applied)}"
          + (f" | clean quiet: {sum(r['quiet'] for r in cleans)}/{len(cleans)}" if cleans else ""))


if __name__ == "__main__":
    main()
