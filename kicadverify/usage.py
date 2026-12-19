"""Token usage of the AI sessions driving a kicad-verify project.

kicad-verify itself is deterministic and consumes no tokens: the consumption
happens in the coding agent that uses it (Claude Code). That agent records the
per-message usage of its session in a transcript file, and the hooks installed
by `kicadverify install-claude` receive the transcript path on every event, so
this module keeps the running total next to the verification state:

- ``estimate``  an up-front estimate of the tokens this tool hands the agent
  (skill instructions, project configuration, hook and report text). It is a
  chars/4 approximation over text the tool writes, labelled as an estimate.
- ``sessions``  the actual usage, read incrementally from each session's
  transcript (input, output and the two cache buckets, plus message counts).

The state lives in ``verification/pcb/usage.json``; ``kicadverify tokens PATH``
prints the estimate against the running consumption.
"""
import json
import time
from pathlib import Path

from . import config

CHARS_PER_TOKEN = 4            # plain-text approximation; the estimate is labelled as one
HOOK_ALLOWANCE_CHARS = 2000    # session-start note and per-run hook messages
REPORT_ALLOWANCE_CHARS = 6000  # one --fast report handed back, before it exists
CONFIG_FILES = ("design_intent.md", "pins.yaml", "requirements.yaml", "project.yaml")
FIELDS = ("input", "output", "cache_read", "cache_creation")
_TRANS_FIELDS = {"input": "input_tokens", "output": "output_tokens",
                 "cache_read": "cache_read_input_tokens",
                 "cache_creation": "cache_creation_input_tokens"}


def usage_path(root):
    return Path(root) / config.DIRNAME / "usage.json"


def _fmt(n):
    return f"{n / 1000:.1f}k" if n >= 10_000 else str(n)


def estimate_context(root):
    """Estimate, in tokens, the text this tool hands the agent: the skill
    instructions, the project configuration it is told to read or fill, and
    the hook messages and one fast report. A chars/4 approximation."""
    skills = 0
    for md in sorted((config.DATA / "claude" / "skills").glob("*/SKILL.md")):
        skills += md.stat().st_size
    base = Path(root) / config.DIRNAME
    project = sum(p.stat().st_size for p in (base / n for n in CONFIG_FILES) if p.is_file())
    allowances = HOOK_ALLOWANCE_CHARS + REPORT_ALLOWANCE_CHARS
    chars = skills + project + allowances
    return {"tokens": (chars + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN,
            "chars": chars, "skills_chars": skills, "project_chars": project,
            "allowances_chars": allowances}


def _read_new_lines(path, offset):
    """Read complete new lines from a JSONL transcript from byte `offset`.
    Returns (lines, new_offset); an incomplete trailing line is left for the
    next read."""
    with open(path, "rb") as f:
        f.seek(offset)
        chunk = f.read()
    if not chunk:
        return [], offset
    lines, consumed = [], 0
    parts = chunk.split(b"\n")
    for raw in parts[:-1]:                       # complete lines end at their newline
        consumed += len(raw) + 1
        _append(lines, raw)
    tail = parts[-1]                             # a final line may lack the newline
    if tail.strip() and _append(lines, tail) is not None:
        consumed += len(tail)
    return lines, offset + consumed


def _append(lines, raw):
    try:
        obj = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return None
    if isinstance(obj, dict):
        lines.append(obj)
    return obj


def _usage_of(line):
    """Per-message usage from a transcript line, or None when it has none."""
    if line.get("type") != "assistant":
        return None
    u = (line.get("message") or {}).get("usage")
    if not isinstance(u, dict):
        return None
    out = {k: int(u.get(f, 0) or 0) for k, f in _TRANS_FIELDS.items()}
    return out if any(out.values()) else None


def load(root):
    try:
        st = json.loads(usage_path(root).read_text(encoding="utf-8"))
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def save(root, st):
    try:
        p = usage_path(root)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(st, indent=1, sort_keys=True), encoding="utf-8")
    except OSError:
        pass  # usage accounting must never break a hook or a verification


