"""`kicadverify mcp`: kicad-verify as an MCP server (stdio), for any agent that designs KiCad boards.

The agent gets four tools: `verify` (the gate and its blockers), `ship` (READY or NOT READY to order,
with the package), `explain` (the chain of proof behind one requirement) and `checks` (what each
verifier covers). Every tool runs the kicad-verify command line in a subprocess and answers with the
command's own JSON, trimmed to what an agent acts on: the verdict, the blockers with what to do,
and the findings, never more than the report holds.

Register it with an MCP client, for example Claude Code:

    claude mcp add kicad-verify -- kicadverify mcp

The protocol is JSON-RPC 2.0, one message per line on stdin and stdout (MCP's stdio transport).
Only the parts a tool server needs are implemented: initialize, tools/list, tools/call and ping.
"""
import json
import subprocess
import sys
from pathlib import Path

from . import __version__

PROTOCOL = "2025-06-18"
MAX_FINDINGS = 40

TOOLS = [
    {
        "name": "verify",
        "title": "Verify a KiCad board",
        "description": (
            "Run kicad-verify's deterministic checks on a KiCad project and evaluate every requirement against a "
            "gate (dev, fab or release). Returns whether the gate passes, each blocking requirement with its "
            "status (FAILED, NOT_VERIFIABLE, NOT_RUN), the reason and what to do, and the FAIL findings with "
            "their keys. Full mode runs KiCad's ERC and DRC and takes 10-60 s; fast mode about 4 s. "
            "Use it after every edit (fast) and before declaring a board done (full)."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "KiCad project directory or .kicad_pro file"},
                "gate": {"type": "string", "enum": ["dev", "fab", "release"], "default": "fab"},
                "fast": {"type": "boolean", "default": False,
                         "description": "skip ERC, DRC and the Gerber re-plot (cannot pass the fab gate)"},
            },
            "required": ["path"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "ship",
        "title": "Is the board ready to order?",
        "description": (
            "Answer READY or NOT READY for ordering from one fab. Builds the fab's package from the board "
            "(Gerbers, drill, BOM with part numbers, CPL at pad centres) in verification/pcb/ship/FAB/, runs "
            "the full verification against it and reads the package back. NOT READY lists every blocker "
            "with what to do. READY never means the circuit works: the answer lists what it does not cover. "
            "It does not place or pay for an order."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "KiCad project directory or .kicad_pro file"},
                "fab": {"type": "string", "enum": ["jlcpcb", "pcbway"], "default": "jlcpcb"},
                "assembly": {"type": "boolean", "default": True,
                             "description": "false for bare boards (no BOM, no CPL)"},
            },
            "required": ["path"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "explain",
        "title": "Explain one requirement's verdict",
        "description": ("The source, method, coverage, findings and evidence behind one requirement's verdict in "
                        "the last verification (run verify or ship first)."),
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"},
                           "requirement": {"type": "string", "description": "for example CIR-POL-001"}},
            "required": ["path", "requirement"],
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "checks",
        "title": "What each verifier covers",
        "description": "The catalogue of verifiers: what each one checks and, as important, what it does not.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
]


def _run(args, timeout=1800):
    r = subprocess.run([sys.executable, "-m", "kicadverify", *args], capture_output=True, text=True,
                       timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def _json_from(out):
    i = out.find("{")
    return json.loads(out[i:]) if i >= 0 else None


def trim_report(rep, gate):
    """What an agent acts on: the gate, its blockers, the FAIL findings (capped), the counts."""
    ver = rep.get("verification") or {}
    g = (ver.get("gates") or {}).get(gate) or {}
    findings = []
    for res in rep.get("results") or []:
        if res.get("status") != "FAIL":
            continue
        for v in res.get("violations") or []:
            if v.get("status", "FAIL") == "FAIL":
                findings.append({"check": res.get("check"), "key": v.get("key"), "text": v.get("text")})
    return {
        "gate": gate, "pass": bool(g.get("pass")),
        "blockers": g.get("blockers") or [],
        "summary": (ver.get("summary") or {}).get("by_status"),
        "fail_findings": findings[:MAX_FINDINGS],
        "fail_findings_total": len(findings),
        "design_hash": rep.get("design_hash"),
        "report": "verification/pcb/reports/verify_report.json",
    }


def call(name, args):
    """(result dict, is_error)."""
    if name == "checks":
        code, out, err = _run(["checks"])
        return {"checks": out.strip().splitlines()}, code != 0
    path = str(Path(args.get("path") or ".").expanduser())
    if name == "verify":
        gate = args.get("gate") or "fab"
        cmd = ["verify", path, "--gate", gate, "--json"] + (["--fast"] if args.get("fast") else [])
        code, out, err = _run(cmd)
        rep = _json_from(out)
        if rep is None:
            return {"error": (err or out).strip()[-2000:], "exit_code": code}, True
        return trim_report(rep, gate), False
    if name == "ship":
        cmd = ["ship", path, "--fab", args.get("fab") or "jlcpcb", "--json"]
        if args.get("assembly") is False:
            cmd.append("--no-assembly")
        code, out, err = _run(cmd)
        man = _json_from(out)
        if man is None:
            return {"verdict": "NOT READY", "error": (err or out).strip()[-2000:], "exit_code": code}, False
        return man, False
    if name == "explain":
        code, out, err = _run(["explain", str(args.get("requirement") or ""), "--path", path])
        return {"explanation": (out or err).strip()}, code not in (0, 1)
    return {"error": f"unknown tool {name!r}"}, True


def handle(msg):
    """The response to one JSON-RPC message, or None for a notification."""
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion") or PROTOCOL,
                  "capabilities": {"tools": {"listChanged": False}},
                  "serverInfo": {"name": "kicad-verify", "version": __version__},
                  "instructions": ("kicad-verify checks KiCad boards with evidence. Call verify (fast) after edits, "
                                   "verify (full, gate fab) before calling a board done, and ship before an "
                                   "order. Act on blockers by their 'action'; never report a board as ready "
                                   "unless ship answers READY.")}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        name = params.get("name")
        if name not in {t["name"] for t in TOOLS}:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name!r}"}}
        try:
            data, is_error = call(name, params.get("arguments") or {})
        except subprocess.TimeoutExpired:
            data, is_error = {"error": "timed out"}, True
        result = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=1)}],
                  "structuredContent": data, "isError": is_error}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve(stdin=None, stdout=None):
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            resp = handle(msg) if isinstance(msg, dict) else None
        if resp is not None:
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0
