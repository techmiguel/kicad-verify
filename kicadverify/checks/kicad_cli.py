"""ERC and DRC through kicad-cli (flags verified with --help on KiCad 10.0.5)."""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .. import config
from ..report import FAIL, NOT_VERIFIABLE, PASS, WARN, Result, count, not_verifiable
from ..waivers import vkey
from . import verify

PARITY_TYPES = {
    "missing_footprint", "extra_footprint", "net_conflict", "footprint_symbol_mismatch",
    "duplicate_footprints", "footprint_filters_mismatch", "schematic_parity",
}


# findings about the machine's library tables or the drawing, not about the design that is built: a
# library not installed where the check runs (a git submodule not cloned, a project library missing
# from the CI's tables), the embedded copy of a symbol or footprint differing from the installed
# library version, a wire end off the connection grid (connectivity itself is checked by the other
# ERC types). Reported under PCB-HYGIENE-001, which does not gate
HYGIENE_TYPES = {"lib_symbol_issues", "lib_symbol_mismatch", "footprint_link_issues", "lib_footprint_issues",
                 "lib_footprint_mismatch", "endpoint_off_grid"}


def _hygiene(raw, label, source, evidence):
    vs = [_violation(v, f"hyg:{label}") for v in raw]
    return Result("PCB-HYGIENE-001", WARN if vs else PASS,
                  f"{label}: {count(len(vs), source + ' library/drawing finding')}", violations=vs, evidence=evidence)


# placement conflicts that do not exist on the assembled board when one of the footprints is DNP:
# an alternative part laid over another (a regulator footprint over a buck converter, two connector
# options). Drilled-hole conflicts stay errors: the holes are drilled whether the part is fitted or not
DNP_PLACEMENT_TYPES = {"courtyards_overlap", "pth_inside_courtyard", "npth_inside_courtyard"}
REF_RE = re.compile(r"(?:Footprint|of) ([^\s;()\[\]]+)")


def _dnp_downgrade(v, dnp):
    """A DNP-alternative placement conflict becomes a warning that names the DNP footprints."""
    if v.get("type") not in DNP_PLACEMENT_TYPES or v.get("severity") != "error" or not dnp:
        return v
    refs = sorted({m for i in v.get("items", []) for m in REF_RE.findall(i.get("description", ""))} & set(dnp))
    if not refs:
        return v
    return {**v, "severity": "warning", "description": f"{v.get('description')} [DNP: {', '.join(refs)}]"}


def _run(args, timeout=900):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def _items_text(v):
    items = v.get("items", [])
    return "; ".join(i.get("description", "") for i in items)


def _violation(v, label):
    text = f"[{v.get('severity')}] {v.get('type')}: {v.get('description')} ({_items_text(v)})"
    out = {"key": vkey(label, v.get("type"), _items_text(v)), "text": text}
    if v.get("severity") != "error":
        # the engine's own warning stays a warning inside a failing ERC or DRC: an unconnected
        # wire end beside a real error is not itself a blocker
        out["status"] = WARN
    return out


# pin types that can carry a supply onto a net without being a power output: a connector or a
# ferrite (passive), a bidirectional or output pin of a module. A net holding one of these is fed;
# ERC's power_pin_not_driven there only asks for a PWR_FLAG
SOURCE_PIN_TYPES = {"passive", "power_out", "output", "bidirectional", "tri_state", "open_collector",
                    "open_emitter", "unspecified"}
PIN_ITEM_RE = re.compile(r"Symbol (\S+) (?:Hidden )?[Pp]in (\S+) \[([^,\]]*)")


ITEM_PIN_RE = re.compile(r"Symbol (\S+) (?:Hidden )?[Pp]in (\S+) \[([^,\]]*), ([^,\]]*)")


# a module's ground pins drawn as power outputs (a Pico's GND and AGND): one symbol's grounds tied together
GROUND_PIN_RE = re.compile(r"(A|D|P|S)?GND\d*|VSS[AD]?|EP|PAD|GROUND", re.I)


