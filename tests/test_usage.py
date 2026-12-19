"""Token-usage accounting: estimate basis, incremental transcript reads, CLI output."""
import json
import subprocess
import sys

from kicadverify import config, usage


def _project(tmp_path):
    root = tmp_path / "board"
    (root / config.DIRNAME).mkdir(parents=True)
    text = "board: b.kicad_pro\nstatus: dev\n"
    (root / config.DIRNAME / "project.yaml").write_text(text)
    return root


def _msg(tok):
    return {"type": "assistant", "message": {"usage": {
        "input_tokens": tok, "output_tokens": tok * 2,
        "cache_read_input_tokens": tok * 3, "cache_creation_input_tokens": 0}}}


def test_estimate_counts_skills_configs_and_allowances(tmp_path):
    root = _project(tmp_path)
    est = usage.estimate_context(root)
    assert est["tokens"] == (est["chars"] + usage.CHARS_PER_TOKEN - 1) // usage.CHARS_PER_TOKEN
    assert est["skills_chars"] > 0          # the packaged skill instructions
    assert est["project_chars"] == len("board: b.kicad_pro\nstatus: dev\n")
    assert est["allowances_chars"] == usage.HOOK_ALLOWANCE_CHARS + usage.REPORT_ALLOWANCE_CHARS


def test_transcript_usage_sums_assistant_messages(tmp_path):
    tr = tmp_path / "s.jsonl"
    tr.write_text("\n".join(json.dumps(m) for m in
                            [{"type": "user", "message": {}}, _msg(100),
                             {"type": "system"}, _msg(50)]))
    lines, _ = usage._read_new_lines(tr, 0)
    tot = dict.fromkeys(usage.FIELDS, 0) | {"messages": 0}
    for line in lines:
        u = usage._usage_of(line)
        if u:
            for k in usage.FIELDS:
                tot[k] += u[k]
            tot["messages"] += 1
    assert tot == {"input": 150, "output": 300, "cache_read": 450,
                   "cache_creation": 0, "messages": 2}


def test_incremental_read_only_counts_new(tmp_path):
    tr = tmp_path / "s.jsonl"
    tr.write_text(json.dumps(_msg(10)) + "\n")
    lines, off = usage._read_new_lines(tr, 0)
    assert len(lines) == 1 and off == tr.stat().st_size
    with open(tr, "a") as f:
        f.write(json.dumps(_msg(20)) + "\n")
    lines2, off2 = usage._read_new_lines(tr, off)
    assert len(lines2) == 1 and off2 == tr.stat().st_size


def test_update_accumulates_sessions_and_totals(tmp_path):
    root = _project(tmp_path)
    tr = tmp_path / "s.jsonl"
    tr.write_text("\n".join(json.dumps(m) for m in [_msg(10), _msg(20)]) + "\n")
    st = usage.update(root, {"session_id": "abc", "transcript_path": str(tr)})
    assert st["sessions"]["abc"]["input"] == 30
    assert st["totals"]["input"] == 30
    st = usage.update(root, {"session_id": "abc", "transcript_path": str(tr)})  # same offset: no double count
    assert st["totals"]["input"] == 30
    usage.record_estimate(root)
    assert usage.load(root)["estimate"]["tokens"] > 0


def test_usage_line_and_summary(tmp_path):
    root = _project(tmp_path)
    usage.record_estimate(root)
    assert "estimated" in usage.usage_line(root) and "no session usage" in usage.usage_line(root)
    tr = tmp_path / "s.jsonl"
    tr.write_text(json.dumps(_msg(20_000)) + "\n")
    usage.update(root, {"session_id": "abcdefgh1234", "transcript_path": str(tr)})
    out = usage.summary(root)
    assert "estimate" in out and "abcdefgh" in out
    assert "% of the estimate" in usage.usage_line(root)


def test_cli_tokens(tmp_path):
    root = _project(tmp_path)
    r = subprocess.run([sys.executable, "-m", "kicadverify", "tokens", str(root)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "estimate" in r.stdout
