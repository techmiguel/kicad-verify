"""Errata bench: defects that board owners and reviewers reported in public issues, run through `ship`.

    python bench/errata.py bench/errata.yaml --work /tmp/errata [--only ID,ID] [--jobs 4] [--results docs/RESULTS.md]

Each erratum names a public KiCad project, the issue that reported a defect, the last commit before the
report (the board as the reporter saw it) and the board file. Its family and whether that family is in
kicad-verify's stated coverage (`scope`) were written down before any run, from docs/COVERAGE.md, so the
score cannot be tuned after the fact. The board is shipped as an outsider would ship it: `init`, then
`ship --fab jlcpcb`, with no project configuration.

An erratum is caught when a FAIL finding under a requirement that blocks the fab gate matches one of its
`match` patterns (the part, pin or net the issue names). Patterns can match a finding about something
else on the same part, so every automatic catch is read by hand and recorded in `confirmed` with what the
finding says; only confirmed catches count. A WARN that names the defect is reported apart, also confirmed
by hand (`confirmed.warned`): it does not stop the order.
"""
import argparse
import datetime
import json
import math
import os
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from seed import blocking_checks, fails  # noqa: E402

START, END = "<!-- errata:start -->", "<!-- errata:end -->"
GIT_ENV = {**os.environ, "GIT_LFS_SKIP_SMUDGE": "1", "GIT_TERMINAL_PROMPT": "0"}


def load(path):
    m = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if m.get("schema") != "errata@1":
        raise SystemExit(f"{path}: schema must be errata@1")
    root = (Path(path).parent / m.get("root", "../.bench-pool/errata")).resolve()
    return m, root


def _git(*a, cwd=None, timeout=900):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, timeout=timeout, env=GIT_ENV)


def checkout(e, root):
    """A worktree of the erratum's repository at its commit; returns the board's directory."""
    repo = e["issue"].split("/issues/")[0].removeprefix("https://github.com/")
    clone = root / repo.replace("/", "__")
    if not (clone / ".git").exists():
        clone.parent.mkdir(parents=True, exist_ok=True)
        r = _git("clone", "-q", "--filter=blob:none", "--no-checkout", f"https://github.com/{repo}.git", str(clone))
        if r.returncode:
            raise RuntimeError("clone failed: " + r.stderr[-300:])
    wt = root / "work" / e["id"]
    head = _git("rev-parse", "HEAD", cwd=wt).stdout.strip() if wt.exists() else ""
    if head != e["commit"]:
        if wt.exists():
            _git("worktree", "remove", "--force", str(wt), cwd=clone)
        r = _git("worktree", "add", "-q", "--detach", str(wt), e["commit"], cwd=clone)
        if r.returncode:
            raise RuntimeError("checkout failed: " + r.stderr[-300:])
    return wt / Path(e["board"]).parent, Path(e["board"]).name


def _kv(*args, timeout=2400):
    return subprocess.run([sys.executable, "-m", "kicadverify", *args], capture_output=True, text=True,
                          timeout=timeout, cwd=str(HERE.parent))


def run_one(e, root, work):
    row = {k: e.get(k) for k in ("id", "issue", "family", "scope", "found_on")}
    try:
        d, pro = checkout(e, root)
    except Exception as x:  # noqa: BLE001 - a repository that cannot be fetched is reported, not fatal
        return {**row, "error": str(x)}
    if not (d / config_dir).joinpath("project.yaml").exists():
        r = _kv("init", str(d), "--board", str(d / pro))
        if r.returncode:
            return {**row, "error": "init: " + (r.stderr or r.stdout)[-300:]}
    out = work / e["id"]
    r = _kv("ship", str(d), "--fab", "jlcpcb", "--out", str(out))
    rep_path = out / "verify_report.json"
    if not rep_path.exists():
        return {**row, "error": "ship: " + (r.stdout + r.stderr)[-400:]}
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    man = json.loads((out / "ship.json").read_text(encoding="utf-8")) if (out / "ship.json").exists() else {}
    pats = [re.compile(p) for p in e["match"]]
    blocking = blocking_checks(rep)
    import fnmatch
    hits = [f"{c}: {t[:220]}" for (c, _k), t in fails(rep).items()
            if any(fnmatch.fnmatchcase(c, p) for p in blocking) and any(p.search(t) for p in pats)]
    warns = []
    for res in rep["results"]:
        for v in res.get("violations") or []:
            if (v.get("status") or res.get("status")) == "WARN" and any(p.search(v.get("text", "")) for p in pats):
                warns.append(f"{res['check']}: {v['text'][:220]}")
    return {**row, "verdict": man.get("verdict"), "auto_caught": bool(hits), "hits": hits[:6],
            "warned": bool(warns), "warns": warns[:4], "fails": len(fails(rep))}


config_dir = "verification/pcb"


def wilson(k, n, z=1.96):
    if not n:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, (c - h) / d), min(1.0, (c + h) / d))