def _erc_hygiene_reason(v, nl):
    """Why an ERC error is drawing hygiene rather than a circuit error, or None:
    - pin_to_pin between two power outputs that are the same pin name of one symbol (a part drawn
      with every GND pin as a power output: sergei's U2, werkzeug's PMOD1) or two PWR_FLAGs;
    - pin_not_driven on an input pin that is alone on its net: the same pin ERC already reports as
      pin_not_connected, counted twice."""
    pins = [m.groups() for m in (ITEM_PIN_RE.search(i.get("description", "")) for i in v.get("items", [])) if m]
    if v.get("type") == "pin_to_pin" and len(pins) == 2:
        (r1, _p1, n1, t1), (r2, _p2, n2, t2) = pins
        same_pin = r1 == r2 and (n1 == n2 or (GROUND_PIN_RE.fullmatch(n1) and GROUND_PIN_RE.fullmatch(n2)))
        if t1 == t2 == "Power output" and (same_pin or r1.startswith("#FLG") or r2.startswith("#FLG")):
            return ("two power outputs of one rail drawn as such (one symbol's repeated pins, or a PWR_FLAG "
                    "on a rail something already drives)")
    if v.get("type") == "pin_not_driven" and nl and len(pins) == 1:
        ref, pin = pins[0][0], pins[0][1]
        net = nl["pin_net"].get((ref, pin))
        if net is not None and len(nl["nets"].get(net) or []) <= 1:
            return "the pin is alone on its net: the unconnected pin ERC also reports as pin_not_connected"
        # an MCU GPIO drawn as an unspecified or bidirectional pin drives the net (openfc-lite's
        # regulator enable on GPIO11): ERC counts only output-typed pins as drivers. A passive pin
        # alone (a capacitor) is not a driver, so an input held only by a capacitor stays an error
        for node in nl["nets"].get(net) or []:
            t = (node.get("type") or "").split("+")[0]
            if (node.get("ref"), node.get("pin")) != (ref, pin) and t in DRIVER_PIN_TYPES:
                return (f"the net is driven by {node['ref']} pin {node['pin']} ({t}), a pin type ERC "
                        "does not count as a driver")
    return None


DRIVER_PIN_TYPES = {"output", "bidirectional", "tri_state", "open_collector", "open_emitter", "unspecified",
                    "power_out"}


def _orphan_power_symbol(v, nl, pwr):
    """For a power_pin_not_driven on a power symbol: True when the symbol's net reaches no
    component pin at all (the netlist holds no such net), a leftover symbol that feeds nothing."""
    if not nl or not pwr:
        return False
    names = []
    for it in v.get("items", []):
        m = PIN_ITEM_RE.search(it.get("description", ""))
        if not m or not m.group(1).startswith("#") or not pwr.get(m.group(1)):
            return False
        names.append(pwr[m.group(1)])
    return bool(names) and not any(n in nl["nets"] or "/" + n in nl["nets"] for n in names)


HIER_LABEL_RE = re.compile(r"[Hh]ierarchical [Ll]abel '?([^'\s]+)'?")


def _label_twinned(sch, v, cache):
    """For a hier_label_mismatch on a hierarchical label: True when the label's name appears on
    two or more hierarchical labels of one sheet file and on no sheet pin anywhere. The labels
    join each other inside that sheet (azukar-fpga's 100MHz_CLK, from the oscillator to the FPGA
    on one sheet): the missing parent pin exports nothing anyone wires."""
    items = v.get("items", [])
    m = len(items) == 1 and HIER_LABEL_RE.search(items[0].get("description", ""))
    if not m:
        return False
    name = m.group(1)
    if "files" not in cache:
        cache["files"] = {}
        for f in sorted(Path(sch).parent.glob("*.kicad_sch")):
            try:
                cache["files"][f] = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
    q = re.escape(name)
    if any(re.search(r'\(pin "' + q + r'"', text) for text in cache["files"].values()):
        return False
    return any(len(re.findall(r'\(hierarchical_label "' + q + r'"', text)) >= 2 for text in cache["files"].values())


def power_symbol_nets(sch):
    """{#PWR reference: net} for the power symbols of a schematic and its sub-sheets. A power
    symbol is left out of the netlist, and KiCad 10 names no pin in its ERC item ('Symbol #PWR02
    Pin 1 [Power input, Line]'): the global net it puts on the wire is its Value."""
    out = {}
    for f in sorted(Path(sch).parent.glob("*.kicad_sch")):
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in re.finditer(r'\(lib_id "power:[^"]*"\).*?\(property "Reference" "([^"]+)".*?'
                             r'\(property "Value" "([^"]*)"', text, re.S):
            out.setdefault(m.group(1), m.group(2))
    return out


