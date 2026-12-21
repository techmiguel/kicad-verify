"""CIR-ERCSET-001: what the project's own ERC and DRC settings silence, advisory.

A rule set to ignore reports nothing, and an exclusion recorded without a comment silences one
finding with no why. Both live in the .kicad_pro (`erc.rule_severities`, `erc.erc_exclusions`,
`board.design_settings.rule_severities`, `board.design_settings.drc_exclusions`). Reported, never
gating: the settings are the designer's call; this check is the record of what they are.
"""
import json
from pathlib import Path

from ..report import PASS, WARN, Result, count, coverage
from ..waivers import vkey

_IGNORE = ("ignore", "ignored", "off")


def run(pro, label):
    try:
        data = json.loads(Path(pro).read_text(encoding="utf-8"))
    except Exception as e:  # the other checks read this file too; a broken one is theirs to report
        return Result("CIR-ERCSET-001", PASS, f"{label}: project file not readable ({e})",
                      coverage=coverage("ERC and DRC settings", 0))
    bad = []
    erc = data.get("erc") or {}
    erc_sev = erc.get("rule_severities") or {}
    bds = ((data.get("board") or {}).get("design_settings") or {})
    drc_sev = bds.get("rule_severities") or {}
    muted = {}
    for kind, sev in (("ERC", erc_sev), ("DRC", drc_sev)):
        for rule, level in sorted(sev.items()):
            if str(level).lower() in _IGNORE:
                muted.setdefault(kind, []).append(rule)
    excl_total = 0
    for kind, lst in (("ERC", erc.get("erc_exclusions") or []), ("DRC", bds.get("drc_exclusions") or [])):
        for x in lst:
            excl_total += 1
            comment = (x.get("comment") or "").strip() if isinstance(x, dict) else str(x or "").strip()
            if not comment:
                bad.append({"key": vkey("ercset", kind.lower(), "excl", excl_total),
                            "text": f"{kind} exclusion without a comment (why is it excluded?)"})
    total = len(erc_sev) + len(drc_sev) + excl_total
    detail = (f"{label}: {count(len(erc_sev), 'ERC rule')} and {count(len(drc_sev), 'DRC rule')} "
              f"configured, {count(excl_total, 'exclusion')} recorded; advisory, never gates")
    muted_txt = "; ".join(f"{kind}: {', '.join(sorted(rules))}" for kind, rules in muted.items())
    if muted_txt:
        detail += f"; muted to ignore: {muted_txt}"
    if not total:
        detail += " (defaults in use, nothing overridden)"
    return Result("CIR-ERCSET-001", WARN if bad else PASS, detail, violations=bad,
                  coverage=coverage("ERC and DRC severities and exclusions", total))