def summary(m, rows):
    conf = {e["id"]: e.get("confirmed") for e in m["errata"]}
    ok = [r for r in rows if not r.get("error")]

    def caught(r):
        c = conf.get(r["id"])
        return bool(r.get("auto_caught")) and bool(c and c.get("caught"))

    def rate(sel):
        k, n = sum(caught(r) for r in sel), len(sel)
        lo, hi = wilson(k, n)
        return {"caught": k, "n": n, "ci": [round(lo, 3), round(hi, 3)]}
    fam = defaultdict(list)
    for r in ok:
        fam[r["family"]].append(r)
    return {
        "all": rate(ok),
        "in_scope": rate([r for r in ok if r["scope"] == "in"]),
        "out_of_scope": rate([r for r in ok if r["scope"] == "out"]),
        "fabricated": rate([r for r in ok if r["found_on"] == "fabricated"]),
        "warned_only": sum(1 for r in ok if not caught(r) and (conf.get(r["id"]) or {}).get("warned")),
        "not_ready": sum(1 for r in ok if r.get("verdict") == "NOT READY"),
        "by_family": {f: rate(v) for f, v in sorted(fam.items())},
        "errors": [{"id": r["id"], "error": r["error"][:200]} for r in rows if r.get("error")],
        "unconfirmed": [r["id"] for r in ok if r.get("auto_caught") and conf.get(r["id"]) is None],
        "repos": len({r["issue"].split("/issues/")[0] for r in ok}),
    }


def _pct(x):
    return f"{x['caught']}/{x['n']} ({100 * x['ci'][0]:.0f}-{100 * x['ci'][1]:.0f}%)" if x["n"] else "-"


def markdown(s, commit=None, date=None):
    L = [START, "",
         f"Errata bench (`bench/errata.yaml`), {s['all']['n']} public errata from {s['repos']} KiCad repositories, "
         f"each board shipped at the last commit before its report"
         + (f", kicad-verify {commit}" if commit else "") + (f", {date}" if date else "") + ".", "",
         "| Set | Caught (95% CI) |", "|---|---|",
         f"| All errata | {_pct(s['all'])} |",
         f"| In kicad-verify's stated coverage (pre-registered) | {_pct(s['in_scope'])} |",
         f"| Outside it | {_pct(s['out_of_scope'])} |",
         f"| Found on a fabricated board | {_pct(s['fabricated'])} |", "",
         f"{s['warned_only']} more were named only in a warning, which does not stop the order. "
         f"{s['not_ready']} of {s['all']['n']} boards came out NOT READY for some reason; only a FAIL that names "
         "the reported defect counts as caught.", "",
         "| Family | Caught |", "|---|---|"]
    L += [f"| {f} | {_pct(v)} |" for f, v in s["by_family"].items()]
    if s["errors"]:
        L += ["", "Not run: " + "; ".join(f"{x['id']} ({x['error'][:80]})" for x in s["errors"])]
    L += ["", END]
    return "\n".join(L)


def write_results(path, block):
    p = Path(path)
    t = p.read_text(encoding="utf-8")
    if START in t:
        t = t[:t.index(START)] + block + t[t.index(END) + len(END):]
    else:
        t = t.rstrip() + "\n\n## Errata bench\n\n" + block + "\n"
    p.write_text(t, encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("manifest")
    ap.add_argument("--work", required=True)
    ap.add_argument("--only", help="comma-separated ids")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--results", help="update this Markdown file's errata block")
    ap.add_argument("--rows", help="reuse rows from this JSON instead of running (to re-score after confirming)")
    ap.add_argument("--commit", help="the kicad-verify commit the rows were run with (default: HEAD)")
    ap.add_argument("--date", help="the date of the run (default: today)")
    a = ap.parse_args(argv)
    m, root = load(a.manifest)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    todo = [e for e in m["errata"] if not a.only or e["id"] in a.only.split(",")]
    if a.rows:
        rows = json.loads(Path(a.rows).read_text(encoding="utf-8"))
    else:
        with ThreadPoolExecutor(a.jobs) as ex:
            rows = list(ex.map(lambda e: run_one(e, root, work), todo))
        (work / "rows.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    for r in rows:
        mark = "ERR" if r.get("error") else ("HIT" if r.get("auto_caught") else ("warn" if r.get("warned") else "miss"))
        print(f"{mark:4} {r['id']:<38} {r['scope']:<3} {r['family']:<18} {r.get('verdict') or r.get('error', '')[:60]}")
        for h in r.get("hits") or []:
            print("       ", h[:200])
    s = summary(m, rows)
    print(json.dumps({k: v for k, v in s.items() if k != "by_family"}, indent=1))
    if a.results:
        sha = a.commit or subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                         cwd=str(HERE.parent)).stdout.strip()
        write_results(a.results, markdown(s, sha, a.date or datetime.date.today().isoformat()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
