"""Unit tests for the labelled bench: manifest validation, scoring, aggregate and report."""
import json

import pytest

from kicadverify import bench


def F(cid, status="FAIL", text="x"):
    return {"id": cid, "check": cid.split(":")[0], "status": status, "text": text,
            "rule": {}, "evidence": []}


def entry(**kw):
    e = {"name": "b", "path": "/tmp/nope", "expect": {}}
    e.update(kw)
    return e


def test_load_rejects_bad_schema(tmp_path):
    f = tmp_path / "m.yaml"
    f.write_text("schema: other\nboards: []\n", encoding="utf-8")
    with pytest.raises(bench.BoardError):
        bench.load(f)


def test_load_rejects_empty_and_labelless(tmp_path):
    f = tmp_path / "m.yaml"
    f.write_text("schema: kicad-verify/bench@1\nboards: []\n", encoding="utf-8")
    with pytest.raises(bench.BoardError):
        bench.load(f)
    f.write_text("schema: kicad-verify/bench@1\nboards:\n  - name: a\n    path: /x\n"
                 "    expect:\n      defects:\n        - match: foo\n", encoding="utf-8")
    with pytest.raises(bench.BoardError):
        bench.load(f)


def test_scoring_defects_noise_extras():
    fnd = [F("PCB-USB-001:a", text="skew 26.04 mm"), F("PCB-USB-001:b", text="skew 4.11 mm"),
           F("PCB-ZONE-001:c", status="WARN", text="fill islands kept"),
           F("PCB-ZONE-001:d", text="island removed at 5,5"), F("PCB-SILK-001:e", text="mystery")]
    e = entry(expect={"defects": [{"check": "PCB-USB-001", "match": "26.04"}],
                      "noise": [{"check": "PCB-ZONE-001", "match": "fill islands"}]})
    s = bench.score_board(e, fnd)
    assert s["recall"] == [1, 1] and s["leak"] == [0, 1]  # WARN keeps noise clean, FAIL leaks
    assert [f["id"] for f in s["extra"]] == ["PCB-SILK-001:e"] and s["passed"]


def test_scoring_ignore_and_pass():
    fnd = [F("PCB-NETLIST", text="export failed")]
    e = entry(expect={"defects": []}, ignore_checks=["PCB-NETLIST"])
    s = bench.score_board(e, fnd)
    assert s["extra"] == [] and s["passed"] and s["recall"] == [0, 0]


def test_negative_control_tolerance():
    fnd = [F("PCB-SILK-001:q", text="minor")]
    e = entry(role="negative_control", tolerated=1)
    assert bench.score_board(e, fnd)["passed"]
    assert not bench.score_board(entry(role="negative_control"), fnd)["passed"]


def test_run_aggregates_and_reports(tmp_path):
    m = tmp_path / "m.yaml"
    m.write_text("schema: kicad-verify/bench@1\nboards:\n  - name: ok\n    path: /x\n"
                 "    expect:\n      defects:\n        - check: PCB-USB-001\n"
                 "  - name: bad\n    path: /y\n    expect:\n      defects:\n"
                 "        - check: PCB-USB-001\n", encoding="utf-8")
    packs = {"/x": [F("PCB-USB-001:a", text="skew 26.04")], "/y": []}
    def runner(e, mode):
        return packs[e["path"]]
    s = bench.run(str(m), run_board=runner)
    assert s["recall"] == [1, 2] and s["failed"] == ["bad"]
    md = bench.write_report(tmp_path / "out", s)
    txt = md.read_text(encoding="utf-8")
    assert "Recall over labelled defects: **1/2**" in txt and "MISSED" in txt
    data = json.loads((tmp_path / "out" / "bench-report.json").read_text(encoding="utf-8"))
    assert data["recall"] == [1, 2]


def test_default_run_requires_init(tmp_path):
    with pytest.raises(bench.BoardError):
        bench.default_run(entry(path=str(tmp_path)), "fast")
