"""The vision pass: the board renders reviewed by eye, by a model or a person.

`kicadverify vision-review` renders every copper layer to SVG (render.py, pure
Python: no KiCad install), writes the review prompt and either runs the
reviewer (the claude CLI or any shell backend) or hands you the workspace for a
manual pass. The findings land in vision_bundle/findings.json and PCB-VIS-001
verifies them: advisory (gate none), because what a reviewer sees in a render
complements the geometry checks, it does not replace them."""
import json
import shutil
import subprocess
import time
from pathlib import Path

from ..config import DATA
from ..report import FAIL, PASS, Result, not_verifiable
from ..waivers import vkey
from . import render

BUNDLE = "vision_bundle"
SEVERITY = ("critical", "functional", "quality", "advisory")
SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "layer": {"type": "string"},
                "where": {"type": "string"},
                "what": {"type": "string"},
                "severity": {"type": "string", "enum": list(SEVERITY)},
                "confidence": {"type": "number"}},
            "required": ["layer", "where", "what", "severity"]}},
        "notes": {"type": "string"}},
    "required": ["findings"],
}


def bundle_dir(pcb):
    """The vision workspace lives beside the board it reviews."""
    return Path(pcb).parent / BUNDLE


def build_bundle(root, k):
    """The vision workspace beside the project: renders/, prompt.md and an empty
    findings template. findings.json is written only when a review lands, so an
    unbuilt pass can never read as a clean one."""
    from . import board as board_src
    b = board_src.load(k["pcb"])
    bdir = bundle_dir(k["pcb"])
    renders = render.render(b, bdir / "renders", name=k["label"])
    try:
        rel = bdir.relative_to(Path(root)).as_posix()
    except ValueError:
        rel = str(bdir)
    prompt = (DATA / "vision_prompt.md").read_text(encoding="utf-8").format(
        root=str(root), bundle=rel, renders=", ".join(p.name for p in renders))
    (bdir / "prompt.md").write_text(prompt, encoding="utf-8")
    (bdir / "findings.template.json").write_text("[]\n", encoding="utf-8")
    return bdir


def run_vision(root, bdir, model, timeout_s=1800, runner=None):
    """One reviewer session over the workspace: the reviewer reads the renders and
    answers the schema JSON. `runner` chooses the backend: None runs the claude CLI,
    a callable is a test hook with the claude argv, and a shell-command string is any
    backend that reads the prompt on stdin and answers claude-style JSON."""
    claude = shutil.which("claude")
    if runner is None and not claude:
        raise RuntimeError("`claude` CLI not found in PATH")
    prompt = (bdir / "prompt.md").read_text(encoding="utf-8")
    cmd = [claude or "claude", "-p", "--model", model, "--output-format", "json",
           "--json-schema", json.dumps(SCHEMA), "--no-session-persistence",
           "--allowedTools", "Read", "Grep", "Glob"]
    t0 = time.time()
    if callable(runner):
        p = runner(cmd, cwd=str(root), input=prompt, timeout=timeout_s)
    elif isinstance(runner, str):
        p = subprocess.run(runner, shell=True, cwd=str(root), input=prompt, capture_output=True,
                           text=True, timeout=timeout_s, encoding="utf-8", errors="replace")
    else:
        p = subprocess.run(cmd, cwd=str(root), input=prompt, capture_output=True, text=True,
                           timeout=timeout_s, encoding="utf-8", errors="replace")
    meta = {"model": model, "duration_s": round(time.time() - t0, 1)}
    if isinstance(p, tuple):
        meta.update(p[1])
        raw = p[0]
    else:
        out = json.loads(p.stdout)
        meta.update({"returncode": p.returncode, "cost_usd": out.get("total_cost_usd"),
                     "num_turns": out.get("num_turns")})
        raw = out.get("structured_output")
        if raw is None:
            raw = json.loads(out.get("result") or "")
    return raw, meta


def validate(raw):
    """Normalize the reviewer's verdicts: severity kept honest, everything else verbatim."""
    fs = []
    for f in (raw or {}).get("findings") or []:
        sev = str(f.get("severity") or "advisory").lower()
        fs.append({"layer": str(f.get("layer") or ""), "where": str(f.get("where") or ""),
                   "what": str(f.get("what") or ""),
                   "severity": sev if sev in SEVERITY else "advisory",
                   "confidence": float(f.get("confidence") or 0.0)})
    return fs, str((raw or {}).get("notes") or "")


def visual_review(board, label, proj, pcb=None):
    """PCB-VIS-001. The findings a vision pass over the board renders recorded in
    vision_bundle/findings.json. No review on record is NOT_VERIFIABLE, never a
    failure: an unreviewed board is an unreviewed board, not a bad one."""
    if not pcb:
        return [not_verifiable("PCB-VIS-001", f"{label}: no visual review on record")]
    fpath = bundle_dir(pcb) / "findings.json"
    if not fpath.is_file():
        return [not_verifiable("PCB-VIS-001",
                               f"{label}: no visual review on record (run `kicadverify vision-review`)")]
    try:
        fs = json.loads(fpath.read_text(encoding="utf-8"))
    except Exception as e:
        return [not_verifiable("PCB-VIS-001", f"{label}: findings.json unreadable: {e}")]
    if not fs:
        return [Result("PCB-VIS-001", PASS,
                       f"{label}: the vision pass over the layer renders found nothing to flag",
                       evidence=[fpath])]
    vs = [{"key": vkey(f.get("layer"), f.get("where"), f.get("what")),
           "text": "{}: {} at {} ({})".format(f.get("layer"), f.get("what"), f.get("where"), f.get("severity"))}
          for f in fs]
    return [Result("PCB-VIS-001", FAIL,
                   f"{label}: {len(fs)} visible defect(s) from the vision pass over the renders",
                   violations=vs, evidence=[fpath])]
