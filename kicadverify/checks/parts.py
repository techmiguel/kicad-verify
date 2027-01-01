"""Checks that compare the board with what its parts really are, for any board:

PART-PINOUT-001  the symbol's pin numbers against the part's reference pinout: the KiCad library symbol
                 of the same part number, the datasheet's pin table read by kicad-verify, and the facts
                 an extraction agent read from the datasheet with a quote that kicad-verify found in it.
PART-PKG-001     the footprint against the part's package: the size coded in a passive's part number,
                 and the land patterns the KiCad library allows for that part.
CIR-ROLE-001     signals crossed between parts: SDA on SCL, D+ on D-, MOSI on MISO, TX on TX, P on N,
                 a net whose name says one signal on a pin of the other, and a load hung on an
                 input-only pin.
"""
import re

from .. import partdata as pd
from .. import partfacts
from ..report import FAIL, NOT_VERIFIABLE, PASS, SKIP, WARN, Result, count, coverage
from ..waivers import vkey

IC_REF = re.compile(r"^(?:(?:U|IC|Q)[A-Z0-9_]*|(?:M|MOD|A|D|LED|VR|PS)\d+)$", re.I)
CONN_REF = re.compile(r"^(J|P|CN|X|H|CON|JP|TP|SW|K)\d", re.I)


# ---------------------------------------------------------------------------------- pinout

def _footprint_pads(board):
    out = {}
    for fp in (board or {}).get("footprints", []):
        out[fp["ref"]] = {p["number"] for p in fp["pads"] if p.get("number")}
    return out


GENERIC_SYMBOL = re.compile(r"^(Q_[NP](MOS|PN|JFET|IGBT)\w*|[NP]PN|[NP]MOS|R|C|L|D|LED|Q_\w+)$", re.I)


def _reference_symbol(lib, comp):
    """The KiCad library symbol for this part when the board's symbol is not that symbol itself:
    found by the MPN or the value. Returns (lib id, entry) or (None, None)."""
    if lib is None:
        return None, None
    own = f"{comp['lib']}:{comp['part']}"
    for key in (pd.mpn(comp), comp["value"]):
        if GENERIC_SYMBOL.match(key or ""):
            continue  # a value that only names a generic symbol (Q_PMOS_GDS) says nothing about the part
        for lid in lib.find(key):
            if lid == own:
                return None, None  # the board uses the library's own symbol
            e = lib.get(lid)
            if e and len(e["pins"]) >= 2:
                return lid, e
    return None, None


def _pkg_ok(entry, comp, pads):
    """The reference describes the same package as the board's footprint: same package family when the
    library names one, and pins that all exist as pads."""
    ref_pkg = pd.package_family(entry.get("footprint") or "")
    user_pkg = pd.package_family(comp["footprint"] or "")
    if ref_pkg and user_pkg and not pd.same_package(ref_pkg, user_pkg):
        return False
    nums = set(entry["pins"])
    return not pads or nums <= pads or len(nums - pads) <= 1


_TAB_ROLE = {"D": ("D", "DRAIN"), "C": ("C", "COLLECTOR")}


def tab_pins(nl, board):
    """Transistors on a package with a tab (SOT-223, SOT-89, DPAK, D2PAK): the tab is the drain of every
    MOSFET and the collector of every bipolar transistor made in them, so the symbol pin numbered like the
    tab pad must be D (or C). Returns [(ref, value, tab pad, symbol name on it, the pin that is D/C)]."""
    out, checked = [], 0
    fps = {fp["ref"]: fp for fp in (board or {}).get("footprints", [])}
    for ref, c in sorted(nl["components"].items()):
        fp = fps.get(ref)
        if not fp or not ref.upper().startswith("Q") or c.get("dnp"):
            continue
        if not re.search(r"SOT-?223|SOT-?89|TO-?252|TO-?263|DPAK|D2PAK|TO-?261", fp["name"], re.I):
            continue
        names = {n: pd.canon(p.get("name")) for n, p in c["pins"].items()}
        kind = "D" if {"G", "S", "D"} <= set(names.values()) else "C" if {"B", "C", "E"} <= set(names.values()) \
            else None
        pads = [p for p in fp["pads"] if p.get("number") and p.get("size")]
        if not kind or len(pads) < 3:
            continue
        big = max(pads, key=lambda p: p["size"][0] * p["size"][1])
        rest = sorted(p["size"][0] * p["size"][1] for p in pads if p is not big)
        if big["size"][0] * big["size"][1] < 2.0 * rest[-1]:
            continue  # no pad stands out as the tab
        checked += 1
        on_tab = names.get(big["number"])
        if on_tab is not None and on_tab not in _TAB_ROLE[kind]:
            want = next((n for n, nm in names.items() if nm in _TAB_ROLE[kind]), "?")
            out.append((ref, c["value"], big["number"], c["pins"][big["number"]]["name"], want, kind))
    return out, checked


