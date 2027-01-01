"""What each part on a board really is, from sources that do not depend on the board's own author:
KiCad's bundled symbol libraries (pin names and numbers, default footprint, datasheet link) and the
part's datasheet (its pin table and package). Works for any board: parts are found by the symbol's
library id, its MPN or its value, datasheets by the symbol's Datasheet field, the library symbol's
link, a PDF in the project or the LCSC number; everything read is cached across boards."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path

from . import sexp

INDEX_VERSION = 2
UA = {"User-Agent": "Mozilla/5.0 (kicad-verify part data)"}
MPN_FIELDS = ("MPN", "Manufacturer Part Number", "Manufacturer_Part_Number", "Manufacturer Part", "MFR PN", "MFN",
              "Mfr. Part #", "Part Number", "PartNumber", "PN", "Mouser Part Number", "Digikey Part Number")
LCSC_FIELDS = ("LCSC", "LCSC Part", "LCSC Part #", "LCSC#", "JLCPCB Part", "JLC", "LCSC Part Number")


def cache_dir():
    base = os.environ.get("KICAD_VERIFY_CACHE") or (
        Path(os.environ.get("LOCALAPPDATA", Path.home() / ".cache")) / "kicad-verify")
    return Path(base)


# ---------------------------------------------------------------------------------- KiCad library

def symbol_dirs(params=None):
    """KiCad's bundled symbol libraries: the configured path, KiCad's own environment variables, or
    the usual install locations."""
    params = params or {}
    cands = [(params.get("parts") or {}).get("kicad_symbol_dir")]
    cands += [v for k, v in sorted(os.environ.items()) if re.fullmatch(r"KICAD\d*_SYMBOL_DIR", k)]
    cands += ["/usr/share/kicad/symbols", "/usr/local/share/kicad/symbols",
              "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols",
              *[f"C:/Program Files/KiCad/{v}/share/kicad/symbols" for v in ("10.0", "9.0", "8.0")]]
    return [Path(c) for c in cands if c and Path(c).is_dir() and any(Path(c).glob("*.kicad_sym"))]


def _prop(node, name):
    for x in node:
        if isinstance(x, list) and len(x) > 2 and x[0] == "property" and x[1] == name:
            return x[2]
    return ""


def _pins(node, out):
    for x in node:
        if not isinstance(x, list) or not x:
            continue
        if x[0] == "pin":
            name = next((y[1] for y in x if isinstance(y, list) and y and y[0] == "name" and len(y) > 1), "")
            num = next((y[1] for y in x if isinstance(y, list) and y and y[0] == "number" and len(y) > 1), "")
            alts = [y[1] for y in x if isinstance(y, list) and y and y[0] == "alternate" and len(y) > 1]
            if num:
                out[num] = {"name": name, "type": x[1] if len(x) > 1 and isinstance(x[1], str) else ""}
                if alts:
                    out[num]["alt"] = alts
        elif x[0] == "symbol":
            _pins(x, out)
    return out


def _parse_lib(path):
    root = sexp.parse(path.read_text(encoding="utf-8", errors="replace"))
    lib = path.stem
    top = root[0] if root and isinstance(root[0], list) else root
    out = {}
    for s in top:
        if not (isinstance(s, list) and len(s) > 1 and s[0] == "symbol"):
            continue
        name = s[1]
        ext = next((x[1] for x in s if isinstance(x, list) and x and x[0] == "extends"), "")
        fp_filters = _prop(s, "ki_fp_filters").split()
        out[name] = {"lib": lib, "name": name, "extends": ext, "pins": _pins(s, {}),
                     "footprint": _prop(s, "Footprint"), "fp_filters": fp_filters,
                     "datasheet": _prop(s, "Datasheet"), "description": _prop(s, "Description")
                     or _prop(s, "ki_description"), "value": _prop(s, "Value")}
    for e in out.values():  # derived symbols carry their parent's pins
        seen = 0
        while e["extends"] and not e["pins"] and seen < 5:
            base = out.get(e["extends"]) or {}
            e["pins"] = dict(base.get("pins", {}))
            e["footprint"] = e["footprint"] or base.get("footprint", "")
            e["fp_filters"] = e["fp_filters"] or base.get("fp_filters", [])
            seen += 1
    return out


# ordering codes that do not change the part: tape and reel, lead-free, automotive grade, reel size
ORDER_SUFFIX = re.compile(r"(TR|T|R|PBF|TRPBF|G|E3|REEL|REEL7|NOPB|7F|13F|7|13|Q1|TRG|CT|ND|LF|Z|U|UR)")


def norm_part(s):
    return re.sub(r"[^A-Z0-9.+]", "", (s or "").upper())


class Library:
    """Index of KiCad's symbol libraries: lib:name -> pins, default footprint, footprint filters,
    datasheet. Built once per library version (about 30 s) and cached."""

    def __init__(self, entries):
        self.entries = entries
        self.by_key = {}
        for lid, e in entries.items():
            for key in {norm_part(e["name"]), norm_part(e["value"])} - {""}:
                self.by_key.setdefault(key, []).append(lid)

    @classmethod
    def load(cls, params=None):
        dirs = symbol_dirs(params)
        if not dirs:
            return None
        d = dirs[0]
        files = sorted(d.glob("*.kicad_sym"))
        sig = hashlib.sha1(json.dumps([INDEX_VERSION, str(d)] + [(f.name, f.stat().st_size) for f in files])
                           .encode()).hexdigest()[:16]
        cache = cache_dir() / "parts" / f"kicad-lib-{sig}.json"
        if cache.exists():
            try:
                return cls(json.loads(cache.read_text()))
            except Exception:
                pass
        entries = {}
        for f in files:
            try:
                for name, e in _parse_lib(f).items():
                    entries[f"{e['lib']}:{name}"] = e
            except Exception:
                continue
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(entries))
        return cls(entries)

    def family(self, token, npins):
        """Library symbols whose name starts with `token` (an MCU family such as STM32G474) and that have
        `npins` pins: the package variants a custom symbol of that chip may stand for."""
        t = norm_part(token)
        if len(t) < 6:
            return []
        if not hasattr(self, "_names"):
            self._names = sorted((norm_part(e["name"]), lid) for lid, e in self.entries.items())
        import bisect
        i = bisect.bisect_left(self._names, (t, ""))
        out = []
        while i < len(self._names) and self._names[i][0].startswith(t):
            lid = self._names[i][1]
            if abs(len(self.entries[lid]["pins"]) - npins) <= 1:
                out.append(lid)
            i += 1
        return out

    def consensus(self, footprint, pins, hint=""):
        """How KiCad's library numbers parts that have these pin names in this package: every symbol with
        the same pin names (VIN/IN, GND/VSS... counted as one), the same pin count and a footprint or filter
        for the package votes, one vote per base symbol. Symbols whose part number has the same digits as
        `hint` (L78L05_SOT89 for an L7805) are the part's own variants and are used alone when there are any.
        Returns {"pins": {num: name}, "votes", "of", "examples", "variants"} or None."""
        key = pkg_key(footprint, len(pins))
        mine = pin_signature(pins)
        if not key or not mine:
            return None
        if not hasattr(self, "_by_pkg"):
            self._by_pkg = {}
            for lid, e in self.entries.items():
                sig = pin_signature(e["pins"])
                if not sig:
                    continue
                base = e["extends"] or e["name"]
                for f in {e["footprint"], *e["fp_filters"]}:
                    k = pkg_key(f, len(e["pins"]))
                    if k:
                        slot = self._by_pkg.setdefault((k, sig[1]), {}).setdefault((e["lib"], base), [sig[0], []])
                        slot[1].append(lid)
        cands = self._by_pkg.get((key, mine[1]), {})
        if not cands:
            return None
        core = digits(hint)
        own = {}
        if core and len(core) >= 3:
            for b, (m, lids) in cands.items():
                mine_ = [lid for lid in lids if digits(lid) == core]
                if mine_:
                    own[b] = (m, mine_)
        pool = own or cands
        votes = {}
        for m, lids in pool.values():
            votes.setdefault(m, []).append(sorted(lids)[0])
        best, lids = max(votes.items(), key=lambda kv: len(kv[1]))
        known = any(m == mine[0] for m, _ in cands.values())
        top_lib = [b for b, (m, _) in pool.items() if m == best]
        from collections import Counter
        libs = {Counter(b[0] for b in top_lib).most_common(1)[0][0]}
        in_lib = [m for b, (m, _) in pool.items() if b[0] in libs]
        share = sum(1 for m in in_lib if m == best) / max(1, len(in_lib))
        return {"pins": dict(best), "votes": len(lids), "of": len(pool), "known": known, "share": share,
                "examples": sorted(lid.split(":")[-1] for lid in lids)[:3], "variants": bool(own), "package": key}

    def get(self, lib_id):
        return self.entries.get(lib_id)

    def find(self, key):
        """Library symbols named after a part number: exact, or the part number with an ordering suffix
        (tape and reel, temperature, lead-free) after a library name of five characters or more."""
        k = norm_part(key)
        if len(k) < 3:
            return []
        if k in self.by_key:
            return self.by_key[k]
        for n in range(len(k) - 1, max(4, len(k) - 8), -1):
            if k[:n] in self.by_key and ORDER_SUFFIX.fullmatch(k[n:]):
                return self.by_key[k[:n]]
        return []


def mpn(comp):
    f = comp.get("fields") or {}
    for k in MPN_FIELDS:
        for fk, v in f.items():
            if fk.lower() == k.lower() and v.strip() and v.strip() not in ("~", "-"):
                return v.strip()
    return ""


def part_numbers(comp):
    """Every manufacturer part number the symbol carries, field name -> number."""
    f = comp.get("fields") or {}
    out = {}
    for fk, v in f.items():
        if any(fk.lower() == k.lower() for k in MPN_FIELDS) and v.strip() and v.strip() not in ("~", "-"):
            out[fk] = v.strip()
    return out


def lcsc(comp):
    f = comp.get("fields") or {}
    for k in LCSC_FIELDS:
        for fk, v in f.items():
            if fk.lower() == k.lower() and re.fullmatch(r"C\d{3,9}", v.strip()):
                return v.strip()
    return ""


# ---------------------------------------------------------------------------------- datasheets

def _fetch(url, timeout):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read()


def _lcsc_pdf_url(code, timeout):
    """LCSC's product record names the datasheet PDF it hosts for the part."""
    try:
        data = json.loads(_fetch(f"https://wmsc.lcsc.com/ftps/wm/product/detail?productCode={code}", timeout))
        res = data.get("result") or {}
        return res.get("pdfUrl") or ""
    except Exception:
        return ""


