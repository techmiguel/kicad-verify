"""Seeded defects for any KiCad board: one defect per operator, written into the .kicad_pcb text.

The public bench's defect labels mostly began as the tool's own findings, so its recall says how
well the tool keeps finding what it found once. These operators plant defects the tool never saw,
on boards whose owners report them working, and measure whether `ship` stops each one. Every
operator is generic (KiCad 7 to 10 text), picks its target the same way on every run, and returns
None when the board has nothing it applies to, so a board is never scored on a defect it lacks.
"""
import re

# ------------------------------------------------------------------ s-expression spans


def span(t, start):
    """End index of the balanced s-expression opening at `start` (quoted parens do not count)."""
    depth, j, inq = 0, start, False
    while j < len(t):
        c = t[j]
        if inq:
            if c == "\\" and j + 1 < len(t):
                j += 1
            elif c == '"':
                inq = False
        elif c == '"':
            inq = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    raise ValueError("unbalanced s-expression")


def top_blocks(t):
    """(kind, start, end) of every item directly inside (kicad_pcb ...)."""
    out, i = [], t.index("(") + 1
    while True:
        i = t.find("(", i)
        if i < 0:
            break
        end = span(t, i)
        m = re.match(r"\(([\w.]+)", t[i:i + 40])
        out.append((m.group(1) if m else "", i, end))
        i = end
    return out


def inner_blocks(b, kind):
    """(start, end) of every (kind ...) child inside block text `b`, at any depth."""
    out = []
    for m in re.finditer(r"\(" + re.escape(kind) + r"[\s)]", b):
        out.append((m.start(), span(b, m.start())))
    return out


def fp_ref(b):
    m = re.search(r'\(property\s+"Reference"\s+"([^"]*)"', b) or re.search(r'\(fp_text\s+reference\s+"?([^"\s)]+)', b)
    return m.group(1) if m else None


def footprints(t):
    return [(fp_ref(t[s:e]), s, e) for k, s, e in top_blocks(t) if k in ("footprint", "module")]


def _num(x):
    return float(x)


def _fmt(x):
    return f"{x:.4f}".rstrip("0").rstrip(".")


def _at(b):
    m = re.search(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)(?:\s+(-?[\d.]+))?\)", b)
    return (_num(m.group(1)), _num(m.group(2)), _num(m.group(3) or 0)) if m else None


def _pads(b):
    """(start, end, text) of every pad in a footprint block."""
    return [(s, e, b[s:e]) for s, e in inner_blocks(b, "pad")]


def _pad_type(p):
    m = re.match(r'\(pad\s+"?[^"\s]*"?\s+(\w+)', p)
    return m.group(1) if m else ""


def _net_token(p):
    m = re.search(r'\(net\s+(?:\d+\s+)?(?:"[^"]*"|[^\s)]+)?\s*\)', p)
    return m.group(0) if m else None


def _segment_net(token):
    """A pad's net token as a track takes it: KiCad 8 writes `(net 3 "GND")` in a pad and `(net 3)` in a
    track; KiCad 10 writes `(net "GND")` in both."""
    m = re.match(r'\(net\s+(\d+)\s+"[^"]*"\s*\)', token)
    return f"(net {m.group(1)})" if m else token


def _replace_block(t, s, e, new):
    return t[:s] + new + t[e:]


def _passives(t):
    """Two-pad SMD resistors and capacitors, in file order: the commonest part on any board."""
    out = []
    for ref, s, e in footprints(t):
        b = t[s:e]
        pads = _pads(b)
        if ref and re.fullmatch(r"[RC]\d+", ref) and len(pads) == 2 and all(_pad_type(p) == "smd" for *_x, p in pads):
            attr = re.search(r"\(attr[^)]*\)", b)
            if all(_net_token(p) for *_x, p in pads) and not (attr and "dnp" in attr.group(0)):
                out.append((ref, s, e))
    return out


