"""Stage 5: run kicad-verify (frozen commit) on the before and after design of each corpus pair.
A defect is caught when a finding that names one of its refs is in the before report and gone after."""

import json
import os
import re
import subprocess
import sys
import tempfile
import shutil
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import diff as D

KV = sys.argv[1]
OUT = sys.argv[2]
BASE = os.environ.get("FIXBENCH_DIR", "fixbench-work")
env = dict(os.environ, PYTHONPATH=KV)  # KICAD_CLI, KICAD10_SYMBOL_DIR and the rest come from the caller


def norm(f):
    """A finding without its measured numbers, to find the same finding after the fix."""
    return f["check"], re.sub(r"\d+(\.\d+)?\s*mm|\d+(\.\d+)?%", "#", f["text"])


def findings(rep):
    out = []
    for r in rep.get("results", []):
        if r["status"] not in ("FAIL", "WARN"):
            continue
        vs = r.get("violations") or []
        for v in vs:
            st = v.get("status") or r["status"]
            out.append({"check": r["check"], "status": st, "text": v.get("text") if isinstance(v, dict) else str(v)})
        if not vs:
            out.append({"check": r["check"], "status": r["status"], "text": r.get("detail") or ""})
    return out


def run(c, tag, sha, tmp):
    d = f"{BASE}/repos/{c['repo'].replace('/', '__')}"
    dest = f"{tmp}/{tag}"
    if not D.extract(d, sha, c["project"], dest):
        return None
    proj = os.path.join(dest, c["project"]) if c["project"] else dest
    pro = c["schematic"][: -len(".kicad_sch")] + ".kicad_pro"
    subprocess.run(
        [sys.executable, "-m", "kicadverify", "init", proj, "--board", os.path.join(dest, pro)],
        env=env,
        cwd=KV,
        capture_output=True,
        timeout=600,
    )
    r = subprocess.run(
        [sys.executable, "-m", "kicadverify", "verify", proj, "--json"],
        env=env,
        cwd=KV,
        capture_output=True,
        text=True,
        timeout=1500,
    )
    try:
        i = r.stdout.index("{")
        return json.loads(r.stdout[i:])
    except Exception:
        return None


def one(c):
    tmp = tempfile.mkdtemp(dir=BASE + "/tmp")
    try:
        b = run(c, "before", c["parent"], tmp)
        a = run(c, "after", c["commit"], tmp)
    except Exception:
        b = a = None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if b is None:
        return {"id": c["id"], "error": "before did not run"}
    fb = findings(b)
    fa = findings(a) if a else []
    refs = c["defect_refs"]
    pat = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(map(re.escape, refs)) + r")(?![0-9])") if refs else None
    after_keys = {norm(f) for f in fa}
    hits = [f for f in fb if pat and pat.search(f["text"]) and (a is None or norm(f) not in after_keys)]
    return {
        "id": c["id"],
        "after_ran": a is not None,
        "caught": [f for f in hits if f["status"] == "FAIL"][:8],
        "warned": [f for f in hits if f["status"] == "WARN"][:8],
        "n_fail_before": sum(f["status"] == "FAIL" for f in fb),
    }


if __name__ == "__main__":
    corpus = json.load(open(BASE + "/corpus.json"))
    with open(OUT, "w") as fo, ThreadPoolExecutor(4) as ex:
        for res in ex.map(one, corpus):
            fo.write(json.dumps(res) + "\n")
            fo.flush()