def local_pdfs(root):
    """PDFs that ship with the project (datasheets/, docs/, hardware/...): name -> path."""
    out = {}
    if not root:
        return out
    for p in Path(root).rglob("*.pdf"):
        if any(part.startswith(".") for part in p.relative_to(root).parts[:-1]):
            continue
        out.setdefault(norm_part(p.stem), p)
    return out


def find_datasheet(comp, lib_entry, root, params, local=None):
    """Path of the part's datasheet PDF, cached; (path, source) or (None, why)."""
    cfg = (params or {}).get("parts") or {}
    store = cache_dir() / "datasheets"
    keys = [k for k in (mpn(comp), comp.get("value", "")) if len(norm_part(k)) >= 4]
    local = local if local is not None else local_pdfs(root)
    for k in keys:  # a PDF in the project named after the part
        nk = norm_part(k)
        for name, p in local.items():
            if re.search(r"SILK|SCHEMATIC|LAYOUT|GERBER|ASSEMBLY|BOM|PLACEMENT|FAB|DRILL|STACKUP", name):
                continue
            if nk and (name == nk or (len(nk) >= 5 and nk in name)):
                return p, f"project file {p.name}"
    urls = []
    for u in (comp.get("datasheet"), (lib_entry or {}).get("datasheet")):
        u = (u or "").strip()
        if u.lower().startswith("http") and u not in urls:
            urls.append(u)
    code = lcsc(comp)
    for u in urls:
        target = store / (hashlib.sha1(u.encode()).hexdigest()[:20] + ".pdf")
        if target.exists():
            return target, u
    if not cfg.get("fetch", True):
        return None, "datasheet download is off (parts.fetch: false)"
    timeout = float(cfg.get("timeout_s", 20))
    if code:
        lu = _lcsc_pdf_url(code, timeout)
        if lu:
            urls.append(lu)
    why = "no datasheet link, project PDF or LCSC number"
    for u in urls:
        target = store / (hashlib.sha1(u.encode()).hexdigest()[:20] + ".pdf")
        if target.exists():
            return target, u
        try:
            data = _fetch(u, timeout)
        except Exception as e:
            why = f"{u}: {e}"
            continue
        if not data.startswith(b"%PDF"):
            m = re.search(rb'https?://[^"\'<> ]+\.pdf', data)  # a landing page that links the PDF
            if m:
                try:
                    data = _fetch(m.group(0).decode(), timeout)
                except Exception:
                    data = b""
        if data.startswith(b"%PDF"):
            store.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            return target, u
        why = f"{u}: did not return a PDF"
    return None, why


