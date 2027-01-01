"""`kicadverify ship`: is this board ready to order from a given fab, and the exact files to upload.

The package is made from the board, not taken from whatever exports sit in the folder: Gerbers and
drill files by kicad-cli (zones refilled), the placement file by kicad-cli, the BOM from the
footprints the board fits. Then the whole verification runs against that package, and the package
is read back on its own (FAB-PKG-001): every layer the fab needs, every file complete, the outline
in the Gerbers the size of the board, a part number on every BOM line the fab has to source.

READY means: the fab gate passes on this package, the fab profile is confirmed against the fab's
own page, and the full mode ran (ERC, DRC, re-plot). Anything less is NOT READY, with what to do.
READY never means the board works: see NOT_COVERED.
"""
import csv
import math
import datetime
import hashlib
import io
import json
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

from . import __version__, config
from .checks import board as board_mod
from .checks import dfm
from .report import FAIL, PASS, Result, count
from .waivers import vkey

PKG_CHECK = "FAB-PKG-001"
PKG_REQUIREMENT = {
    "id": PKG_CHECK,
    "text": "The package to upload is complete and agrees with the board: every layer the fab needs, "
            "every file whole, the outline the size of the board, a part number on every line to source",
    "source": {"kind": "fab_capability", "ref": "What the fab takes: Gerber RS-274X, Excellon, BOM and CPL"},
    "gate": "fab",
}

# what a fab takes, and where its profiles and part numbers come from
FABS = {
    "jlcpcb": {
        "title": "JLCPCB",
        "profiles": {2: "jlcpcb-1-2-layer-standard", 32: "jlcpcb-multilayer-standard"},
        "part_fields": ("LCSC", "LCSC Part", "LCSC Part #", "LCSC#", "LCSC_PART", "LCSC Part Number",
                        "JLCPCB Part #", "JLCPCB Part", "JLC", "JLCPCB", "JLC Part"),
        "part_label": "LCSC Part #",
        "bom_header": ("Comment", "Designator", "Footprint", "LCSC Part #"),
        "upload": "Upload {gerbers} under 'Add gerber file'. For assembly, add {bom} as the BOM and {cpl} as "
                  "the CPL, then check every part's orientation in JLCPCB's placement preview.",
    },
    "pcbway": {
        "title": "PCBWay",
        "profiles": {2: "pcbway-1-2-layer-standard", 14: "pcbway-multilayer-standard"},
        "part_fields": ("MPN", "Manufacturer Part Number", "Manufacturer_Part_Number", "MFR Part #", "Mfr. #",
                        "PN", "Part Number", "LCSC", "LCSC Part #", "Digikey", "DigiKey", "Mouser"),
        "part_label": "Manufacturer Part Number",
        "bom_header": ("Item #", "Designator", "Qty", "Manufacturer", "Manufacturer Part Number",
                       "Description / Value", "Package/Footprint"),
        "upload": "Upload {gerbers} in PCBWay's quote form. For assembly, send {bom} and {cpl} with the order.",
    },
}

