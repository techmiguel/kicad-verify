"""Stage 1-2: blobless clone of each repo, list commits that touch a KiCad 6+ schematic or board with a
message that reads like a fix. Output: candidates.jsonl."""

import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

BASE = os.environ.get("FIXBENCH_DIR", "fixbench-work")
FIX = re.compile(
    r"\b(fix|fixe[sd]|fixing|bug|errat|swap|swapped|wrong|incorrect|correct(?:ed|ion)?|mistake|revers|"
    r"flip|polarit|pinout|rotat|short|miss(?:ing)?|typo)\w*",
    re.I,
)
SKIP = re.compile(
    r"\b(silk|silkscreen|readme|doc|render|3d model|bom only|gerber|label|logo|text|comment|revert|merge)\b", re.I
)
known = set()
for f in (os.environ.get("FIXBENCH_KNOWN", BASE + "/known.txt"),):
    if os.path.exists(f):
        known |= {line.strip().lower() for line in open(f) if line.strip()}


def run(cmd, cwd=None, timeout=600):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def one(line):
    name, stars, size = line.split()
    if name.lower() in known or int(size) > 400000:
        return []
    d = f"{BASE}/repos/{name.replace('/', '__')}"
    if not os.path.isdir(d + "/.git") and not os.path.exists(d + "/HEAD"):
        r = run(
            ["git", "clone", "-q", "--bare", "--filter=blob:none", f"https://github.com/{name}.git", d], timeout=900
        )
        if r.returncode:
            return []
    r = run(
        ["git", "log", "--no-merges", "--format=%H%x09%P%x09%aI%x09%s", "HEAD", "--", "*.kicad_sch", "*.kicad_pcb"],
        cwd=d,
    )
    out = []
    for line in r.stdout.splitlines():
        sha, par, date, msg = (line.split("\t") + ["", "", "", ""])[:4]
        if " " in par or not par:
            continue
        if FIX.search(msg) and not SKIP.search(msg):
            out.append({"repo": name, "stars": int(stars), "commit": sha, "parent": par, "date": date, "message": msg})
    return out


if __name__ == "__main__":
    lines = [line for line in open(f"{BASE}/repos.txt").read().splitlines() if line.strip()]
    os.makedirs(f"{BASE}/repos", exist_ok=True)
    n = 0
    with open(f"{BASE}/candidates.jsonl", "w") as fo, ThreadPoolExecutor(6) as ex:
        for res in ex.map(one, lines):
            for c in res:
                fo.write(json.dumps(c) + "\n")
                n += 1
            fo.flush()
    print("candidates", n)