def pdf_text(path):
    """Text of a PDF with its columns kept (pdftotext -layout), cached next to the PDF's hash."""
    path = Path(path)
    h = hashlib.sha1(path.read_bytes()).hexdigest()[:20]
    cache = cache_dir() / "datasheets" / f"{h}-all.txt"
    if cache.exists():
        return cache.read_text(encoding="utf-8", errors="replace")
    text = ""
    if shutil.which("pdftotext"):
        try:
            text = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True,
                                  timeout=120).stdout.decode("utf-8", "replace")
        except Exception:
            text = ""
    if not text.strip():
        try:
            from pypdf import PdfReader
            r = PdfReader(str(path))
            text = "\n\f".join((p.extract_text(extraction_mode="layout") or "") for p in r.pages)
        except Exception:
            text = ""
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(text, encoding="utf-8")
    return text


# ---------------------------------------------------------------------------------- pin names

_SYN = [{"VIN", "IN", "VI", "INPUT"}, {"VOUT", "OUT", "VO", "OUTPUT"}, {"GND", "VSS", "GROUND", "0V", "AGND"},
        {"VCC", "VDD", "V+", "+V", "VS+", "VCC+", "VS"}, {"V-", "-V", "VS-", "VEE", "GND", "VSS"},
        {"-IN", "IN-", "INN", "-INA", "-"}, {"+IN", "IN+", "INP", "+INA", "+"},
        {"EN", "ENABLE", "CE", "SHDN", "ON/OFF", "ONOFF", "EN/UVLO"}, {"ADJ", "FB", "ADJ/FB"},
        {"SDA", "SDI/SDA", "SDA/SDI"}, {"SCL", "SCK/SCL", "SCL/SCK", "SCLK/SCL"},
        # an isolated converter's outputs and an AC-DC module's inputs (HLK-PM01: Vo+ / +Vout)
        {"VOUT+", "+VOUT", "VO+", "+VO", "OUT+", "+OUT", "V+OUT"}, {"VOUT-", "-VOUT", "VO-", "-VO", "OUT-", "-OUT"},
        {"AC/L", "ACL", "AC1", "L", "AC(L)", "LINE"}, {"AC/N", "ACN", "AC2", "N", "AC(N)", "NEUTRAL"}]