NOT_COVERED = [
    "that the circuit works: no simulation, no firmware, no bring-up",
    "thermal behaviour, EMC and RF performance",
    "part orientation in the fab's own library (CPL rotations): check the fab's placement preview",
    "stock and price of the parts at the fab",
    "mechanical fit beyond the checks configured for this project",
]


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _cli(args):
    r = subprocess.run([config.KICAD_CLI, *args], capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        raise RuntimeError(f"kicad-cli {' '.join(args[:3])} failed: {(r.stderr or r.stdout).strip()[:400]}")
    return r


def profile_for(fab, board, params):
    """The fab profile for this board: the project's own when it names one, else the built-in one
    for the fab and the board's copper layer count."""
    spec = (params.get("fab") or {}).get("profile")
    if spec:
        return spec
    n = len(board["copper_layers"])
    for layers, name in sorted(FABS[fab]["profiles"].items()):
        if n <= layers:
            return name
    return None


def part_number(fp, fab, sch_fields=None, bom_pn=None):
    """The fab's part number for one footprint: from the footprint's own fields, else from its
    symbol's fields in the schematic (a board not updated from the schematic since the field was
    added carries it only there), else from the designer's own BOM line for that part."""
    for fields in (fp.get("props") or {}, sch_fields or {}, {FABS[fab]["part_fields"][0]: bom_pn or ""}):
        low = {k.lower().strip(): v for k, v in fields.items()}
        for f in FABS[fab]["part_fields"]:
            v = (low.get(f.lower()) or "").strip()
            if v and v not in ("~", "-"):
                return v
    return ""


def bom_parts(board):
    """Footprints a BOM orders: fitted, in the BOM, with pads (what fab.py calls assembled)."""
    from .checks.fab import _assembled
    return _assembled(board)


def _natural(ref):
    m = re.match(r"([A-Za-z_#]*)(\d*)", ref)
    return (m.group(1), int(m.group(2) or 0), ref)


def designer_part_numbers(board, files):
    """{ref: part number} from the designer's own BOM, the one that agrees best with the board, for
    parts whose value it states the same. Returns ({}, None) with no usable BOM."""
    from .checks import fab as fabmod
    from .netlist import same_value
    named = [f for f in files if fabmod._has_ref_column(f)]
    if not named:
        return {}, None
    _, chosen, _ = fabmod._best(named, lambda f: fabmod._bom_check(board, f))
    parts, out = bom_parts(board), {}
    for r in fabmod._rows(chosen):
        pns = [x.strip() for x in (fabmod._part_numbers(r) or []) if x and x.strip()]
        val = fabmod._col(r, "value", "comment", "val") or ""
        for d in fabmod._designators(fabmod._col(r, *fabmod.REF_COLUMNS) or ""):
            if pns and d in parts and (not val or same_value(val, parts[d]["value"])):
                out[d] = pns[0]
    return out, chosen


def designer_rotations(files):
    """{ref: (x, y, side, rotation)} from the designer's own placement file, the first one that holds
    rotations. A rotation there that differs from KiCad's is a correction the designer made for the
    fab's library (smartRele's K1: KiCad 270, JLCPCB 180, and the boards came back right)."""
    from .checks import fab as fabmod
    for f in files:
        out = {}
        for r in fabmod._rows(f):
            d = (fabmod._col(r, *fabmod.REF_COLUMNS) or "").strip()
            x = fabmod._num(fabmod._col(r, "mid x", "posx", "pos_x", "pos x", "x"))
            y = fabmod._num(fabmod._col(r, "mid y", "posy", "pos_y", "pos y", "y"))
            rot = fabmod._num(fabmod._col(r, "rotation", "rot"))
            side = (fabmod._col(r, "layer", "side") or "").strip().lower()[:1]
            if d and None not in (x, y, rot):
                out[d] = (x, y, side, rot)
        if out:
            return out, f
    return {}, None


def write_bom(board, fab, path, sch_fields=None, bom_pns=None):
    groups = {}
    for ref, fp in bom_parts(board).items():
        key = (fp["value"], fp["name"].split(":")[-1],
               part_number(fp, fab, (sch_fields or {}).get(ref), (bom_pns or {}).get(ref)))
        groups.setdefault(key, []).append(ref)
    rows = sorted(((sorted(refs, key=_natural), k) for k, refs in groups.items()), key=lambda x: _natural(x[0][0]))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(FABS[fab]["bom_header"])
    for i, (refs, (value, fpname, pn)) in enumerate(rows, 1):
        if fab == "pcbway":
            w.writerow([i, ",".join(refs), len(refs), "", pn, value, fpname])
        else:
            w.writerow([value, ",".join(refs), fpname, pn])
    Path(path).write_text(buf.getvalue(), encoding="utf-8")
    return rows


def pad_centre(fp):
    """Middle of the box around a footprint's copper pads (unplated holes left out)."""
    pads = [p for p in fp["pads"] if p["type"] != "np_thru_hole"] or fp["pads"]
    xs, ys = [p["x"] for p in pads], [p["y"] for p in pads]
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2) if pads else (fp["x"], fp["y"])


POS_EXCLUDED_RE = re.compile(r"\s+exclude_from_pos_files")


