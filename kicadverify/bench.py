"""The labelled bench: boards with known verdicts, the tool scored against them.

A bench manifest lists boards (local paths), the real defects hand-verified on them, the
findings known to be noise, and per-board checks to ignore (environment-dependent ones the
machine cannot run, or verdicts a human settled and the tool is not expected to overturn).
Every run executes the deterministic verifier on each board and scores it: recall over the
labelled defects, how much known noise still FAILs, and findings nobody has labelled yet --
those are tomorrow's labels, reported, never silently dropped.
"""

import json
import os
from pathlib import Path

import yaml

from . import config
from .agent import findings as pack_findings
from .cli import checks as run_checks
from .report import FAIL


class BoardError(RuntimeError):
    """A board the bench cannot run (missing path, uninitialised, no board chosen)."""


def load(path):
    """Reads and validates a bench manifest."""
    path = Path(path)
    m = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if str(m.get("schema", "")) != "kicad-verify/bench@1":
        raise BoardError(f"{path}: schema must be 'kicad-verify/bench@1'")
    boards = m.get("boards") or []
    if not boards:
        raise BoardError(f"{path}: no boards listed")
    for i, b in enumerate(boards):
        if not b.get("name") or not b.get("path"):
            raise BoardError(f"{path}: boards[{i}] needs name and path")
        if not Path(b["path"]).is_absolute():  # relative paths live under the manifest's `root:`
            b["path"] = str(_root(m, path) / b["path"])
        if m.get("strict") and "strict" not in b:
            b["strict"] = True
        if b.get("role") not in (None, "board", "negative_control"):
            raise BoardError(f"{path}: boards[{i}].role must be board or negative_control")
        for kind in ("defects", "noise", "intended"):
            for lab in (b.get("expect") or {}).get(kind) or []:
                if not lab.get("check"):
                    raise BoardError(f"{path}: boards[{i}] {kind} label needs check")
    return m


def _root(m, manifest_path):
    """The folder relative board paths live under: `root:` as written when absolute, else relative
    to the manifest's own folder, so a manifest kept in the repository runs from any directory."""
    root = Path(m.get("root", ".")).expanduser()
    return root if root.is_absolute() else (Path(manifest_path).resolve().parent / root)


