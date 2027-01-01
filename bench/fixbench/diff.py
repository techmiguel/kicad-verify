"""Stage 3: electrical diff of each candidate fix (schematic netlist before/after). Output: pairs.jsonl"""

import json
import os
import subprocess
import sys
import tempfile
import shutil
import hashlib
from concurrent.futures import ThreadPoolExecutor

from kicadverify import netlist  # noqa: E402  (the kicad-verify under test, from PYTHONPATH)

BASE = os.environ.get("FIXBENCH_DIR", "fixbench-work")


def git(d, *a, **k):
    return subprocess.run(["git", *a], cwd=d, capture_output=True, text=k.get("text", True), timeout=600)


def roots(d, sha, changed):
    files = git(d, "ls-tree", "-r", "--name-only", sha).stdout.splitlines()
    pros = [f for f in files if f.endswith(".kicad_pro")]
    out = set()
    for c in changed:
        best = None
        for p in pros:
            pd = os.path.dirname(p)
            if (c.startswith(pd + "/") or pd == "") and (best is None or len(pd) > len(os.path.dirname(best))):
                best = p
        if best:
            sch = best[: -len(".kicad_pro")] + ".kicad_sch"
            if sch in files:
                out.add((os.path.dirname(best), sch))
    return sorted(out)


def extract(d, sha, sub, dest):
    os.makedirs(dest, exist_ok=True)
    a = subprocess.run(["git", "archive", sha, sub or "."], cwd=d, capture_output=True, timeout=600)
    if a.returncode:
        return False
    t = subprocess.run(["tar", "x", "-C", dest], input=a.stdout, capture_output=True)
    return t.returncode == 0


def partners(nl):
    out = {}
    for pins in nl["nets"].values():
        keys = [(p["ref"], p["pin"]) for p in pins]
        for k in keys:
            out[k] = frozenset(x for x in keys if x != k)
    return out


def compare(a, b):
    ra, rb = set(a["components"]), set(b["components"])
    common = ra & rb
    pa, pb = partners(a), partners(b)
    changed = []
    for k in set(pa) | set(pb):
        if k[0] not in common:
            continue
        x = {p for p in pa.get(k, frozenset()) if p[0] in common}
        y = {p for p in pb.get(k, frozenset()) if p[0] in common}
        if x != y:
            changed.append(
                {
                    "pin": f"{k[0]}.{k[1]}",
                    "lost": sorted(f"{r}.{p}" for r, p in x - y)[:6],
                    "gained": sorted(f"{r}.{p}" for r, p in y - x)[:6],
                }
            )
    parts = []
    for r in sorted(common):
        ca, cb = a["components"][r], b["components"][r]
        for f in ("value", "footprint", "lib", "part"):
            if (ca.get(f) or "") != (cb.get(f) or ""):
                parts.append({"ref": r, "field": f, "before": ca.get(f), "after": cb.get(f)})
        pna = {n: (v or {}).get("name") for n, v in (ca.get("pins") or {}).items()}
        pnb = {n: (v or {}).get("name") for n, v in (cb.get("pins") or {}).items()}
        if pna and pnb and pna != pnb and ca.get("part") == cb.get("part"):
            parts.append(
                {
                    "ref": r,
                    "field": "pin_names",
                    "before": str(sorted(pna.items()))[:300],
                    "after": str(sorted(pnb.items()))[:300],
                }
            )
    return {
        "pins": sorted(changed, key=lambda c: c["pin"]),
        "parts": parts,
        "added": sorted(rb - ra),
        "removed": sorted(ra - rb),
        "n_parts": len(common),
    }


def one(c):
    d = f"{BASE}/repos/{c['repo'].replace('/', '__')}"
    changed = git(d, "diff-tree", "--no-commit-id", "--name-only", "-r", c["parent"], c["commit"]).stdout.splitlines()
    ch = [f for f in changed if f.endswith((".kicad_sch", ".kicad_pcb"))]
    if not ch or not any(f.endswith(".kicad_sch") for f in ch):
        return None
    rs = roots(d, c["commit"], [f for f in ch if f.endswith(".kicad_sch")])
    if len(rs) != 1:
        return None
    sub, sch = rs[0]
    tmp = tempfile.mkdtemp(dir=BASE + "/tmp")
    try:
        nls = []
        for tag, sha in (("before", c["parent"]), ("after", c["commit"])):
            dest = f"{tmp}/{tag}"
            if not extract(d, sha, sub, dest):
                return None
            p = f"{dest}/{sch}"
            if not os.path.exists(p):
                return None
            try:
                nl = netlist.load(p, f"{dest}/.nl")
            except Exception:
                nl = None
            if not nl:
                return None
            nls.append(nl)
        diff = compare(*nls)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    n = len(diff["pins"]) + len(diff["parts"])
    c = {**c, "project": sub, "schematic": sch, "files": ch, "diff": diff}
    c["id"] = hashlib.sha1(f"{c['repo']}@{c['commit']}".encode()).hexdigest()[:10]
    c["keep"] = (
        1 <= n <= 40
        and len(diff["added"]) + len(diff["removed"]) <= 8
        and (diff["n_parts"] == 0 or sum(1 for p in diff["parts"] if p["field"] == "value") < 0.3 * diff["n_parts"])
    )
    return c


if __name__ == "__main__":
    os.makedirs(BASE + "/tmp", exist_ok=True)
    cands = [json.loads(line) for line in open(f"{BASE}/candidates.jsonl")]
    done = set()
    if os.path.exists(f"{BASE}/pairs.jsonl"):
        done = {json.loads(line)["commit"] for line in open(f"{BASE}/pairs.jsonl")}
    todo = [c for c in cands if c["commit"] not in done]
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(todo)
    # one repo's commits spread out: take round-robin across repos so early pairs cover many repos
    by = {}
    for c in todo:
        by.setdefault(c["repo"], []).append(c)
    order = []
    while any(by.values()):
        for r in list(by):
            if by[r]:
                order.append(by[r].pop(0))
    kept = 0
    with open(f"{BASE}/pairs.jsonl", "a") as fo, open(f"{BASE}/diff.log", "a") as lg, ThreadPoolExecutor(4) as ex:
        for c, res in zip(order[:limit], ex.map(one, order[:limit]), strict=True):
            rec = res or {**c, "keep": False, "diff": None}
            fo.write(json.dumps(rec) + "\n")
            fo.flush()
            kept += bool(rec["keep"])
            lg.write(f"{c['repo']} {c['commit'][:7]} keep={rec['keep']}\n")
            lg.flush()
    print("kept", kept)
