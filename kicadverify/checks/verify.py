"""Second-source verification: no finding leaves on one reading of one file.

- embedded_symbols: symbol pins read from the .kicad_sch's own lib_symbols block (the copy the
  schematic was drawn against), never from an assumed or installed-library count;
- sheet_pin_wired: whether the parent sheet actually wires a hierarchical sheet pin, so an ERC
  mismatch that breaks no circuit can be reported as the drawing hygiene it is;
- gate: findings a second source (the engine) also reports carry a confirmation tag. The registry
  below documents what the engine has an opinion on; an absence is never a contradiction, because
  the engine's rules measure different things.
- DISAGREE: claims the engine can affirmatively contradict. The DRC enumerates every unrouted
  connection, so a net it does not list is routed; a finding whose claims are all ruled out is
  demoted. No engine evidence still means nothing.
"""
import json
import re
from pathlib import Path

from ..report import FAIL, WARN
from .. import sexp


def embedded_symbols(sch):
    """{symbol name: {pin number: pin name}} from the schematic's own lib_symbols block. Units
    nest under their parent symbol, so a part's pins fold into one entry under its name."""
    tree = sexp.parse(Path(sch).read_text(encoding="utf-8"))
    out = {}
    for block in sexp.children(tree, "lib_symbols"):
        for sym in sexp.children(block, "symbol"):
            if len(sym) > 1:
                out[sym[1]] = _pins_of(sym)
    return out


def _pins_of(node):
    pins = {}
    for unit in sexp.children(node, "symbol"):
        pins.update(_pins_of(unit))
    for pin in sexp.children(node, "pin"):
        number = sexp.child(pin, "number")
        if number and len(number) > 1:
            name = sexp.child(pin, "name")
            pins[number[1]] = name[1] if name and len(name) > 1 else ""
    return pins


def sheet_pin_wired(sch, name, x, y, tol=0.02):
    """True when a wire endpoint sits on the named hierarchical sheet pin's position. `x`/`y` come
    from an ERC report, in the report's own coordinate units: the factor against the schematic's
    millimetres is calibrated against the sheet pins found, and a position that matches none keeps
    the engine's word (True: treated as wired)."""
    try:
        tree = sexp.parse(Path(sch).read_text(encoding="utf-8"))
    except OSError:
        return True
    pins = []
    for sheet in sexp.children(tree, "sheet"):
        for pin in sexp.children(sheet, "pin"):
            at = sexp.child(pin, "at")
            if len(pin) > 1 and pin[1] == name and at and len(at) > 2:
                pins.append((sexp.num(at[1]), sexp.num(at[2])))
    if not pins:
        return True
    for factor in (1.0, 10.0, 100.0, 1000.0):
        px, py = x * factor, y * factor
        if any(abs(px - ax) <= tol and abs(py - ay) <= tol for ax, ay in pins):
            return _wires_touch(tree, px, py, tol)
    return True


def _wires_touch(tree, x, y, tol):
    for wire in sexp.children(tree, "wire"):
        for q in sexp.children(sexp.child(wire, "pts") or [], "xy"):
            if len(q) > 2 and abs(sexp.num(q[1]) - x) <= tol and abs(sexp.num(q[2]) - y) <= tol:
                return True
    return False


# check id -> the engine's opinion on the same facts. A finding the engine also reports gains a
# confirmation tag; the engine staying silent means nothing and never demotes.
GATE = {"PCB-SILK-001": {"kind": "drc", "types": ("silk_over_copper", "silk_overlap"),
                         "tag": "confirmed by kicad-cli DRC"}}


# Claims the engine can affirmatively contradict. The engine's DRC enumerates every unrouted
# connection, so a net absent from that enumeration is affirmatively routed, not merely
# unconfirmed: the claim gets a contradiction tag, and a finding whose every claim is ruled out is
# demoted. No engine evidence still means nothing and never demotes.
DISAGREE = {"KH-RT-001": {"kind": "drc", "pattern": r"Unrouted net (\S+)",
                          "tag": "kicad-cli DRC: net routed, contradicts"}}


