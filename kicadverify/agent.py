"""Agentic review: the deterministic findings get an agent pass that builds its own context
(reads the design files, the datasheets and the project context in the review workspace) and
classifies every finding, with citations the harness validates.

Verdict rules (enforced here, not trusted to the model):
- every classification needs at least one citation whose quote is found verbatim in a workspace
  file; without one the finding degrades to needs_human (unproven).
- a finding's measurement is fixed: the agent classifies it, never rewrites it.
- a fix proposal counts only after it is applied to a COPY of the project and the full verifier
  confirms the fixed findings are gone and no new one appeared.
"""
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import config, requirements
from . import review as _review
from .report import FAIL, WARN

GUARD_ENV = _review.GUARD_ENV
DATA = config.DATA
VALID = ("real_defect", "noise", "intended_design", "needs_human")
SEVERITY = ("critical", "functional", "quality", "advisory")
# Known default severities for real defects, by check. The agent can always say otherwise.
SEVERITY_BY_CHECK = {"PCB-SILK-001": "quality", "PCB-USB-001": "critical"}
SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "classification": {"type": "string", "enum": list(VALID)},
                "severity": {"type": "string", "enum": list(SEVERITY)},
                "rationale": {"type": "string"},
                "confidence": {"type": "number"},
                "cites": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"file": {"type": "string"}, "quote": {"type": "string"}},
                    "required": ["file", "quote"]}},
                "fix": {"type": "object",
                        "properties": {"file": {"type": "string"}, "find": {"type": "string"},
                                       "replace": {"type": "string"}, "why": {"type": "string"}},
                        "required": ["file", "find", "replace"]}},
            "required": ["id", "classification", "rationale", "confidence", "cites"]}}},
    "required": ["findings"]}


def findings(results):
    """The findings an agent pass reviews: every FAIL or WARN, one entry per violation."""
    out = []
    for r in results:
        if r.status not in (FAIL, WARN):
            continue
        reg = requirements.registry_entry(r.check_id) or {}
        rule = {k: reg.get(k, "") for k in ("title", "covers", "limits")}
        ev = [e if isinstance(e, (dict, str)) else str(e) for e in r.evidence]
        if r.violations:
            for i, v in enumerate(r.violations):
                # a violation may carry its own, milder status (a renamed net beside real parity
                # differences, an edge graze beside ink on a pad): the finding is judged by it
                out.append({"id": f'{r.check_id}:{v.get("key") or i}', "check": r.check_id,
                            "status": v.get("status") or r.status, "text": v.get("text") or v.get("detail") or "",
                            "rule": rule, "evidence": ev})
        else:
            out.append({"id": r.check_id, "check": r.check_id, "status": r.status, "text": r.detail,
                        "rule": rule, "evidence": ev})
    return out


def build_workspace(root, proj, designs, kh, results, mode="full"):
    """The agent's workspace: the review bundle (design context, datasheet text, project files)
    plus findings.json, the list of findings to classify."""
    rep = {"mode": mode, "results": [r.as_dict() for r in results]}
    bdir, _reqs = _review.build_bundle(root, proj, designs, rep, kh)
    fnd = findings(results)
    (bdir / "findings.json").write_text(json.dumps(fnd, indent=1, ensure_ascii=False), encoding="utf-8")
    return bdir, fnd


