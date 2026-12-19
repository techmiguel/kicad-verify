
#!/usr/bin/env python3
"""CI guard: every example must reproduce its committed baseline verdicts.

Runs `kicadverify verify --fast --json` on each examples/<name>/ with a
baseline.json and compares the per-requirement verdicts and the overall
verdict. A change on unchanged board files is a parser or rule regression,
not example drift: exit 1 in that case.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def verdicts(report):
    reqs = {q["id"]: q["status"] for q in report["verification"]["requirements"]}
    reqs["__overall__"] = report["overall"]
    return reqs


def run_one(example):
    proc = subprocess.run(
        [sys.executable, "-m", "kicadverify", "verify", "--fast", "--json", str(example)],
        capture_output=True, text=True,
    )
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None, proc.stderr.strip() or f"exit {proc.returncode} with no JSON"
    return verdicts(report), None


def main():
    examples = sorted(d for d in HERE.iterdir() if (d / "baseline.json").is_file())
    if not examples:
        print("no examples with baseline.json found", file=sys.stderr)
        return 1
    failures = 0
    for ex in examples:
        baseline = json.loads((ex / "baseline.json").read_text(encoding="utf-8"))
        got, err = run_one(ex)
        if got is None:
            print(f"FAIL  {ex.name}: verify did not produce a report ({err})")
            failures += 1
            continue
        want = verdicts(baseline)
        drift = {k: (want[k], got.get(k)) for k in want if want[k] != got.get(k)}
        drift.update({k: ("<absent>", got[k]) for k in got if k not in want})
        if drift:
            print(f"DRIFT {ex.name}:")
            for k, (a, b) in sorted(drift.items()):
                print(f"      {k}: {a} -> {b}")
            failures += 1
        else:
            print(f"ok    {ex.name} ({want['__overall__']})")
    print(f"\n{len(examples) - failures}/{len(examples)} examples reproduce their baseline")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