def canon(name):
    n = (name or "").upper().replace("\u2212", "-").replace("\u2013", "-").replace("\u00b1", "-")
    n = re.sub(r"~\{([^}]*)\}", r"\1", n)
    n = re.sub(r"[\s_~{}]", "", n)
    return n


def same_pin_name(a, b):
    a, b = canon(a), canon(b)
    if not a or not b:
        return False
    if a == b:
        return True
    for g in _SYN:
        if a in g and b in g:
            return True
    # GND/ADJ in a datasheet names both functions of one pin
    pa, pb = set(re.split(r"[/,]", a)), set(re.split(r"[/,]", b))
    return bool(len(pa | pb) > 2 and pa & pb)


_GROUPS = []
for _g in _SYN:  # synonym sets that share a name (GND is both ground and V-) are one set
    _hit = [x for x in _GROUPS if x & _g]
    for x in _hit:
        _GROUPS.remove(x)
        _g = _g | x
    _GROUPS.append(set(_g))


def gname(name):
    """One name per function: 'VI', 'VIN' and 'IN' all read IN; NC, EP and bare numbers read ''."""
    c = canon(name)
    if IGNORED.match(c) or re.fullmatch(r"\d+", c) or re.fullmatch(r"PIN\d+", c):
        return ""
    for g in _GROUPS:
        if c in g:
            return min(g)
    return c


def pin_signature(pins):
    """({num: function} as a sorted tuple, the sorted multiset of functions) for a symbol whose pins say
    what they are (at least two distinct named functions); None otherwise."""
    m = tuple(sorted((n, gname(p.get("name") if isinstance(p, dict) else p)) for n, p in pins.items()))
    named = {g for _, g in m if g}
    if len(named) < 2:
        return None
    return m, tuple(sorted(g for _, g in m))


def digits(s):
    """The digits of a part name before any package suffix: L7805 and L78L05_SOT89 both give 7805."""
    return re.sub(r"\D", "", (s or "").split(":")[-1].split("_")[0])


