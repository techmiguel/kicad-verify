"""`kicadverify mcp`: the JSON-RPC exchange an agent sees. The commands it runs are stubbed."""
import io
import json

from kicadverify import mcp_server


def _talk(*msgs):
    out = io.StringIO()
    mcp_server.serve(io.StringIO("\n".join(json.dumps(m) for m in msgs) + "\n"), out)
    return [json.loads(x) for x in out.getvalue().splitlines()]


def test_initialize_and_list_tools():
    init, tools = _talk({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                         "params": {"protocolVersion": "2025-06-18"}},
                        {"jsonrpc": "2.0", "method": "notifications/initialized"},
                        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert init["result"]["serverInfo"]["name"] == "kicad-verify"
    assert "tools" in init["result"]["capabilities"]
    assert [t["name"] for t in tools["result"]["tools"]] == ["verify", "ship", "explain", "checks"]
    assert all(t["inputSchema"]["type"] == "object" for t in tools["result"]["tools"])


def test_verify_returns_the_gate_blockers_and_fail_findings(monkeypatch):
    rep = {"design_hash": "abc", "verification": {
        "gates": {"fab": {"pass": False, "blockers": [{"id": "CIR-POL-001", "status": "FAILED", "reason": "r",
                                                        "action": "fix"}]}},
        "summary": {"by_status": {"FAILED": 1}}},
        "results": [{"check": "CIR-POL-001", "status": "FAIL", "violations": [
            {"key": "k1", "text": "D2 reversed"}, {"key": "k2", "text": "note", "status": "WARN"}]},
            {"check": "PCB-SILK-001", "status": "WARN", "violations": [{"key": "k3", "text": "edge"}]}]}
    seen = {}

    def fake(args, timeout=1800):
        seen["args"] = args
        return 1, "kicad-cli warning\n" + json.dumps(rep), ""
    monkeypatch.setattr(mcp_server, "_run", fake)
    [resp] = _talk({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                    "params": {"name": "verify", "arguments": {"path": "/b", "fast": True}}})
    sc = resp["result"]["structuredContent"]
    assert seen["args"] == ["verify", "/b", "--gate", "fab", "--json", "--fast"]
    assert sc["pass"] is False and sc["blockers"][0]["id"] == "CIR-POL-001"
    assert sc["fail_findings"] == [{"check": "CIR-POL-001", "key": "k1", "text": "D2 reversed"}]
    assert resp["result"]["isError"] is False and json.loads(resp["result"]["content"][0]["text"]) == sc


def test_ship_passes_the_fab_and_bare_boards(monkeypatch):
    seen = {}

    def fake(args, timeout=1800):
        seen["args"] = args
        return 1, json.dumps({"verdict": "NOT READY", "blocking": ["x"]}), ""
    monkeypatch.setattr(mcp_server, "_run", fake)
    [resp] = _talk({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                    "params": {"name": "ship", "arguments": {"path": "/b", "fab": "pcbway", "assembly": False}}})
    assert seen["args"] == ["ship", "/b", "--fab", "pcbway", "--json", "--no-assembly"]
    assert resp["result"]["structuredContent"]["verdict"] == "NOT READY"


def test_unknown_tool_and_method_are_errors():
    a, b, c = _talk({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "rm"}},
                    {"jsonrpc": "2.0", "id": 6, "method": "nope"},
                    {"jsonrpc": "2.0", "id": 7, "method": "ping"})
    assert a["error"]["code"] == -32602 and b["error"]["code"] == -32601 and c["result"] == {}
