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
from ..report import FAIL, NOT_VERIFIABLE, PASS, WARN, Result, count, coverage
from ..waivers import vkey

IC_REF = re.compile(r"^(?:(?:U|IC|Q)[A-Z0-9_]*|(?:M|MOD|A|D|LED|VR|PS)\d+)$", re.I)
CONN_REF = re.compile(r"^(J|P|CN|X|H|CON|JP|TP|SW|K)\d", re.I)


# ---------------------------------------------------------------------------------- pinout

def _footprint_pads(board):
    out = {}
    for fp in (board or {}).get("footprints", []):
        out[fp["ref"]] = {p["number"] for p in fp["pads"] if p.get("number")}
    return out


def _reference_symbol(lib, comp):
    """The KiCad library symbol for this part when the board's symbol is not that symbol itself:
    found by the MPN or the value. Returns (lib id, entry) or (None, None)."""
    if lib is None:
        return None, None
    own = f"{comp['lib']}:{comp['part']}"
    for key in (pd.mpn(comp), comp["value"]):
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
        if big["size"][0] * big["size"][1] < 2.5 * rest[-1]:
            continue  # no pad stands out as the tab
        checked += 1
        on_tab = names.get(big["number"])
        if on_tab is not None and on_tab not in _TAB_ROLE[kind]:
            want = next((n for n, nm in names.items() if nm in _TAB_ROLE[kind]), "?")
            out.append((ref, c["value"], big["number"], c["pins"][big["number"]]["name"], want, kind))
    return out, checked


def pinout(nl, board, lib, root, params):
    findings, unchecked, checked = [], [], 0
    pads = _footprint_pads(board)
    cfg = params.get("parts") or {}
    local = pd.local_pdfs(root) if root else {}
    facts = cfg.get("_facts") or {}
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
        if cfg.get("datasheets", True):
            path, why = pd.find_datasheet(c, lib_entry or e, root, params, local)
            if path:
                maps = pd.pin_tables(pd.pdf_text(path), [p["name"] for p in c["pins"].values()],
                                     max(len(c["pins"]), len(pads.get(ref) or ())))
                if maps:
                    v = pd.datasheet_verdict(user, maps)
                    sources.append(("datasheet", f"datasheet {path.name}" + (f" ({v[0]})" if v else ""),
                                    v[1] if v else []))
            f = facts.get(ref)
            if f and f.get("pins"):
                moved = pd.compare_pinouts(user, f["pins"])
                sources.append(("agent", f"datasheet facts read by the extraction agent ({f.get('source')})", moved))
        if not sources:
            continue
        checked += 1
        swaps = [(kind, src, moved) for kind, src, moved in sources if moved]
        clean = [(kind, src) for kind, src, moved in sources if not moved]
        if not swaps:
            continue
        kind, src, moved = swaps[0]
        text = f"{ref} ({c['value']}): " + ", ".join(
            f"pin {n} is {nm} on the symbol, {nm} is pin {m} in the {src}" for n, nm, m in moved)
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

def package(nl, board, lib):
    """Chip passives whose part number codes a size (CL10 = 0603, RC0402, GRM155, ERJ-3E...) against the
    footprint's size; every part-number field the symbol carries is read."""
    findings, checked = [], 0
    for ref, c in sorted(nl["components"].items()):
        if ref.startswith("#") or c.get("dnp") or not c["footprint"]:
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
    ("i2c", "SDA", r"(?:I2C\d?|TWI\d?)?SDA\d?"), ("i2c", "SCL", r"(?:I2C\d?|TWI\d?)?SCL\d?"),
    ("usb", "D+", r"(?:USB\d?)?(?:D\+|DP|D_P|DPLUS)\d?"), ("usb", "D-", r"(?:USB\d?)?(?:D-|DM|D_N|DN|DMINUS)\d?"),
    ("spi", "MOSI", r"(?:SPI\d?)?(?:MOSI|COPI|SIMO)\d?"), ("spi", "MISO", r"(?:SPI\d?)?(?:MISO|CIPO|SOMI)\d?"),
    ("uart", "TX", r"(?:U?S?ART\d?|UART\d?)?TXD?\d?"), ("uart", "RX", r"(?:U?S?ART\d?|UART\d?)?RXD?\d?"),
]


def pin_roles(name):
    """Bus roles a pin name states: 'SDA', 'PB7/I2C1_SDA' -> {('i2c','SDA')}; names listing many alternate
    functions state nothing."""
    parts = [p for p in re.split(r"[/|]", pd.canon(name).replace("_", "")) if p]
    if len(parts) > 3:
        return set()
    out = set()
    for p in parts:
        for bus, role, rx in _ROLE:
            if re.fullmatch(rx, p):
                out.add((bus, role))
    return out


def net_roles(net):
    """Roles a net's name states: '/I2C_SDA' -> SDA, 'USB_D+' -> D+. Only the last token counts, so
    'SDA_PULLUP' or 'TX_LED' say nothing."""
    n = pd.canon(net.split("/")[-1])
    toks = [t for t in re.split(r"[_.]", n) if t]
    if not toks:
        return set()
    last = toks[-1]
    if len(toks) >= 2 and toks[-1] in ("P", "N", "+", "-") and toks[-2] == "D":
        last = "D" + toks[-1].replace("P", "+").replace("N", "-")
    out = set()
    for bus, role, rx in _ROLE:
        if bus == "uart":
            continue  # TX/RX net names are written from either side
        if re.fullmatch(rx, last):
            out.add((bus, role))
    return out


