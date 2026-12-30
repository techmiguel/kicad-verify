"""Seeded-defect bench: plant one defect at a time in each negative control and ask `ship` about it.

    python bench/seed.py bench/boards.yaml --work /tmp/seed [--only a,b] [--jobs 4] [--results docs/RESULTS.md]

For every board marked negative_control (fabricated and reported working by its owner), the clean
board is shipped once as the baseline; then each operator of kicadverify.seeding is applied to a
fresh copy and shipped again. A seeded defect is caught when the shipped copy has a FAIL finding the
baseline lacks, under a requirement that blocks the fab gate, and the finding names the part the
operator changed (or, for an operator that changes no part, comes from the checks that own that kind
of defect). Needs kicad-cli (KICAD_CLI) and the boards fetched (`kicadverify bench --fetch`).
"""
import argparse
import datetime
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from kicadverify import bench, seeding  # noqa: E402

# for operators that name no part: the checks that own the defect
OWNERS = {
    "track_too_thin": {"FAB-DFM-001", "PCB-DRC-001", "PCB-WIDTH-001"},
    "via_drill_tiny": {"FAB-DFM-001", "PCB-DRC-001"},
    "copper_at_edge": {"FAB-DFM-001", "PCB-DRC-001"},
    "outline_gap": {"PCB-DRC-001", "FAB-PKG-001", "FAB-DFM-001", "FAB-GERBER-001", "PCB-KEEPOUT-001"},
}
OPS = set()
START, END = "<!-- seeded:start -->", "<!-- seeded:end -->"
SKIP = shutil.ignore_patterns(".git", "reports", "ship", "*.kicad_prl", "_autosave*", "*-backups")


def _pcb(root, entry):
    pro = entry.get("board")
    if pro:
        return root / Path(pro).with_suffix(".kicad_pcb")
    found = sorted(root.glob("*.kicad_pcb"))
    return found[0] if found else None


def _ship(d, out):
    env = dict(os.environ)
    r = subprocess.run([sys.executable, "-m", "kicadverify", "ship", str(d), "--out", str(out)], capture_output=True,
                       text=True, timeout=1800, env=env, cwd=str(HERE.parent))
    rep_path = out / "verify_report.json"
    if not rep_path.exists():
        return None, (r.stdout + r.stderr)[-600:]
    return json.loads(rep_path.read_text(encoding="utf-8")), None


def fails(rep):
    """{(check, key): text} of every FAIL finding."""
    out = {}
    for res in rep["results"]:
        if res["status"] != "FAIL":
            continue
        for v in res.get("violations") or [{"key": "-", "text": res.get("detail", "")}]:
            if v.get("status", "FAIL") == "FAIL":
                out[(res["check"], v["key"])] = v["text"]
    return out


def blocking_checks(rep):
    """Check-id patterns of the FAILED requirements that block the fab gate."""
    blk = {b["id"] for b in rep["verification"]["gates"]["fab"]["blockers"] if b["status"] == "FAILED"}
    return [p for v in rep["verification"]["requirements"] if v["id"] in blk for p in v.get("verified_by") or [v["id"]]]


def caught(op, names, base, rep):
    pats = blocking_checks(rep)
    new = {k: t for k, t in fails(rep).items() if k not in base}
    hits = []
    for (check, _key), text in new.items():
        if not any(fnmatch.fnmatchcase(check, p) for p in pats):
            continue
        named = any(re.search(rf"(?<![\w]){re.escape(n)}(?![\w])", text) for n in names)
        if named or (not names and check in OWNERS.get(op, set())):
            hits.append(f"{check}: {text[:160]}")
    return hits, len(new)