def _power_source(v, nl, pwr=None):
    """For a power_pin_not_driven: the pin that can feed the net ('J1 pin 1 (passive)'), or None
    when every pin on it is a power input (a rail nothing feeds: a mistyped label, a missing
    regulator) or the net cannot be resolved."""
    if not nl:
        return None
    for it in v.get("items", []):
        m = PIN_ITEM_RE.search(it.get("description", ""))
        if not m:
            continue
        ref, pin, pin_name = m.group(1), m.group(2), m.group(3).strip()
        net = nl["pin_net"].get((ref, pin))
        if net is None and pin_name in nl["nets"]:
            net = pin_name  # a power symbol (#PWR) is not in the netlist: its net is its name
        if net is None and ref.startswith("#") and (pwr or {}).get(ref):
            name = pwr[ref]
            net = name if name in nl["nets"] else next((n for n in nl["nets"] if n.lstrip("/") == name), None)
        for node in nl["nets"].get(net) or []:
            t = (node.get("type") or "").split("+")[0]
            if t in SOURCE_PIN_TYPES and not str(node.get("ref", "")).startswith("#"):
                return f"{node['ref']} pin {node['pin']} ({t})"
    return None


def _status(vs_raw):
    sev = {v.get("severity") for v in vs_raw}
    if "error" in sev:
        return FAIL
    if sev:
        return WARN
    return PASS


def _keep(src, evidence_dir, name):
    """Copies a raw tool report next to the verification report: it is the evidence."""
    if not evidence_dir:
        return None
    dst = Path(evidence_dir) / name
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, dst)
    return dst


def _tool_failed(cid, label, what):
    return Result(cid, WARN, f"{label}: {what}", outcome=NOT_VERIFIABLE)


SHEET_PIN_RE = re.compile(r"[Ss]heet [Pp]in '?([^'\s]+)'?")


def _sheet_pin_name(v):
    """The sheet pin a violation names, when its only item is a sheet pin."""
    items = v.get("items", [])
    m = len(items) == 1 and SHEET_PIN_RE.search(items[0].get("description", ""))
    return m.group(1) if m else None


def _sheet_pin_wired(sch, violation, cache):
    """A hier_label_mismatch only breaks the circuit when the parent side of the sheet pin is
    wired: a pin nobody connects is a leftover label (ERC hygiene), a wired pin whose label
    vanished is a real connection error."""
    name, pos = None, None
    for it in violation.get("items", []):
        # KiCad 10.0.9 quotes the name ("Hierarchical Sheet Pin '+3V0_AREF'"); earlier releases did not
        m = SHEET_PIN_RE.search(it.get("description", ""))
        if m and it.get("pos"):
            name, pos = m.group(1), it["pos"]
            break
    if not name or not pos:
        return True  # cannot check: keep the engine's word
    key = (name, round(pos["x"], 4), round(pos["y"], 4))
    if key not in cache:
        cache[key] = verify.sheet_pin_wired(Path(sch), name, pos["x"], pos["y"])
    return cache[key]


