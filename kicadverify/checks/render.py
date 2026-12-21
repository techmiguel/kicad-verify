"""SVG renders of a parsed board: the layer images a vision pass reviews.

Pure Python over the board dict `board.load()` returns: no KiCad install, no
kicad-cli. One SVG per copper layer, copper and pours underneath, pads and vias
on top, then the silkscreen of that side and the board outline, so silkscreen
over a pad or a broken trace is visible the way it is on the real board."""
import html
from pathlib import Path

MARGIN_MM = 2.0
BG = "#20232a"
COPPER = {"F.Cu": "#c87533", "B.Cu": "#9c6b3f"}
PAD = "#d4af37"
SILK = "#e6e6e6"
EDGE = "#8f9aa8"
VIA = "#d4af37"

_CU_RE = ("F.Cu", "B.Cu")


def _w(v):
    return f"{float(v):.4f}"


def _svg_open(minx, miny, maxx, maxy):
    w, h = maxx - minx, maxy - miny
    hpx = max(1, int(1600 * h / max(w, 0.001)))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" '
            f'viewBox="{_w(minx)} {_w(miny)} {_w(w)} {_w(h)}" width="1600" height="{hpx}">'
            f'<rect x="{_w(minx)}" y="{_w(miny)}" width="{_w(w)}" height="{_w(h)}" fill="{BG}"/>')


def _poly(points, fill, stroke="none", stroke_width=0.0):
    pts = " ".join(f"{_w(x)},{_w(y)}" for x, y in points)
    extra = f' stroke="{stroke}" stroke-width="{_w(stroke_width)}"' if stroke != "none" else ""
    return f'<polygon points="{pts}" fill="{fill}"{extra}/>'


def _copper(b, ly):
    color = COPPER.get(ly, "#9c6b3f")
    out = []
    for z in b.get("zone_fills") or []:
        if z.get("layer") == ly and z.get("pts") and len(z["pts"]) > 2:
            out.append(_poly(z["pts"], color))
    for t in b.get("tracks") or []:
        if t.get("layer") == ly and t.get("start") and t.get("end"):
            s, e = t["start"], t["end"]
            out.append(f'<line x1="{_w(s[0])}" y1="{_w(s[1])}" x2="{_w(e[0])}" y2="{_w(e[1])}" '
                       f'stroke="{color}" stroke-width="{_w(t.get("width") or 0.2)}" stroke-linecap="round"/>')
    for p in b.get("pours") or []:
        if p.get("layer") == ly and p.get("segs"):
            for seg in p["segs"]:
                if seg and len(seg) > 2:
                    out.append(_poly(seg, color))
                elif seg and len(seg) == 2:
                    (a, c) = seg[0], seg[1]
                    out.append(f'<line x1="{_w(a[0])}" y1="{_w(a[1])}" x2="{_w(c[0])}" y2="{_w(c[1])}" '
                               f'stroke="{color}" stroke-width="0.3" stroke-linecap="butt"/>')
    return out


def _pad_shape(pad):
    """SVG element(s) for one pad at its board position; the drill hole drawn last."""
    size = pad.get("size") or [0.6, 0.6]
    w, h = float(size[0]), float(size[1])
    x, y = float(pad.get("x") or 0), float(pad.get("y") or 0)
    shape = (pad.get("shape") or "rect").lower()
    ang = pad.get("board_angle")
    if ang in (None, ""):
        ang = pad.get("angle")
    rot = ""
    if ang not in (None, 0, 360, 0.0, 360.0):
        rot = f' transform="rotate({_w(ang)} {_w(x)} {_w(y)})"'
    if shape in ("circle",):
        el = f'<circle cx="{_w(x)}" cy="{_w(y)}" r="{_w(w / 2)}" fill="{PAD}"{rot}/>'
    elif shape in ("oval", "obround"):
        r = min(w, h) / 2
        el = (f'<rect x="{_w(x - w / 2)}" y="{_w(y - h / 2)}" width="{_w(w)}" height="{_w(h)}" '
              f'rx="{_w(r)}" ry="{_w(r)}" fill="{PAD}"{rot}/>')
    elif shape in ("roundrect", "trapezoid"):
        rx = w * float(pad.get("rratio") or 0.25)
        el = (f'<rect x="{_w(x - w / 2)}" y="{_w(y - h / 2)}" width="{_w(w)}" height="{_w(h)}" '
              f'rx="{_w(rx)}" ry="{_w(rx)}" fill="{PAD}"{rot}/>')
    else:  # rect, custom and anything unmodelled: the pad's bounding box
        el = (f'<rect x="{_w(x - w / 2)}" y="{_w(y - h / 2)}" width="{_w(w)}" height="{_w(h)}" '
              f'fill="{PAD}"{rot}/>')
    drill = pad.get("drill")
    if drill:
        el += (f'<circle cx="{_w(x)}" cy="{_w(y)}" r="{_w(float(drill) / 2)}" fill="{BG}" stroke="none"/>')
    return el


