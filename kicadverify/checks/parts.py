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
        if big["size"][0] * big["size"][1] < 2.0 * rest[-1]:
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
                    f = partfacts.read(path, pd.mpn(c) or c["value"], c["footprint"], len(pads.get(ref) or ()),
                                       params, run=mode == "all" or (mode == "auto" and not settled))
                    if f:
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
    ("i2c", "SDA", r"(?:I2C\d?|TWI\d?)?SDA\d?|SDIO"), ("i2c", "SCL", r"(?:I2C\d?|TWI\d?)?SCL\d?|SCLK|SCK"),
    ("usb", "D+", r"(?:USB\d?)?(?:D\+|DP|D_P|DPLUS)\d?"), ("usb", "D-", r"(?:USB\d?)?(?:D-|DM|D_N|DN|DMINUS)\d?"),
    ("spi", "MOSI", r"(?:SPI\d?)?(?:MOSI|COPI|SIMO)\d?"), ("spi", "MISO", r"(?:SPI\d?)?(?:MISO|CIPO|SOMI)\d?"),
    ("spi", "SCK", r"(?:SPI\d?)?(?:SCK|SCLK|CLK)"),
    ("uart", "TX", r"(?:U?S?ART\d?|UART\d?)?TXD?\d?"), ("uart", "RX", r"(?:U?S?ART\d?|UART\d?)?RXD?\d?"),
    ("can", "TX", r"(?:FD)?CAN\d?TXD?"), ("can", "RX", r"(?:FD)?CAN\d?RXD?"),
    ("i2s", "SCK", r"(?:SAI\d?|I2S\d?)(?:SCK|CK|BCLK)[A-Z]?|BCLK|BCK|SCLK|SCK"),
    ("i2s", "WS", r"(?:SAI\d?|I2S\d?)(?:FS|WS)[A-Z]?|LRCK|LRCLK|WCLK"),
    ("i2s", "SD", r"(?:SAI\d?|I2S\d?)(?:SD|SDO|SDI|DIN|DOUT|EXTSD)[A-Z]?|SDOUT|SDIN|DACDAT|ADCDAT"),
]
CAN_TRANSCEIVER = {"CANH", "CANL", "LIN"}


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
    parts = [p for p in re.split(r"[/|]", cn.replace("_", "").replace("-I2C", "/I2C")) if p]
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
    if comp is not None and out & {("i2c", "SDA"), ("i2c", "SCL")} and _spi_part(comp):
        # display modules label their SPI clock and data SCL and SDA, and sensors with a CS pin speak
        # both I2C and SPI on the same pins
        out |= {("spi", "*")}
    return out


def _spi_part(comp):
    names = {pd.canon(p.get("name")) for p in comp.get("pins", {}).values()}
    return bool(names & {"CS", "NCS", "/CS", "!CS", "CSN", "DC", "D/C", "RS", "A0", "SS"})


def net_roles(net):
    """Roles a net's name states: '/I2C_SDA' -> SDA, 'USB_D+' -> D+. Only the last token counts, so
    'SDA_PULLUP' or 'TX_LED' say nothing; TX/RX net names are written from either side and say nothing."""
    n = net.split("/")[-1].upper().replace("\u2212", "-")
    toks = [t for t in re.split(r"[_.\s]", n) if t]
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
            if rs:
                out[(ref, num)] = rs
    return out, which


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
    for net, own in sorted(nl["nets"].items()):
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
                if agree:  # both ends are the other signal: only the name is wrong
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

def run(nl, board, label, params, root=None):
    if nl is None:
        return [Result(c, SKIP, f"{label}: no schematic netlist", outcome=NOT_VERIFIABLE)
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
    lf, l2 = led_drivers(nl)
    rf, r_checked = roles(nl, lib)
    rf += lf
    r_checked += l2
    res.append(Result("CIR-ROLE-001", FAIL if any(f.get("status") != WARN for f in rf) else WARN if rf else PASS,
                      f"{label}: {count(len(rf), 'crossed signal')}", violations=rf,
                      coverage=coverage("nets with pins named for a bus role", r_checked)))
    return res