def fetch(manifest_path, only=None, git="git"):
    """Clones each board's `source` at its pinned `commit` under the manifest's root. A board
    without a commit is skipped and named: an unpinned board is not reproducible. Returns
    (fetched, skipped) lists of board names; an existing checkout at the right commit is kept."""
    import subprocess
    env = {**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"}  # board files are plain text; LFS holds media
    m = load(manifest_path)
    fetched, skipped = [], []
    for b in m["boards"]:
        if only and b["name"] not in only:
            continue
        src, sha = b.get("source"), b.get("commit")
        if not src or not sha:
            skipped.append(b["name"])
            continue
        dest = Path(b["path"])
        if not (dest / ".git").exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([git, "init", "-q", str(dest)], check=True)
            subprocess.run([git, "-C", str(dest), "remote", "add", "origin", src], check=True)
        head = subprocess.run([git, "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True)
        if head.returncode == 0 and head.stdout.strip().startswith(sha):
            fetched.append(b["name"])
            continue
        subprocess.run([git, "-C", str(dest), "fetch", "-q", "--depth", "1", "origin", sha], check=True, env=env)
        subprocess.run([git, "-C", str(dest), "checkout", "-q", "FETCH_HEAD"], check=True, env=env)
        fetched.append(b["name"])
    return fetched, skipped


def _hits(label, fnd):
    """Findings a label matches: same check, and `match` (given) inside the text."""
    want = (label.get("match") or "").casefold()
    return [f for f in fnd if f["check"] == label["check"] and (not want or want in f["text"].casefold())]


def score_board(entry, fnd):
    """Scores one board's findings against its labels."""
    labeled_checks = set()
    defects = []
    for lab in (entry.get("expect") or {}).get("defects") or []:
        hits = _hits(lab, fnd)
        defects.append({**{k: lab.get(k) for k in ("check", "match")},
                        "caught": bool(hits), "finding": hits[0]["id"] if hits else None})
        labeled_checks.add(lab["check"])
    noise = []
    for lab in (entry.get("expect") or {}).get("noise") or []:
        hits = [f for f in _hits(lab, fnd) if f["status"] == FAIL]
        noise.append({**{k: lab.get(k) for k in ("check", "match")},
                      "leaked": bool(hits), "finding": hits[0]["id"] if hits else None})
        labeled_checks.add(lab["check"])
    intended, claimed = [], set()
    for lab in (entry.get("expect") or {}).get("intended") or []:
        hits = _hits(lab, fnd)
        intended.append({**{k: lab.get(k) for k in ("check", "match")}, "found": bool(hits)})
        claimed.update(f["id"] for f in hits)
    ignore = set(entry.get("ignore_checks") or [])
    extra = [f for f in fnd if f["check"] not in labeled_checks | ignore and f["id"] not in claimed]
    caught = sum(1 for d in defects if d["caught"])
    leaked = sum(1 for n in noise if n["leaked"])
    ok = (caught == len(defects)) and not leaked
    # strict: every FAIL on the board is accounted for by a label (defect, noise or intended), so
    # a new false alarm fails the bench instead of joining the unlabelled pile
    labelled_ids = {f["id"] for lab in ((entry.get("expect") or {}).get("defects") or [])
                    + ((entry.get("expect") or {}).get("noise") or []) for f in _hits(lab, fnd)} | claimed
    unlabelled_fails = [f for f in fnd if f["status"] == FAIL and f["check"] not in ignore
                        and f["id"] not in labelled_ids]
    if entry.get("strict"):
        ok = ok and not unlabelled_fails
    if entry.get("role") == "negative_control":
        # a known-good board must not FAIL on anything unexplained; review-note WARNs are fine
        ok = ok and sum(1 for f in extra if f["status"] == "FAIL") <= int(entry.get("tolerated", 0))
    return {"name": entry["name"], "role": entry.get("role") or "board",
            "defects": defects, "noise": noise, "intended": intended, "extra": extra,
            "unlabelled_fails": [f["text"] for f in unlabelled_fails] if entry.get("strict") else [],
            "recall": [caught, len(defects)], "leak": [leaked, len(noise)],
            "passed": ok}


def default_run(entry, mode, init_missing=False):
    """The deterministic run: verify the board, return its findings pack."""
    root = Path(entry["path"]).expanduser().resolve()
    if not root.is_dir():
        raise BoardError(f"{entry['name']}: no such directory: {root}")
    if not (root / config.DIRNAME / "project.yaml").exists():
        if not init_missing:
            raise BoardError(f"{entry['name']}: not initialised (run kicadverify init, or bench --init)")
        hint = entry.get("board")
        board = (root / hint).resolve() if hint else None
        if hint and not (board and board.exists()):
            raise BoardError(f"{entry['name']}: board hint {hint} not found under {root}")
        config.init_project(root, board=board)
    proj = config.load_project(root)
    if not config.discover(root) and not entry.get("board"):
        raise BoardError(f"{entry['name']}: several boards and no hint (board: in the manifest)")
    if entry.get("board"):
        pro = (root / entry["board"]).resolve()
        if str(pro.relative_to(root)).replace(os.sep, "/") != (proj["project"].get("board") or ""):
            config.set_board(root, pro)
            proj = config.load_project(root)
    det, _designs, _kh = run_checks(root, proj, mode)
    return pack_findings(det)


def run(manifest, mode="full", run_board=None, init_missing=False, only=None,
        cache_dir=None, fresh=False):
    """Runs every board and scores it. run_board(entry, mode) returns the findings pack.

    With cache_dir, each board's findings pack is saved there (one JSON per board) and reused
    on the next run unless fresh is set: re-labelling a board then costs nothing.
    """
    m = manifest if isinstance(manifest, dict) else load(manifest)
    cache_dir = Path(cache_dir) if cache_dir else None
    results = []
    for entry in m["boards"]:
        if only and entry["name"] not in only:
            continue
        # a label can hold for one mode only (ERC and DRC findings exist only in full mode)
        entry = {**entry, "expect": {k: [lab for lab in (v or []) if lab.get("mode") in (None, mode)]
                                     for k, v in (entry.get("expect") or {}).items()}}
        cache = cache_dir / f"{entry['name']}.json" if cache_dir else None
        try:
            if cache and cache.exists() and not fresh:
                fnd = json.loads(cache.read_text(encoding="utf-8"))
            else:
                fnd = (run_board or (lambda e, md: default_run(e, md, init_missing)))(entry, mode)
                if cache:
                    cache_dir.mkdir(parents=True, exist_ok=True)
                    cache.write_text(json.dumps(fnd, indent=1, ensure_ascii=False), encoding="utf-8")
        except BoardError as e:
            results.append({"name": entry["name"], "error": str(e), "passed": False})
            continue
        results.append(score_board(entry, fnd))
    return summarize(m, results)


def summarize(m, results):
    c = [sum(r["recall"][0] for r in results if "recall" in r),
         sum(r["recall"][1] for r in results if "recall" in r)]
    lk = [sum(r["leak"][0] for r in results if "leak" in r),
          sum(r["leak"][1] for r in results if "leak" in r)]
    extras = sum(len(r.get("extra", [])) for r in results)
    failed = [r["name"] for r in results if not r.get("passed")]
    return {"manifest": m, "results": results,
            "recall": c, "leak": lk, "extras": extras, "failed": failed}


def write_report(out_dir, s):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "bench-report.json").write_text(
        json.dumps(s, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    lines = ["# kicad-verify bench", "",
             f"Recall over labelled defects: **{s['recall'][0]}/{s['recall'][1]}**. "
             f"Known noise still FAILing: **{s['leak'][0]}/{s['leak'][1]}**. "
             f"Unlabelled findings: **{s['extras']}** (tomorrow's labels).", ""]
    for r in s["results"]:
        if "error" in r:
            lines += [f"## {r['name']}", "", f"ERROR: {r['error']}", ""]
            continue
        lines.append(f"## {r['name']} ({r['role']})")
        lines.append("")
        for d in r["defects"]:
            lines.append(f"- defect {d['check']}"
                         + (f" match {d['match']!r}" if d.get("match") else "")
                         + f": {'caught' if d['caught'] else 'MISSED'}")
        for n in r["noise"]:
            lines.append(f"- noise {n['check']}"
                         + (f" match {n['match']!r}" if n.get("match") else "")
                         + f": {'LEAKED' if n['leaked'] else 'clean'}")
        for i in r.get("intended") or []:
            lines.append(f"- intended {i['check']}" + (f" match {i['match']!r}" if i.get("match") else "")
                         + f": {'present' if i['found'] else 'gone'}")
        for t in r.get("unlabelled_fails") or []:
            lines.append(f"- UNLABELLED FAIL: {t[:120]}")
        if r["role"] == "negative_control":
            lines.append(f"- extra findings (should be none): {len(r['extra'])}")
        else:
            lines.append(f"- unlabelled findings: {len(r['extra'])}")
        # grouped so a human can label a whole class in one pass instead of 400 lines
        groups = {}
        for f in r["extra"]:
            groups.setdefault((f["check"], f["status"]), []).append(f)
        for (check, status), fs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            shown = "; ".join(f["text"][:80] for f in fs[:3])
            more = f" (+{len(fs) - 3} more)" if len(fs) > 3 else ""
            lines.append(f"  - {check} [{status}] x{len(fs)}: {shown}{more}")
        lines.append("")
    (out_dir / "bench-report.md").write_text("\n".join(lines), encoding="utf-8")
    return out_dir / "bench-report.md"