def write_cpl(pcb, board, path, rotations=None):
    """kicad-cli's placement export, rewritten with the column names fabs read: Designator, Mid X,
    Mid Y, Layer, Rotation. A fab places only what the BOM orders, so the CPL holds exactly the BOM's
    parts: DNP parts are left out, and parts the board excludes from position files but the BOM
    orders (through-hole parts the fab fits, as on smartRele's JLCPCB order) are exported from a copy
    of the board without that flag, in KiCad's own coordinates. Where the designer's own placement
    file puts a part at the same place and side with another rotation, that rotation is kept: it is
    the correction their order was placed with. Returns (rows, refs un-excluded, {ref: (kicad, theirs)})."""
    ordered = set(bom_parts(board))
    unflag = sorted(r for r, fp in bom_parts(board).items() if "exclude_from_pos_files" in fp["attr"])
    with tempfile.TemporaryDirectory(dir="/tmp") as td:
        src = Path(pcb)
        if unflag:
            copy = Path(td) / src.name
            copy.write_text(POS_EXCLUDED_RE.sub("", src.read_text(encoding="utf-8")), encoding="utf-8")
            src = copy
        raw = Path(td) / "pos.csv"
        _cli(["pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both", "--exclude-dnp",
              "-o", str(raw), str(src)])
        rows = list(csv.DictReader(raw.read_text(encoding="utf-8-sig").splitlines()))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(("Designator", "Mid X", "Mid Y", "Layer", "Rotation"))
    kept, turned = 0, {}
    parts = bom_parts(board)
    for r in sorted(rows, key=lambda r: _natural(r["Ref"])):
        if r["Ref"] not in ordered:
            continue
        x, y = float(r["PosX"]), float(r["PosY"])
        fp = parts[r["Ref"]]
        # the fab places a part by its middle, and a footprint's origin is not always there (pin 1 of
        # a through-hole part, one corner of a module): smartRele's JLCPCB order, whose boards work,
        # puts every part at its pad centre, C1, F1, J1, K1 and the ESP-12F module U2 among them
        cx, cy = pad_centre(fp)
        x, y = x + (cx - fp["x"]), y - (cy - fp["y"])
        side = "Top" if r["Side"].lower().startswith("t") else "Bottom"
        rot = r["Rot"]
        theirs = (rotations or {}).get(r["Ref"])
        if theirs and theirs[2] in ("", side[0].lower()) and (theirs[3] - float(rot)) % 360 \
                and min(math.hypot(theirs[0] - x, theirs[1] - sy * y) for sy in (1, -1)) <= 0.5:
            turned[r["Ref"]] = (float(rot), theirs[3])
            rot = f"{theirs[3]:g}"
        w.writerow((r["Ref"], f"{x:.4f}", f"{y:.4f}", side, rot))
        kept += 1
    Path(path).write_text(buf.getvalue(), encoding="utf-8")
    return kept, unflag, turned


GERBER_LAYERS = ("F.Mask", "B.Mask", "F.Paste", "B.Paste", "F.Silkscreen", "B.Silkscreen", "Edge.Cuts")


def write_gerbers(pcb, board, gdir):
    gdir.mkdir(parents=True, exist_ok=True)
    layers = list(board["copper_layers"]) + list(GERBER_LAYERS)
    _cli(["pcb", "export", "gerbers", "--check-zones", "--layers", ",".join(layers), "-o", str(gdir) + "/", str(pcb)])
    _cli(["pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm", "--excellon-zeros-format",
          "decimal", "--excellon-oval-format", "alternate", "--excellon-separate-th", "--generate-map",
          "--map-format", "gerberx2", "-o", str(gdir) + "/", str(pcb)])
    return layers


