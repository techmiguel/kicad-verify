"""Unit tests for the agentic review pass: findings pack, citation validation, fix gate."""
import json


from kicadverify import agent
from kicadverify.report import FAIL, NOT_VERIFIABLE, PASS, SKIP, WARN, Result


def test_findings_pack():
    rs = [Result("PCB-SILK-001", FAIL, "2 silkscreen items over pads",
                 violations=[{"key": "abc123", "text": "U2: F.SilkS line covers U2.8"},
                             {"key": "def456", "text": "R3: text over pad 1"}]),
          Result("PCB-ZONE-001", WARN, "one fill island the engine keeps"),
          Result("PCB-CONN-001", PASS, "net parity holds")]
    fnd = agent.findings(rs)
    assert [f["id"] for f in fnd] == ["PCB-SILK-001:abc123", "PCB-SILK-001:def456", "PCB-ZONE-001"]
    assert fnd[0]["status"] == FAIL and fnd[2]["status"] == WARN
    assert all("title" in f["rule"] for f in fnd)


def _workspace(tmp_path):
    root = tmp_path / "proj"
    (root / "bundle").mkdir(parents=True)
    (root / "board.kicad_pcb").write_text("(kicad_pcb (version 20241229) (generator \"kicad\"))", encoding="utf-8")
    bdir = root / "bundle"
    (bdir / "findings.json").write_text("[]", encoding="utf-8")
    return root, bdir


def test_validate_citations_and_fixes(tmp_path):
    root, bdir = _workspace(tmp_path)
    (root / "notes.txt").write_text("The USB differential pair is intentionally length tuned.", encoding="utf-8")
    fnd = [{"id": "PCB-X:1", "check": "PCB-X-001", "status": WARN, "text": "skew on USB pair",
            "rule": {"title": "t", "covers": "", "limits": ""}, "evidence": []}]
    raw = {"findings": [
        {"id": "PCB-X:1", "classification": "intended_design", "rationale": "length tuned on purpose",
         "confidence": 0.9,
         "cites": [{"file": "notes.txt", "quote": "intentionally length tuned"}]},
        {"id": "NOPE", "classification": "noise", "rationale": "x", "confidence": 0.5, "cites": []},
    ]}
    verdicts, notes = agent.validate(raw, fnd, root, bdir)
    assert verdicts[0]["classification"] == "intended_design" and len(verdicts[0]["cites"]) == 1
    assert any(n.get("id") == "NOPE" for n in notes)
    verdicts, notes = agent.validate({"findings": []}, fnd, root, bdir)
    assert verdicts[0]["classification"] == "needs_human"
    assert any("without a verdict" in n["note"] for n in notes)


def test_validate_unproven_classification_degrades(tmp_path):
    root, bdir = _workspace(tmp_path)
    fnd = [{"id": "PCB-Y:1", "check": "PCB-Y-001", "status": FAIL, "text": "x", "rule": {}, "evidence": []}]
    raw = {"findings": [{"id": "PCB-Y:1", "classification": "real_defect", "rationale": "trust me",
                         "confidence": 0.8, "cites": [{"file": "ghost.txt", "quote": "not in any file"}]}]}
    verdicts, _notes = agent.validate(raw, fnd, root, bdir)
    assert verdicts[0]["classification"] == "needs_human"
    assert verdicts[0]["unproven"] == "every citation failed validation"
    assert verdicts[0]["rejected_cites"]


def test_fix_validation(tmp_path):
    root, _bdir = _workspace(tmp_path)
    (root / "settings.yaml").write_text("width: 0.2\n", encoding="utf-8")
    ok, why = agent.check_fix({"file": "settings.yaml", "find": "width: 0.2", "replace": "width: 0.3"}, root)
    assert ok and why == "ok"
    ok, why = agent.check_fix({"file": "settings.yaml", "find": "width: 9", "replace": "x"}, root)
    assert not ok and "not present" in why
    (root / "many.txt").write_text("keep this line\nkeep this line", encoding="utf-8")
    ok, why = agent.check_fix({"file": "many.txt", "find": "keep this line", "replace": "x"}, root)
    assert not ok and "exactly once" in why


def _fake_run(remaining):
    def rerun(_root):
        return [Result("PCB-X-001", FAIL, "skew", violations=[{"key": "k", "text": t}])
                for t in remaining]
    return rerun