def erc(sch, label, evidence_dir=None, params=None, nl=None):
    cid = "PCB-ERC-001"
    if not Path(sch).exists():
        return [not_verifiable(cid, f"{label}: no schematic")]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        out = Path(td) / "erc.json"
        try:
            _run([config.KICAD_CLI, "sch", "erc", "--format", "json", "--severity-all",
                  "-o", str(out), str(sch)])
        except Exception as e:
            return [_tool_failed(cid, label, f"kicad-cli ERC did not run: {e}")]
        if not out.exists():
            return [_tool_failed(cid, label, "ERC produced no report")]
        data = json.loads(out.read_text(encoding="utf-8"))
        kept = _keep(out, evidence_dir, f"{label}.erc.json")
    allv = [v for s in data.get("sheets", []) for v in s.get("violations", [])]
    extra_hyg = {str(t) for t in (params or {}).get("erc_hygiene_types") or []}
    wired_cache, twin_cache = {}, {}
    pwr = power_symbol_nets(sch) if any(v.get("type") == "power_pin_not_driven" for v in allv) else {}
    # a sheet pin with no label inside and no wire outside connects nothing on either side: the
    # pin_not_connected ERC reports on it is the same orphan drawing, not an open signal
    orphans = {_sheet_pin_name(v) for v in allv
               if v.get("type") == "hier_label_mismatch" and not _sheet_pin_wired(sch, v, wired_cache)}
    orphans.discard(None)
    raw, hyg_raw = [], []
    for v in allv:
        if v.get("type") == "hier_label_mismatch" and not _sheet_pin_wired(sch, v, wired_cache):
            hyg_raw.append({**v, "description": f"{v.get('description', '')} [the sheet pin is not "
                                                "wired on the parent sheet: drawing hygiene]"})
        elif v.get("type") == "hier_label_mismatch" and _label_twinned(sch, v, twin_cache):
            hyg_raw.append({**v, "description": f"{v.get('description', '')} [two labels of that name on "
                                                "one sheet join each other; no sheet pin asks for it: "
                                                "drawing hygiene]"})
        elif v.get("type") == "pin_not_connected" and _sheet_pin_name(v) in orphans:
            hyg_raw.append({**v, "description": f"{v.get('description', '')} [an orphan sheet pin: no "
                                                "label inside the sheet, no wire outside: drawing hygiene]"})
        elif v.get("type") in HYGIENE_TYPES | extra_hyg:
            hyg_raw.append(v)
        elif v.get("severity") == "error" and (why := _erc_hygiene_reason(v, nl)):
            hyg_raw.append({**v, "description": f"{v.get('description', '')} [{why}: drawing hygiene]"})
        elif v.get("type") == "power_pin_not_driven" and _orphan_power_symbol(v, nl, pwr):
            hyg_raw.append({**v, "description": f"{v.get('description', '')} [the power symbol's net "
                                                "reaches no component pin: a leftover symbol, drawing hygiene]"})
        elif v.get("type") == "power_pin_not_driven" and (src := _power_source(v, nl, pwr)):
            hyg_raw.append({**v, "description": f"{v.get('description', '')} [the net is fed through "
                                                f"{src}: a missing PWR_FLAG, drawing hygiene]"})
        else:
            raw.append(v)
    vs = [_violation(v, f"erc:{label}") for v in raw]
    ev = [str(sch)] + ([kept] if kept else [])
    return [Result(cid, _status(raw), f"{label}: {count(len(raw), 'ERC violation')}", violations=vs, evidence=ev),
            _hygiene(hyg_raw, label, "ERC", ev)]


# DRC findings judged against the project's design rules: with no rules in the project they are
# judged against KiCad's defaults, which are not the designer's (ulx3s ships a KiCad 7 board with
# only a KiCad 5 .pro beside it, and DRC against defaults reports 2000 violations)
RULE_TYPES = {"clearance", "hole_clearance", "drill_out_of_range", "track_width", "via_diameter",
              "annular_width", "copper_edge_clearance", "hole_to_hole", "connection_width",
              "solder_mask_bridge", "starved_thermal", "copper_sliver", "length_out_of_range",
              "skew_out_of_range", "diff_pair_gap_out_of_range", "diff_pair_uncoupled_length_too_long",
              "microvia_drill_out_of_range", "via_annulus"}


