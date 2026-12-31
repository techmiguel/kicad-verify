"""The "Check before ordering" button in KiCad's PCB editor (plugin/ holds the KiCad side).

KiCad 9 and later run the plugin in its own Python environment (plugin/requirements.txt installs
kicad-verify and kicad-python there) and hand it a connection to the running editor. The plugin asks
KiCad for the open board and for its own kicad-cli, runs `kicadverify ship` on the saved files and
opens the answer, READY or NOT READY with what to fix, as a page in the browser. It checks the board
as saved on disk: unsaved edits are not in the answer, and the page says so.

`run(board_path, fab, kicad_cli)` is everything but the KiCad connection, so it is tested without KiCad.
"""
import html
import json
import os
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path

FABS = ("jlcpcb", "pcbway")


def _settings(path):
    """{'fab': ...} from the plugin's settings file, written with the default the first time."""
    f = Path(path) / "settings.json" if path else None
    data = {"fab": "jlcpcb", "assembly": True}
    if f:
        try:
            data.update(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if data.get("fab") not in FABS:
        data["fab"] = "jlcpcb"
    return data


def _kv(args, env, timeout=1800):
    return subprocess.run([sys.executable, "-m", "kicadverify", *args], capture_output=True, text=True,
                          timeout=timeout, env=env)


def run(board_path, fab="jlcpcb", kicad_cli=None, assembly=True):
    """Ship the saved board; returns (manifest dict or None, the page's path)."""
    board = Path(board_path).resolve()
    root = board.parent
    pro = board.with_suffix(".kicad_pro")
    env = dict(os.environ)
    if kicad_cli:
        env["KICAD_CLI"] = kicad_cli
    from .checks import happy
    if happy.locate({}) is None:  # first run: fetch the pinned analysis engine (needs git and the network)
        _kv(["setup"], env, timeout=600)
    if not (root / "verification" / "pcb" / "project.yaml").exists():
        _kv(["init", str(root), "--board", str(pro)], env, timeout=300)
    args = ["ship", str(root), "--fab", fab, "--json"] + ([] if assembly else ["--no-assembly"])
    r = _kv(args, env)
    i = r.stdout.find("{")
    man = None
    if i >= 0:
        try:
            man = json.loads(r.stdout[i:])
        except ValueError:
            man = None
    page = root / "verification" / "pcb" / "ship" / fab / "ship.html"
    if not page.parent.exists():
        page = Path(tempfile.gettempdir()) / f"kicad-verify-{board.stem}.html"
    page.write_text(render(man, board, fab, (r.stderr or r.stdout)[-3000:]), encoding="utf-8")
    return man, page


def render(man, board, fab, log=""):
    e = html.escape
    saved = ""
    try:
        import datetime
        saved = datetime.datetime.fromtimestamp(Path(board).stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    except OSError:
        pass
    head = ("<!doctype html><meta charset='utf-8'><title>kicad-verify: " + e(Path(board).stem) + "</title>"
            "<style>body{font:15px/1.45 system-ui,sans-serif;max-width:860px;margin:2em auto;padding:0 1em}"
            ".ready{color:#14794b}.not{color:#b42318}li{margin:.35em 0}code{font-size:13px}"
            "small{color:#666}</style>")
    if not man:
        return head + (f"<h1 class='not'>kicad-verify could not check {e(Path(board).name)}</h1>"
                       f"<pre>{e(log)}</pre>")
    ready = man.get("verdict") == "READY"
    out = [head, f"<h1 class='{'ready' if ready else 'not'}'>{e(man['verdict'])} to order from {e(fab)}</h1>",
           f"<p><small>{e(Path(board).name)}, as saved {e(saved)}. Unsaved edits are not checked: save and run "
           f"again. {e(man.get('tool') or '')}, design {e(str(man.get('design_hash'))[:12])}.</small></p>"]
    if man.get("blocking"):
        out.append(f"<h2>{len(man['blocking'])} to fix before ordering</h2><ul>")
        out += [f"<li>{e(b)}</li>" for b in man["blocking"]]
        out.append("</ul><p>Each line names the requirement, why it does not pass and what to do. "
                   "<code>kicadverify explain ID</code> shows the evidence behind one.</p>")
    else:
        out.append(f"<p>{e(man.get('upload') or '')}</p>")
    out.append("<h2>Package</h2><ul>" + "".join(f"<li><code>{e(n)}</code> <small>sha256 {e(h[:12])}</small></li>"
                                                for n, h in (man.get("files") or {}).items()) + "</ul>")
    out.append("<h2>READY does not cover</h2><ul>" + "".join(f"<li>{e(x)}</li>" for x in man.get("not_covered") or [])
               + "</ul>")
    return "".join(out)


def main():
    """Entry point when KiCad runs the plugin."""
    from kipy import KiCad
    kicad = KiCad()
    board = kicad.get_board()
    project = board.get_project()
    path = Path(project.path) / board.name
    try:
        settings_dir = kicad.get_plugin_settings_path("com.github.techmiguel.kicad-verify")
    except Exception:  # noqa: BLE001 - older KiCad: settings stay at their defaults
        settings_dir = None
    cfg = _settings(settings_dir)
    try:
        cli = kicad.get_kicad_binary_path("kicad-cli")
    except Exception:  # noqa: BLE001
        cli = None
    _man, page = run(path, cfg["fab"], cli, cfg.get("assembly", True))
    webbrowser.open(page.as_uri())
    return 0
