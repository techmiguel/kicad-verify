"""Datasheet facts read by an extraction agent, one part at a time, and checked before use.

The agent (`claude -p`, read-only tools) reads the datasheet text and returns each package's pins, every
pin with a verbatim quote. kicad-verify keeps a pin only if its quote is in the datasheet's text and holds
the pin's number and name, so a misreading or an invented pin cannot reach a verdict. Results are cached
per datasheet and part, so each part is read once per machine, for every board that uses it."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import partdata as pd
from .config import DATA

PROMPT_VERSION = 2
SCHEMA = {
    "type": "object",
    "properties": {
        "part": {"type": "string"},
        "packages": {"type": "array", "items": {"type": "object", "properties": {
            "package": {"type": "string"},
            "pitch_mm": {"type": "number"}, "span_mm": {"type": "number"}, "dims_quote": {"type": "string"},
            "pins": {"type": "array", "items": {"type": "object", "properties": {
                "number": {"type": "string"}, "name": {"type": "string"}, "quote": {"type": "string"}},
                "required": ["number", "name", "quote"]}}},
            "required": ["package", "pins"]}},
    },
    "required": ["packages"],
}


def _norm(s):
    s = (s or "").replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-").replace("\u00b1", "-")
    return re.sub(r"\s+", " ", s).strip().lower()


def cache_path(pdf_path, part):
    h = hashlib.sha1(Path(pdf_path).read_bytes()).hexdigest()[:16]
    return pd.cache_dir() / "partfacts" / f"{h}-{pd.norm_part(part)[:40]}-v{PROMPT_VERSION}.json"


def verify(raw, text):
    """Keep only pins whose quote is in the datasheet text and shows the pin's number and name."""
    nt = _norm(text)
    flat = nt.replace(" ", "")
    out, dropped = [], 0
    for pk in (raw or {}).get("packages", []):
        pins = {}
        for p in pk.get("pins", []):
            q, num, name = _norm(p.get("quote")), str(p.get("number", "")).strip(), (p.get("name") or "").strip()
            ok = len(q) >= 3 and (q in nt or q.replace(" ", "") in flat)
            ok = ok and re.search(rf"(?<![0-9a-z]){re.escape(num.lower())}(?![0-9])", q) is not None
            ok = ok and pd.canon(name).lower().replace("-", "") in pd.canon(q).lower().replace("-", "")
            if ok and num not in pins:
                pins[num] = name
            else:
                dropped += 1
        if len(pins) >= 2:
            item = {"package": pk.get("package", ""), "pins": pins}
            item.update(_dims(pk, nt, flat))
            out.append(item)
    return out, dropped


def _num(x):
    return f"{float(x):g}"


def _dims(pk, nt, flat):
    """Lead pitch and lead span (tip to tip across the rows) of a package, kept only if the quote is in the
    datasheet text and shows each number."""
    q = _norm(pk.get("dims_quote"))
    if len(q) < 3 or not (q in nt or q.replace(" ", "") in flat):
        return {}
    out = {}
    for k in ("pitch_mm", "span_mm"):
        v = pk.get(k)
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        nums = [float(x) for x in re.findall(r"(?<![0-9.])\d+(?:\.\d+)?", q)]
        exact = re.search(rf"(?<![0-9.]){re.escape(_num(v))}0*(?![0-9])", q)
        # a nominal between a minimum and a maximum the drawing gives (5.80 6.20 -> 6.0)
        between = any(a < v < b and b - a <= 0.15 * v for a in nums for b in nums)
        if 0.2 <= v <= 30 and (exact or between):
            out[k] = v
    return out


def choose(packages, footprint, pads):
    """The package that matches the board's footprint: same package family, else the same pin count."""
    fam = pd.package_family(footprint or "")
    best = None
    for pk in packages:
        pf = pd.package_family(pk["package"])
        score = (2 if fam and pf and pd.same_package(fam, pf) else 0) + (1 if pads and len(pk["pins"]) in
                                                                         (pads, pads - 1) else 0)
        if best is None or score > best[0]:
            best = (score, pk)
    return best[1] if best and (best[0] > 0 or len(packages) == 1) else None


def read(pdf_path, part, footprint, pads, params, run=True):
    """Verified facts {"package", "pins", "source", "dropped"} for a part, from the cache or the agent."""
    cfg = (params or {}).get("parts") or {}
    cp = cache_path(pdf_path, part)
    text = pd.pdf_text(pdf_path)
    raw = None
    if cp.exists():
        try:
            raw = json.loads(cp.read_text())
        except Exception:
            raw = None
    if raw is None and run and shutil.which("claude"):
        raw = _run_agent(pdf_path, text, part, footprint, pads, cfg)
        if raw is not None:
            cp.parent.mkdir(parents=True, exist_ok=True)
            cp.write_text(json.dumps(raw, indent=1))
    if raw is None:
        return None
    pkgs, dropped = verify(raw, text)
    pk = choose(pkgs, footprint, pads)
    if not pk:
        return None
    return {"package": pk["package"], "pins": pk["pins"], "dropped": dropped,
            "pitch_mm": pk.get("pitch_mm"), "span_mm": pk.get("span_mm"),
            "source": f"{Path(pdf_path).name}, {pk['package']}"}


def _run_agent(pdf_path, text, part, footprint, pads, cfg):
    work = pd.cache_dir() / "partfacts" / "work"
    work.mkdir(parents=True, exist_ok=True)
    tf = work / (hashlib.sha1(text.encode()).hexdigest()[:16] + ".txt")
    tf.write_text(text, encoding="utf-8")
    prompt = (DATA / "partfacts_prompt.md").read_text(encoding="utf-8").format(
        part=part, footprint=footprint, pads=pads, text_file=tf.name, pdf_file=str(pdf_path))
    cmd = [shutil.which("claude"), "-p", "--model", cfg.get("agent_model", "sonnet"), "--output-format", "json",
           "--json-schema", json.dumps(SCHEMA), "--no-session-persistence", "--allowedTools", "Read", "Grep"]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=str(work), input=prompt, capture_output=True, text=True,
                           timeout=float(cfg.get("agent_timeout_s", 600)), encoding="utf-8", errors="replace",
                           env=dict(os.environ, KICADVERIFY_AGENT="partfacts"))
        out = json.loads(p.stdout)
    except Exception:
        return None
    raw = out.get("structured_output")
    if raw is None:
        try:
            raw = json.loads(out.get("result") or "")
        except Exception:
            return None
    raw["_meta"] = {"seconds": round(time.time() - t0, 1), "cost_usd": out.get("total_cost_usd"),
                    "prompt_version": PROMPT_VERSION}
    return raw