def _project_rules(pcb):
    """The design rules the project carries ({} when the .kicad_pro is missing, unreadable or a stub)."""
    pro = Path(pcb).with_suffix(".kicad_pro")
    try:
        data = json.loads(pro.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return ((data.get("board") or {}).get("design_settings") or {}).get("rules") or {}


ZONE_NET_RE = re.compile(r"Zone \[([^\]]*)\]")


def _same_zone_net(v):
    nets = [m.group(1) for i in v.get("items", []) for m in [ZONE_NET_RE.search(i.get("description", ""))] if m]
    return len(nets) == 2 and nets[0] == nets[1] and nets[0] not in ("", "<no net>")


NO_RULES_NOTE = " [the project holds no design rules: judged against KiCad's defaults, not the designer's]"


INTERNAL_TYPES = {"clearance", "hole_clearance", "shorting_items", "solder_mask_bridge", "copper_sliver",
                  "annular_width", "hole_to_hole"}
OF_FOOTPRINT_RE = re.compile(r"\bof ([A-Za-z_#][\w#.\-]*)(?: on |$)")


def _one_footprint(v):
    """The footprint reference when every item of a DRC violation belongs to the same footprint."""
    refs = []
    for it in v.get("items", []):
        m = OF_FOOTPRINT_RE.search(it.get("description", ""))
        if not m:
            return None
        refs.append(m.group(1))
    return refs[0] if len(refs) >= 2 and len(set(refs)) == 1 else None


def _refs_with_smd_pads(pcb):
    """References of the footprints that carry at least one SMD pad."""
    try:
        from .board import load
        return {fp["ref"] for fp in load(pcb)["footprints"] if any(p["type"] == "smd" for p in fp["pads"])}
    except Exception:
        return set()


def _bodies(pcb):
    """Footprints by reference (a list: unnamed mounting holes share REF**), and the body-box helper."""
    try:
        from .board import body_box, load
        out = {}
        for fp in load(pcb)["footprints"]:
            out.setdefault(fp["ref"], []).append(fp)
        return out, body_box
    except Exception:
        return {}, None


def _boxes_meet(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


FOOTPRINT_RE = re.compile(r"Footprint ([^\s;()]+)")


def _copperless(fp):
    return bool(fp["pads"]) and all(p["type"] == "np_thru_hole" for p in fp["pads"])


def _placement_note(v, fps, body_box):
    """Why a courtyard overlap or a keep-out hit does not gate, or None when it does.
    Courtyards are the bodies plus a placement margin: when no body of one part meets a body of the
    other, the parts fit and only the margin is shared (a decoupling capacitor tucked against its
    regulator). A keep-out hit only by holes with no copper (a mounting hole by an antenna) puts no
    metal there, unless a screw does."""
    t, items = v.get("type"), [i.get("description", "") for i in v.get("items", [])]
    if t == "courtyards_overlap" and body_box:
        refs = [m.group(1) for d in items for m in [FOOTPRINT_RE.search(d)] if m]
        if len(refs) == 2 and all(r in fps for r in refs):
            boxes = [[body_box(fp) for fp in fps[r]] for r in refs]
            if all(x for bs in boxes for x in bs) and not any(_boxes_meet(x, y) for x in boxes[0] for y in boxes[1]):
                return (f"[the courtyards overlap but the bodies of {refs[0]} and {refs[1]} do not meet: "
                        "a shared placement margin, check the parts clear each other]")
    if t == "items_not_allowed" and "keepout" in v.get("description", "").lower():
        hit = [d for d in items if "keepout" not in d.lower()]

        def holes_only(d):
            if d.startswith("NPTH pad"):
                return True
            m = FOOTPRINT_RE.search(d)
            return bool(m) and m.group(1) in fps and all(_copperless(fp) for fp in fps[m.group(1)])
        if hit and all(holes_only(d) for d in hit):
            return "[a hole with no copper in the keep-out: no metal there, unless a screw goes in it]"
    return None


NEAR_MISS_RE = re.compile(r"(?:clearance|width|diameter|annular width|drill) ([\d.]+) mm; actual ([\d.]+) mm")


def _near_miss(v):
    m = NEAR_MISS_RE.search(v.get("description", ""))
    if not m:
        return False
    want, got = float(m.group(1)), float(m.group(2))
    return 0 < want - got <= 0.005 and got > 0


def drc(pcb, label, evidence_dir=None, dnp=()):
    """DRC (zones refilled in memory, file untouched) and unrouted connections. Parity lives in parity.py.
    `dnp`: references of DNP footprints, whose placement conflicts are reported as warnings."""
    if not Path(pcb).exists():
        return [not_verifiable("PCB-DRC-001", f"{label}: no PCB"), not_verifiable("PCB-CONN-001", f"{label}: no PCB")]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        out = Path(td) / "drc.json"
        try:
            _run([config.KICAD_CLI, "pcb", "drc", "--format", "json", "--severity-all",
                  "--all-track-errors", "--refill-zones", "-o", str(out), str(pcb)])
        except Exception as e:
            return [_tool_failed(c, label, f"kicad-cli DRC did not run: {e}") for c in ("PCB-DRC-001", "PCB-CONN-001")]
        if not out.exists():
            # Older engines (KiCad 9) reject the newer flag set and print usage instead of
            # writing the report; retry with the flags every version accepts.
            try:
                _run([config.KICAD_CLI, "pcb", "drc", "--format", "json", "-o", str(out), str(pcb)])
            except Exception:
                pass
        if not out.exists():
            return [_tool_failed(c, label, "DRC produced no report") for c in ("PCB-DRC-001", "PCB-CONN-001")]
        data = json.loads(out.read_text(encoding="utf-8"))
        kept = _keep(out, evidence_dir, f"{label}.drc.json")
    allv = [_dnp_downgrade(v, dnp) for v in data.get("violations", []) if v.get("type") not in PARITY_TYPES]
    unconn = data.get("unconnected_items", [])
    # zones of one net that overlap are one piece of copper: KiCad 10 asks for distinct priorities,
    # but the copper is the same whichever fills first (werkzeug's and sergei's power pours)
    allv = [{**v, "severity": "warning", "description": v.get("description", "") + " [both zones carry the "
             "same net: one piece of copper]"}
            if v.get("type") == "zones_intersect" and v.get("severity") == "error" and _same_zone_net(v) else v
            for v in allv]
    # a clearance between two items of one footprint (a USB-C receptacle's pads and its own NPTH
    # pegs, a connector's copper polygon and its hole) is the part's own geometry as its maker
    # drew it: reported, not gating; the fab's DFM review judges it against what it can build
    allv = [{**v, "severity": "warning", "description": v.get("description", "") + " [both items belong "
             f"to {ref}: the footprint's own geometry]"}
            if v.get("severity") == "error" and v.get("type") in INTERNAL_TYPES and (ref := _one_footprint(v))
            else v for v in allv]
    # a thermal relief with fewer spokes than its zone asks for still joins the pad to the pour:
    # KiCad reports it as an error, but the copper connects; it is a soldering and current note
    # (USB-C ground pads with one spoke on boards that ship and work). No spoke at all stays an error.
    allv = [{**v, "severity": "warning", "description": v.get("description", "") + " [the pad still "
             "reaches the pour: fewer spokes than the zone asks, a soldering and current note]"}
            if v.get("type") == "starved_thermal" and v.get("severity") == "error"
            and (m := re.search(r"actual (\d+)\)", v.get("description", ""))) and int(m.group(1)) >= 1
            else v for v in allv]
    # an SMD part with plated pegs, shell legs or thermal vias (a USB-C receptacle, a PowerPAD
    # package): KiCad expects 'through hole' from the plated holes, but SMD is the attribute that keeps
    # the part in the machine's placement file. The reverse (all-SMD pads marked through hole) drops an
    # SMD part from the placement file and stays an error
    smd_refs = _refs_with_smd_pads(pcb) if any(v.get("type") == "footprint_type_mismatch" for v in allv) else set()
    allv = [{**v, "severity": "warning", "description": v.get("description", "") + " [an SMD part with plated "
             "pegs or vias: SMD keeps it in the placement file]"}
            if v.get("type") == "footprint_type_mismatch" and v.get("severity") == "error"
            and "expected 'Through hole'; actual 'SMD'" in v.get("description", "")
            and (m := re.search(r"Footprint (\S+)\)?", _items_text(v))) and m.group(1).rstrip(")") in smd_refs
            else v for v in allv]
    # a violation within a few micrometres of its rule (0.4738 mm against 0.475) is the arc
    # approximation of the outline or the pour, below what any fab resolves: a note, not a gate
    allv = [{**v, "severity": "warning", "description": v.get("description", "") + " [within 5 µm of "
             "the rule: below any fab's resolution]"}
            if v.get("severity") == "error" and _near_miss(v) else v for v in allv]
    if any(v.get("severity") == "error" and v.get("type") in ("courtyards_overlap", "items_not_allowed")
           for v in allv):
        fps, body_box = _bodies(pcb)
        allv = [{**v, "severity": "warning", "description": v.get("description", "") + " " + note}
                if v.get("severity") == "error" and (note := _placement_note(v, fps, body_box)) else v
                for v in allv]
    no_rules = not _project_rules(pcb)
    if no_rules:
        allv = [{**v, "severity": "warning", "description": v.get("description", "") + NO_RULES_NOTE}
                if v.get("type") in RULE_TYPES and v.get("severity") == "error" else v for v in allv]
        # zones were refilled with those default clearances too, so their connections are in doubt
        unconn = [{**v, "severity": "warning", "description": v.get("description", "") + NO_RULES_NOTE}
                  for v in unconn]
    drc_raw = [v for v in allv if v.get("type") not in HYGIENE_TYPES]
    res = [_hygiene([v for v in allv if v.get("type") in HYGIENE_TYPES], label, "DRC",
                    [str(pcb)] + ([kept] if kept else []))]
    vs = [_violation(v, f"drc:{label}") for v in drc_raw]
    note = " (the project holds no design rules: rule checks judged against KiCad's defaults warn)" \
        if no_rules else ""
    res.append(Result("PCB-DRC-001", _status(drc_raw), f"{label}: {count(len(drc_raw), 'DRC violation')}{note}",
                      violations=vs, evidence=[str(pcb)] + ([kept] if kept else [])))
    vs = [_violation(v, f"unconn:{label}") for v in unconn]
    res.append(Result("PCB-CONN-001", (WARN if no_rules else FAIL) if unconn else PASS,
                      f"{label}: {count(len(unconn), 'unrouted connection')}{note}", violations=vs,
                      evidence=[str(pcb)] + ([kept] if kept else [])))
    return res
