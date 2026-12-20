"""A refill by KiCad's own filler as the authority on fill islands and stale fills.

The zone check reads fill islands from one reading of the committed file. Whether an island is a
defect or the board's own island-removal policy is a question the engine itself answers: refill a
scratch copy with KiCad's filler and re-read the fills. An island the refill keeps is policy; one
it clears was stale committed fill. KiCad 10's kicad-cli refills and saves in its DRC; until that
is wired in, the refill runs on KiCad's bundled Python with pcbnew (the interpreter next to
kicad-cli, or KICADVERIFY_KICAD_PYTHON). Every failure is silent: without a refill the checks keep
their one-reading behaviour.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .. import config

_REFILL_SRC = (
    "import sys\n"
    "import pcbnew\n"
    "board = pcbnew.LoadBoard(sys.argv[1])\n"
    "pcbnew.ZONE_FILLER(board).Fill(board.Zones())\n"
    "assert board.Save(sys.argv[1]), 'the refilled board could not be saved'\n"
)


def _env_for(py):
    """The bundled Python of a KiCad AppImage or install needs its own libraries on the loader
    path (libwx and friends) before pcbnew imports."""
    env = dict(os.environ)
    root = py.parent.parent
    libs = [root / "usr" / "lib", root / "usr" / "lib" / "x86_64-linux-gnu", root / "lib"]
    extra = ":".join(str(d) for d in libs if d.is_dir())
    if extra:
        old = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = f"{extra}:{old}" if old else extra
    return env


def kicad_python():
    """The Python interpreter that imports pcbnew, of the same KiCad as kicad-cli; None when none
    works here."""
    cands = []
    if os.environ.get("KICADVERIFY_KICAD_PYTHON"):
        cands.append(Path(os.environ["KICADVERIFY_KICAD_PYTHON"]))
    cands.append(Path(config.KICAD_CLI).parent / "python3")
    for py in cands:
        if not py.is_file():
            continue
        try:
            r = subprocess.run([str(py), "-c", "import pcbnew; print(pcbnew.Version())"],
                               env=_env_for(py), capture_output=True, text=True, timeout=120)
            if r.returncode == 0:
                return py
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def load_refilled(pcb):
    """A scratch copy of `pcb` with every zone filled by KiCad's own filler, loaded as a board
    dict. None whenever no refiller is available or the refill fails: the caller keeps its
    one-reading behaviour."""
    try:
        py = kicad_python()
        if py is None:
            return None
        from . import board as board_mod
        pcb = Path(pcb)
        with tempfile.TemporaryDirectory(prefix="kv-refill-") as tmp:
            copy = Path(tmp) / pcb.name
            shutil.copy2(pcb, copy)
            for suffix in (".kicad_pro", ".kicad_dru"):
                side = pcb.with_suffix(suffix)
                if side.exists():
                    shutil.copy2(side, Path(tmp) / side.name)
            r = subprocess.run([str(py), "-c", _REFILL_SRC, str(copy)], env=_env_for(py),
                               capture_output=True, text=True, timeout=600)
            if r.returncode != 0:
                return None
            return board_mod.load(copy)
    except Exception:
        return None