def run_agent(root, bdir, model, timeout_s=1800, runner=None):
    """One agent session over the workspace: the agent reads the design files, the datasheets and
    the project context on its own, then returns structured verdicts for every finding.

    `runner` chooses the backend: None runs the `claude` CLI, a callable is a test hook with the
    claude argv, and a shell-command string is any agentic backend that reads the prompt on stdin
    and answers claude-style JSON (`{"structured_output": ...}` or `{"result": "..."}`)."""
    claude = shutil.which("claude")
    if runner is None and not claude:
        raise RuntimeError("`claude` CLI not found in PATH")
    prompt = (DATA / "agent_prompt.md").read_text(encoding="utf-8").format(
        root=str(root), bundle=str(bdir.relative_to(Path(root)).as_posix()))
    cmd = [claude or "claude", "-p", "--model", model, "--output-format", "json",
           "--json-schema", json.dumps(SCHEMA), "--no-session-persistence",
           "--allowedTools", "Read", "Grep", "Glob"]
    env = dict(os.environ, **{GUARD_ENV: "1"})
    t0 = time.time()
    if callable(runner):
        p = runner(cmd, cwd=str(root), input=prompt, timeout=timeout_s)
    elif isinstance(runner, str):
        p = subprocess.run(runner, shell=True, cwd=str(root), input=prompt, capture_output=True,
                           text=True, timeout=timeout_s, env=env, encoding="utf-8", errors="replace")
    else:
        p = subprocess.run(cmd, cwd=str(root), input=prompt, capture_output=True, text=True,
                           timeout=timeout_s, env=env, encoding="utf-8", errors="replace")
    meta = {"model": model, "duration_s": round(time.time() - t0, 1)}
    if isinstance(p, tuple):
        meta.update(p[1])
        raw = p[0]
    else:
        out = json.loads(p.stdout)
        meta.update({"returncode": p.returncode, "cost_usd": out.get("total_cost_usd"),
                     "num_turns": out.get("num_turns"),
                     "models": list((out.get("modelUsage") or {}).keys())})
        raw = out.get("structured_output")
        if raw is None:
            raw = json.loads(out.get("result") or "")
    return raw, meta


def _norm(s):
    return re.sub(r"\s+", " ", (s or "").strip()).lower()


def check_fix(fx, root):
    """A fix proposal is usable only when its find string occurs exactly once in one project file."""
    f = (fx.get("file") or "").replace("\\", "/").lstrip("./")
    path = Path(root) / f
    if not path.is_file():
        return False, f"file not found: {f}"
    try:
        txt = path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return False, f"cannot read {f}: {e}"
    find = fx.get("find") or ""
    if len(find) < 8:
        return False, "find shorter than 8 characters"
    n = txt.count(find)
    if n == 0:
        return False, "find not present in file"
    if n > 1:
        return False, f"find occurs {n} times, must occur exactly once"
    return True, "ok"


def _severity(f, cls, given):
    """Severity label for a verdict: the agent's word when valid, else a default."""
    if given in SEVERITY:
        return given
    if cls == "real_defect":
        return SEVERITY_BY_CHECK.get(f["check"], "functional")
    return "advisory"


def validate(raw, fnd, root, bdir):
    """Applies the verdict rules to the agent's answer. Returns (verdicts, notes)."""
    by_id = {f["id"]: f for f in fnd}
    out, notes = [], []
    for v in raw.get("findings") or []:
        f = by_id.get(v.get("id"))
        if f is None:
            notes.append({"note": "unknown finding id, dropped", "id": str(v.get("id"))[:80]})
            continue
        cls = v.get("classification")
        if cls not in VALID:
            cls = "needs_human"
        cites, bad = [], []
        for c in v.get("cites") or []:
            ok, why = _review.check_evidence(c, root, bdir)
            (cites.append(c), None) if ok else bad.append((c, why))
        conf = v.get("confidence")
        conf = conf if isinstance(conf, (int, float)) and 0 <= conf <= 1 else None
        item = {"id": f["id"], "check": f["check"], "status": f["status"], "text": f["text"],
                "classification": cls, "rationale": (v.get("rationale") or "")[:2000],
                "confidence": (round(conf, 2) if conf is not None else None), "cites": cites,
                "rejected_cites": [{"file": (c[0].get("file") or "")[:200], "reason": c[1]} for c in bad]}
        if bad and not cites:
            item["classification"], item["unproven"] = "needs_human", "every citation failed validation"
        item["severity"] = _severity(f, item["classification"], v.get("severity"))
        fx = v.get("fix")
        if fx and item["classification"] == "real_defect":
            ok, why = check_fix(fx, root)
            if ok:
                item["fix"] = {k: fx.get(k) for k in ("file", "find", "replace", "why")}
            else:
                item["fix_rejected"] = why
        out.append(item)
    missing = [f["id"] for f in fnd if f["id"] not in {i["id"] for i in out}]
    if missing:
        notes.append({"note": f"{len(missing)} findings without a verdict, reported as needs_human",
                      "ids": missing[:20]})
        have = {i["id"] for i in out}
        out += [{"id": f["id"], "check": f["check"], "status": f["status"], "text": f["text"],
                 "classification": "needs_human", "rationale": "no verdict from the agent",
                 "severity": "advisory", "confidence": None, "cites": [], "rejected_cites": []}
                 for f in fnd if f["id"] not in have]
    return out, notes


