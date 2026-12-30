"""The KiCad button without KiCad: settings, the ship call and the page it opens."""
import json
import subprocess

from kicadverify import kicad_plugin


def test_settings_default_and_bad_fab(tmp_path):
    assert kicad_plugin._settings(tmp_path)["fab"] == "jlcpcb"
    assert json.loads((tmp_path / "settings.json").read_text())["fab"] == "jlcpcb"
    (tmp_path / "settings.json").write_text('{"fab": "acme"}')
    assert kicad_plugin._settings(tmp_path)["fab"] == "jlcpcb"
    (tmp_path / "settings.json").write_text('{"fab": "pcbway", "assembly": false}')
    assert kicad_plugin._settings(tmp_path) == {"fab": "pcbway", "assembly": False}


def test_run_inits_ships_and_writes_the_page(tmp_path, monkeypatch):
    board = tmp_path / "b.kicad_pcb"
    board.write_text("(kicad_pcb)")
    calls = []
    man = {"verdict": "NOT READY", "blocking": ["CIR-POL-001 FAILED: D2 <reversed>"], "files": {"b.zip": "ab" * 32},
           "not_covered": ["that the circuit works"], "tool": "kicad-verify x", "design_hash": "f" * 64}

    def fake(args, env, timeout=0):
        calls.append((args, env.get("KICAD_CLI")))
        out = json.dumps(man) if args[0] == "ship" else ""
        return subprocess.CompletedProcess(args, 1, out, "")
    monkeypatch.setattr(kicad_plugin, "_kv", fake)
    monkeypatch.setattr("kicadverify.checks.happy.locate", lambda p: "x")
    got, page = kicad_plugin.run(board, "pcbway", "/opt/kicad-cli", assembly=False)
    assert got == man
    assert [c[0][0] for c in calls] == ["init", "ship"]
    assert calls[1] == (["ship", str(tmp_path), "--fab", "pcbway", "--json", "--no-assembly"], "/opt/kicad-cli")
    t = page.read_text()
    assert "NOT READY to order from pcbway" in t and "D2 &lt;reversed&gt;" in t and "Unsaved edits" in t


def test_page_when_ship_gives_no_answer(tmp_path):
    t = kicad_plugin.render(None, tmp_path / "x.kicad_pcb", "jlcpcb", "kicad-cli <not found>")
    assert "could not check" in t and "&lt;not found&gt;" in t