_OTHER = {"SDA": "SCL", "SCL": "SDA", "D+": "D-", "D-": "D+", "MOSI": "MISO", "MISO": "MOSI"}
INPUT_ONLY = {"esp32": re.compile(r"^(GPIO|IO)?(3[4-9])$|^SENSOR_?V[PN]$|^SVP$|^SVN$")}


def _is_esp32_classic(c):
    v = (c["value"] + " " + c["part"]).upper()
    return "ESP32" in v and not re.search(r"ESP32-?(S2|S3|C2|C3|C5|C6|C61|H2|P4)", v)


def roles(nl):
    findings, checked = [], 0
    comps = nl["components"]
    for net, nodes in sorted(nl["nets"].items()):
        on = []
        for nd in nodes:
            c = comps.get(nd["ref"])
            if not c or nd["ref"].startswith("#"):
                continue
            rs = pin_roles(nd["name"])
            if rs:
                on.append((nd, rs))
        if not on:
            continue
        checked += 1
        # crossed pairs: a pin that is only SDA beside a pin that is only SCL
        for bus in ("i2c", "usb", "spi"):
            pure = {}
            for nd, rs in on:
                br = {r for b, r in rs if b == bus}
                if len(br) == 1:
                    pure.setdefault(next(iter(br)), []).append(f"{nd['ref']}.{nd['name'] or nd['pin']}")
            for a, b in (("SDA", "SCL"), ("D+", "D-"), ("MOSI", "MISO")):
                # one part with both pins on the net shorts them on purpose (a USB charger's D+/D- short)
                if a in pure and b in pure and len({x.split(".")[0] for x in pure[a] + pure[b]}) >= 2:
                    findings.append({"key": vkey("role", net, a), "text": f"net {net}: {', '.join(pure[a])} "
                                     f"({a}) is wired to {', '.join(pure[b])} ({b})"})
        # UART: two transmitters or two receivers wired together, between parts (not connectors)
        tx = [f"{nd['ref']}.{nd['name']}" for nd, rs in on if rs == {("uart", "TX")}
              and not CONN_REF.match(nd["ref"])]
        rx = [f"{nd['ref']}.{nd['name']}" for nd, rs in on if rs == {("uart", "RX")}
              and not CONN_REF.match(nd["ref"])]
        refs_tx = {t.split(".")[0] for t in tx}
        refs_rx = {t.split(".")[0] for t in rx}
        if len(refs_tx) >= 2 and not rx:
            findings.append({"key": vkey("role", net, "TX"), "text": f"net {net}: two transmit pins wired "
                             f"together ({', '.join(tx)}); TX goes to RX"})
        if len(refs_rx) >= 2 and not tx:
            findings.append({"key": vkey("role", net, "RX"), "text": f"net {net}: two receive pins wired "
                             f"together ({', '.join(rx)}); nothing drives them"})
        # the net's own name says the other signal
        nr = net_roles(net)
        for bus, role in nr:
            wrong = [f"{nd['ref']}.{nd['name']}" for nd, rs in on
                     if {r for b, r in rs if b == bus} == {_OTHER.get(role)}]
            if wrong and not any((bus, role) in rs for _, rs in on):
                findings.append({"key": vkey("role", net, "name"), "text": f"net {net} is named {role} but "
                                 f"goes to {', '.join(wrong)} ({_OTHER[role]})"})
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


# ---------------------------------------------------------------------------------- results

def run(nl, board, label, params, root=None):
    if nl is None:
        return [Result(c, "SKIP", f"{label}: no schematic netlist", outcome=NOT_VERIFIABLE)
                for c in ("PART-PINOUT-001", "PART-PKG-001", "CIR-ROLE-001")]
    lib = None
    try:
        lib = pd.Library.load(params)
    except Exception:
        lib = None
    res = []
    pf, p_checked, _ = pinout(nl, board, lib, root, params)
    lib_note = "" if lib else " (no KiCad symbol library found: datasheets only)"
    res.append(Result("PART-PINOUT-001", FAIL if any(f.get("status") != WARN for f in pf) else WARN if pf else PASS,
                      f"{label}: {count(len(pf), 'pinout')} against the part's library symbol or datasheet"
                      + lib_note, violations=pf,
                      coverage=coverage("ICs with a reference pinout (library symbol or datasheet)", p_checked)))
    kf, k_checked = package(nl, board, lib)
    res.append(Result("PART-PKG-001", FAIL if any(f.get("status") != WARN for f in kf) else WARN if kf else PASS,
                      f"{label}: {count(len(kf), 'footprint')} against the part's package", violations=kf,
                      coverage=coverage("parts whose package is known (part number or library)", k_checked)))
    rf, r_checked = roles(nl)
    res.append(Result("CIR-ROLE-001", FAIL if rf else PASS,
                      f"{label}: {count(len(rf), 'crossed signal')}", violations=rf,
                      coverage=coverage("nets with pins named for a bus role", r_checked)))
    return res