def build(root, kicad, fab, out_dir, assembly=True, sch_fields=None, bom_pns=None, bom_source=None,
          rotations=None, rot_source=None):
    """Writes the package. Returns {files, gerbers_zip, bom, cpl, layers, board} (paths absolute)."""
    pcb = kicad["pcb"]
    b = board_mod.load(pcb)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.rglob("*"):  # a package is made whole every time: nothing from an earlier run stays
        if old.is_file():
            old.unlink()
    stem = Path(pcb).stem
    gdir = out / "gerbers"
    layers = write_gerbers(pcb, b, gdir)
    zpath = out / f"{stem}-{fab}-gerbers.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(gdir.iterdir()):
            z.write(f, f.name)
    pkg = {"board": b, "layers": layers, "gerbers_dir": gdir, "gerbers_zip": zpath, "bom": None, "cpl": None}
    if assembly:
        pkg["bom"] = out / f"{stem}-{fab}-bom.csv"
        pkg["bom_rows"] = write_bom(b, fab, pkg["bom"], sch_fields, bom_pns)
        own = {r for r, fp in bom_parts(b).items()
               if part_number(fp, fab, (sch_fields or {}).get(r))}
        pkg["from_bom"] = (sorted(set(bom_pns or {}) & set(bom_parts(b)) - own, key=_natural), bom_source)
        pkg["cpl"] = out / f"{stem}-{fab}-cpl.csv"
        pkg["cpl_rows"], pkg["pos_unflagged"], turned = write_cpl(pcb, b, pkg["cpl"], rotations)
        pkg["turned"] = (turned, rot_source)
    return pkg


# ---------------------------------------------------------------- reading the package back
FS_RE = re.compile(r"%FSLAX(\d)(\d)Y(\d)(\d)\*%")
OP_RE = re.compile(r"^(G0?[123])?(?:X(-?\d+))?(?:Y(-?\d+))?(?:I(-?\d+))?(?:J(-?\d+))?D0?([123])\*$")
MODE_RE = re.compile(r"^G0?([123])\*$")


def _arc_points(sx, sy, ex, ey, cx, cy, clockwise):
    """Start, end and every axis extreme an arc passes through (Gerber Y up: G02 is clockwise)."""
    import math
    r = math.hypot(sx - cx, sy - cy)
    a0, a1 = math.atan2(sy - cy, sx - cx), math.atan2(ey - cy, ex - cx)
    sweep = (a0 - a1) if clockwise else (a1 - a0)
    sweep %= 2 * math.pi
    if sweep == 0:
        sweep = 2 * math.pi  # start = end: a full circle
    pts = [(sx, sy), (ex, ey)]
    for k in range(4):
        q = k * math.pi / 2
        d = ((a0 - q) if clockwise else (q - a0)) % (2 * math.pi)
        if d <= sweep:
            pts.append((cx + r * math.cos(q), cy + r * math.sin(q)))
    return pts


def gerber_extent(text):
    """(xmin, ymin, xmax, ymax) in mm of what a Gerber file draws or flashes, arcs by their real
    extent (an outline's rounded top lies beyond its end points) and moves left out (a D02 to the
    origin is no copper), or None. Absolute coordinates, as kicad-cli writes them."""
    m = FS_RE.search(text)
    if not m:
        return None
    dec = int(m.group(2))
    scale = 25.4 if "%MOIN*%" in text else 1.0
    x = y = 0
    mode = "1"
    pts = []
    for ln in text.splitlines():
        ln = ln.strip()
        g = MODE_RE.match(ln)
        if g:
            mode = g.group(1)
            continue
        op = OP_RE.match(ln)
        if not op:
            continue
        if op.group(1):
            mode = op.group(1)[-1]
        px, py = x, y
        x = int(op.group(2)) if op.group(2) is not None else x
        y = int(op.group(3)) if op.group(3) is not None else y
        if op.group(6) == "1":
            if mode in ("2", "3") and (op.group(4) is not None or op.group(5) is not None):
                cx, cy = px + int(op.group(4) or 0), py + int(op.group(5) or 0)
                pts += _arc_points(px, py, x, y, cx, cy, mode == "2")
            else:
                pts += [(px, py), (x, y)]
        elif op.group(6) == "3":
            pts.append((x, y))
    if not pts:
        return None
    k = scale / 10 ** dec
    return (min(p[0] for p in pts) * k, min(p[1] for p in pts) * k, max(p[0] for p in pts) * k,
            max(p[1] for p in pts) * k)


def _function(text):
    m = re.search(r"%TF\.FileFunction,([^*]+)\*%", text)
    return m.group(1) if m else ""