IGNORED = re.compile(r"^(NC|N\.C\.|DNC|NU|RSVD|RESERVED|EP|EPAD|PAD|TAB|THERMALPAD|EXPOSEDPAD|~|)$")


def named_pins(pins):
    """{number: name} for pins whose name is unique on the part and says something."""
    names = {}
    for num, p in pins.items():
        n = canon(p.get("name") if isinstance(p, dict) else p)
        if IGNORED.match(n) or re.fullmatch(r"\d+", n):
            continue
        names.setdefault(n, []).append(num)
    return {nums[0]: n for n, nums in names.items() if len(nums) == 1}


def compare_pinouts(user, ref):
    """Swapped or rotated pins between the board's symbol and a reference pinout, both {number: name}.
    Only a closed permutation counts: every name on a mismatched pin sits, in the reference, on another
    mismatched pin. A different naming style, or a part with other pins, is not a finding."""
    agree, wrong = [], []
    for n, u in user.items():
        r = ref.get(n)
        if r is None:
            continue
        (agree if same_pin_name(u, r) else wrong).append(n)
    if not wrong or len(agree) + len(wrong) < 2:
        return []
    moved = []
    for n in wrong:
        u = user[n]
        where = [m for m, r in ref.items() if same_pin_name(u, r)]
        if len(where) != 1 or where[0] not in wrong:
            return []
        moved.append((n, u, where[0]))
    return moved


# ---------------------------------------------------------------------------------- datasheet pin tables

_HEAD = re.compile(r"pin\s*(?:functions?|descriptions?|configurations?|assignments?|definitions?|out|list|"
                   r"name|no\.?)|terminal\s+functions|pinout|pin-out", re.I)
_PKG = re.compile(r"\b(SOT-?\d+(?:-\d)?|SOT-?223|SOIC-?\d*|SOP-?\d*|MSOP-?\d*|TSSOP-?\d*|SSOP-?\d*|QFN-?\d*|"
                  r"DFN-?\d*|WSON-?\d*|SON-?\d*|VSON-?\d*|TO-?\d+[A-Z]?|DIP-?\d*|PDIP-?\d*|SC-?70(?:-\d)?|"
                  r"SC-?\d+|DPAK|D2PAK|LQFP-?\d*|TQFP-?\d*|QFP-?\d*|BGA-?\d*|DBV|DCK|DRV|DGK|DDA|DCQ|DCY|DRL|"
                  r"PW|DGN|DRB|DSG|D)\b")


def pin_tables(text, symbol_names, max_pin):
    """Pinouts read from a datasheet's pin tables and pinout drawings: one {number: name} per table
    (each pin-table heading starts one) and per package column when a table lists several packages
    side by side. Names are the board symbol's own pin names, so a datasheet that calls a pin
    something the symbol does not is simply not read for that pin. Returns [(heading, {num: name})]."""
    lines = text.splitlines()
    starts = [i for i, ln in enumerate(lines) if _HEAD.search(ln)]
    if not starts:
        return []
    names = {canon(n) for n in symbol_names}
    names = {n for n in names if n and not IGNORED.match(n)}
    out = []
    for si, start in enumerate(starts):
        end = min(len(lines), start + 140, starts[si + 1] if si + 1 < len(starts) else len(lines))
        cols = {}
        for ln in lines[start:end]:
            toks = [(m.start(), m.group(0)) for m in re.finditer(r"[^\s,]+", ln)]
            nums = [(p, int(t)) for p, t in toks if re.fullmatch(r"\d{1,3}", t) and 1 <= int(t) <= max_pin]
            found, seen = [], set()
            for p, t in toks:
                c = canon(t.strip("()*:;"))
                if c not in names and "/" in c:  # GND/ADJ names both functions of one pin
                    c = next((x for x in c.split("/") if x in names), c)
                if c in names and c not in seen:
                    found.append((p, c))
                    seen.add(c)
            if not found or not nums:
                continue
            if len(found) == 1:
                if len(nums) > 4:
                    continue  # prose or a table of figures, not a pin row
                for col, (_, n) in enumerate(nums):
                    cols.setdefault(col, {}).setdefault(found[0][1], {}).setdefault(n, 0)
                    cols[col][found[0][1]][n] += 1
            elif len(nums) >= 2:
                # a pinout drawing: each name next to its number
                for p, c in found:
                    near = min(nums, key=lambda x: abs(x[0] - p))
                    if abs(near[0] - p) <= 12:
                        cols.setdefault("d", {}).setdefault(c, {}).setdefault(near[1], 0)
                        cols["d"][c][near[1]] += 1
        for col in cols.values():
            m = {}
            for name, nv in col.items():
                best = max(nv.values())
                top = [n for n, v in nv.items() if v == best]
                if len(top) == 1 and str(top[0]) not in m:
                    m[str(top[0])] = name
            if len(m) >= 2:
                out.append((lines[start].strip()[:80], m))
    return out