def _rerun(root):
    """The full deterministic verifier, again, on the fix copy."""
    from . import cli
    proj = config.load_project(root)
    det, _designs, _kh = cli.checks(root, proj, "full")
    return det


def _keys(results):
    """(check, text) pairs for every FAIL or WARN finding in a run."""
    out = set()
    for r in results:
        if r.status not in (FAIL, WARN):
            continue
        if r.violations:
            for v in r.violations:
                out.add((r.check_id, _norm(v.get("text") or "")))
        else:
            out.add((r.check_id, _norm(r.detail)))
    return out


def apply_fixes(root, fnd, verdicts, rerun=None):
    """Applies validated real_defect fixes to a COPY of the project and re-runs the full verifier
    on the copy. The gate: every fixed finding is gone and no new finding appeared. Returns
    (copy path or None, applied ids, gate report)."""
    root = Path(root)
    fixes = [v for v in verdicts if v.get("fix")]
    if not fixes:
        return None, [], {"gate": "pass", "applied": [], "reason": "no fix proposals"}
    copy = root.parent / (root.name + "-agentfix")
    if copy.exists():
        shutil.rmtree(copy)
    shutil.copytree(root, copy, symlinks=True)
    applied = []
    for v in fixes:
        fx = v["fix"]
        p = copy / fx["file"].replace("\\", "/").lstrip("./")
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8")
        if txt.count(fx["find"]) != 1:
            continue
        p.write_text(txt.replace(fx["find"], fx["replace"], 1), encoding="utf-8")
        applied.append(v["id"])
    rerun = rerun or _rerun
    new = rerun(copy)
    after = _keys(new)
    before = {(f["check"], _norm(f["text"])) for f in fnd}
    fixed = {(v["check"], _norm(v["text"])) for v in fixes}
    gone = not (fixed & after)
    no_new = after <= before
    gate = {"gate": "pass" if (gone and no_new) else "fail", "applied": applied,
            "new_findings": sorted(f"{c}: {t[:160]}" for c, t in (after - before)),
            "still_present": sorted(f"{c}: {t[:160]}" for c, t in (fixed & after))}
    if gate["gate"] != "pass":
        shutil.rmtree(copy, ignore_errors=True)
        copy = None
    return copy, applied, gate


def write_report(proj, meta, fnd, verdicts, notes, gate=None, fix_copy=None):
    """The review of the findings, next to the verify report."""
    d = proj["dir"] / "review"
    d.mkdir(parents=True, exist_ok=True)
    counts, sev = {}, {}
    for v in verdicts:
        counts[v["classification"]] = counts.get(v["classification"], 0) + 1
        k = v.get("severity") or "advisory"
        sev[k] = sev.get(k, 0) + 1
    rep = {"schema": "kicad-verify/agent-review@1", "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "agent": meta, "findings_reviewed": len(fnd), "counts": counts, "severities": sev, "notes": notes,
           "verdicts": verdicts}
    if gate:
        rep["fix_gate"] = gate
        rep["fix_copy"] = str(fix_copy) if fix_copy else None
    (d / "agent_review.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    lines = [f"# Agent review ({meta.get('model')}, {meta.get('duration_s')} s, "
             f"${meta.get('cost_usd')})", ""]
    lines.append("severity: " + ", ".join(f"{k} {sev.get(k, 0)}" for k in SEVERITY))
    lines.append(f"{len(verdicts)} findings: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    for v in verdicts:
        lines.append(f"\n## {v.get('severity')} · {v['classification']} · {v['id']} (confidence {v.get('confidence')})")
        lines.append(f"{v['text'][:200]}")
        if v["rationale"]:
            lines.append(v["rationale"])
        for c in v["cites"][:3]:
            lines.append(f"- {c.get('file')}: \"{(c.get('quote') or '')[:120]}\"")
        if v.get("fix"):
            lines.append(f"- fix: {v['fix']['file']} ({v['fix'].get('why', '')[:120]})")
    (d / "agent_review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return d / "agent_review.md"