def check_package(pkg, fab, assembly):
    """FAB-PKG-001: the package read back from the zip, independently of how it was written."""
    b = pkg["board"]
    viol, notes = [], []
    with zipfile.ZipFile(pkg["gerbers_zip"]) as z:
        names = z.namelist()
        texts = {n: z.read(n).decode("ascii", errors="replace") for n in names}
    gerbers = {n: t for n, t in texts.items() if not n.lower().endswith((".drl", ".gbrjob"))}
    drills = [n for n in names if n.lower().endswith(".drl")]
    funcs = {n: _function(t) for n, t in gerbers.items()}
    ncu = len(b["copper_layers"])
    copper = [f for f in funcs.values() if f.startswith("Copper,")]
    if len(copper) != ncu:
        viol.append(f"{len(copper)} copper Gerbers in the zip for a {ncu}-layer board")
    for want, label in (("Soldermask,Top", "top solder mask"), ("Soldermask,Bot", "bottom solder mask"),
                        ("Profile", "board outline")):
        if not any(f.startswith(want) for f in funcs.values()):
            viol.append(f"no {label} Gerber in the zip")
    if not drills:
        viol.append("no drill file in the zip")
    for n, t in gerbers.items():
        if "M02*" not in t[-200:]:
            viol.append(f"{n}: the file does not end with M02 (cut short)")
        elif not FS_RE.search(t):
            viol.append(f"{n}: no coordinate format statement")
    for n in drills:
        t = texts[n]
        if not t.lstrip().startswith("M48") or "M30" not in t[-100:]:
            viol.append(f"{n}: not a complete Excellon file (M48 header to M30)")
    prof = next((t for n, t in gerbers.items() if funcs[n].startswith("Profile")), None)
    ob = b.get("outline_bbox")
    if prof and ob:
        ext = gerber_extent(prof)
        if ext:
            w_g, h_g = ext[2] - ext[0], ext[3] - ext[1]
            w_b, h_b = ob[2] - ob[0], ob[3] - ob[1]
            # the Gerber outline carries its line width, and the board's outline is read with its arcs
            # as polylines (a 60 mm radius arc sampled in 17 degree steps comes 0.66 mm short): what
            # this catches is the wrong board or a lost piece of outline, which are off by far more
            tol = max(1.0, 0.01 * max(w_b, h_b))
            if abs(w_g - w_b) > tol or abs(h_g - h_b) > tol:
                viol.append(f"outline in the Gerbers {w_g:.2f} x {h_g:.2f} mm, board outline {w_b:.2f} x {h_b:.2f} mm")
            else:
                notes.append(f"outline {w_b:.1f} x {h_b:.1f} mm in both")
    elif not ob:
        viol.append("the board has no outline on Edge.Cuts")
    nparts = 0
    if assembly:
        missing = [refs for refs, (_v, _f, pn) in pkg.get("bom_rows", []) if not pn]
        nparts = sum(len(refs) for refs, _ in pkg.get("bom_rows", []))
        n_missing = sum(len(refs) for refs in missing)
        if missing and n_missing == nparts:
            # no line carries a part number: the board was not prepared for this fab's assembly. One
            # decision, not a line per part: add the numbers, or order bare boards
            viol.append(f"none of the {count(nparts, 'part')} carries a {FABS[fab]['part_label']}, so "
                        f"{FABS[fab]['title']} cannot assemble the board: add the field to each part, or order "
                        "bare boards with `kicadverify ship --no-assembly`")
            missing = []
        for refs in missing:
            viol.append(f"{', '.join(refs[:6])}{' ...' if len(refs) > 6 else ''}: no {FABS[fab]['part_label']} "
                        f"on the part, so {FABS[fab]['title']} cannot source it (add the field, or ship without "
                        "assembly; a part you solder yourself is excluded from the BOM in its properties)")
        taken, src = pkg.get("from_bom") or ([], None)
        if taken:
            notes.append(f"part numbers of {count(len(taken), 'part')} taken from the designer's {Path(src).name} "
                         "(not on the parts themselves)")
        turned, rsrc = pkg.get("turned") or ({}, None)
        if turned:
            which = ", ".join(f"{r} ({k:g} in KiCad, {t:g} in yours)" for r, (k, t) in list(turned.items())[:6])
            notes.append(f"rotation of {which}"
                         f" taken from the designer's {Path(rsrc).name}: the correction their order was placed with")
        if pkg.get("pos_unflagged"):
            notes.append(f"{count(len(pkg['pos_unflagged']), 'part')} the board excludes from position files "
                         f"placed too, because the BOM orders them: {', '.join(pkg['pos_unflagged'][:8])}")
        if pkg.get("cpl_rows", 0) != nparts:
            viol.append(f"the CPL places {pkg.get('cpl_rows', 0)} parts, the BOM orders {nparts} (parts excluded "
                        "from position files are placed by nobody)")
    vs = [{"key": vkey("pkg", v[:60]), "text": v} for v in viol]
    detail = (f"{len(names)} files in {pkg['gerbers_zip'].name}, {count(ncu, 'copper layer')}"
              + (f", {count(nparts, 'part')} to assemble" if assembly else ", bare board") + "; "
              + (count(len(viol), "problem") if viol else "complete")
              + (f". Notes: {'; '.join(notes)}" if notes else ""))
    return Result(PKG_CHECK, FAIL if viol else PASS, detail, violations=vs,
                  evidence=[str(pkg["gerbers_zip"])] + [str(p) for p in (pkg.get("bom"), pkg.get("cpl")) if p])