def run_board(entry, root, work):
    pcb = _pcb(root, entry)
    rows = []
    if not pcb or not pcb.exists():
        return [{"board": entry["name"], "op": None, "error": "no .kicad_pcb"}]
    text = pcb.read_text(encoding="utf-8")
    bdir = work / entry["name"]
    if bdir.exists():
        shutil.rmtree(bdir)
    clean = bdir / "clean"
    shutil.copytree(root, clean, ignore=SKIP)
    base_rep, err = _ship(clean, bdir / "clean_pkg")
    if not base_rep:
        return [{"board": entry["name"], "op": None, "error": f"baseline ship failed: {err}"}]
    base = fails(base_rep)
    rel = pcb.relative_to(root)
    for op in seeding.OPERATORS:
        if OPS and op not in OPS:
            continue
        got = seeding.apply(op, text)
        row = {"board": entry["name"], "op": op, "family": seeding.OPERATORS[op][1]}
        if not got:
            rows.append({**row, "applied": False})
            continue
        new_text, what, names = got
        d = bdir / op
        shutil.copytree(clean, d, ignore=SKIP)
        (d / rel).write_text(new_text, encoding="utf-8")
        rep, err = _ship(d, bdir / f"{op}_pkg")
        if not rep:
            rows.append({**row, "applied": True, "what": what, "error": err, "caught": False})
            continue
        hits, nnew = caught(op, names, base, rep)
        rows.append({**row, "applied": True, "what": what, "caught": bool(hits), "hits": hits[:5], "new_fails": nnew})
        shutil.rmtree(d, ignore_errors=True)
    return rows


def summary(rows):
    done = [r for r in rows if r.get("applied") and not r.get("error")]
    k, n = sum(r["caught"] for r in done), len(done)
    by = {}
    for r in done:
        f = by.setdefault(r["op"], [0, 0])
        f[0] += r["caught"]
        f[1] += 1
    return {"caught": k, "seeded": n, "ci": bench.wilson(k, n), "by_op": by,
            "boards": len({r["board"] for r in rows}), "errors": [r for r in rows if r.get("error")],
            "missed": [r for r in done if not r["caught"]]}


def markdown(s, commit=None):
    lo, hi = s["ci"]
    lines = [f"Seeded-defect run: {datetime.date.today().isoformat()}"
             + (f", kicad-verify commit `{commit}`" if commit else "") + f", {s['boards']} negative-control boards, "
             f"{len(seeding.OPERATORS)} operators ({s['seeded']} defects planted where they apply).", "",
             f"`kicadverify ship` stopped {s['caught']} of {s['seeded']} "
             f"({100 * s['caught'] / max(1, s['seeded']):.0f}%, 95% CI {100 * lo:.0f}-{100 * hi:.0f}%).", "",
             "| Defect planted | Stopped |", "|---|---|"]
    for op, (k, n) in s["by_op"].items():
        lines.append(f"| {op.replace('_', ' ')} | {k}/{n} |")
    if s["missed"]:
        lines += ["", "Missed:"] + [f"- {r['board']}, {r['op']}: {r['what']}" for r in s["missed"]]
    return "\n".join(lines) + "\n"


def write_results(path, block):
    path = Path(path)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    new = f"{START}\n{block}{END}"
    if START in text and END in text:
        text = text[:text.index(START)] + new + text[text.index(END) + len(END):]
    else:
        text = text.rstrip("\n") + "\n\n" + new + "\n"
    path.write_text(text, encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("manifest")
    ap.add_argument("--work", default="/tmp/kicadverify-seed")
    ap.add_argument("--only")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--ops", help="only these operators (comma-separated)")
    ap.add_argument("--results", help="write the rates block into this Markdown file")
    a = ap.parse_args(argv)
    OPS.update(a.ops.split(",") if a.ops else ())
    m = bench.load(a.manifest)
    root = bench._root(m, Path(a.manifest))
    only = set(a.only.split(",")) if a.only else None
    boards = [e for e in m["boards"] if e.get("role") == "negative_control" and (not only or e["name"] in only)]
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        rows = [r for rs in ex.map(lambda e: run_board(e, root / e["path"], work), boards) for r in rs]
    s = summary(rows)
    (work / "seeded.json").write_text(json.dumps({"rows": rows, "summary": {k: v for k, v in s.items()
                                                                             if k != "missed"}}, indent=1),
                                      encoding="utf-8")
    head = subprocess.run(["git", "-C", str(HERE.parent), "rev-parse", "--short", "HEAD"], capture_output=True,
                          text=True).stdout.strip() or None
    md = markdown(s, head)
    print(md)
    for e in s["errors"]:
        print(f"error: {e['board']} {e.get('op')}: {e['error'][:300]}", file=sys.stderr)
    if a.results:
        write_results(a.results, md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
