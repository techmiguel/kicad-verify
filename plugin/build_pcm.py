"""Build the KiCad Plugin and Content Manager package: dist/kicad-verify-pcm-VERSION.zip.

    python plugin/build_pcm.py

The zip holds metadata.json, plugins/ (the IPC plugin: plugin.json, the entry point, requirements.txt,
icons) and resources/icon.png, the layout the PCM installs from ("Install from File..."). The printed
sha256 and sizes are what a repository entry for the package lists.
"""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def version():
    return re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)


def metadata(v):
    return {
        "$schema": "https://go.kicad.org/pcm/schemas/v1",
        "name": "kicad-verify: check before ordering",
        "description": "READY or NOT READY to order from JLCPCB or PCBWay, with what to fix and the fab package",
        "description_full": (
            "One button in the PCB editor runs kicad-verify on the saved board: ERC, DRC, schematic and PCB "
            "parity, polarity and circuit checks, the fab's design rules, and a read-back of the Gerber, drill, "
            "BOM and placement files it builds. The answer opens in the browser: READY, or NOT READY with "
            "each blocker and what to do. READY never means the circuit works; the page lists what it does "
            "not cover.\n\nThe fab is set in settings.json in the plugin's settings folder (jlcpcb or pcbway)."),
        "identifier": "com.github.techmiguel.kicad-verify",
        "type": "plugin",
        "author": {"name": "techmiguel", "contact": {"github": "https://github.com/techmiguel"}},
        "license": "MIT",
        "resources": {"homepage": "https://github.com/techmiguel/kicad-verify"},
        "tags": ["verification", "drc", "erc", "fabrication", "jlcpcb", "pcbway"],
        "versions": [{"version": v, "status": "stable", "kicad_version": "9.0", "runtime": "ipc"}],
    }


def build(out_dir=None):
    v = version()
    out = Path(out_dir or ROOT / "dist") / f"kicad-verify-pcm-{v}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    files = ["plugin.json", "check_before_ordering.py", "requirements.txt",
             "icon-24.png", "icon-24@2x.png", "icon-24-dark.png", "icon-24-dark@2x.png"]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("metadata.json", json.dumps(metadata(v), indent=2) + "\n")
        for f in files:
            z.write(HERE / f, f"plugins/{f}")
        z.write(HERE / "icon-64.png", "resources/icon.png")
    size = sum(i.file_size for i in zipfile.ZipFile(out).infolist())
    print(out, "sha256", hashlib.sha256(out.read_bytes()).hexdigest(), "download_size", out.stat().st_size,
          "install_size", size)
    return out


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else None)
