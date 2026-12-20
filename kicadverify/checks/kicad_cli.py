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
    return {"key": vkey(label, v.get("type"), _items_text(v)), "text": text}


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


def _sheet_pin_wired(sch, violation, cache):
    """A hier_label_mismatch only breaks the circuit when the parent side of the sheet pin is
    wired: a pin nobody connects is a leftover label (ERC hygiene), a wired pin whose label
    vanished is a real connection error."""
    name, pos = None, None
    for it in violation.get("items", []):
        m = re.search(r"[Ss]heet [Pp]in (\S+)", it.get("description", ""))
        if m and it.get("pos"):
            name, pos = m.group(1), it["pos"]
            break
    if not name or not pos:
        return True  # cannot check: keep the engine's word
    key = (name, round(pos["x"], 4), round(pos["y"], 4))
    if key not in cache:
        cache[key] = verify.sheet_pin_wired(Path(sch), name, pos["x"], pos["y"])
    return cache[key]


def erc(sch, label, evidence_dir=None, params=None):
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
    wired_cache = {}
    raw, hyg_raw = [], []
    for v in allv:
        if v.get("type") == "hier_label_mismatch" and not _sheet_pin_wired(sch, v, wired_cache):
            hyg_raw.append({**v, "description": f"{v.get('description', '')} [the sheet pin is not "
                                                "wired on the parent sheet: drawing hygiene]"})
        elif v.get("type") in HYGIENE_TYPES | extra_hyg:
            hyg_raw.append(v)
        else:
            raw.append(v)
    vs = [_violation(v, f"erc:{label}") for v in raw]
    ev = [str(sch)] + ([kept] if kept else [])
    return [Result(cid, _status(raw), f"{label}: {count(len(raw), 'ERC violation')}", violations=vs, evidence=ev),
            _hygiene(hyg_raw, label, "ERC", ev)]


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
    drc_raw = [v for v in allv if v.get("type") not in HYGIENE_TYPES]
    unconn = data.get("unconnected_items", [])
    res = [_hygiene([v for v in allv if v.get("type") in HYGIENE_TYPES], label, "DRC",
                    [str(pcb)] + ([kept] if kept else []))]
    vs = [_violation(v, f"drc:{label}") for v in drc_raw]
    res.append(Result("PCB-DRC-001", _status(drc_raw), f"{label}: {count(len(drc_raw), 'DRC violation')}",
                      violations=vs, evidence=[str(pcb)] + ([kept] if kept else [])))
    vs = [_violation(v, f"unconn:{label}") for v in unconn]
    res.append(Result("PCB-CONN-001", FAIL if unconn else PASS,
                      f"{label}: {count(len(unconn), 'unrouted connection')}", violations=vs,
                      evidence=[str(pcb)] + ([kept] if kept else [])))
    return res