def _pick(items, n=1):
    """The n-th item counted from the middle of the list: not the first part placed, which is often
    a special one (a connector, a fiducial), and the same choice on every run."""
    if not items:
        return None
    return items[(len(items) // 2 + n - 1) % len(items)]


# ------------------------------------------------------------------ operators
# each takes the .kicad_pcb text and returns (new text, what was done, references or nets it names)


def track_too_thin(t):
    for k, s, e in top_blocks(t):
        if k == "segment":
            b = t[s:e]
            m = re.search(r"\(width\s+([\d.]+)\)", b)
            if m and _num(m.group(1)) >= 0.15 and _net_token(b):
                nb = b.replace(m.group(0), "(width 0.05)", 1)
                return _replace_block(t, s, e, nb), "a track narrowed to 0.05 mm", []
    return None


def via_drill_tiny(t):
    for k, s, e in top_blocks(t):
        if k == "via":
            b = t[s:e]
            nb = re.sub(r"\(size\s+[\d.]+\)", "(size 0.2)", b, count=1)
            nb = re.sub(r"\(drill\s+[\d.]+\)", "(drill 0.08)", nb, count=1)
            if nb != b:
                return _replace_block(t, s, e, nb), "a via drilled 0.08 mm with a 0.2 mm pad", []
    return None


def _first_tht_pad(t):
    for ref, s, e in footprints(t):
        b = t[s:e]
        for ps, pe, p in _pads(b):
            if (_pad_type(p) == "thru_hole" and re.search(r"\(drill\s+[\d.]+\)", p)
                    and re.search(r"\(size\s+[\d.]+\s+[\d.]+\)", p)):
                return ref, s, e, ps, pe, p
    return None


def pth_drill_huge(t):
    hit = _first_tht_pad(t)
    if not hit:
        return None
    ref, s, e, ps, pe, p = hit
    np_ = re.sub(r"\(drill\s+[\d.]+\)", "(drill 7)", p, count=1)
    np_ = re.sub(r"\(size\s+[\d.]+\s+[\d.]+\)", "(size 7.6 7.6)", np_, count=1)
    b = t[s:e]
    return _replace_block(t, s, e, b[:ps] + np_ + b[pe:]), f"{ref}: a plated hole drilled 7 mm", [ref]


def annular_thin(t):
    hit = _first_tht_pad(t)
    if not hit:
        return None
    ref, s, e, ps, pe, p = hit
    d = _num(re.search(r"\(drill\s+([\d.]+)\)", p).group(1))
    np_ = re.sub(r"\(size\s+[\d.]+\s+[\d.]+\)", f"(size {_fmt(d + 0.08)} {_fmt(d + 0.08)})", p, count=1)
    b = t[s:e]
    return (_replace_block(t, s, e, b[:ps] + np_ + b[pe:]), f"{ref}: a plated hole with a 0.04 mm annular ring",
            [ref])


def _move(t, s, e, dx, dy, to=None):
    b = t[s:e]
    at = _at(b)
    if not at:
        return None
    x, y = (to if to else (at[0] + dx, at[1] + dy))
    rot = f" {_fmt(at[2])}" if at[2] else ""
    m = re.search(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)(?:\s+(-?[\d.]+))?\)", b)
    # pad positions are relative to the footprint, so moving its (at ...) moves the whole part
    return _replace_block(t, s, e, b[:m.start()] + f"(at {_fmt(x)} {_fmt(y)}{rot})" + b[m.end():])


def footprint_off_board(t):
    hit = _pick(_passives(t))
    if not hit:
        return None
    ref, s, e = hit
    nt = _move(t, s, e, 300, 0)
    return (nt, f"{ref} moved 300 mm, off the board", [ref]) if nt else None


def parts_stacked(t):
    ps = _passives(t)
    if len(ps) < 2:
        return None
    a, b = _pick(ps), _pick(ps, 2)
    if a[0] == b[0]:
        return None
    at = _at(t[a[1]:a[2]])
    nt = _move(t, b[1], b[2], 0, 0, to=(at[0] + 0.3, at[1]))
    return (nt, f"{b[0]} placed on top of {a[0]}", [a[0], b[0]]) if nt else None


def pad_nets_swapped(t):
    for ref, s, e in _passives(t)[len(_passives(t)) // 2:] + _passives(t):
        b = t[s:e]
        (s1, e1, p1), (s2, e2, p2) = _pads(b)[:2]
        n1, n2 = _net_token(p1), _net_token(p2)
        if n1 and n2 and n1 != n2:
            q1, q2 = p1.replace(n1, n2, 1), p2.replace(n2, n1, 1)
            nb = b[:s1] + q1 + b[e1:s2] + q2 + b[e2:]
            return _replace_block(t, s, e, nb), f"{ref}: the nets of its two pads swapped on the PCB", [ref]
    return None


def value_changed(t):
    for ref, s, e in [p for p in _passives(t) if p[0].startswith("R")][::-1] or _passives(t)[::-1]:
        b = t[s:e]
        m = re.search(r'\(property\s+"Value"\s+"([^"]+)"', b) or re.search(r'\(fp_text\s+value\s+"?([^"\s)]+)"?', b)
        if m and re.match(r"\d", m.group(1)):
            new = "4M7" if m.group(1) != "4M7" else "1R"
            nb = b[:m.start(1)] + new + b[m.end(1):]
            return _replace_block(t, s, e, nb), f"{ref}: value {m.group(1)} changed to {new} on the PCB", [ref]
    return None


def footprint_removed(t):
    hit = _pick(_passives(t), 3)
    if not hit:
        return None
    ref, s, e = hit
    # the tracks to its pads stay, as when a part is deleted by mistake
    return t[:s] + t[e:], f"{ref} deleted from the PCB", [ref]


def _pad_xy(b):
    """Board coordinates of the first two pads of a footprint block."""
    import math
    at = _at(b)
    rot = math.radians(at[2])
    out = []
    for _s, _e, p in _pads(b)[:2]:
        m = re.search(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)", p)
        if not m:
            return None
        px, py = _num(m.group(1)), _num(m.group(2))
        out.append((at[0] + px * math.cos(rot) + py * math.sin(rot), at[1] - px * math.sin(rot) + py * math.cos(rot)))
    return out if len(out) == 2 else None


def silk_over_pad(t):
    hit = _pick(_passives(t), 4)
    if not hit:
        return None
    ref, s, e = hit
    b = t[s:e]
    xy = _pad_xy(b)
    if not xy:
        return None
    (x1, y1), (x2, y2) = xy
    layer = "B.SilkS" if re.search(r'\(layer\s+"?B\.Cu', b) else "F.SilkS"
    # a line from one pad centre to the other: across both pads whatever the part's rotation
    line = (f'\n\t(gr_line (start {_fmt(x1)} {_fmt(y1)}) (end {_fmt(x2)} {_fmt(y2)}) '
            f'(stroke (width 0.15) (type solid)) (layer "{layer}"))')
    i = t.rstrip().rfind(")")
    return t[:i] + line + "\n" + t[i:], f"a silkscreen line drawn across {ref}'s pads", [ref]


def outline_gap(t):
    for k, s, e in top_blocks(t):
        if k == "gr_line" and re.search(r'\(layer\s+"?Edge\.Cuts', t[s:e]):
            return t[:s] + t[e:], "one edge of the board outline deleted", []
    return None


def short_across_part(t):
    hit = _pick(_passives(t), 5)
    if not hit:
        return None
    ref, s, e = hit
    b = t[s:e]
    (_s1, _e1, p1), (_s2, _e2, p2) = _pads(b)[:2]
    xy = _pad_xy(b)
    if not xy or _net_token(p1) == _net_token(p2):
        return None
    (x1, y1), (x2, y2) = xy
    layer = "B.Cu" if re.search(r'\(layer\s+"?B\.Cu', b) else "F.Cu"
    seg = (f'\n\t(segment (start {_fmt(x1)} {_fmt(y1)}) (end {_fmt(x2)} {_fmt(y2)}) (width 0.2) '
           f'(layer "{layer}") {_segment_net(_net_token(p1))})')
    i = t.rstrip().rfind(")")
    return t[:i] + seg + "\n" + t[i:], f"a track shorting {ref}'s two pads", [ref]


def copper_at_edge(t):
    """A track laid along the longest straight piece of the outline, 0.05 mm inside it. Inside is the
    side toward the outline's middle: on a notched or rounded outline the box's own edge may be far
    from any copper, so the track follows a real edge."""
    import math
    lines = []
    for k, s, e in top_blocks(t):
        b = t[s:e]
        if k == "gr_line" and re.search(r'\(layer\s+"?Edge\.Cuts', b):
            m1 = re.search(r"\(start\s+(-?[\d.]+)\s+(-?[\d.]+)\)", b)
            m2 = re.search(r"\(end\s+(-?[\d.]+)\s+(-?[\d.]+)\)", b)
            if m1 and m2:
                lines.append(((_num(m1.group(1)), _num(m1.group(2))), (_num(m2.group(1)), _num(m2.group(2)))))
    seg = next((t[s:e] for k, s, e in top_blocks(t) if k == "segment" and _net_token(t[s:e])), None)
    if not lines or not seg:
        return None
    pts = [p for ln in lines for p in ln]
    mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    (x1, y1), (x2, y2) = max(lines, key=lambda ln: math.dist(*ln))
    length = math.dist((x1, y1), (x2, y2))
    if length < 2:
        return None
    nx, ny = -(y2 - y1) / length, (x2 - x1) / length
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    if (mx - cx) * nx + (my - cy) * ny < 0:
        nx, ny = -nx, -ny
    off = 0.05 + 0.125  # the track's edge 0.05 mm from the outline (0.25 mm wide)
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    a0, a1 = 0.4 * length, 0.6 * length
    sx, sy = x1 + ux * a0 + nx * off, y1 + uy * a0 + ny * off
    ex, ey = x1 + ux * a1 + nx * off, y1 + uy * a1 + ny * off
    net = _net_token(seg)
    layer = re.search(r'\(layer\s+"?([^")\s]+)', seg).group(1)
    new = (f'\n\t(segment (start {_fmt(sx)} {_fmt(sy)}) (end {_fmt(ex)} {_fmt(ey)}) (width 0.25) '
           f'(layer "{layer}") {net})')
    i = t.rstrip().rfind(")")
    return t[:i] + new + "\n" + t[i:], "a track laid 0.05 mm inside the board edge", []


def dnp_on_pcb_only(t):
    hit = _pick(_passives(t), 6)
    if not hit:
        return None
    ref, s, e = hit
    b = t[s:e]
    m = re.search(r"\(attr\s+([^)]*)\)", b)
    if m:
        nb = b[:m.end(1)] + " dnp" + b[m.end(1):]
    else:
        lm = re.search(r'\(layer\s+"?[^")]+"?\)', b)
        nb = b[:lm.end()] + "\n\t\t(attr smd dnp)" + b[lm.end():]
    return _replace_block(t, s, e, nb), f"{ref} marked do-not-populate on the PCB only", [ref]


OPERATORS = {
    "track_too_thin": (track_too_thin, "geometry"),
    "via_drill_tiny": (via_drill_tiny, "geometry"),
    "pth_drill_huge": (pth_drill_huge, "geometry"),
    "annular_thin": (annular_thin, "geometry"),
    "copper_at_edge": (copper_at_edge, "geometry"),
    "outline_gap": (outline_gap, "outline"),
    "footprint_off_board": (footprint_off_board, "placement"),
    "parts_stacked": (parts_stacked, "placement"),
    "silk_over_pad": (silk_over_pad, "silkscreen"),
    "short_across_part": (short_across_part, "connectivity"),
    "pad_nets_swapped": (pad_nets_swapped, "parity"),
    "value_changed": (value_changed, "parity"),
    "footprint_removed": (footprint_removed, "parity"),
    "dnp_on_pcb_only": (dnp_on_pcb_only, "parity"),
}


def apply(name, text):
    """(new text, description, names) or None when the operator does not apply to this board."""
    fn, _family = OPERATORS[name]
    try:
        out = fn(text)
    except (ValueError, AttributeError, IndexError):
        return None
    if not out or out[0] == text:
        return None
    return out