def test_apply_fixes_gate(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "board.kicad_pcb").write_text("width = 0.2\n", encoding="utf-8")
    fnd = [{"id": "PCB-X:1", "check": "PCB-X-001", "status": FAIL, "text": "width 0.2 is thin",
            "rule": {}, "evidence": []}]
    verdicts = [{"id": "PCB-X:1", "check": "PCB-X-001", "status": FAIL, "text": "width 0.2 is thin",
                 "classification": "real_defect", "rationale": "", "confidence": 0.9, "cites": [],
                 "fix": {"file": "board.kicad_pcb", "find": "width = 0.2", "replace": "width = 0.3",
                         "why": "too thin"}}]
    # gate passes: the finding is gone and nothing new appeared
    copy, applied, gate = agent.apply_fixes(root, fnd, verdicts, rerun=_fake_run([]))
    assert gate["gate"] == "pass" and applied == ["PCB-X:1"]
    assert copy is not None and "width = 0.3" in (copy / "board.kicad_pcb").read_text(encoding="utf-8")
    # gate fails on a new finding: the copy is discarded
    copy, _applied, gate = agent.apply_fixes(root, fnd, verdicts, rerun=_fake_run(["a brand new defect"]))
    assert gate["gate"] == "fail" and copy is None
    assert not (tmp_path / "proj-agentfix").exists()
    # gate fails when the finding survives the edit
    copy, _applied, gate = agent.apply_fixes(root, fnd, verdicts,
                                             rerun=_fake_run(["width 0.2 is thin"]))
    assert gate["gate"] == "fail" and gate["still_present"]


def test_report_written(tmp_path):
    proj = {"dir": tmp_path / "v", "project": {"name": "demo"}}
    meta = {"model": "opus", "duration_s": 12.3, "cost_usd": 0.42, "num_turns": 9}
    verdicts = [{"id": "PCB-X:1", "check": "PCB-X-001", "status": FAIL, "text": "t",
                 "classification": "real_defect", "rationale": "r", "confidence": 0.9, "cites": [],
                 "fix": {"file": "f", "find": "aaaaaaaaaaa", "replace": "bbbbbbb", "why": "w"}}]
    p = agent.write_report(proj, meta, [{"id": "PCB-X:1"}], verdicts, [], {"gate": "pass", "applied": ["PCB-X:1"]})
    rep = json.loads((proj["dir"] / "review" / "agent_review.json").read_text(encoding="utf-8"))
    assert rep["counts"] == {"real_defect": 1} and rep["fix_gate"]["gate"] == "pass"
    assert p.name == "agent_review.md"


def test_severity_labels(tmp_path):
    root, bdir = _workspace(tmp_path)
    (root / "notes.txt").write_text("The silk overhang is cosmetic only.", encoding="utf-8")
    cite = {"file": "notes.txt", "quote": "silk overhang is cosmetic"}
    fnd = [{"id": "PCB-SILK-001:a", "check": "PCB-SILK-001", "status": FAIL, "text": "silk over pad",
            "rule": {"title": "t", "covers": "", "limits": ""}, "evidence": []},
           {"id": "PCB-Q:b", "check": "PCB-Q-999", "status": WARN, "text": "unknown check",
            "rule": {"title": "t", "covers": "", "limits": ""}, "evidence": []},
           {"id": "PCB-Q:c", "check": "PCB-Q-999", "status": WARN, "text": "another",
            "rule": {"title": "t", "covers": "", "limits": ""}, "evidence": []}]
    raw = {"findings": [
        {"id": "PCB-SILK-001:a", "classification": "real_defect", "rationale": "x", "confidence": 0.9,
         "cites": [cite]},
        {"id": "PCB-Q:b", "classification": "real_defect", "severity": "critical", "rationale": "y",
         "confidence": 0.8, "cites": [cite]},
        {"id": "PCB-Q:c", "classification": "noise", "severity": "blocking", "rationale": "z",
         "confidence": 0.7, "cites": [cite]}]}
    verdicts, _ = agent.validate(raw, fnd, root, bdir)
    sev = {v["id"]: v["severity"] for v in verdicts}
    assert sev["PCB-SILK-001:a"] == "quality"
    assert sev["PCB-Q:b"] == "critical"
    assert sev["PCB-Q:c"] == "advisory"


def test_run_agent_shell_runner(tmp_path):
    """A runner may be any shell command: prompt on stdin, claude-style JSON on stdout."""
    import sys
    root, bdir = _workspace(tmp_path)
    raw, meta = agent.run_agent(
        root, bdir, "test-model",
        runner=sys.executable + " -c \"import json,sys; sys.stdin.read(); "
                           "json.dump({'structured_output': {'findings': []}}, sys.stdout)\"")
    assert raw == {"findings": []}
    assert meta["returncode"] == 0 and meta["model"] == "test-model"


def test_parity_empty_netlist_is_not_verifiable():
    """An export that parses to zero parts is not a netlist: parity must not report
    every PCB part as 'on the PCB, not in the schematic'."""
    from kicadverify.checks.parity import run as parity_run
    from kicadverify.report import NOT_VERIFIABLE
    rs = parity_run({}, {"components": {}, "nets": {}, "pin_net": {}}, "x")
    assert all(r.status == SKIP and r.outcome == NOT_VERIFIABLE for r in rs)
    assert all("no schematic netlist" in r.detail for r in rs)