def footprint_geometry(fp):
    """(pitch, row distance) of a footprint's pads in mm, in the footprint's own frame: the pitch is the
    median distance between neighbouring pads, the row distance the distance between the centres of the two
    rows of a two-row part (None for other layouts). An exposed pad much bigger than the rest is left out."""
    import math
    pads = [p for p in fp.get("pads", []) if p.get("number") and p.get("size") and p.get("x") is not None]
    if len(pads) < 4:
        return None, None
    areas = sorted(p["size"][0] * p["size"][1] for p in pads)
    med = areas[len(areas) // 2]
    pads = [p for p in pads if p["size"][0] * p["size"][1] <= 3 * med]
    a = math.radians(fp.get("rot") or 0)
    pts = [((p["x"] - fp["x"]) * math.cos(a) - (p["y"] - fp["y"]) * math.sin(a),
            (p["x"] - fp["x"]) * math.sin(a) + (p["y"] - fp["y"]) * math.cos(a)) for p in pads]
    nn = sorted(min(math.dist(q, r) for r in pts if r is not q) for q in pts)
    pitch = nn[len(nn) // 2]
    span = None
    for ax in (0, 1):
        vals = sorted(round(q[ax], 1) for q in pts)
        lo, hi = vals[0], vals[-1]
        if hi - lo > 1.5 * pitch and all(abs(v - lo) < 0.3 or abs(v - hi) < 0.3 for v in vals):
            span = hi - lo
    return pitch, span


def _geometry_finding(ref, c, f, board):
    """The datasheet's lead pitch and lead span (read by the extraction agent, quote checked) against the
    footprint's pads: an SOIC-8 150-mil part on a 208-mil footprint, a 2.54 mm DIP on a 1.27 mm footprint."""
    fp = next((x for x in (board or {}).get("footprints", []) if x["ref"] == ref), None)
    if not fp or not (f.get("pitch_mm") or f.get("span_mm")):
        return None
    pitch, span = footprint_geometry(fp)
    bad = []
    if f.get("pitch_mm") and pitch and abs(pitch - f["pitch_mm"]) > 0.15 * f["pitch_mm"]:
        bad.append(f"pad pitch {pitch:.2f} mm, lead pitch {f['pitch_mm']:g} mm")
    if f.get("span_mm") and span and not (f["span_mm"] - 2.2 <= span <= f["span_mm"] + 0.3):
        bad.append(f"pad rows {span:.2f} mm apart (centres), leads {f['span_mm']:g} mm tip to tip")
    if not bad:
        return None
    return {"key": vkey("pkg", ref, "geometry"), "text": f"{ref} ({c['value']}): footprint "
            f"{c['footprint'].split(':')[-1]} does not fit the part: {'; '.join(bad)} ({f['source']}, read by the "
            "extraction agent, numbers quoted from the datasheet)"}


def _consensus(lib, c, own):
    """How KiCad's library numbers this package for parts with these pin names, when the board's part is
    not itself in the library for this package: an NPN drawn with a simulation symbol (1=C 2=B 3=E) on a
    SOT-23, where every SOT-23 transistor in the library is 1=B 2=E 3=C; an L7805 drawn on SOT-89, where the
    7805-family SOT-89 parts are 1=OUT 3=IN. Only a clear majority counts. Returns a source or None."""
    if lib is None:
        return None
    key = pd.pkg_key(c["footprint"], len(c["pins"]))
    if own and key and any(pd.pkg_key(f, len(own["pins"])) == key for f in {own["footprint"], *own["fp_filters"]}):
        return None  # the board uses the library's own symbol for this package
    r = lib.consensus(c["footprint"], c["pins"], hint=pd.mpn(c) or c["value"] or c["part"])
    # the part's own package variants, or else no part with these pin names in this package is numbered
    # like the symbol while many are numbered one way
    if not r:
        return None
    if r["variants"]:
        # the part's own variants in this package; when another part with these pins is numbered like the
        # symbol, that only settles it if the library offers the named part in other packages only
        if r["known"] and not (own and not any(pd.pkg_key(f, len(own["pins"])) == key
                                               for f in {own["footprint"], *own["fp_filters"]})):
            return None
    elif r["known"] or r["votes"] < 5 or r["share"] < 0.85 or r["votes"] < 0.7 * r["of"]:
        return None
    mine = {n: pd.gname(p.get("name")) for n, p in c["pins"].items()}
    moved = []
    for n, g in sorted(mine.items(), key=lambda x: (len(x[0]), x[0])):
        want = r["pins"].get(n)
        if g and want is not None and want != g:
            name_at = {pd.gname(p.get("name")): p.get("name") for p in c["pins"].values()}
            moved.append((n, c["pins"][n].get("name") or g, name_at.get(want) or want or "unnamed"))
    pkg = r["package"].split("/")[0]
    src = (f"{pkg} variants of this part in KiCad's library ({', '.join(r['examples'])})" if r["variants"] else
           f"{r['votes']} of {r['of']} parts in KiCad's library with these pin names on {pkg} "
           f"({', '.join(r['examples'])}...), and none is numbered like the symbol,")
    return ("consensus", src, moved)


def pinout(nl, board, lib, root, params, pkgf=None):
    findings, unchecked, checked = [], [], 0
    pkgf = [] if pkgf is None else pkgf
    pads = _footprint_pads(board)
    cfg = params.get("parts") or {}
    local = pd.local_pdfs(root) if root else {}
    for ref, c in sorted(nl["components"].items()):
        if ref.startswith("#") or not IC_REF.match(ref) or c.get("dnp") or len(c["pins"]) < 3:
            continue
        user = pd.named_pins(c["pins"])
        if len(user) < 2:
            continue
        sources = []
        lid, e = _reference_symbol(lib, c)
        if e and _pkg_ok(e, c, pads.get(ref)):
            moved = pd.compare_pinouts(user, pd.named_pins(e["pins"]))
            sources.append(("library", f"KiCad library symbol {lid}", moved))
        lib_entry = lib.get(f"{c['lib']}:{c['part']}") if lib else None
        if not sources:
            cons = _consensus(lib, c, lib_entry)
            if cons:
                sources.append(cons)
        if cfg.get("datasheets", True):
            path, why = pd.find_datasheet(c, lib_entry or e, root, params, local)
            settled = False
            if path:
                maps = pd.pin_tables(pd.pdf_text(path), [p["name"] for p in c["pins"].values()],
                                     max(len(c["pins"]), len(pads.get(ref) or ())))
                if maps:
                    v = pd.datasheet_verdict(user, maps)
                    sources.append(("datasheet", f"datasheet {path.name}" + (f" ({v[0]})" if v else ""),
                                    v[1] if v else []))
                    settled = bool(v) or any(sum(1 for n, u in user.items() if n in m and pd.same_pin_name(u, m[n]))
                                             >= 2 for _, m in maps)
                mode = cfg.get("agent", "auto")
                if mode != "off":
                    rows2 = pd.pkg_base(c["footprint"]) in ("SOIC", "TSSOP", "MSOP", "SSOP", "DIP")
                    f = partfacts.read(path, pd.mpn(c) or c["value"], c["footprint"], len(pads.get(ref) or ()),
                                       params, run=mode == "all" or (mode == "auto" and (not settled or rows2)))
                    if f:
                        g = _geometry_finding(ref, c, f, board)
                        if g:
                            pkgf.append(g)
                        sources.append(("agent", f"datasheet pin table read by the extraction agent "
                                        f"({f['source']}, every pin quoted)", pd.compare_pinouts(user, f["pins"])))
        if not sources:
            continue
        checked += 1
        swaps = [(kind, src, moved) for kind, src, moved in sources if moved]
        clean = [(kind, src) for kind, src, moved in sources if not moved]
        if not swaps:
            continue
        kind, src, moved = swaps[0]
        if kind == "consensus":  # the third field is the name the reference gives that pin
            text = (f"{ref} ({c['value']}): the symbol has " + ", ".join(f"{n}={nm}" for n, nm, _ in moved) +
                    f"; the {src} have " + ", ".join(f"{n}={m}" for n, _, m in moved))
        else:
            text = (f"{ref} ({c['value']}): " + ", ".join(f"pin {n} is {nm}" for n, nm, m in moved) +
                    " on the symbol; in the " + src + " " + ", ".join(f"{nm} is pin {m}" for n, nm, m in moved))
        if clean:  # two readings disagree: a person has to look
            text += f"; but the {clean[0][1]} agrees with the symbol - check by hand"
            findings.append({"key": vkey("pinout", ref), "text": text, "status": WARN})
        else:
            findings.append({"key": vkey("pinout", ref), "text": text})
    tabs, t_checked = tab_pins(nl, board)
    for ref, value, pad, name, want, kind in tabs:
        role = "drain" if kind == "D" else "collector"
        findings.append({"key": vkey("pinout", ref, "tab"), "text": f"{ref} ({value}): the footprint's tab is pad "
                         f"{pad}, which the symbol makes {name}; a {role} tab is what this package has, and the "
                         f"symbol puts {'D' if kind == 'D' else 'C'} on pin {want} (pin order GSD/GDS or BCE/BEC "
                         "does not match the part)"})
    return findings, checked + t_checked, unchecked


# ---------------------------------------------------------------------------------- package

def _power_in_small(lib, c):
    """A power part (KiCad's library offers it only in TO-220, TO-247, DPAK or D2PAK) on a small-signal
    footprint (TO-92, SOT-23, SOD): an IRF740 on TO-92S cannot be built. Parts sold in both, like a 1N4148,
    are not judged."""
    if lib is None:
        return None
    mine = pd.pkg_base(c["footprint"])
    if mine not in pd.SMALL_PKG and not (mine or "").startswith("SOD-"):
        return None
    own = lib.get(f"{c['lib']}:{c['part']}")
    cands = [own] if own else []
    for key in (pd.mpn(c), c["value"]):
        cands += [lib.get(x) for x in lib.find(key)]
    for e in cands:
        if not e:
            continue
        pk = {pd.pkg_base(f) for f in {e["footprint"], *e["fp_filters"]}} - {None}
        if pk and pk <= pd.POWER_PKG and norm(e["name"]) in (norm(c["value"]), norm(pd.mpn(c)), norm(c["part"])):
            return {"key": vkey("pkg", c["ref"]), "text": f"{c['ref']} ({c['value']}): footprint "
                    f"{c['footprint'].split(':')[-1]} is {mine}, but {e['name']} comes in "
                    f"{', '.join(sorted(pk))} only (KiCad library {e['lib']}:{e['name']})"}
    return None


def norm(s):
    return pd.norm_part(s)


def _body(fp):
    """(width, length) of a footprint's body from its name: SOIC-8_3.9x4.9mm, *SOIC*5.3x5.3mm*."""
    m = re.search(r"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)mm", fp or "", re.I)
    return (float(m.group(1)), float(m.group(2))) if m else None


def _body_width(lib, c):
    """A part that KiCad's library offers in one body width (the ATtiny85-20S in the 5.3 mm SOIC) on a
    footprint of the same package with another width (3.9 mm)."""
    if lib is None:
        return None
    mine = _body(c["footprint"])
    base = pd.pkg_base(c["footprint"])
    if not mine or base not in ("SOIC", "TSSOP", "SSOP", "MSOP"):
        return None
    keys = [pd.mpn(c), c["value"], *re.split(r"[_\s]", c["part"] or "")]
    for key in keys:
        if not key or len(pd.norm_part(key)) < 5:
            continue
        for lid in lib.find(key):
            e = lib.get(lid)
            if pd.norm_part(e["name"])[:5] != pd.norm_part(key)[:5]:
                continue  # found through another symbol's value, not this part's own entry
            fps = [f for f in {e["footprint"], *e["fp_filters"]} if f and pd.pkg_base(f) == base]
            bodies = {_body(f) for f in fps} - {None}
            if bodies and all(abs(b[0] - mine[0]) > 0.5 for b in bodies):
                said = " or ".join(f"{b[0]:g} mm" for b in sorted(bodies))
                # a warning: the library draws one body of a part some makers sell in both widths
                return {"key": vkey("pkg", c["ref"], "body"), "status": WARN,
                        "text": f"{c['ref']} ({c['value']}): footprint "
                        f"{c['footprint'].split(':')[-1]} is a {mine[0]:g} mm wide {base}, but KiCad's library draws "
                        f"{e['name']} in the {said} wide body ({lid}); check the part's own width"}
    return None


def _dsub_gender(c):
    """A D-sub drawn as one gender with the other gender's footprint: the pin numbering is mirrored."""
    sym = (c["part"] + " " + c["value"]).upper()
    fp = c["footprint"].upper()
    if not re.search(r"D-?SUB|DB\d|DE\d|DA\d|DC\d|DD\d|HD\d", sym + fp):
        return None
    sg = "FEMALE" if "FEMALE" in sym else "MALE" if re.search(r"(?<!FE)MALE", sym) else None
    fg = "FEMALE" if "FEMALE" in fp else "MALE" if re.search(r"(?<!FE)MALE", fp) else None
    if sg and fg and sg != fg:
        return {"key": vkey("pkg", c["ref"], "gender"), "text": f"{c['ref']} ({c['value']}): the symbol is a "
                f"{sg.lower()} D-sub but the footprint {c['footprint'].split(':')[-1]} is {fg.lower()}, so the pin "
                "numbering is mirrored"}
    return None


def via_pads(nl, board):
    """Pads inside an exposed pad that the symbol does not list and that have no net (a TPS5450 footprint's
    thermal vias numbered 10 to 17 inside its GND pad 9): they are left unconnected instead of joining it."""
    out = []
    for fp in (board or {}).get("footprints", []):
        c = nl["components"].get(fp["ref"])
        if not c or c.get("dnp"):
            continue
        pads = [p for p in fp["pads"] if p.get("number") and p.get("size")]
        big = [p for p in pads if p.get("net") and p["size"][0] * p["size"][1] >= 2.0]
        lost = []
        for p in pads:
            if p.get("net") or p["number"] in c["pins"]:
                continue
            for e in big:
                if abs(p["x"] - e["x"]) < e["size"][0] / 2 and abs(p["y"] - e["y"]) < e["size"][1] / 2 and \
                        p is not e:
                    lost.append((p["number"], e["number"], e["net"]))
                    break
        if len(lost) >= 2:
            nums = sorted({x[0] for x in lost}, key=lambda n: (len(n), n))
            out.append({"key": vkey("pkg", fp["ref"], "vias"), "text": f"{fp['ref']} ({c['value']}): pads "
                        f"{', '.join(nums)} sit inside pad {lost[0][1]} ({lost[0][2].split('/')[-1]}) but the symbol "
                        "has no pin with those numbers, so they get no net; number them like the exposed pad"})
    return out


def _winding(fp):
    """Signed area of the loop through a footprint's pads in pin-number order: negative for a footprint seen
    from its own side (KiCad's y axis points down), positive once it is mirrored onto the back."""
    pads = [p for p in fp.get("pads", []) if (p.get("number") or "").isdigit() and p.get("size")]
    if len(pads) < 6:
        return None
    areas = sorted(p["size"][0] * p["size"][1] for p in pads)
    med = areas[len(areas) // 2]
    pads = sorted((p for p in pads if p["size"][0] * p["size"][1] <= 3 * med), key=lambda p: int(p["number"]))
    a = sum(pads[i]["x"] * pads[(i + 1) % len(pads)]["y"] - pads[(i + 1) % len(pads)]["x"] * pads[i]["y"]
            for i in range(len(pads)))
    return a


def unmirrored(board):
    """An IC on the back copper whose pads are numbered the way a front-side footprint is: it was moved to
    B.Cu without being flipped, so every pin lands on its mirror pad."""
    out = []
    for fp in (board or {}).get("footprints", []):
        if fp.get("layer") != "B.Cu" or not re.search(r"SOIC|SSOP|SOP|QFN|QFP|DFN|SON", fp["name"], re.I):
            continue
        if not all(any(lay.startswith("B.") for lay in p.get("layers", [])) for p in fp["pads"] if p.get("number")):
            continue
        w = _winding(fp)
        if w is not None and w < 0:
            out.append({"key": vkey("pkg", fp["ref"], "mirror"), "text": f"{fp['ref']} ({fp['value']}): it sits on "
                        f"the back, but its pads run in the order of a front-side {fp['name'].split(':')[-1]} "
                        "(not mirrored), so each pin lands on the pad of its mirror pin"})
    return out


def package(nl, board, lib):
    """Chip passives whose part number codes a size (CL10 = 0603, RC0402, GRM155, ERJ-3E...) against the
    footprint's size; every part-number field the symbol carries is read."""
    findings, checked = [], 0
    for ref, c in sorted(nl["components"].items()):
        if ref.startswith("#") or c.get("dnp") or not c["footprint"]:
            continue
        power = _power_in_small(lib, c) or _body_width(lib, c) or _dsub_gender(c)
        if power:
            checked += 1
            findings.append(power)
            continue
        have = pd.footprint_size(c["footprint"])
        if not have:
            continue
        sizes = {}
        for field, part in pd.part_numbers(c).items():
            s = pd.passive_size(part)
            if s:
                sizes.setdefault(s, []).append(f"{field} {part}")
        if not sizes:
            continue
        checked += 1
        bad = {s: f for s, f in sizes.items() if s != have}
        if bad:
            said = "; ".join(f"{', '.join(f)} is {s}" for s, f in sorted(bad.items()))
            findings.append({"key": vkey("pkg", ref), "text": f"{ref} ({c['value']}): footprint "
                             f"{c['footprint'].split(':')[-1]} is {have}, but {said}"})
    return findings, checked


# ---------------------------------------------------------------------------------- signal roles

_ROLE = [
    ("i2c", "SDA", r"(?:I2C\d?|TWI\d?)?SDA\d?|SDIO"), ("i2c", "SCL", r"(?:I2C\d?|TWI\d?)?SCL\d?|SCLK|SCK"),
    ("usb", "D+", r"(?:USB\d?)?(?:D\+|DP|D_P|DPLUS)\d?"), ("usb", "D-", r"(?:USB\d?)?(?:D-|DM|D_N|DN|DMINUS)\d?"),
    ("spi", "MOSI", r"(?:SPI\d?)?(?:MOSI|COPI|SIMO)\d?"), ("spi", "MISO", r"(?:SPI\d?)?(?:MISO|CIPO|SOMI)\d?"),
    ("spi", "SCK", r"(?:(?:QUAD|OCTO|Q|O)?SPI\d?(?:BK\d)?)?(?:SCK|SCLK|CLK)"),
    ("spi", "*", r"(?:QUAD|OCTO|Q|O)SPI\d?(?:BK\d)?(?:IO|D)\d|(?:QUAD|OCTO|Q|O)SPI\d?(?:BK\d)?N?CS"),
    ("uart", "TX", r"(?:U?S?ART\d?|UART\d?)?TXD?\d?"), ("uart", "RX", r"(?:U?S?ART\d?|UART\d?)?RXD?\d?"),
    ("can", "TX", r"(?:FD)?CAN\d?TXD?"), ("can", "RX", r"(?:FD)?CAN\d?RXD?"),
    ("i2s", "SCK", r"(?:SAI\d?|I2S\d?)(?:SCK|CK|BCLK)[A-Z]?|BCLK|BCK|SCLK|SCK"),
    ("i2s", "WS", r"(?:SAI\d?|I2S\d?)(?:FS|WS)[A-Z]?|LRCK|LRCLK|WCLK"),
    ("i2s", "SD", r"(?:SAI\d?|I2S\d?)(?:SD|SDO|SDI|DIN|DOUT|EXTSD)[A-Z]?|SDOUT|SDIN|DACDAT|ADCDAT"),
]
CAN_TRANSCEIVER = {"CANH", "CANL", "LIN"}
_ADC = re.compile(r"ADC\d*(?:IN|_?CH)?\d+|ADC\d+_?IN\d+|AIN\d+|ADC\d*")


def _rp2040_roles(n):
    """Functions of RP2040 GPIOn (RP2040 datasheet, GPIO function table): I2C, UART and SPI repeat every
    four pins (UART TX/RX on GPIO 0/1 mod 4; I2C SDA/SCL alternate every pin)."""
    k = n % 4
    # every GPIO is also an SPI pin, MISO or MOSI depending on which side is the controller
    # any GPIO can also run USB from a PIO block (Pico-PIO-USB)
    out = {("i2c", ("SDA", "SCL", "SDA", "SCL")[k]), ("spi", "*"), ("usb", "*")}
    if k in (0, 1):
        out.add(("uart", ("TX", "RX")[k]))
    return out


def pin_roles(name, comp=None):
    """Bus roles a pin can take: from its name ('SDA', 'PB7/I2C1_SDA'), or for an RP2040 or Pico GPIO from
    the chip's fixed function table. Names listing many alternate functions state nothing."""
    cn = pd.canon(name)
    if comp is not None:
        v = (comp.get("value", "") + " " + comp.get("part", "")).upper()
        m = re.fullmatch(r"(?:GPIO|GP|IO)(\d{1,2})", cn)
        if m and ("RP2040" in v or "RP2350" in v or "PICO" in v) and "ESP32" not in v and int(m.group(1)) <= 29:
            return _rp2040_roles(int(m.group(1)))
    cn = cn.replace("(", "/").replace(")", "")
    parts = [re.sub(r"^(?:P[A-Z]\d{1,2}|GPIO\d{1,2})(?=[A-Z]{2})", "", p)
             for p in re.split(r"[/|]", cn.replace("_", "").replace("-I2C", "/I2C")) if p]
    if len(parts) > 3:
        return set()
    out = set()
    for p in parts:
        for bus, role, rx in _ROLE:
            if re.fullmatch(rx, p):
                out.add((bus, role))
    if comp is not None and out & {("uart", "TX"), ("uart", "RX")} and \
            {pd.canon(p.get("name")) for p in comp.get("pins", {}).values()} & CAN_TRANSCEIVER:
        # a CAN or LIN transceiver's TXD/RXD go to the controller's CAN TX/RX
        out = {("can", r) if b == "uart" else (b, r) for b, r in out}
    if comp is not None and not out and _spi_part(comp) and not _is_mcu(comp):
        # an SPI peripheral (it has a chip select) names its data pins from its own side: SDI and DI are the
        # MOSI line, SDO and DO the MISO line
        for p in parts:
            if re.fullmatch(r"S?DI|SI|SDIN", p):
                out.add(("spi", "MOSI"))
            elif re.fullmatch(r"S?DO|SO|SDOUT", p):
                out.add(("spi", "MISO"))
    if comp is not None and out & {("i2c", "SDA"), ("i2c", "SCL")} and _spi_part(comp):
        # display modules label their SPI clock and data SCL and SDA, and sensors with a CS pin speak
        # both I2C and SPI on the same pins
        out |= {("spi", "*")}
    return out


def _spi_part(comp):
    names = {pd.canon(p.get("name")).replace("(", "/").split("/")[0] for p in comp.get("pins", {}).values()}
    return bool(names & {"CS", "NCS", "/CS", "!CS", "CSN", "DC", "D/C", "RS", "A0", "SS", "NSCS", "SCS", "CSB",
                         "SSN", "CS#", "NSS", "SCSN"})


def _spi_cs(comp):
    """The part has a chip-select pin: it speaks SPI (address pins A0-A2 of an I2C expander do not count)."""
    names = {pd.canon(p.get("name")).replace("(", "/").split("/")[0] for p in comp.get("pins", {}).values()}
    return bool(names & {"CS", "NCS", "/CS", "!CS", "CSN", "SS", "NSCS", "SCS", "CSB", "SSN", "CS#", "NSS",
                         "SCSN"})


def _is_mcu(comp):
    """A part whose pins are named after ports (PA3, GPIO12, P1_4): a microcontroller, FPGA or module."""
    pins = comp.get("pins", {})
    return len(pins) >= 16 and sum(1 for p in pins.values()
                                   if _PORT.match(pd.canon(p.get("name"))) or
                                   re.search(r"(^|/)IO\d{1,2}($|/)", pd.canon(p.get("name")))) >= 6


def net_roles(net):
    """Roles a net's name states: '/I2C_SDA' -> SDA, 'USB_D+' -> D+. Only the last token counts, so
    'SDA_PULLUP' or 'TX_LED' say nothing; TX/RX net names are written from either side and say nothing."""
    n = net.split("/")[-1].upper().replace("\u2212", "-")
    toks = [t for t in re.split(r"[_.\s]|-(?=[A-Z])", n) if t]
    if not toks:
        return set()
    last = toks[-1]
    if len(toks) >= 2 and toks[-1] in ("P", "N", "+", "-") and toks[-2] in ("D", "USB"):
        last = "D" + {"P": "+", "N": "-"}.get(toks[-1], toks[-1])
    out = set()
    for bus, role, rx in _ROLE:
        if bus not in ("i2c", "usb", "spi") or role == "SCK":
            continue
        if re.fullmatch(rx, last) and not (role == "SCL" and last in ("SCK", "SCLK")) and last != "SDIO":
            out.add((bus, role))
    return out


def _compatible(a, b):
    """Two pins on one wire can work together: the same role (SDA to SDA, MOSI to MOSI), or UART TX to RX.
    Pins that share no bus at all (a UART pin reused as I2C through a pin matrix) are not judged."""
    if not {x for x, _ in a} & {x for x, _ in b}:
        return True
    for ba, ra in a:
        for bb, rb in b:
            if ba == bb and (ra == rb or "*" in (ra, rb) if ba != "uart" else ra != rb):
                return True
    return False


INPUT_ONLY = {"esp32": re.compile(r"^(GPIO|IO)?(3[4-9])$|^SENSOR_?V[PN]$|^SVP$|^SVN$")}


def _is_esp32_classic(c):
    v = (c["value"] + " " + c["part"]).upper()
    return "ESP32" in v and not re.search(r"ESP32-?(S2|S3|C2|C3|C5|C6|C61|H2|P4)", v)


def _series_links(nl):
    """Nets joined by a small series resistor (USB's 22-33 ohm, a 0 ohm link): the signal runs through."""
    from ..netlist import parse_value
    links = {}
    for ref, c in nl["components"].items():
        if not re.match(r"^R\d", ref) or len(c["pins"]) != 2 or c.get("dnp"):
            continue
        try:
            ohms = parse_value(c["value"])
        except Exception:
            ohms = None
        if ohms is None and re.search(r"(^|[_\s])0R($|[_\s])|^0$|0\s*OHM", c["value"].upper()):
            ohms = 0.0
        if ohms is None or ohms > 220:
            continue
        a, b = (nl["pin_net"].get((ref, n)) for n in sorted(c["pins"]))
        if a and b and a != b:
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)
    # a net with several links fans out to options (0 ohm jumpers picking one part or another): not a series path
    return {n: far for n, far in links.items() if len(far) == 1}


_PORT = re.compile(r"^(P[A-Z]\d{1,2}|GPIO\d{1,2}|P\d_\d{1,2}|P\d\.\d{1,2})")


def mcu_functions(nl, lib):
    """Hardware functions of each MCU pin from KiCad's library symbol for that chip, found even when the board
    draws its own symbol: the family named by the value or MPN, the same pin count, and port names (PB7,
    GPIO21) that agree on most pins. Returns {(ref, pin): set of roles}, and the library symbol per ref."""
    out, which = {}, {}
    if lib is None:
        return out, which
    for ref, c in nl["components"].items():
        if not ref.upper().startswith(("U", "IC")) or len(c["pins"]) < 16:
            continue
        own = lib.get(f"{c['lib']}:{c['part']}")
        cands = [f"{c['lib']}:{c['part']}"] if own else []
        if not cands:
            for src in (pd.mpn(c), c["value"], c["part"]):
                m = re.match(r"[A-Za-z]+\d+[A-Za-z]*\d*", src or "")
                if m:
                    cands = lib.family(m.group(0), len(c["pins"]))
                    if cands:
                        break
        best = None
        for lid in cands[:40]:
            e = lib.get(lid)
            agree = total = 0
            for num, p in c["pins"].items():
                um = _PORT.match(pd.canon(p.get("name")))
                lp = e["pins"].get(num)
                if not um or not lp:
                    continue
                total += 1
                lm = _PORT.match(pd.canon(lp["name"]))
                agree += bool(lm and lm.group(1) == um.group(1))
            if total >= 8 and agree >= 0.9 * total and (best is None or agree > best[0]):
                best = (agree, lid, e)
        if not best:
            continue
        which[ref] = best[1]
        for num, lp in best[2]["pins"].items():
            rs = set()
            for nm in [lp["name"]] + lp.get("alt", []):
                rs |= pin_roles(nm)
                if any(_ADC.fullmatch(x) for x in re.split(r"[/_]", pd.canon(nm).replace("_", "/"))) or \
                        _ADC.fullmatch(pd.canon(nm)):
                    rs.add(("adc", "*"))
            if rs:
                out[(ref, num)] = rs
            else:
                out[(ref, num)] = set()
    return out, which


_CTL = {"CS": re.compile(r"^(N?CS\d?|CSN|NSS|NCS|CSB|SS\d?|NSS\d)$"),
        "IRQ": re.compile(r"^(N?IRQ\d?|IRQN|N?INT\d?|INTN|DIO\d|GDO\d|DRDY|N?ALERT)$"),
        "RESET": re.compile(r"^(N?RST|NRESET|RESET|RESETN|RSTN|N?MCLR)$")}
_CTL_NET = {"CS": re.compile(r"^(N?CS\d?|CSN|NSS|SS)$"), "IRQ": re.compile(r"^(N?IRQ\d?|IRQN|N?INT\d?|INTN)$"),
            "RESET": re.compile(r"^(N?RST|NRESET|RESET|RESETN|RSTN)$")}
_CTL_SAY = {"CS": "chip select", "IRQ": "interrupt", "RESET": "reset"}


def _ctl_role(name, table):
    n = pd.canon(name).replace("#", "").lstrip("~")
    return next((r for r, rx in table.items() if rx.match(n)), None)


def control_names(nl):
    """A net named for one control signal (chip select, interrupt, reset) that reaches a peripheral's pin
    of another (LORA_IRQ on a radio's NSS): the radio is selected by its interrupt line, and the signal
    the name promises reaches nothing. Microcontroller pins are not judged: any GPIO can be either."""
    findings, checked = [], 0
    comps = nl["components"]
    for net, nodes in sorted(nl["nets"].items()):
        last = re.split(r"[_.\s/]", net.upper().replace("~{", "").replace("}", ""))[-1]
        want = _ctl_role(last, _CTL_NET)
        if not want:
            continue
        periph = [nd for nd in nodes if IC_REF.match(nd["ref"]) and not _is_mcu(comps.get(nd["ref"]) or {})
                  and not CONN_REF.match(nd["ref"])]
        roles_on = [(nd, _ctl_role(nd.get("name"), _CTL)) for nd in periph]
        roles_on = [(nd, r) for nd, r in roles_on if r]
        if not roles_on:
            continue
        checked += 1
        if any(r == want for _, r in roles_on):
            continue
        wrong = [f"{nd['ref']}.{nd['name']}" for nd, r in roles_on]
        # another chip on the net drives it: the line is real, and the name says what it carries
        mine = {nd["ref"] for nd, _ in roles_on}
        host = any(IC_REF.match(nd["ref"]) and nd["ref"] not in mine
                   and len((comps.get(nd["ref"]) or {}).get("pins", {})) >= 8 for nd in nodes)
        item = {"key": vkey("ctl", net), "text": f"net {net} is named for {'an' if want == 'IRQ' else 'a'} "
                f"{_CTL_SAY[want]} but reaches {', '.join(wrong)} ({_CTL_SAY[roles_on[0][1]]}), and no pin "
                f"of that function: the {_CTL_SAY[want]} line goes nowhere on this part"}
        if not host:
            item["status"] = WARN
        findings.append(item)
    return findings, checked


def roles(nl, lib=None):
    findings, checked = [], 0
    comps = nl["components"]
    links = _series_links(nl)
    hw, which = mcu_functions(nl, lib)
    # the board's own pin label against the chip's real functions (PB7 drawn as SCL on a chip where PB7's
    # only I2C function is SDA)
    for (ref, num), rs in sorted(hw.items()):
        p = comps[ref]["pins"].get(num) or {}
        label = pin_roles(p.get("name"))
        for bus, role in label:
            real = {r for b, r in rs if b == bus}
            if real and role not in real and nl["pin_net"].get((ref, num)):
                findings.append({"key": vkey("role", ref, num), "text": f"{ref} pin {num} is drawn as {p.get('name')} "
                                 f"but its {bus.upper()} function on {which[ref].split(':')[-1]} is "
                                 f"{'/'.join(sorted(real))} (KiCad library symbol)"})
    from .circuit import net_voltage_from_name
    for net, own in sorted(nl["nets"].items()):
        if net_voltage_from_name(net) is not None or _rail(net, nl):
            continue  # pins strapped to a supply or ground are not a bus
        nodes = list(own) + [nd for far in sorted(links.get(net, ())) for nd in nl["nets"].get(far, [])]
        on = []
        for nd in nodes:
            c = comps.get(nd["ref"])
            if not c or nd["ref"].startswith("#"):
                continue
            rs = hw.get((nd["ref"], nd["pin"])) or pin_roles(nd["name"], c)
            if CONN_REF.match(nd["ref"]):
                rs = {r for r in rs if r[0] != "uart"}  # a header's TX may be named from the cable's side
            if rs:
                on.append((nd, rs))
        nr = net_roles(net)
        if not on:
            continue
        checked += 1
        pairs = []
        for i, (na, ra) in enumerate(on):
            for nb, rb in on[i + 1:]:
                if na["ref"] != nb["ref"] and not _compatible(ra, rb):
                    pairs.append((na, ra, nb, rb))
        if pairs:
            na, ra, nb, rb = pairs[0]
            say = lambda rs: "/".join(sorted({r for _, r in rs} - {"*"}))  # noqa: E731
            text = (f"net {net}: {na['ref']}.{na['name']} ({say(ra)}) is wired to {nb['ref']}.{nb['name']} "
                    f"({say(rb)}), which cannot work together")
            if any(re.search(r"RP2040|RP2350|PICO", (comps[n["ref"]]["value"] + comps[n["ref"]]["part"]).upper())
                   and "ESP32" not in comps[n["ref"]]["value"].upper() for n in (na, nb)):
                text += " (an RP2040 pin's hardware function; only a PIO program could swap it)"
            findings.append({"key": vkey("role", net), "text": text})
            continue
        # the net's own name says one signal, a pin on it can only be the other of the pair
        for bus, role in nr:
            other = {"SDA": "SCL", "SCL": "SDA", "D+": "D-", "D-": "D+", "MOSI": "MISO", "MISO": "MOSI"}[role]
            wrong = [f"{nd['ref']}.{nd['name']}" for nd, rs in on if {r for b, r in rs if b == bus} == {other}]
            if wrong and not any((bus, role) in rs for _, rs in on):
                agree = len({w.split(".")[0] for w in wrong}) >= 2
                text = f"net {net} is named {role} but goes to {', '.join(wrong)} ({other})"
                conn = sorted({nd["ref"] for nd in own if CONN_REF.match(nd["ref"]) and not nd["ref"].startswith("TP")
                               and not pin_roles(nd["name"])})
                if agree and conn:  # the name is the contract with the board on the other side of the connector
                    findings.append({"key": vkey("role", net, "name"), "text": text + f"; it leaves the board on "
                                     f"{', '.join(conn)} as {role}, so the other side drives {role} into {other}"})
                elif agree:  # both ends are the other signal: only the name is wrong
                    findings.append({"key": vkey("role", net, "name"), "status": WARN,
                                     "text": text + "; every pin on it agrees, so only the net's name is wrong"})
                else:
                    findings.append({"key": vkey("role", net, "name"), "text": text + "; firmware or a reader "
                                     "following the name wires the bus crossed"})
    # a load on an input-only pin: the pin cannot drive the LED, transistor or input it is wired to
    for ref, c in sorted(comps.items()):
        if not _is_esp32_classic(c):
            continue
        for num, p in c["pins"].items():
            if not INPUT_ONLY["esp32"].match(pd.canon(p.get("name"))):
                continue
            net = nl["pin_net"].get((ref, num))
            if not net:
                continue
            loads = []
            nodes = [nd for nd in nl["nets"].get(net, []) if nd["ref"] != ref]
            drivers = [nd for nd in nodes if (nd["type"] or "") in ("output", "bidirectional", "tri_state",
                                                                     "power_out", "open_collector")]
            if drivers:
                continue
            for nd in nodes:
                oc = comps.get(nd["ref"]) or {}
                t = (nd["type"] or "").lower()
                nm = pd.canon(nd["name"])
                if t == "input" and not CONN_REF.match(nd["ref"]):
                    loads.append(f"{nd['ref']}.{nd['name'] or nd['pin']} (an input)")
                elif nd["ref"][0] in "R" and len(oc.get("pins", {})) == 2:
                    a = [n2 for (r2, n2), nn in nl["pin_net"].items() if r2 == nd["ref"] and nn != net]
                    far = nl["pin_net"].get((nd["ref"], a[0])) if a else None
                    for fn in nl["nets"].get(far, []) if far else []:
                        fc = comps.get(fn["ref"]) or {}
                        fnm = pd.canon(fn["name"])
                        if (fn["ref"].startswith(("D", "LED")) and fnm in ("A", "ANODE")) or \
                                (fn["ref"].startswith("Q") and fnm in ("B", "G")) or \
                                ("LED" in (fc.get("part") or "").upper() and fnm in ("A", "ANODE")):
                            loads.append(f"{fn['ref']}.{fn['name']} through {nd['ref']}")
                elif nd["ref"].startswith("Q") and nm in ("B", "G"):
                    loads.append(f"{nd['ref']}.{nd['name']}")
                elif re.match(r"^D(IN|I)$", nm):
                    loads.append(f"{nd['ref']}.{nd['name']} (data in)")
            if loads:
                findings.append({"key": vkey("role", ref, num), "text": f"{ref}.{p['name']} is input-only on "
                                 f"the ESP32 but drives {', '.join(loads)}"})
    return findings, checked


# ---------------------------------------------------------------------------------- numbered buses

_BUS_NET = re.compile(r"^(?:Q?SPI\d?|QSPI|SDRAM|DRAM|RAM|MEM|FMC|FSMC|EMC|LCD|DB|SD|EMMC|FLASH|PSRAM|DATA|ADDR|"
                      r"BUS|SRAM|NOR|NAND|HB|OSPI)?[_-]?(SIO|SD|IO|DQ|DATA|DB|D|ADDR|ADR|A)(\d{1,2})$")
_BUS_PIN = re.compile(r"^(SIO|IO|DQ|DATA|DB|D|ADDR|ADR|A)(\d{1,2})$")
_CLASS = {"SIO": "data", "SD": "data", "IO": "data", "DQ": "data", "DATA": "data", "DB": "data", "D": "data",
          "ADDR": "addr", "ADR": "addr", "A": "addr"}


def _bus_index(name):
    """('data', 3) for 'IO3', '/HOLD-IO3', 'DO(IO1)' -> ('data', 1); None for a pin without a bus index."""
    cn = pd.canon(name).replace("(", "/").replace(")", "")
    got = set()
    for p in re.split(r"[/|,]|-(?=[A-Z])|(?<=[A-Z])-", cn):
        m = _BUS_PIN.match(p)
        if m:
            got.add((_CLASS[m.group(1)], int(m.group(2))))
    return got.pop() if len(got) == 1 else None


def numbered_buses(nl):
    """Data and address lines whose net number is not the pin's number: QSPI_SD2 on a flash's IO3 breaks quad
    mode; SDRAM_D14 on DQ15. Only parts with a real bus (four or more numbered pins of one kind) and nets
    that carry a bus name count."""
    findings, checked = [], 0
    comps = nl["components"]
    for ref, c in sorted(comps.items()):
        if ref.startswith("#") or c.get("dnp") or _is_mcu(c) or CONN_REF.match(ref):
            continue
        idx = {n: _bus_index(p.get("name")) for n, p in c["pins"].items()}
        kinds = {}
        for k in idx.values():
            if k:
                kinds.setdefault(k[0], set()).add(k[1])
        bad = []
        for n, k in sorted(idx.items(), key=lambda x: (len(x[0]), x[0])):
            if not k or len(kinds.get(k[0], ())) < 4:
                continue
            net = nl["pin_net"].get((ref, n)) or ""
            m = _BUS_NET.match(net.split("/")[-1].upper())
            if not m or _CLASS.get(m.group(1)) != k[0]:
                continue
            checked += 1
            want = int(m.group(2))
            if want != k[1] and want in kinds[k[0]]:
                bad.append((n, c["pins"][n].get("name"), net, k, want))
        if not bad:
            continue
        names = {pd.canon(p.get("name")) for p in c["pins"].values()}
        if any(k[0] == "addr" for _, _, _, k, _ in bad) and sum(1 for x in names if re.fullmatch(r"B\d{1,2}", x)) >= 4:
            bad = [b for b in bad if b[3][0] != "addr"]  # A1..A8/B1..B8 of a bus transceiver are ports, not bits
        if len({w - k[1] for _, _, _, k, w in bad}) == 1 and len(bad) >= 2:
            continue  # one offset on every line: a word-addressed memory (CPU A1 on the chip's A0), as designed
        if not bad:
            continue
        sdram = bool({pd.canon(p.get("name")) for p in c["pins"].values()} & {"DQM", "DQML", "DQMH", "LDQM", "UDQM",
                                                                             "RAS", "CAS", "DQS", "LDQS", "UDQS"})
        lane = sdram and all(k[0] == "data" and k[1] // 8 == w // 8 for _, _, _, k, w in bad)
        what = ", ".join(f"{net.split('/')[-1]} on {nm} (pin {n})" for n, nm, net, _, _ in bad[:6])
        if lane:
            findings.append({"key": vkey("bus", ref), "status": WARN, "text": f"{ref} ({c['value']}): {what}; on "
                             "SDRAM a data-bit swap inside one byte lane still works, so this is only a fault if "
                             "it was not meant (the net names and the pins disagree)"})
        else:
            findings.append({"key": vkey("bus", ref), "text": f"{ref} ({c['value']}): {what}: the bus is crossed "
                             "at this part (data or address bit numbers do not match)"})
    return findings, checked


# ---------------------------------------------------------------------------------- ESP boot pins

def _ties(nl, net):
    """What holds a net at power-up: ('gnd'|'rail', via) for each resistor (via=ref) or direct tie
    (via=None) to ground or a supply; plus whether any other part's pin is on it."""
    from .circuit import GND_RE
    ties, others = [], []
    n = (net or "").split("/")[-1]
    if GND_RE.match(n):
        ties.append(("gnd", None))
    elif _rail(net, nl):
        ties.append(("rail", None))
    for nd in nl["nets"].get(net, []):
        oc = nl["components"].get(nd["ref"]) or {}
        if nd["ref"].startswith("R") and len(oc.get("pins", {})) == 2 and not oc.get("dnp"):
            far = [nl["pin_net"].get((nd["ref"], x)) for x in oc["pins"] if x != nd["pin"]]
            f = (far[0] or "") if far else ""
            if GND_RE.match(f.split("/")[-1]):
                ties.append(("gnd", nd["ref"]))
            elif f and _rail(f, nl):
                ties.append(("rail", nd["ref"]))
            else:
                others.append(nd)
        elif not nd["ref"].startswith(("C", "#")):
            others.append(nd)
    return ties, others


def _gpio(name):
    m = re.search(r"(?:^|/)(?:GPIO|IO)(\d{1,2})(?:/|$)", pd.canon(name))
    return int(m.group(1)) if m else None


def esp_pins(nl):
    """ESP8266 and ESP32 module pins whose use stops the module: the internal flash's pins wired to other
    parts, boot straps held the wrong way (ESP8266 GPIO15 not pulled low, GPIO0/GPIO2 held low; ESP32 GPIO12
    pulled high, which sets a 1.8 V flash supply), EN left without a pull-up, and ESP32-S2 GPIO46, which is
    input-only, driving a load."""
    findings, checked = [], 0
    comps = nl["components"]
    for ref, c in sorted(comps.items()):
        v = (c["value"] + " " + c["part"]).upper()
        esp8266 = bool(re.search(r"ESP-?(12|07|03|01)|ESP8266|ESP-WROOM-02", v))
        esp32 = _is_esp32_classic(c) and bool(re.search(r"WROOM|WROVER|SOLO|ESP32-MINI|MODULE", v))
        if not (esp8266 or esp32) or c.get("dnp"):
            continue
        checked += 1
        for num, p in c["pins"].items():
            name = pd.canon(p.get("name"))
            net = nl["pin_net"].get((ref, num))
            if not net:
                continue
            ties, others = _ties(nl, net)
            others = [o for o in others if o["ref"] != ref]
            gpio = _gpio(p.get("name"))
            flash = (esp8266 and re.fullmatch(r"CS0|MISO|MOSI|SCLK|SD[0-3]|CMD|CLK", name)) or \
                (esp32 and re.search(r"(^|/)(SD[0-3]|CMD|CLK)$", name))
            if flash and (others or ties) and not net.upper().startswith("UNCONNECTED"):
                findings.append({"key": vkey("esp", ref, num), "text": f"{ref}.{p['name']} (pin {num}) is the "
                                 f"module's internal SPI flash, but it is wired to "
                                 f"{', '.join(o['ref'] for o in others[:4]) or 'a supply'}: the module stops "
                                 "running from flash"})
                continue
            low = [t for t in ties if t[0] == "gnd"]
            high = [t for t in ties if t[0] == "rail"]
            if esp8266 and gpio == 15 and not low:
                findings.append({"key": vkey("esp", ref, num), "text": f"{ref}.{p['name']} (GPIO15, a boot strap) "
                                 "has no pull-down: it must be low at reset or the module does not boot from flash"})
            elif esp8266 and gpio in (0, 2) and low and not high and not others:
                findings.append({"key": vkey("esp", ref, num), "text": f"{ref}.{p['name']} (GPIO{gpio}, a boot "
                                 "strap) is held low: the module starts in its UART bootloader, not from flash"})
            elif esp32 and gpio == 12 and high and "WROVER" not in v:
                findings.append({"key": vkey("esp", ref, num), "text": f"{ref}.{p['name']} (GPIO12/MTDI, a boot "
                                 f"strap) is pulled high{' by ' + high[0][1] if high[0][1] else ''}: that selects a "
                                 "1.8 V flash supply and the 3.3 V flash of this module does not start"})
            elif esp32 and gpio == 0 and any(t == ("gnd", None) for t in low):
                findings.append({"key": vkey("esp", ref, num), "text": f"{ref}.{p['name']} (GPIO0) is tied to "
                                 "ground: the module always starts in its bootloader"})
            elif name in ("EN", "CHPD", "CH_PD", "CHEN") and not high and not others:
                findings.append({"key": vkey("esp", ref, num), "text": f"{ref}.{p['name']} has no pull-up: the "
                                 "enable pin floats and the module may not start"})
    for ref, c in sorted(comps.items()):  # ESP32-S2: GPIO46 is input-only
        v = (c["value"] + " " + c["part"]).upper()
        if not re.search(r"ESP32-?S2", v):
            continue
        for num, p in c["pins"].items():
            if _gpio(p.get("name")) != 46:
                continue
            net = nl["pin_net"].get((ref, num))
            loads = [nd for nd in nl["nets"].get(net, []) if nd["ref"] != ref and
                     ((nd["type"] or "") == "input" or (nd["ref"].startswith(("D", "LED", "Q"))))]
            if net and loads:
                said = ", ".join(nd["ref"] + "." + (nd["name"] or nd["pin"]) for nd in loads[:3])
                findings.append({"key": vkey("esp", ref, num), "text": f"{ref}.{p['name']} is input-only on the "
                                 f"ESP32-S2 but drives {said}"})
    return findings, checked


# ---------------------------------------------------------------------------------- pins that must be set

def _floating(nl, ref, num):
    net = nl["pin_net"].get((ref, num))
    if not net:
        return True
    if net.lower().startswith("unconnected"):
        return True
    return all(nd["ref"] == ref for nd in nl["nets"].get(net, []))


_REG = re.compile(r"LDO|REG|^LM\d|^AP2|^XC6|^TLV7|^TPS7|^MIC5|^ST1L|^LD39|^NCP1|^RT9|^ME6|^HT7|^AMS|^SPX", re.I)
_XTAL_PAIRS = [("XI", "XO"), ("XIN", "XOUT"), ("XTAL1", "XTAL2"), ("XTALIN", "XTALOUT"), ("OSCI", "OSCO"),
               ("OSCIN", "OSCOUT"), ("XTALI", "XTALO"), ("X1", "X2")]
_INTERNAL_OSC = re.compile(r"CH340[CEKBXN]|CH9102|CP210|FT232R|FT231X|FT230X", re.I)


def must_connect(nl):
    """Pins a part cannot work with left open: a regulator's enable (the output stays off or floats), the
    crystal pins of a chip that has no clock of its own (a CH340T without its 12 MHz crystal never enumerates),
    and a USB-C sink's CC pull-downs, which must be 5.1 kohm for a source to turn VBUS on."""
    findings, checked = [], 0
    comps = nl["components"]
    for ref, c in sorted(comps.items()):
        if ref.startswith("#") or c.get("dnp") or not IC_REF.match(ref):
            continue
        names = {pd.canon(p.get("name")): n for n, p in c["pins"].items()}
        reg = bool(_REG.search(c["value"] + " " + c["part"] + " " + (c.get("lib") or ""))) and \
            bool({pd.gname(x) for x in names} & {"IN"}) and bool({pd.gname(x) for x in names} & {"OUT"})
        if reg:
            for en in ("EN", "ENABLE", "CE", "SHDN", "ON/OFF", "~SHDN", "/SHDN", "EN/UVLO"):
                if en in names:
                    checked += 1
                    if _floating(nl, ref, names[en]):
                        findings.append({"key": vkey("pin", ref, names[en]), "text": f"{ref} ({c['value']}): its "
                                         f"enable pin {en} (pin {names[en]}) is not connected; a regulator with an "
                                         "enable pin needs it driven or tied to its input, or the output stays off"})
                    break
        if not _is_mcu(c) and not _INTERNAL_OSC.search(c["value"] + c["part"]):
            for a, b in _XTAL_PAIRS:
                if a in names and b in names:
                    checked += 1
                    if _floating(nl, ref, names[a]) and _floating(nl, ref, names[b]):
                        findings.append({"key": vkey("pin", ref, "xtal"), "text": f"{ref} ({c['value']}): crystal "
                                         f"pins {a} (pin {names[a]}) and {b} (pin {names[b]}) are both left open, so "
                                         "the chip has no clock (it needs a crystal or a clock on them)"})
                    break
    from .circuit import GND_RE
    from ..netlist import parse_value
    # a supply pin left open while its twin is connected: one of a chip's GND or VDD pins forgotten.
    # On a module the pins are joined inside it, so that is a warning; on a bare chip each one matters
    sup = re.compile(r"^((?:A|D|P)?GND|VSS|VSSA|VDD|VDDA|VCC|VCCA|VDDIO|VBAT|3V3|5V)\d?$")
    for ref, c in sorted(comps.items()):
        if ref.startswith("#") or c.get("dnp") or not IC_REF.match(ref) or ref.upper().startswith("Q"):
            continue
        groups = {}
        for num, p in c["pins"].items():
            nm = pd.canon(p.get("name"))
            if sup.match(nm) and (p.get("type") or "") != "no_connect":
                groups.setdefault(nm, []).append((num, p.get("type") or ""))
        for nm, typed in sorted(groups.items()):
            nums = [n for n, _ in typed]
            if len(nums) < 2:
                continue
            # a power pin (power_in) is the chip's own supply; a passive GND pin (a filter's second ground,
            # a module's extra pin) may be a duplicate the part does not need: a warning
            power = any(t.startswith("power") for _, t in typed)
            checked += 1
            open_ = [n for n in nums if _floating(nl, ref, n)]
            tied = [n for n in nums if n not in open_]
            if open_ and tied:
                module = bool(re.search(r"MODULE|TEENSY|DEVKIT|PICO|ARDUINO|NANO|XIAO|WROOM|WROVER|FEATHER|"
                                        r"BLUEPILL|ESP-?\d\d|_BOARD|BREAKOUT",
                                        " ".join((c["value"], c["part"], c["footprint"], c.get("lib") or "")).upper()))
                item = {"key": vkey("pin", ref, nm), "text": f"{ref} ({c['value']}): {nm} pin"
                        f"{'s' if len(open_) > 1 else ''} {', '.join(open_)} left open while pin {tied[0]} is on "
                        f"{nl['pin_net'].get((ref, tied[0]))}" + (" (a module joins its own pins inside, check "
                                                                    "that this one is)" if module else
                                                                    ": every supply pin of a chip must be connected")}
                if module or not power:
                    item["status"] = WARN
                findings.append(item)
    from . import circuit as cmod
    try:
        fg, n_fg = cmod.floating_gates(cmod.Circuit(nl, {}))
    except Exception:
        fg, n_fg = [], 0
    checked += n_fg
    findings += [{"key": vkey("pin", ref, "gate"), "text": t} for ref, t in fg]
    for ref, c in sorted(comps.items()):  # USB-C receptacle CC pull-downs
        if not CONN_REF.match(ref) or "USB" not in (c["value"] + c["part"]).upper() or c.get("dnp"):
            continue
        for num, p in c["pins"].items():
            if not re.fullmatch(r"CC[12]?", pd.canon(p.get("name"))):
                continue
            net = nl["pin_net"].get((ref, num))
            for nd in nl["nets"].get(net, []) if net else []:
                oc = comps.get(nd["ref"]) or {}
                if not nd["ref"].startswith("R") or len(oc.get("pins", {})) != 2 or oc.get("dnp"):
                    continue
                far = [nl["pin_net"].get((nd["ref"], x)) for x in oc["pins"] if x != nd["pin"]]
                if not far or not far[0] or not GND_RE.match(far[0].split("/")[-1]):
                    continue
                checked += 1
                try:
                    ohms = parse_value(oc["value"])
                except Exception:
                    ohms = None
                if ohms is not None and not 4500 <= ohms <= 5700:
                    findings.append({"key": vkey("pin", ref, num), "text": f"{ref}.{p['name']}: its pull-down "
                                     f"{nd['ref']} is {oc['value']} ({ohms:g} ohm); a USB-C sink needs 5.1 kohm on "
                                     "each CC pin, or a source does not turn VBUS on"})
    return findings, checked


# ---------------------------------------------------------------------------------- ADC inputs

_ANALOG_NET = re.compile(r"(^|[_\-/])(V?BATT?|VBAT|NTC|THERM(ISTOR)?|VBAT_?SENSE|BATT?_?SENSE|VDIV)([_\-]|\d|$)",
                         re.I)


def _divider_mid(nl, net):
    """The net is the midpoint of a resistor divider or an NTC: two resistors meet there, one goes to ground."""
    from .circuit import GND_RE
    gnd = top = 0
    for nd in nl["nets"].get(net, []):
        oc = nl["components"].get(nd["ref"]) or {}
        if nd["ref"].startswith(("R", "TH", "NTC", "RT")) and len(oc.get("pins", {})) == 2:
            far = [nl["pin_net"].get((nd["ref"], x)) for x in oc["pins"] if x != nd["pin"]]
            f = (far[0] or "") if far else ""
            if GND_RE.match(f.split("/")[-1]):
                gnd += 1
            elif f and _rail(f, nl):
                top += 1
    return gnd >= 1 and top >= 1


def adc_inputs(nl, hw):
    """An analog signal (a battery or thermistor divider, a net named BATT, NTC, SENSE...) on a pin that has
    no ADC: on a chip whose library symbol lists ADC inputs on other pins, and the ESP32-C3's ADC2, which
    Espressif's errata rule out for readings."""
    findings, checked = [], 0
    comps = nl["components"]
    from .circuit import net_voltage_from_name
    adc_chips = {r for (r, _), rs in hw.items() if ("adc", "*") in rs}

    def analog(ref, net):
        if not net or net.lower().startswith("unconnected") or net_voltage_from_name(net) is not None \
                or _rail(net, nl):
            return False
        if any(nd["ref"] != ref and IC_REF.match(nd["ref"]) and not nd["ref"].startswith(("D", "LED"))
               for nd in nl["nets"].get(net, [])):
            return False  # another chip drives or reads it: a digital line
        if re.search(r"VBUS|USB", net.upper()):
            return False  # a VBUS divider on a VBUS-sense pin is a digital input
        return bool(_ANALOG_NET.search(net.split("/")[-1])) or _divider_mid(nl, net)
    for (ref, num), rs in sorted(hw.items()):
        if ref not in adc_chips or not _PORT.match(pd.canon(comps[ref]["pins"].get(num, {}).get("name"))):
            continue
        net = nl["pin_net"].get((ref, num))
        if not analog(ref, net):
            continue
        checked += 1
        if ("adc", "*") not in rs:
            findings.append({"key": vkey("adc", ref, num), "text": f"{ref} pin {num} "
                             f"({comps[ref]['pins'][num].get('name')}) reads the analog net {net}, but it has no "
                             "ADC input on this chip (KiCad library symbol)"})
    for ref, c in sorted(comps.items()):
        if not re.search(r"ESP32-?C3", (c["value"] + c["part"]).upper()):
            continue
        for num, p in c["pins"].items():
            if _gpio(p.get("name")) != 5 and "ADC2" not in pd.canon(p.get("name")):
                continue
            net = nl["pin_net"].get((ref, num))
            if analog(ref, net):
                checked += 1
                findings.append({"key": vkey("adc", ref, num), "text": f"{ref}.{p['name']} reads the analog net "
                                 f"{net}, but GPIO5 is the ESP32-C3's ADC2, which Espressif's errata say gives no "
                                 "valid readings (use an ADC1 pin, GPIO0-GPIO4)"})
    return findings, checked


# ---------------------------------------------------------------------------------- relay poles

_POL = re.compile(r"(?:[_-]?(POS|NEG|P|N|PLUS|MINUS|HI|LO|H|L)|[+-])$")


def _pole_contacts(c):
    """{pole: {"COM": pin, "NC": pin, "NO": pin}} from the EN 50005 numbers (11 common, 12 NC, 14 NO) or
    from COMn/NCn/NOn names."""
    poles = {}
    for n, p in c["pins"].items():
        m = re.fullmatch(r"([1-9])([124])", n)
        if m:
            poles.setdefault(m.group(1), {})[{"1": "COM", "2": "NC", "4": "NO"}[m.group(2)]] = n
            continue
        m = re.fullmatch(r"(COM|NC|NO)_?([1-9])", pd.canon(p.get("name")))
        if m:
            poles.setdefault("n" + m.group(2), {})[m.group(1)] = n
    return {k: v for k, v in poles.items() if len(v) == 3}


def relay_poles(nl):
    """Two poles of one relay that switch the two halves of a pair (X_POS on one pole, X_NEG on the other):
    both poles must be wired alike. CH3_IN_NEG on one common and CH3_OUT_POS on the other means one half
    switches the input and the other the output."""
    findings, checked = [], 0
    for ref, c in sorted(nl["components"].items()):
        if not re.match(r"^(K|RL|RLY)\d", ref, re.I) or c.get("dnp"):
            continue
        poles = _pole_contacts(c)
        if len(poles) < 2:
            continue
        wired = {}
        for k, contacts in poles.items():
            nets = {r: (nl["pin_net"].get((ref, n)) or "").split("/")[-1].upper() for r, n in contacts.items()}
            if not all(nets.values()):
                continue
            pol = {r: _POL.search(v) for r, v in nets.items()}
            if not all(pol.values()):
                continue
            wired[k] = {r: (_POL.sub("", v), pol[r].group(0).strip("_-")) for r, v in nets.items()}
        ks = sorted(wired)
        for i, a in enumerate(ks):
            for b in ks[i + 1:]:
                A, B = wired[a], wired[b]
                if {x[0] for x in A.values()} != {x[0] for x in B.values()} or len({x[0] for x in A.values()}) < 3:
                    continue
                if len({x[1] for x in A.values()}) != 1 or len({x[1] for x in B.values()}) != 1 or \
                        next(iter(A.values()))[1] == next(iter(B.values()))[1]:
                    continue  # not one pole per half of a pair
                checked += 1
                diff = [r for r in ("COM", "NC", "NO") if A[r][0] != B[r][0]]
                if diff:
                    def say(P, _k, diff=diff):
                        return ", ".join(f"{r} {P[r][0]}" for r in diff)
                    findings.append({"key": vkey("relay", ref), "text": f"{ref} ({c['value']}): the pole that "
                                     f"switches the {next(iter(A.values()))[1]} half has {say(A, a)}, the "
                                     f"{next(iter(B.values()))[1]} half has {say(B, b)}: the two halves of the pair "
                                     "are wired to different contacts"})
    return findings, checked


# ---------------------------------------------------------------------------------- I2C pull-ups

def _rail(net, nl):
    from .circuit import net_voltage_from_name
    v = net_voltage_from_name(net)
    if v:
        return v > 0
    n = (net or "").split("/")[-1].upper()
    if re.search(r"^(\+|V)?(VCC|VDD|VIO|VDDIO|VBAT|VSYS|VREF|VLOGIC|PWR|VBUS|3V3|5V|1V8)", n):
        return True
    from .circuit import GND_RE
    if GND_RE.match(n):
        return False
    return any((nd.get("type") or "") in ("power_out", "power_in") and
               not GND_RE.match(pd.canon(nd.get("name")) or "")
               and not pd.canon(nd.get("name")).startswith(("V-", "VEE"))
               for nd in nl["nets"].get(net, []))


def i2c_pullups(nl):
    """An I2C line with no resistor to a supply: SDA and SCL are open-drain and never go high without one. A
    line that also leaves the board (connector, module) may be pulled up on the other side: a warning."""
    findings, checked = [], 0
    comps = nl["components"]
    links = _series_links(nl)
    for net, nodes in sorted(nl["nets"].items()):
        named = []
        for nd in nodes:
            oc = comps.get(nd["ref"])
            if not oc or CONN_REF.match(nd["ref"]) or _is_mcu(oc) or not IC_REF.match(nd["ref"]):
                continue
            parts_ = re.split(r"[/|,()]", pd.canon(nd["name"]))
            other = [x for x in parts_ if x and not re.fullmatch(r"(?:I2C\d?|TWI\d?)?(?:SDA|SCL)\d?", x)]
            if any(len(x) >= 3 and re.sub(r"[^A-Z0-9]", "", x)[:4] in re.sub(r"[^A-Z0-9]", "", net.upper())
                   for x in other):
                continue  # the net is named for the pin's other function (CTL0/SDA used as CTL0)
            if len([x for x in parts_ if x]) <= 3 and not _spi_cs(oc) and \
                    any(re.fullmatch(r"(?:I2C\d?|TWI\d?)?(?:SDA|SCL)\d?", x) for x in parts_):
                named.append(nd)
        if not named or net.lower().startswith("unconnected") or re.search(r"SPI|SCK|SCLK|MOSI|MISO|I2S|SDIO",
                                                                            net.split("/")[-1].upper()):
            continue
        if any(_spi_cs(comps[nd["ref"]]) for nd in nodes if nd["ref"] in comps and IC_REF.match(nd["ref"])):
            continue  # a part on the line speaks SPI on these pins
        checked += 1
        pulled = False
        nodes = list(nodes) + [nd for far in sorted(links.get(net, ())) for nd in nl["nets"].get(far, [])]
        for nd in nodes:
            oc = comps.get(nd["ref"]) or {}
            if re.match(r"^(RN|RP|RA|RR|AR)\d", nd["ref"]) or \
                    (nd["ref"].startswith("R") and len(oc.get("pins", {})) > 2):
                pulled = True  # a resistor network
            elif nd["ref"].startswith("R") and len(oc.get("pins", {})) == 2 and not oc.get("dnp"):
                far = [nl["pin_net"].get((nd["ref"], n)) for n in oc["pins"] if n != nd["pin"]]
                if far and far[0] and _rail(far[0], nl):
                    pulled = True
        if pulled:
            continue
        away = sorted({nd["ref"] for nd in nodes if (CONN_REF.match(nd["ref"]) and not nd["ref"].startswith("TP"))
                       or re.match(r"^(A|M|MOD)\d", nd["ref"])
                       or "MODULE" in ((comps.get(nd["ref"]) or {}).get("lib") or "").upper()})
        who = ", ".join(f"{nd['ref']}.{nd['name']}" for nd in named[:3])
        if away:
            findings.append({"key": vkey("pullup", net), "status": WARN, "text": f"I2C line {net} ({who}) has no "
                             f"pull-up resistor on this board; it also goes to {', '.join(away)}, so it is fine only "
                             "if the other side pulls it up"})
        else:
            findings.append({"key": vkey("pullup", net), "text": f"I2C line {net} ({who}) has no pull-up resistor: "
                             "SDA and SCL are open-drain and stay low without one"})
    return findings, checked


# ---------------------------------------------------------------------------------- UART header

_BRIDGE = re.compile(r"CH34[0-9]|CH910|CH9102|CP210|FT23|FT22|FT4232|PL230|MCP2221|CY7C652", re.I)


def ftdi_headers(nl, hw):
    """The 6-pin FTDI serial header (GND, CTS, VCC, TXD, RXD, RTS/DTR): the cable drives pin 4 and listens on
    pin 5, so a board's microcontroller receives on pin 4 and sends on pin 5; a USB-serial bridge on the
    board, which is the cable side, sends on pin 4."""
    findings, checked = [], 0
    comps = nl["components"]
    for ref, c in sorted(comps.items()):
        if not CONN_REF.match(ref) or len(c["pins"]) != 6 or c.get("dnp"):
            continue
        net = {n: nl["pin_net"].get((ref, n)) or "" for n in c["pins"]}
        g, v = net.get("1", ""), net.get("3", "")
        if not re.search(r"GND|VSS", g.upper()) or not re.search(r"VCC|VDD|\+?\d+V\d*|VBUS|5V|3V3|VIN|PWR",
                                                                v.split("/")[-1].upper()):
            continue
        ends = {}
        if not net.get("4") or not net.get("5"):
            continue
        for pin in ("4", "5"):
            for nd in nl["nets"].get(net[pin], []):
                oc = comps.get(nd["ref"])
                if not oc or nd["ref"] == ref or CONN_REF.match(nd["ref"]):
                    continue
                rs = hw.get((nd["ref"], nd["pin"])) or pin_roles(nd["name"], oc)
                u = {r for b, r in rs if b == "uart"}
                if len(u) == 1:
                    ends.setdefault(pin, []).append((nd, u.pop(), bool(_BRIDGE.search(oc["value"] + oc["part"]))))
        if not ends:
            continue
        checked += 1
        wrong = []
        for pin, lst in sorted(ends.items()):
            for nd, role, bridge in lst:
                want = {"4": "TX", "5": "RX"}[pin] if bridge else {"4": "RX", "5": "TX"}[pin]
                if role != want:
                    wrong.append(f"pin {pin} goes to {nd['ref']}.{nd['name']} ({role})")
        if wrong and len(wrong) == sum(len(x) for x in ends.values()):
            findings.append({"key": vkey("ftdi", ref), "text": f"{ref} is laid out as an FTDI serial header (pin 1 "
                             f"GND, pin 3 {net['3'].split('/')[-1]}), where the cable sends on pin 4 and listens on "
                             f"pin 5, but {'; '.join(wrong)}: TX and RX are crossed"})
    return findings, checked


# ---------------------------------------------------------------------------------- LED drivers

def led_drivers(nl):
    """LEDs on a MAX7219/MAX7221 matrix: DIG pins sink the cathodes, SEG pins drive the anodes."""
    findings, checked = [], 0
    comps = nl["components"]
    for ref, c in comps.items():
        if not re.search(r"MAX72(19|21)|AS1100|AS1106|AS1107", (c["value"] + c["part"]).upper()):
            continue
        for num, p in c["pins"].items():
            nm = pd.canon(p.get("name"))
            net = nl["pin_net"].get((ref, num))
            if not net or not re.fullmatch(r"DIG\d|SEG[A-G]|SEGDP|DP", nm):
                continue
            want = "K" if nm.startswith("DIG") else "A"
            for nd in nl["nets"].get(net, []):
                if nd["ref"] == ref or not nd["ref"].upper().startswith(("D", "LED")):
                    continue
                side = pd.canon(nd["name"])
                if side in ("A", "K", "ANODE", "CATHODE"):
                    checked += 1
                    if side[0] != want and not any(f["key"] == vkey("drv", ref, nd["ref"]) for f in findings):
                        findings.append({"key": vkey("drv", ref, nd["ref"]),
                                         "text": f"{nd['ref']}: its {'anode' if side[0] == 'A' else 'cathode'} "
                                         f"is on {ref}.{p['name']}, which "
                                         f"{'sinks cathodes' if want == 'K' else 'drives anodes'} - the LED is "
                                         "reversed"})
    return findings, checked


# ---------------------------------------------------------------------------------- results

def _role_detail(rf):
    """'2 crossed signals, 1 bus pin to confirm': errors and warnings counted apart, so a warning
    about a pull-up on another board is not announced as a crossed signal"""
    hard = sum(1 for f in rf if f.get("status") != WARN)
    soft = len(rf) - hard
    if not rf:
        return "0 crossed signals"
    parts = ([count(hard, "crossed signal")] if hard else []) + \
        ([count(soft, "bus signal") + " to confirm"] if soft else [])
    return ", ".join(parts)


def run(nl, board, label, params, root=None):
    if nl is None:
        return [Result(c, SKIP, f"{label}: no schematic netlist", outcome=NOT_VERIFIABLE)
                for c in ("PART-PINOUT-001", "PART-PKG-001", "CIR-ROLE-001", "CIR-PIN-001")]
    lib = None
    try:
        lib = pd.Library.load(params)
    except Exception:
        lib = None
    res = []
    geo = []
    pf, p_checked, _ = pinout(nl, board, lib, root, params, geo)
    lib_note = "" if lib else " (no KiCad symbol library found: datasheets only)"
    res.append(Result("PART-PINOUT-001", FAIL if any(f.get("status") != WARN for f in pf) else WARN if pf else PASS,
                      f"{label}: {count(len(pf), 'pinout')} against the part's library symbol or datasheet"
                      + lib_note, violations=pf,
                      coverage=coverage("ICs with a reference pinout (library symbol or datasheet)", p_checked)))
    kf, k_checked = package(nl, board, lib)
    kf += geo + via_pads(nl, board) + unmirrored(board)
    k_checked += len(geo)
    res.append(Result("PART-PKG-001", FAIL if any(f.get("status") != WARN for f in kf) else WARN if kf else PASS,
                      f"{label}: {count(len(kf), 'footprint')} against the part's package", violations=kf,
                      coverage=coverage("parts whose package is known (part number or library)", k_checked)))
    lf, l2 = led_drivers(nl)
    rf, r_checked = roles(nl, lib)
    bf, b2 = numbered_buses(nl)
    pf2, p2 = i2c_pullups(nl)
    kf2, k2 = relay_poles(nl)
    ef, e2 = esp_pins(nl)
    af, a2 = adc_inputs(nl, mcu_functions(nl, lib)[0])
    ef += af
    e2 += a2
    bf += pf2 + kf2 + ef
    b2 += p2 + k2 + e2
    ff, f2 = ftdi_headers(nl, mcu_functions(nl, lib)[0])
    cf, c2 = control_names(nl)
    rf += lf + bf + ff + cf
    r_checked += l2 + b2 + f2 + c2
    res.append(Result("CIR-ROLE-001", FAIL if any(f.get("status") != WARN for f in rf) else WARN if rf else PASS,
                      f"{label}: " + _role_detail(rf), violations=rf,
                      coverage=coverage("nets with pins named for a bus role", r_checked)))
    mf, m_checked = must_connect(nl)
    res.append(Result("CIR-PIN-001", FAIL if any(f.get("status") != WARN for f in mf) else WARN if mf else PASS,
                      f"{label}: {count(len(mf), 'pin')} that must be connected or set", violations=mf,
                      coverage=coverage("enable, crystal and USB-C CC pins", m_checked)))
    return res