def update(root, payload):
    """Hook entry point: fold the new transcript lines into the running state."""
    st = load(root)
    st.setdefault("schema", 1)
    st.setdefault("sessions", {})
    transcript = (payload or {}).get("transcript_path")
    sid = str((payload or {}).get("session_id") or "unknown")
    if transcript:
        sess = st["sessions"].setdefault(sid, dict.fromkeys(FIELDS, 0) | {"messages": 0, "offset": 0})
        try:
            lines, offset = _read_new_lines(transcript, int(sess.get("offset", 0)))
            for line in lines:
                u = _usage_of(line)
                if u:
                    for k in FIELDS:
                        sess[k] = sess.get(k, 0) + u[k]
                    sess["messages"] = sess.get("messages", 0) + 1
            sess["offset"] = offset
            sess["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        except OSError:
            pass
    sessions = st["sessions"]
    tot = {k: sum(s.get(k, 0) for s in sessions.values()) for k in FIELDS}
    st["totals"] = tot | {"messages": sum(s.get("messages", 0) for s in sessions.values())}
    st["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    save(root, st)
    return st


def record_estimate(root, est=None):
    st = load(root)
    st["estimate"] = est or estimate_context(root)
    save(root, st)
    return st


def usage_line(root, st=None):
    """One line for reports and hook messages."""
    st = st or load(root)
    est = (st.get("estimate") or {}).get("tokens")
    tot = st.get("totals") or {}
    if not any(tot.get(k) for k in FIELDS):
        if est:
            return f"tokens: ~{_fmt(est)} estimated for this tool's context; no session usage recorded yet"
        return "tokens: no usage recorded yet"
    used = sum(tot.get(k, 0) for k in FIELDS)
    detail = (f"in {_fmt(tot.get('input', 0))}, out {_fmt(tot.get('output', 0))}"
              + (f", cache-read {_fmt(tot['cache_read'])}" if tot.get("cache_read") else "")
              + (f", cache-write {_fmt(tot['cache_creation'])}" if tot.get("cache_creation") else ""))
    line = (f"tokens: ~{_fmt(est)} estimated, {used} used ({detail})" if est
            else f"tokens: {used} used ({detail})")
    if est:
        line += f", {100.0 * used / est:.0f}% of the estimate"
    return line


def summary(root):
    st = load(root)
    est = st.get("estimate") or {}
    lines = []
    if est:
        lines.append(f"estimate   ~{_fmt(est['tokens'])} tokens"
                     f"  (skills {est.get('skills_chars', 0)} chars, project config "
                     f"{est.get('project_chars', 0)} chars, allowances {est.get('allowances_chars', 0)} chars;"
                     f" chars/{CHARS_PER_TOKEN}, approximate)")
    else:
        lines.append("estimate   none recorded yet (recorded by the session-start hook)")
    sessions = st.get("sessions") or {}
    tot = st.get("totals") or {}
    if sessions:
        lines.append("sessions   " + "  ".join(
            f"{label}={_fmt(v)}" for label, v in
            (("input", tot.get("input", 0)), ("output", tot.get("output", 0)),
             ("cache-read", tot.get("cache_read", 0)), ("cache-write", tot.get("cache_creation", 0)),
             ("messages", tot.get("messages", 0)))))
        for sid, s in sorted(sessions.items(), key=lambda kv: kv[1].get("updated", "")):
            used = sum(s.get(k, 0) for k in FIELDS)
            lines.append(f"  {sid[:8]}  updated {s.get('updated', '?')}  "
                         f"{_fmt(used)} tokens over {s.get('messages', 0)} messages")
    else:
        lines.append("sessions   none recorded yet")
    lines.append(usage_line(root, st))
    return "\n".join(lines)