# ---------------------------------------------------------------- the verdict
def verdict(rep, prof, mode):
    """(ready, reasons): every reason is one line with what to do."""
    ready, reasons, _ = verdict_items(rep, prof, mode)
    return ready, reasons


def _kind(v):
    if v["status"] == "FAILED":
        return "defect" if v.get("severity") == "error" else "warning"
    return "input"


def verdict_items(rep, prof, mode):
    """(ready, reasons, blockers). A blocker is {id, status, kind, reason, action, findings}: kind is
    defect (a FAIL), warning (findings below FAIL that the requirement still asks to see, one by one)
    or input (a check that could not decide). Each finding carries the key `kicadverify accept`
    waives it by."""
    reasons, items = [], []
    if mode != "full":
        reasons.append("kicad-cli did not run (ERC, DRC and the Gerber re-plot): install KiCad 10 or set KICAD_CLI")
    if not prof:
        reasons.append("no fab profile for this board: set params.fab.profile")
    elif (prof.get("source") or {}).get("confirmed") is not True:
        reasons.append(f"fab profile {prof['name']} is not confirmed against the fab's page: check its limits and "
                       "set confirmed: true with the date")
    by_id = {v["id"]: v for v in rep["verification"].get("requirements") or []}
    gate = rep["verification"]["gates"]["fab"]
    for bl in gate["blockers"]:
        reasons.append(f"{bl['id']} {bl['status']}: {bl['reason']} -> {bl['action']}")
        v = by_id.get(bl["id"], {})
        found = [{"check": f.get("check") or bl["id"], "key": f.get("key"), "text": f.get("text", ""),
                  "status": f.get("status") or "FAIL"} for f in v.get("findings") or [] if f.get("key")]
        keys = {f["key"] for f in found}
        found += [{"check": bl["id"], "key": u["key"], "text": u["text"], "status": "UNCHECKED"}
                  for u in ((v.get("coverage") or {}).get("unchecked") or []) if u.get("key") not in keys]
        items.append({"id": bl["id"], "status": bl["status"], "kind": _kind(v or bl), "reason": bl["reason"],
                      "action": bl["action"], "findings": found})
    return not reasons, reasons, items


def manifest(pkg, rep, fab, prof, ready, reasons, mode):
    files = [pkg["gerbers_zip"]] + [p for p in (pkg.get("bom"), pkg.get("cpl")) if p]
    blockers = verdict_items(rep, prof, mode)[2]
    return {
        "schema": "kicad-verify/ship@1",
        "tool": f"kicad-verify {__version__}",
        "time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "fab": fab, "profile": {"name": prof.get("name"), "source": prof.get("source")} if prof else None,
        "mode": mode, "design_hash": rep.get("design_hash"),
        "verdict": "READY" if ready else "NOT READY", "blocking": reasons, "blockers": blockers,
        "files": {Path(f).name: _sha(f) for f in files},
        "upload": FABS[fab]["upload"].format(gerbers=pkg["gerbers_zip"].name,
                                             bom=Path(pkg["bom"]).name if pkg.get("bom") else "-",
                                             cpl=Path(pkg["cpl"]).name if pkg.get("cpl") else "-"),
        "not_covered": NOT_COVERED,
        "not_checked": [{"id": e["id"], "reason": e.get("reason")} for e in rep["verification"].get("excluded") or []],
    }