def _pads(b, ly):
    out = []
    for fp in b.get("footprints") or []:
        for pad in fp.get("pads") or []:
            layers = [ly for ly in (pad.get("layers") or []) if ly]
            on = any(ly in (*_CU_RE, "*.Cu") for ly in layers)
            if not on:
                continue
            if ly not in layers and "*.Cu" not in layers:
                continue
            out.append(_pad_shape(pad))
    return out


def _vias(b):
    out = []
    for v in b.get("vias") or []:
        pos = v.get("pos") or (0, 0)
        size = float(v.get("size") or 0.6)
        out.append(f'<circle cx="{_w(pos[0])}" cy="{_w(pos[1])}" r="{_w(size / 2)}" fill="{VIA}"/>')
        drill = v.get("drill")
        if drill:
            out.append(f'<circle cx="{_w(pos[0])}" cy="{_w(pos[1])}" r="{_w(float(drill) / 2)}" fill="{BG}"/>')
    return out


def _silk(b, ly):
    """Silkscreen of one side: F.SilkS rides on F.Cu, B.SilkS on B.Cu."""
    want = ("F.SilkS", "F.Silkscreen") if ly == "F.Cu" else ("B.SilkS", "B.Silkscreen")
    out = []
    for kind in (b.get("silk") or []):
        if kind.get("layer") not in want:
            continue
        if kind.get("kind") == "text":
            at = kind.get("at") or (0, 0)
            h = float(kind.get("height") or kind.get("size") or 1.0)
            txt = html.escape(str(kind.get("text") or ""))
            out.append(f'<text x="{_w(at[0])}" y="{_w(at[1])}" fill="{SILK}" '
                       f'font-size="{_w(h)}" font-family="monospace">{txt}</text>')
            continue
        for seg in kind.get("segs") or []:
            if not seg:
                continue
            pts = " ".join(f"{_w(x)},{_w(y)}" for x, y in seg)
            out.append(f'<polyline points="{pts}" fill="none" stroke="{SILK}" '
                       f'stroke-width="{_w(kind.get("w") or 0.15)}" stroke-linecap="round"/>')
    for fp in b.get("footprints") or []:
        for kind in fp.get("silk") or []:
            if kind.get("layer") not in want:
                continue
            if kind.get("kind") == "text":
                at = kind.get("at") or (0, 0)
                h = float(kind.get("height") or kind.get("size") or 1.0)
                txt = html.escape(str(kind.get("text") or ""))
                out.append(f'<text x="{_w(at[0])}" y="{_w(at[1])}" fill="{SILK}" '
                           f'font-size="{_w(h)}" font-family="monospace">{txt}</text>')
                continue
            for seg in kind.get("segs") or []:
                if not seg:
                    continue
                pts = " ".join(f"{_w(x)},{_w(y)}" for x, y in seg)
                out.append(f'<polyline points="{pts}" fill="none" stroke="{SILK}" '
                           f'stroke-width="{_w(kind.get("w") or 0.15)}" stroke-linecap="round"/>')
    return out


def _edge(b):
    out = [f'<g stroke="{EDGE}" stroke-width="0.15" stroke-dasharray="0.8,0.4" fill="none">']
    for seg in b.get("edge_segments") or []:
        if len(seg) == 2:
            (a, c) = seg
            out.append(f'<line x1="{_w(a[0])}" y1="{_w(a[1])}" x2="{_w(c[0])}" y2="{_w(c[1])}"/>')
    out.append("</g>")
    return out


def render(b, outdir, name="board"):
    """One SVG per copper layer of the parsed board dict `b`; returns the files written."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    bb = b.get("outline_bbox")
    if not bb or len(bb) != 4:
        bb = [0, 0, 100, 100]
    minx, miny, maxx, maxy = (float(v) for v in bb)
    minx, miny, maxx, maxy = minx - MARGIN_MM, miny - MARGIN_MM, maxx + MARGIN_MM, maxy + MARGIN_MM
    files = []
    layers = list(b.get("copper_layers") or ["F.Cu", "B.Cu"])
    for i, ly in enumerate(layers):
        body = _copper(b, ly) + _pads(b, ly) + _vias(b) + _silk(b, ly) + _edge(b)
        fname = f"{name}-{'top' if i == 0 else 'bottom' if i == 1 else ly.replace('.', '').lower()}.svg"
        p = outdir / fname
        p.write_text(_svg_open(minx, miny, maxx, maxy) + "\n".join(body) + "</svg>\n", encoding="utf-8")
        files.append(p)
    return files