def _engine_unconnected_nets(drc):
    """Net names the engine reports as having unrouted connections, from the bracketed net tokens
    in its own descriptions ("Track [row2] on F.Cu")."""
    out = set()
    for v in drc.get("unconnected_items", []):
        texts = [v.get("description", "")] + [i.get("description", "") for i in v.get("items", [])]
        for t in texts:
            out.update(re.findall(r"\[([^\]]+)\]", t))
    return out


def _drc_rule_on(pro, rule):
    """Whether the project's DRC reports `rule` (not set to ignore in its .kicad_pro)."""
    try:
        sev = json.loads(Path(pro).read_text(encoding="utf-8"))["board"]["design_settings"]["rule_severities"]
    except Exception:
        return pro is not None and Path(pro).exists()  # KiCad's defaults report it
    return sev.get(rule, "error") != "ignore"


def _silk_gaps_by_drc(results, label, drc, pro):
    """Pads whose shape the silkscreen check cannot read (custom pads drawn from primitives) are
    still covered by KiCad's own DRC, which tests silk over every pad: where the project's DRC
    reports silk_over_copper and names nothing of that footprint, the pad is checked by it."""
    if not drc or not _drc_rule_on(pro, "silk_over_copper"):
        return
    named = " ".join(i.get("description", "") for v in drc.get("violations", [])
                     if v.get("type") == "silk_over_copper" for i in v.get("items", []))
    for r in results:
        cov = r.coverage
        if r.check_id != "PCB-SILK-001" or not r.detail.startswith(f"{label}:") or not cov:
            continue
        keep, done = [], 0
        for u in cov.get("unchecked") or []:
            m = re.match(r"([^.:\s]+)[.:]", u["text"])
            if "pad shape not parsed" in u["text"] and m and not re.search(rf"\b{re.escape(m.group(1))}\b", named):
                done += 1
                continue
            keep.append(u)
        if done:
            cov["unchecked"] = keep
            cov["checked"] = cov.get("checked", 0) + done
            r.detail += f"; {done} pads of a shape this check does not read checked by kicad-cli DRC instead"
            if not keep and not r.violations and r.status != FAIL:
                r.status, r.outcome = "PASS", None


def gate(results, label, params, evidence_dir=None, pro=None):
    """Second-source pass over finished results: findings the engine also reports are tagged, so the
    report shows where the two independent readers agree. Evidence is the engine's own JSON kept
    next to the verification report by the full run; `verify.second_source: off` disables it."""
    mode = ((params or {}).get("verify") or {}).get("second_source", "reuse")
    if mode == "off":
        return results
    src = {kind: _evidence(evidence_dir, label, kind) for kind in ("drc", "erc")}
    _silk_gaps_by_drc(results, label, src.get("drc"), pro)
    for r in results:
        spec = GATE.get(r.check_id)
        if not spec or not src.get(spec["kind"]) or not r.detail.startswith(f"{label}:"):
            continue
        engine = " ".join(i.get("description", "") for v in src[spec["kind"]].get("violations", [])
                          if v.get("type") in spec["types"] for i in v.get("items", []))
        if not engine:
            continue
        for v in r.violations:
            m = re.match(r"([^:\s]+):", v["text"])
            if m and re.search(rf"\b{re.escape(m.group(1))}\b", engine) and "[confirmed" not in v["text"]:
                v["text"] += f" [{spec['tag']}]"
    for r in results:
        spec = DISAGREE.get(r.check_id)
        if not spec or not src.get(spec["kind"]) or not r.detail.startswith(f"{label}:"):
            continue
        unconn = src[spec["kind"]].get("unconnected_items")
        if unconn is None:
            continue
        routed = _engine_unconnected_nets(src[spec["kind"]])
        tagged = 0
        for v in r.violations:
            m = re.search(spec["pattern"], v["text"])
            if m and m.group(1) not in routed and "[contradicts" not in v["text"]:
                v["text"] += f" [{spec['tag']}]"
                tagged += 1
        if tagged and tagged == len(r.violations) and r.status == FAIL:
            r.status = WARN
            r.detail += ("; every claim contradicted by kicad-cli DRC "
                         f"({len(routed)} net(s) with unrouted connections elsewhere)")
    return results


def _evidence(evidence_dir, label, kind):
    if not evidence_dir:
        return None
    f = Path(evidence_dir) / f"{label}.{kind}.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