SHOW = 6  # findings shown under each blocker; the rest are in the report


def _finding_lines(b):
    out = []
    rank = {"FAIL": 0, "WARN": 1, "UNCHECKED": 2}
    found = sorted(b["findings"], key=lambda f: rank.get(f["status"], 1))
    if b.get("kind") == "defect" and any(f["status"] == "FAIL" for f in found):
        # a defect is shown by its failures: the warnings of the same requirement are in the report
        rest = [f for f in found if f["status"] != "FAIL"]
        found = [f for f in found if f["status"] == "FAIL"]
        if rest:
            b = {**b, "findings": found, "_more": len(rest)}
    for f in found[:SHOW]:
        mark = "unchecked: " if f["status"] == "UNCHECKED" else ""
        out.append(f"      - {mark}{f['text'][:220]}  [{f['key']}]")
    more = max(0, len(found) - SHOW) + b.get("_more", 0)
    if more:
        out.append(f"      ... and {more} more in verification_report.md"
                   + (" (warnings of the same check)" if b.get("_more") and len(found) <= SHOW else ""))
    return out


def text(man):
    lines = [f"{man['verdict']}: {man['fab']} ({(man['profile'] or {}).get('name') or 'no profile'}), "
             f"design {str(man['design_hash'])[:12]}"]
    blockers = man.get("blockers")
    if blockers is None:  # a manifest written before blockers were recorded
        blockers = [{"id": r.split(" ")[0], "kind": "defect" if " FAILED" in r.split(":")[0] else "input",
                     "reason": r, "findings": []} for r in man["blocking"]]
    other = [r for r in man["blocking"] if not any(r.startswith(b["id"] + " ") for b in blockers)]
    groups = (("defect", "to fix", "fix each one, or accept it with a reason: `kicadverify accept KEY --reason ... "
                                   "--by NAME`"),
              ("warning", "to review", "fix them, or accept the ones that are fine: `kicadverify accept KEY ... "
                                       "--reason ... --by NAME` (`--warnings` accepts every warning listed here)"),
              ("input", "waiting on an input or a decision of yours",
               "supply the input, accept each unchecked item you checked by hand (`kicadverify accept KEY`), or "
               "`kicadverify exclude ID --reason ... --by NAME` when the check does not apply to this board"))
    for kind, what, how in groups:
        sel = [b for b in blockers if b["kind"] == kind]
        if not sel:
            continue
        noun = {"defect": "failed requirement", "warning": "requirement", "input": "check"}[kind]
        tail = " with warnings" if kind == "warning" else ""
        lines.append(f"{count(len(sel), noun)}{tail} {what} ({how}):")
        for b in sel:
            lines.append(f"  {b['id']}: {b['reason']}")
            lines += _finding_lines(b)
    for r in other:
        lines.append(f"  - {r}")
    if not man["blocking"]:
        lines.append(man["upload"])
    lines.append("Package: " + ", ".join(f"{n} (sha256 {h[:12]})" for n, h in man["files"].items()))
    if man.get("not_checked"):
        lines.append("Not checked on this board: " + "; ".join(f"{e['id']} ({e['reason'] or 'excluded'})"
                                                              for e in man["not_checked"]))
    lines.append("Not covered by READY: " + "; ".join(man["not_covered"]))
    return "\n".join(lines)


def resolve(params, fab, board):
    name = profile_for(fab, board, params)
    if not name:
        return None
    prof, _err = dfm.resolve_profile({**params, "fab": {**(params.get("fab") or {}), "profile": name}})
    return prof


def write_manifest(out_dir, man):
    path = Path(out_dir) / "ship.json"
    path.write_text(json.dumps(man, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