def datasheet_verdict(user, maps):
    """Compare the board symbol's pinout {num: name} with the datasheet's readings. Returns
    (heading, [(pin, name, datasheet pin)]) for a swap, or None when the datasheet agrees or was not read
    well enough to say. A swap counts only if no other reading (another table, package column or
    drawing) puts those same pins where the symbol has them."""
    best = None
    for head, m in maps:
        agree = [n for n, u in user.items() if n in m and same_pin_name(u, m[n])]
        moved = compare_pinouts(user, m)
        if moved and (len(agree) >= 1 or len(agree) + len(moved) >= len(user)):
            if best is None or len(agree) + len(moved) > best[0]:
                best = (len(agree) + len(moved), head, moved)
    if not best:
        return None
    pins = [n for n, _, _ in best[2]]
    for _, m in maps:
        if all(n in m and same_pin_name(user[n], m[n]) for n in pins):
            return None
    return best[1], best[2]


# ---------------------------------------------------------------------------------- packages

_SIZE = {"0201": "0201", "0402": "0402", "0603": "0603", "0805": "0805", "1206": "1206", "1210": "1210",
         "1812": "1812", "2010": "2010", "2512": "2512"}
# passive part numbers whose size is coded in the number (imperial)
_PASSIVE_SIZE = [
    (r"^RC(0201|0402|0603|0805|1206|1210|2010|2512)", None),            # Yageo RC
    (r"^AC(0201|0402|0603|0805|1206)", None),                           # Yageo AC
    (r"^CC(0201|0402|0603|0805|1206|1210)", None),                      # Yageo CC
    (r"^ERJ-?(1G|2G|3E|6E|8E|14|12|1T)", {"1G": "0201", "2G": "0402", "3E": "0603", "6E": "0805",
                                          "8E": "1206", "14": "1210", "12": "1812", "1T": "2512"}),  # Panasonic
    (r"^CL(03|05|10|21|31|32)", {"03": "0201", "05": "0402", "10": "0603", "21": "0805", "31": "1206",
                                 "32": "1210"}),                         # Samsung
    (r"^GR[MJT](03|15|18|21|31|32)", {"03": "0201", "15": "0402", "18": "0603", "21": "0805",
                                      "31": "1206", "32": "1210"}),      # Murata
    (r"^(0201|0402|0603|0805|1206|1210|2512)W[A-Z]", None),              # Uniroyal 0402WGF...
    (r"^C(0402|0603|0805|1206|1210)C", None),                            # KEMET C0603C...
    (r"^C(1005|1608|2012|3216|3225)[A-Z]", {"1005": "0402", "1608": "0603", "2012": "0805",
                                            "3216": "1206", "3225": "1210"}),  # TDK C1608...
    (r"^(?:CRCW|RMCF|RNCP|ERA-?)(0201|0402|0603|0805|1206|1210|2512)", None),
]


def passive_size(part):
    p = norm_part(part).replace(".", "")
    for rx, table in _PASSIVE_SIZE:
        m = re.match(rx, p)
        if m:
            g = m.group(1)
            return table.get(g) if table else g
    return None


def footprint_size(fp):
    """Imperial size of a chip footprint: R_0603_1608Metric -> 0603."""
    m = re.search(r"(?:^|[_:])(?:R|C|L|D|LED|Fuse|FB)?_?(0201|0402|0603|0805|1206|1210|1812|2010|2512)"
                  r"(?:_\d{4}Metric|\b|_)", fp)
    return m.group(1) if m else None


_PKG_BASE = [(r"SOT-?223", "SOT-223"), (r"SOT-?23(?!\d)|SOT95P", "SOT-23"),
              (r"SOT-?323|SC-?70|SOT65P2", "SOT-323"), (r"SOT-?89", "SOT-89"), (r"SOT-?363|SC-?88", "SOT-363"),
              (r"SOT-?143", "SOT-143"), (r"SOT-?523|SC-?89", "SOT-523"), (r"SOT-?416|SC-?75", "SOT-416"),
              (r"SOT-?563", "SOT-563"), (r"TO-?92", "TO-92"), (r"TO-?220", "TO-220"), (r"TO-?247", "TO-247"),
              (r"TO-?252|DPAK", "TO-252"), (r"TO-?263|D2PAK", "TO-263"), (r"H?TSSOP|SOP65P", "TSSOP"),
              (r"MSOP|VSSOP|SOP50P", "MSOP"), (r"SSOP", "SSOP"), (r"SOIC|(?<![A-Z])SOP|(?<![A-Z])SO-?\d", "SOIC"),
              (r"(?<![A-Z])P?DIP|DIL", "DIP"), (r"QFN", "QFN"), (r"DFN|WSON|(?<![A-Z])SON", "DFN"),
              (r"QFP", "QFP"), (r"SOD-?(\d+)", "SOD"), (r"(?<![A-Z])SM[ABC](?![A-Z])", "SMx")]
POWER_PKG = {"TO-220", "TO-247", "TO-252", "TO-263"}
SMALL_PKG = {"TO-92", "SOT-23", "SOT-323", "SOT-523", "SOT-416", "SOD"}


def pkg_base(fp):
    """The package a footprint name or footprint filter describes, without its pin count: SOT-23 for
    'Package_TO_SOT_SMD:SOT-23', 'SOT?23*', 'SOT95P237X111-3N' or 'SOT-23-3_L2.9-W1.3'."""
    s = (fp or "").split(":")[-1].upper().replace("_", "-").replace("?", "-").replace("*", " ")
    for rx, base in _PKG_BASE:
        m = re.search(rx, s)
        if m:
            return f"SOD-{m.group(1)}" if base == "SOD" else base
    return None


def pkg_key(fp, npins):
    b = pkg_base(fp)
    return f"{b}/{npins}" if b and npins else None


def package_family(fp):
    """Package name in a footprint or datasheet string, normalized: SOT-223, SOT-23-5, SOIC-8, TO-252..."""
    s = fp.split(":")[-1].upper().replace("_", "-")
    for rx, fam in [(r"SOT-?223", "SOT-223"), (r"SOT-?23-?(\d)", None), (r"SOT-?23\b|SOT-?23-", "SOT-23"),
                    (r"SOT-?89", "SOT-89"), (r"SOT-?343|SC-?70-?4", "SOT-343"), (r"SC-?70-?(\d)", None),
                    (r"TO-?252|DPAK", "TO-252"), (r"TO-?263|D2PAK", "TO-263"), (r"TO-?220", "TO-220"),
                    (r"TO-?92", "TO-92"), (r"SOD-?(\d+)", None), (r"SMA\b|DO-?214AC", "SMA"),
                    (r"SMB\b|DO-?214AA", "SMB"), (r"SMC\b|DO-?214AB", "SMC")]:
        m = re.search(rx, s)
        if m:
            if fam:
                return fam
            g = m.group(1)
            base = m.group(0).split(g)[0].rstrip("-")
            return f"{base.replace('SOT23', 'SOT-23').replace('SC70', 'SC-70')}-{g}".replace("--", "-")
    m = re.search(r"\b(SOIC|SOP|MSOP|TSSOP|SSOP|QFN|DFN|LQFP|TQFP|DIP)-?(\d+)", s)
    if m:
        fam = {"SOP": "SOIC"}.get(m.group(1), m.group(1))
        q = re.search(r"(\d+(?:\.\d+)?)X(\d+(?:\.\d+)?)MM", s)
        dims = f"_{float(q.group(1)):g}x{float(q.group(2)):g}" if q and fam in ("QFN", "DFN") else ""
        return f"{fam}-{m.group(2)}{dims}"
    return None


def same_package(a, b):
    """Two package names that describe the same land pattern (SOT-23 and SOT-23-3 are one)."""
    if not a or not b:
        return True
    a, b = a.replace("SOT-23-3", "SOT-23"), b.replace("SOT-23-3", "SOT-23")
    if a == b:
        return True
    # a QFN without dimensions matches one with them
    if a.split("_")[0] == b.split("_")[0] and ("_" not in a or "_" not in b):
        return True
    return False
