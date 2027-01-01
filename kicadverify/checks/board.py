"""Board checks from a direct parse of .kicad_pcb (independent of kicad-cli and of any MCP server
that generated the design)."""
import math
import re
from fnmatch import fnmatch
from pathlib import Path

from .. import sexp
from ..config import DATA
from ..report import FAIL, NOT_VERIFIABLE, PASS, WARN, Result, count, coverage, not_verifiable
from ..waivers import vkey
from . import refill as refill_src

POWER_RE = re.compile(r"(^|/)(\+|V)(\d|CC|DD|BUS|IN|BAT|SYS)|GND|VBAT|VMOT|VSYS", re.I)
# a word after the rail name that makes it a control or status signal of that rail: VBUS_EN, VIN_SENSE
# (matched on the last path component, so a sheet named /Sense/ does not hide its rails)
SIGNAL_RE = re.compile(r"[_\-.](N?EN|ENABLE|N?FAULT|N?FLT|PG|PGOOD|N?OK|SENSE|SNS|DET|DETECT|ADC|MON|STAT|STATUS"
                       r"|CTRL|CTL|ALERT|DIV)([_\-.]|$)", re.I)
# footprints with no physical body to model, matched case-insensitively anywhere in the footprint name
# (KiCad's Symbol:OSHW-Logo..., a project's LIBRESOLAR_LOGO, a Tag-Connect cable footprint)
NO_MODEL_OK = ("testpoint", "mountinghole", "fiducial", "nettie", "logo", "symbol:", "solderjumper",
               "solderwirepad", "tag-connect", "layermarker")


def needs_model(fp):
    """A footprint that places a body on the board: it has pads, is not board-only, and its name is
    not one of the body-less kinds above."""
    name = fp["name"].lower()
    return bool(fp["pads"]) and "board_only" not in fp["attr"] and not any(k in name for k in NO_MODEL_OK)


def _net(node, names=None):
    """Net name of a pad, track, via or zone. KiCad 10 writes `(net "GND")`; KiCad 9 and earlier write
    `(net 1 "GND")` on pads but only `(net 1)` on tracks, vias and zones, resolved through the board's
    net table (`names`)."""
    net = sexp.child(node, "net")
    if not net or len(net) < 2:
        return None
    if len(net) > 2:
        return net[2] or None
    return (names or {}).get(net[1], net[1]) or None


def _xy(node, name):
    c = sexp.child(node, name)
    return (sexp.num(c[1]), sexp.num(c[2])) if c and len(c) > 2 else None


def _drill(node):
    dr = sexp.child(node, "drill")
    if not dr or len(dr) < 2:
        return None
    vals = [sexp.num(v) for v in dr[1:] if not isinstance(v, list) and v != "oval"]
    if not vals:
        return None
    return (vals[0], vals[1] if len(vals) > 1 and dr[1] == "oval" else vals[0])


def _stroke_w(g):
    """Ink width of one drawing item: 0 when the item carries no stroke (a hairline)."""
    st = sexp.child(g, "stroke")
    w = sexp.child(st, "width") if st else None
    return sexp.num(w[1]) if w and len(w) > 1 else 0.0


# a chain of thin tracks that ends at a single capacitor or test point is a stub (decoupling, probing):
# no DC load current flows in it, so its width is not a current-capacity question
STUB_REF = re.compile(r"^(C|CP|TP)\d+$", re.I)


def ipc2221_width_mm(current_a, copper_mm, dt_c=10.0, internal=False):
    """IPC-2221 track width for `current_a` with a `dt_c` temperature rise: I = k dT^0.44 A^0.725
    (A in mil^2; k = 0.048 outer layers, 0.024 inner layers)."""
    k = 0.024 if internal else 0.048
    area_mil2 = (current_a / (k * dt_c ** 0.44)) ** (1 / 0.725)
    return area_mil2 / (copper_mm / 0.0254) * 0.0254


def _chains(segs):
    """Groups of segments joined end to end (within 1 µm)."""
    parent = list(range(len(segs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    at = {}
    for i, s in enumerate(segs):
        for pt in (s["start"], s["end"]):
            key = (round(pt[0], 3), round(pt[1], 3))
            if key in at:
                parent[find(i)] = find(at[key])
            else:
                at[key] = i
    groups = {}
    for i in range(len(segs)):
        groups.setdefault(find(i), []).append(segs[i])
    return list(groups.values())


def _current(params, net):
    """Declared DC current (A) of a net: params.net_currents by exact name, or by a '~regex' key."""
    for k, v in (params.get("net_currents") or {}).items():
        k = str(k)
        if (k.startswith("~") and re.fullmatch(k[1:], net)) or k == net:
            return float(v)
    return None


def power_width(board, label, params):
    """PCB-WIDTH-001. Power nets are found by name; on each, the chains of tracks narrower than the
    limit are judged, except stubs to capacitors and test points. The limit is IPC-2221 for a declared
    current, else the project's min_power_width_mm; with neither, the chain is a coverage gap that asks
    for the net's current."""
    explicit = params.get("min_power_width_mm")
    review = float(params.get("power_review_width_mm", 0.25))
    dt = float(params.get("width_temp_rise_c", 10))
    extra = [re.compile(x, re.I) for x in params.get("power_net_patterns") or []]
    by_net = {}
    for tr in board["tracks"]:
        n = tr["net"] or ""
        if tr["start"] and tr["end"] and (any(r.search(n) for r in extra) or _current(params, n) is not None
                                          or (POWER_RE.search(n) and not SIGNAL_RE.search(n.rsplit("/", 1)[-1]))):
            by_net.setdefault(n, []).append(tr)
    viol, gaps = [], []
    for net, segs in sorted(by_net.items()):
        cur = _current(params, net)

        def limit(tr, cur=cur):
            if cur is not None:
                cu = board.get("copper_mm", {}).get(tr["layer"]) or 0.035
                return ipc2221_width_mm(cur, cu, dt, internal=tr["layer"] not in ("F.Cu", "B.Cu"))
            return float(explicit) if explicit is not None else review
        thin = [tr for tr in segs if tr["width"] < limit(tr) - 1e-6]
        open_pts, open_w = [], None
        for chain in _chains(thin):
            pts = [pt for tr in chain for pt in (tr["start"], tr["end"])]
            # a dead end at ONE capacitor or test point: a thin track between two capacitors may be in
            # the rail's main path (bulk capacitor, thin track, decoupling capacitor, load)
            reached = _reached_pads(board, net, pts)
            if len(reached) == 1 and STUB_REF.match(reached[0].split(".")[0]):
                continue
            w = min(tr["width"] for tr in chain)
            where = _reaches(board, net, pts)
            if cur is not None:
                tr = min(chain, key=lambda x: x["width"] - limit(x))
                cu = board.get("copper_mm", {}).get(tr["layer"]) or 0.035
                viol.append({"key": vkey("width", net, tr["layer"]),
                             "text": f"{net}: {tr['width']} mm on {tr['layer']} for {cur:g} A; IPC-2221 needs "
                                     f"{limit(tr):.2f} mm (+{dt:g} °C, {cu * 1000:.0f} µm copper){where}"})
            elif explicit is not None:
                viol.append({"key": vkey("width", net), "text": f"{net}: {w} mm{where}"})
            else:
                open_pts += pts
                open_w = w if open_w is None else min(open_w, w)
        if open_pts:  # one gap per net, whatever the number of chains: the input asked for is the same
            gaps.append({"key": vkey("widthgap", net),
                         "text": f"{net}: tracks down to {open_w} mm{_reaches(board, net, open_pts)}; declare the "
                                 "net's current in params.net_currents to check them against IPC-2221"})
    # a power net with no tracks is not unrouted when a committed pour carries it: it counts as
    # examined, with a note, because a pour has no trace width to judge
    pour_nets = {}
    for src in (board.get("pours", []), board.get("zone_fills", [])):
        for p in src:
            net = p.get("net") or ""
            if net and net not in by_net and (any(r.search(net) for r in extra)
                                              or _current(params, net) is not None
                                              or (POWER_RE.search(net)
                                                  and not SIGNAL_RE.search(net.rsplit("/", 1)[-1]))):
                pour_nets.setdefault(net, set()).add(p["layer"])
    pour_only = sorted(pour_nets)
    n = len(by_net) + len(pour_only)
    if explicit is not None and not viol:
        detail = f"{label}: no power net below {explicit} mm outside decoupling stubs"
    else:
        detail = f"{label}: {count(len(viol), 'power track')} too narrow for its current or limit"
    if gaps:
        detail += f"; {count(len(gaps), 'net')} with thin tracks and no declared current"
    if pour_only:
        # a net carried by copper pour has no trace to be too narrow: the pour is wider than any
        # track would be. A neck inside a pour is not measured (the limits say so)
        detail += (f"; {count(len(pour_only), 'net')} routed by copper pour only ({', '.join(pour_only[:4])}"
                   f"{' ...' if len(pour_only) > 4 else ''}): no track to judge, necks in a pour are not measured")
    return Result("PCB-WIDTH-001", FAIL if viol else PASS, detail, violations=viol,
                  coverage=coverage("routed power nets", n, gaps))


def net_copper(board, net):
    """Every source of copper for one net: routed track length (mm per layer), via count, and the
    layers where a committed pour or a zone fill carries it. `has_copper` is the union, so a net
    nobody drew a track on is not unrouted when a pour carries it."""
    per_layer = {}
    for t in board["tracks"]:
        if t.get("net") == net and t.get("start") and t.get("end"):
            per_layer[t["layer"]] = per_layer.get(t["layer"], 0.0) + math.dist(t["start"], t["end"])
    vias = sum(1 for v in board["vias"] if v.get("net") == net)
    pour_layers = sorted({p["layer"] for p in board.get("pours", []) if p.get("net") == net}
                         | {f["layer"] for f in board.get("zone_fills", []) if f.get("net") == net})
    return {"tracks_mm": per_layer, "vias": vias, "pour_layers": pour_layers,
            "has_copper": bool(per_layer or vias or pour_layers)}


def _reaches(board, net, points, limit=8):
    """' (thin tracks reach R5.1, R13.1)': the pads of `net` that the narrow segments end on, so a
    reader can tell a feed to a divider or a pull-up from the rail's main current path."""
    hit = _reached_pads(board, net, points)
    if not hit:
        return ""
    more = f" and {len(hit) - limit} more" if len(hit) > limit else ""
    return f" (thin tracks reach {', '.join(hit[:limit])}{more})"


def _reached_pads(board, net, points):
    hit = []
    for fp in board["footprints"]:
        for p in fp["pads"]:
            if p["net"] != net:
                continue
            r = max(p["size"]) / 2 if p["size"] else 0.0
            if any(math.hypot(x - p["x"], y - p["y"]) <= r + 1e-6 for x, y in points):
                hit.append(f"{fp['ref']}.{p['number']}")
    return sorted(set(hit))


# a part whose value says it is not fitted (koppar-lte-modem's four capacitors valued DNP, with no
# DNP attribute): a BOM or CPL may leave it out (koppar) or list it with no part number for the fab
# to skip (abn6502's NC lines); either is consistent
DNP_VALUE_RE = re.compile(r"DNP|DNF|DNI|NF|NP|N/?C|NOPOP|NO ?POP|DO ?NOT ?(PLACE|POPULATE|FIT|MOUNT)", re.I)


def load(pcb):
    tree = sexp.parse(Path(pcb).read_text(encoding="utf-8"))
    names = {n[1]: n[2] for n in sexp.children(tree, "net") if len(n) > 2}  # KiCad <= 9 net table
    fps = []
    for fp in sexp.children(tree, "footprint"):
        at = sexp.child(fp, "at") or ["at", "0", "0"]
        fx, fy = sexp.num(at[1]), sexp.num(at[2])
        rot = sexp.num(at[3]) if len(at) > 3 else 0.0
        a = math.radians(rot)
        pads = []
        for p in sexp.children(fp, "pad"):
            pat = sexp.child(p, "at") or ["at", "0", "0"]
            px, py = sexp.num(pat[1]), sexp.num(pat[2])
            d = _drill(p)
            # a .kicad_pcb stores a pad's angle already including the footprint rotation:
            # the absolute orientation is the stored angle itself (the footprint's only
            # when the pad omits the angle); adding rot again turns non-square pads of
            # a footprint at 90 or 270 by a further 90
            pa = sexp.num(pat[3]) if len(pat) > 3 else rot
            pads.append({
                "number": p[1] if len(p) > 1 else "", "type": p[2] if len(p) > 2 else "",
                "shape": p[3] if len(p) > 3 and isinstance(p[3], str) else "",
                "angle": pa,
                "net": _net(p),
                "x": fx + px * math.cos(a) + py * math.sin(a),
                "y": fy - px * math.sin(a) + py * math.cos(a),
                "drill": d[0] if d else None, "drill2": d[1] if d else None,
                "size": _xy(p, "size") or (0.0, 0.0),
                "layers": list((sexp.child(p, "layers") or [])[1:]),
                "board_angle": pa,
                "rratio": sexp.num((sexp.child(p, "roundrect_rratio") or [None, None])[1]),
            })
        attr = [x for x in (sexp.child(fp, "attr") or [])[1:]]
        silk_fp = []
        for kind in ("fp_line", "fp_arc", "fp_rect", "fp_circle", "fp_poly"):
            for g in sexp.children(fp, kind):
                ly = (sexp.child(g, "layer") or ["", ""])[1]
                if ly in ("F.SilkS", "B.SilkS"):
                    segs = [((fx + x * math.cos(a) + y * math.sin(a), fy - x * math.sin(a) + y * math.cos(a)),
                             (fx + u * math.cos(a) + v * math.sin(a), fy - u * math.sin(a) + v * math.cos(a)))
                            for (x, y), (u, v) in _outline_segments(kind, g)]
                    silk_fp.append({"layer": ly, "kind": kind.split("_", 1)[1], "w": _stroke_w(g),
                                    "segs": segs})
        silk_text_fp = [_text_item(g, fx, fy, rot) for g in sexp.children(fp, "fp_text")]
        silk_text_fp = [it for it in silk_text_fp if it]
        # the part's body as its library draws it on the fabrication layer: the extents a courtyard
        # adds its placement margin to
        body_pts = []
        for kind in ("fp_line", "fp_arc", "fp_rect", "fp_circle", "fp_poly"):
            for g in sexp.children(fp, kind):
                if (sexp.child(g, "layer") or ["", ""])[1] in ("F.Fab", "B.Fab"):
                    for (x, y), (u, v) in _outline_segments(kind, g):
                        body_pts += [(fx + x * math.cos(a) + y * math.sin(a), fy - x * math.sin(a) + y * math.cos(a)),
                                     (fx + u * math.cos(a) + v * math.sin(a), fy - u * math.sin(a) + v * math.cos(a))]
        edges_fp = []
        for kind in ("fp_line", "fp_arc", "fp_rect", "fp_circle", "fp_poly"):
            for g in sexp.children(fp, kind):
                if (sexp.child(g, "layer") or ["", ""])[1] == "Edge.Cuts":
                    edges_fp += [((fx + x * math.cos(a) + y * math.sin(a), fy - x * math.sin(a) + y * math.cos(a)),
                                  (fx + u * math.cos(a) + v * math.sin(a), fy - u * math.sin(a) + v * math.cos(a)))
                                 for (x, y), (u, v) in _outline_segments(kind, g)]
        fps.append({
            "edges": edges_fp,
            "name": fp[1] if len(fp) > 1 else "", "ref": _fp_field(fp, "Reference") or "?",
            "value": _fp_field(fp, "Value") or "", "layer": (sexp.child(fp, "layer") or ["", "F.Cu"])[1],
            "x": fx, "y": fy, "rot": rot, "attr": attr, "dnp": "dnp" in attr,
            "dnp_value": bool(DNP_VALUE_RE.fullmatch((_fp_field(fp, "Value") or "").strip())),
            "models": [m[1] for m in sexp.children(fp, "model") if len(m) > 1], "pads": pads,
            "silk": silk_fp, "silk_text": silk_text_fp,
            "props": {str(c[1]): str(c[2]) for c in sexp.children(fp, "property") if len(c) > 2},
            "body": ((min(x for x, _ in body_pts), min(y for _, y in body_pts),
                      max(x for x, _ in body_pts), max(y for _, y in body_pts)) if body_pts else None),
        })
    tracks = []
    for kind in ("segment", "arc"):
        for s in sexp.children(tree, kind):
            w = sexp.child(s, "width")
            base = {"net": _net(s, names), "width": sexp.num(w[1]) if w else 0.0,
                    "layer": (sexp.child(s, "layer") or ["", ""])[1]}
            st, en, mid = _xy(s, "start"), _xy(s, "end"), _xy(s, "mid")
            if kind == "arc" and st and en and mid:
                # an arc bulges away from its chord (by 1.46 mm for a 90 degree arc of 5 mm radius):
                # it is kept as the polyline through it, ends snapped to the arc's own end points
                pts = _arc_pts(st, mid, en)
                pts[0], pts[-1] = st, en
                tracks += [{**base, "start": a, "end": b, "arc": True} for a, b in zip(pts, pts[1:], strict=False)]
            else:
                tracks.append({**base, "start": st, "end": en})
    vias = []
    for v in sexp.children(tree, "via"):
        d = _drill(v)
        size = sexp.child(v, "size")
        vias.append({"net": _net(v, names), "pos": _xy(v, "at"), "drill": d[0] if d else None,
                     "size": sexp.num(size[1]) if size else 0.0})
    zones = [{"net": (sexp.child(z, "net_name") or [None, None])[1] or _net(z, names),
              "layers": list((sexp.child(z, "layers") or sexp.child(z, "layer") or [])[1:]),
              "keepout": bool(sexp.child(z, "keepout") or sexp.child(z, "rule"))}
             for z in sexp.children(tree, "zone")]
    edge_segments = [s for fp in fps for s in fp["edges"]]
    for kind in ("gr_line", "gr_arc", "gr_rect", "gr_circle", "gr_poly"):
        for g in sexp.children(tree, kind):
            if (sexp.child(g, "layer") or ["", ""])[1] == "Edge.Cuts":
                edge_segments += _outline_segments(kind.replace("gr_", "fp_"), g)
    silk = []
    for kind in ("gr_line", "gr_arc", "gr_rect", "gr_circle", "gr_poly"):
        for g in sexp.children(tree, kind):
            ly = (sexp.child(g, "layer") or ["", ""])[1]
            if ly in ("F.SilkS", "B.SilkS"):
                silk.append({"layer": ly, "kind": kind.split("_", 1)[1], "w": _stroke_w(g),
                             "segs": _outline_segments(kind.replace("gr_", "fp_"), g)})
    silk_text = [it for g in sexp.children(tree, "gr_text") if (it := _text_item(g))]
    # a committed copper pour: a filled polygon on a copper layer carrying a net, drawn outside any
    # zone block. It is real routing copper: a net carried only by one of these is not unrouted.
    pours = []
    for kind in ("gr_poly", "gr_rect", "gr_circle", "gr_line", "gr_arc"):
        for g in sexp.children(tree, kind):
            ly = (sexp.child(g, "layer") or ["", ""])[1]
            net = _net(g, names)
            if ly.endswith(".Cu") and net:
                pours.append({"net": net, "layer": ly, "kind": kind.split("_", 1)[1],
                              "segs": _outline_segments(kind.replace("gr_", "fp_"), g)})
    edge = [p for s in edge_segments for p in s]
    zone_fills = []
    for z in sexp.children(tree, "zone"):
        zn = (sexp.child(z, "net_name") or [None, None])[1] or _net(z, names)
        for fpoly in sexp.children(z, "filled_polygon"):
            pts = sexp.child(fpoly, "pts")
            if pts:
                zone_fills.append({"net": zn, "layer": (sexp.child(fpoly, "layer") or ["", ""])[1],
                                   "pts": [(sexp.num(q[1]), sexp.num(q[2])) for q in sexp.children(pts, "xy")]})
    setup = sexp.child(tree, "setup") or []
    layers = sexp.child(tree, "layers") or []
    general = sexp.child(tree, "general") or []
    th = sexp.child(general, "thickness")
    copper_mm, stackup = {}, []
    for ly in sexp.children(sexp.child(setup, "stackup") or [], "layer"):
        typ = (sexp.child(ly, "type") or ["", ""])[1]
        th = sexp.child(ly, "thickness")
        if typ == "copper":
            stackup.append({"kind": "copper", "name": ly[1],
                            "thickness": sexp.num(th[1]) if th else None})
            if th:
                copper_mm[ly[1]] = sexp.num(th[1])
        elif "dielectric" in typ:
            er = sexp.child(ly, "epsilon_r")
            stackup.append({"kind": "dielectric", "thickness": sexp.num(th[1]) if th else None,
                            "er": sexp.num(er[1]) if er else None})
    copper = [ly[1] for ly in layers[1:] if isinstance(ly, list) and len(ly) > 2 and str(ly[1]).endswith(".Cu")]
    for z in zones:  # KiCad writes a zone on both outer layers as "F&B.Cu", and on every layer as "*.Cu"
        out = []
        for ly in z["layers"]:
            out += (["F.Cu", "B.Cu"] if ly == "F&B.Cu" else copper if ly == "*.Cu" and copper else [ly])
        z["layers"] = list(dict.fromkeys(out))
    return {"footprints": fps, "tracks": tracks, "vias": vias, "zones": zones, "silk": silk,
            "pours": pours,
            "edge_segments": edge_segments, "zone_fills": zone_fills,
            "aux_origin": _xy(setup, "aux_axis_origin") or (0.0, 0.0),
            "grid_origin": _xy(setup, "grid_origin") or (0.0, 0.0),
            "plot_aux_origin": (sexp.child(sexp.child(setup, "pcbplotparams") or [], "useauxorigin")
                                or ["", "no"])[1] in ("yes", "true"),
            "copper_layers": [ly[1] for ly in layers[1:] if isinstance(ly, list) and len(ly) > 2
                              and str(ly[1]).endswith(".Cu")],
            "thickness": sexp.num(th[1], 1.6) if th else 1.6,
            "copper_mm": copper_mm,  # per copper layer, from the board stackup (empty: not declared)
            "stackup": stackup,      # the layer stack in order: copper and the dielectric between
            "silk_text": silk_text,  # board-level text on the silk layers (footprints carry their own)
            "outline_bbox": ([min(p[0] for p in edge), min(p[1] for p in edge),
                              max(p[0] for p in edge), max(p[1] for p in edge)] if edge else None)}


def _circle_pts(cx, cy, r, a0=0.0, sweep=2 * math.pi, n=16):
    return [(cx + r * math.cos(a0 + sweep * i / n), cy + r * math.sin(a0 + sweep * i / n)) for i in range(n + 1)]


def _arc_pts(s, m, e, n=16):
    """Polyline through an arc given by start, mid and end points."""
    ax, ay = s
    bx, by = m
    cx, cy = e
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [s, e]
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    a0, am, a1 = (math.atan2(p[1] - uy, p[0] - ux) for p in (s, m, e))

    def ccw(a, b):
        return (b - a) % (2 * math.pi)
    sweep = ccw(a0, a1) if ccw(a0, am) <= ccw(a0, a1) else -ccw(a1, a0)
    return _circle_pts(ux, uy, r, a0, sweep, n)


def _outline_segments(kind, g):
    """Line segments of one Edge.Cuts item (local coordinates for fp_* items inside footprints)."""
    st, en, mid, ce = _xy(g, "start"), _xy(g, "end"), _xy(g, "mid"), _xy(g, "center")
    pts = []
    if kind == "fp_line" and st and en:
        pts = [st, en]
    elif kind == "fp_arc" and st and en and mid:
        pts = _arc_pts(st, mid, en)
    elif kind == "fp_rect" and st and en:
        pts = [st, (en[0], st[1]), en, (st[0], en[1]), st]
    elif kind == "fp_circle" and ce and en:
        pts = _circle_pts(ce[0], ce[1], math.hypot(en[0] - ce[0], en[1] - ce[1]), n=32)
    elif kind == "fp_poly":
        pp = sexp.child(g, "pts")
        pts = [(sexp.num(p[1]), sexp.num(p[2])) for p in sexp.children(pp, "xy")] if pp else []
        if pts:
            pts.append(pts[0])
    return [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]


def mounting_holes(board, params):
    refs = set(params.get("mounting_refs") or [])
    out = []
    for fp in board["footprints"]:
        # a tooling hole (MountingHole:ToolingHole_1.152mm) locates the panel on the assembly line:
        # no screw, washer or standoff sits in it, so it has no keep-out
        tooling = "toolinghole" in fp["name"].split(":")[-1].lower()
        if fp["ref"] in refs or ("mountinghole" in fp["name"].lower() and not tooling):
            holes = [p for p in fp["pads"] if p["drill"]]
            if holes:
                h = max(holes, key=lambda p: p["drill"])
                out.append({"ref": fp["ref"], "x": h["x"], "y": h["y"], "drill": h["drill"], "net": h["net"]})
    return out


def _seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def approved_footprints(root):
    """Footprints approved for this design, as (exact names, glob patterns).

    The shipped defaults (data/approved_footprints_default.txt) cover the standard
    KiCad library prefixes; the project may extend or narrow them with its own list
    at verification/pcb/approved_footprints.txt.
    """
    names, patterns = set(), set()
    for f in [DATA / "approved_footprints_default.txt", DATA / "approved_footprints.txt",
              Path(root) / "verification" / "pcb" / "approved_footprints.txt"]:
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                line = line.split("#")[0].strip()
                if line:
                    (patterns if any(c in line for c in "*?[") else names).add(line)
    return names, patterns


def _fp_field(fp, key):
    """A footprint's Reference or Value: a (property ...) since KiCad 8, an (fp_text reference ...)
    or (fp_text value ...) in boards saved by KiCad 6 and 7, which still open in KiCad 10. Reading
    only the property left every footprint of a KiCad 7 board named "?"."""
    v = sexp.prop(fp, key)
    if v is not None:
        return v
    for t in sexp.children(fp, "fp_text"):
        if len(t) > 2 and str(t[1]).lower() == key.lower():
            return t[2]
    return None


def _pt_in_poly(pt, poly):
    x, y = pt
    inside = False
    for i, (x1, y1) in enumerate(poly):
        x2, y2 = poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _seg_cross(a1, a2, b1, b2):
    d = (a2[0] - a1[0]) * (b2[1] - b1[1]) - (a2[1] - a1[1]) * (b2[0] - b1[0])
    if d == 0:
        return False
    t = ((b1[0] - a1[0]) * (b2[1] - b1[1]) - (b1[1] - a1[1]) * (b2[0] - b1[0])) / d
    u = ((b1[0] - a1[0]) * (a2[1] - a1[1]) - (b1[1] - a1[1]) * (a2[0] - a1[0])) / d
    return 0 <= t <= 1 and 0 <= u <= 1


def _polys_touch(a, b):
    """Two closed polygons overlap or touch: a vertex of either inside the other, or any pair of
    edges crossing (a thermal-relief spoke terminating on the pad edge has no vertex inside)."""
    if _pt_in_poly(a[0], b) or _pt_in_poly(b[0], a):
        return True
    return any(_seg_cross(a[i], a[(i + 1) % len(a)], b[j], b[(j + 1) % len(b)])
               for i in range(len(a)) for j in range(len(b)))


def _pad_poly(p):
    """Copper outline of one pad on the board, or None for a shape the check does not parse."""
    size = p.get("size") or (0.0, 0.0)
    w, h = size[0], size[1]
    if w <= 0 or h <= 0:
        return None
    shape = p.get("shape") or ""
    if shape == "circle":
        return _circle_pts(p["x"], p["y"], w / 2, n=16)
    a = math.radians(p.get("board_angle") or 0.0)
    ca, sa = math.cos(a), math.sin(a)

    def place(dx, dy):
        return (p["x"] + dx * ca + dy * sa, p["y"] - dx * sa + dy * ca)

    if shape == "oval":
        r = min(w, h) / 2
        L = abs(w - h) / 2
        if L <= 1e-9:
            return _circle_pts(p["x"], p["y"], r, n=16)
        pts = _circle_pts(-L, 0, r, a0=math.pi / 2, sweep=math.pi, n=8)
        pts += _circle_pts(L, 0, r, a0=-math.pi / 2, sweep=math.pi, n=8)
        return [place(x, y) for x, y in pts]
    if shape not in ("rect", "roundrect"):
        return None
    hw, hh = w / 2, h / 2
    rr = ((p.get("rratio") if p.get("rratio") is not None else 0.25) * min(w, h) / 2
          if shape == "roundrect" else 0.0)
    if rr <= 1e-9:
        return [place(x, y) for x, y in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))]
    pts = []
    for sx, sy in ((1, -1), (1, 1), (-1, 1), (-1, -1)):
        a0 = 0.0 if sx > 0 else math.pi
        a1 = math.pi / 2 if sy > 0 else -math.pi / 2
        sweep = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        pts += _circle_pts(sx * (hw - rr), sy * (hh - rr), rr, a0=a0, sweep=sweep, n=4)
    return [place(x, y) for x, y in pts]


def _text_item(g, fx=0.0, fy=0.0, rot=0.0):
    """One text item printed on a silkscreen layer, in board coordinates, or None: footprint text
    comes in local coordinates and is turned by the footprint's placement; board text is already
    absolute. A hidden item is not printed, so it is not collected."""
    txt = g[2] if len(g) > 2 and isinstance(g[2], str) else (g[1] if len(g) > 1 and isinstance(g[1], str) else None)
    if not txt or not txt.strip():
        return None
    lyr = sexp.child(g, "layer")
    ly = (lyr or ["", ""])[1]
    if ly not in ("F.SilkS", "B.SilkS") or (lyr and "hide" in lyr[2:]):
        return None
    at = sexp.child(g, "at") or ["at", "0", "0"]
    x, y = sexp.num(at[1]), sexp.num(at[2])
    ang = sexp.num(at[3]) if len(at) > 3 else 0.0
    eff = sexp.child(g, "effects")
    font = sexp.child(eff, "font") if eff else []
    size = sexp.child(font, "size") or ["size", "1.27", "1.27"]
    h = sexp.num(size[1], 1.27)
    w = sexp.num(size[2], h) if len(size) > 2 else h
    a = math.radians(rot)
    return {"layer": ly, "text": txt, "x": fx + x * math.cos(a) + y * math.sin(a),
            "y": fy - x * math.sin(a) + y * math.cos(a), "angle": ang + rot, "h": h, "w": w}


def _text_rect(it):
    """Outline of the box one text item is printed in, as segments. Estimated, not measured: the
    stroke font's advance is about 0.72 of the character height (stretched text widens by the
    width axis), line spacing 1.4, default justification centred on the item's point."""
    lines = (it.get("text") or "?").split("\n")
    h = it.get("h") or 1.27
    w = it.get("w") or h
    adv = 0.72 * (w if w and abs(w - h) > 1e-9 else h)
    bw = max(len(x) for x in lines) * adv * 0.92 / 2
    bh = len(lines) * 1.4 * h * 0.92 / 2
    a = math.radians(it.get("angle") or 0.0)
    ca, sa = math.cos(a), math.sin(a)
    cx, cy = it["x"], it["y"]
    corners = [(-bw, -bh), (bw, -bh), (bw, bh), (-bw, bh), (-bw, -bh)]

    def place(dx, dy):
        return (cx + dx * ca + dy * sa, cy - dx * sa + dy * ca)
    return [(place(dx, dy), place(ex, ey)) for (dx, dy), (ex, ey) in zip(corners, corners[1:], strict=False)]


def _text_hits(it, poly):
    """A text box touches a pad outline: any corner of one inside the other, or any two edges
    cross, so a pad fully inside the box and a box fully inside a pad both count."""
    segs = _text_rect(it)
    pts = [s[0] for s in segs]
    closed = pts + [pts[0]]
    for (a, b) in segs:
        if _pt_in_poly(a, poly) or _pt_in_poly(b, poly):
            return True
        for c in poly:
            if _pt_in_poly(c, closed):
                return True

    def o(p, q, r):
        s = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return (s > 1e-12) - (s < -1e-12)
    for (a, b) in segs:
        for (c, d) in _poly_edges(poly):
            if o(a, b, c) * o(a, b, d) <= 0 and o(c, d, a) * o(c, d, b) <= 0:
                return True
    return False


def _poly_edges(poly):
    return [(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))]


def body_box(fp):
    """The part's outline as a box: its fabrication-layer drawing, or its pads (holes included)
    when the library draws none (a mounting hole)."""
    if fp.get("body"):
        return fp["body"]
    boxes = [(p["x"] - max(p["size"]) / 2, p["y"] - max(p["size"]) / 2, p["x"] + max(p["size"]) / 2,
              p["y"] + max(p["size"]) / 2) for p in fp["pads"] if p.get("size")]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def _silk_hits(seg, poly, sw):
    """A silkscreen segment touches a pad when its ink reaches the copper (see _silk_overlap)."""
    return _silk_overlap(seg, poly, sw) > 1e-9


# the stroke's centre line has to enter the copper by more than this for the ink to be "on the pad";
# less is the ink's edge grazing the pad edge, which the fab's clipping at the mask opening removes
SILK_ENTER_MM = 0.01


def _bbox(pts, grow=0.0):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs) - grow, min(ys) - grow, max(xs) + grow, max(ys) + grow


def _silk_overlap(seg, poly, sw):
    """How far the ink of one silkscreen stroke reaches into a pad, in mm (0 or less: clear).
    With its centre line inside the pad, half the stroke plus how deep the centre line goes;
    outside, half the stroke minus the centre line's distance to the copper. The stroke is sampled
    every 10 µm, so a line crossing a pad between two of its corners counts (comparing only the
    pad's corners with the line missed it)."""
    a, b = seg
    sx0, sy0, sx1, sy1 = _bbox([a, b], sw / 2)
    px0, py0, px1, py1 = _bbox(poly)
    if sx1 < px0 or px1 < sx0 or sy1 < py0 or py1 < sy0:
        return -1.0
    edges = _poly_edges(poly)
    n = max(2, min(400, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 0.01) + 2))
    best = -1e9
    for i in range(n):
        t = i / (n - 1)
        pt = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        d = min(_seg_dist(pt, c, e) for c, e in edges)
        best = max(best, sw / 2 + d if _pt_in_poly(pt, poly) else sw / 2 - d)
    return best


def _exposed_pads(board):
    """({side: [(name, pad outline)]}, gaps) of the exposed copper of every fitted footprint,
    side F or B. Shared by the silkscreen checks."""
    exposed = {"F": [], "B": []}
    gaps, rings = [], set()
    for fp in board["footprints"]:
        if fp["dnp"]:
            continue
        ring = fp["name"].split(":")[-1].lower().startswith("mountinghole")
        for p in fp["pads"]:
            if p.get("type") not in ("smd", "thru_hole"):
                continue
            name = f"{fp['ref']}.{p['number']}" if p["number"] else fp["ref"]
            if ring:
                rings.add(name)
            poly = _pad_poly(p)
            if poly is None:
                gaps.append({"key": vkey("silkgap", name),
                             "text": f"{name}: pad shape not parsed (not checked)"})
                continue
            lys = set(p.get("layers") or [])
            for side in ("F", "B"):
                # copper on that side AND a mask opening there: a module's thermal-via pads (pad 41 of
                # an ESP32-S3 module) carry *.Cu and F.Mask only, tented on the back where a logo sits
                # (an SMD pad listing no mask layer at all is taken as exposed, as KiCad plots it)
                no_mask = not any(str(m).endswith(".Mask") or m == "*" for m in lys)
                if (any(cu in lys for cu in (side + ".Cu", "*.Cu", "*"))
                        and (any(m in lys for m in (side + ".Mask", "*.Mask", "*"))
                             or (no_mask and p.get("type") == "smd"))):
                    exposed[side].append((name, poly))
    exposed["rings"] = rings  # pads of MountingHole footprints: a screw's ring, not a solder joint
    return exposed, gaps


def silk_over_pads(board, params):
    """PCB-SILK-001. Silkscreen ink over an exposed pad thins the solder the joint needs, so fabs
    flag it at DFM. Footprint and board-level graphics on F.SilkS/B.SilkS are checked against the
    exposed copper of every fitted footprint; a deliberate overlap (a label printed across
    connector pads) is accepted per pad or footprint in params.pcb.silk_pads_ok."""
    ok = {x.strip() for x in ((params.get("pcb") or {}).get("silk_pads_ok") or [])}

    def allowed(name):
        return name in ok or any(fnmatch(name, p) for p in ok)

    exposed, gaps = _exposed_pads(board)
    rings = exposed.pop("rings", set())
    groups, n = {}, 0
    items = [(fp["ref"], it) for fp in board["footprints"] for it in fp.get("silk", [])]
    items += [("", it) for it in board.get("silk", [])]
    for src, it in items:
        n += 1
        depth = {}
        for name, poly in exposed.get(it["layer"][0], []):
            if allowed(name):
                continue
            d = max(_silk_overlap(s, poly, it["w"]) for s in it["segs"])
            if d > 1e-9:
                depth[name] = d
        if not depth:
            continue
        on_pad = any(d > it["w"] / 2 + SILK_ENTER_MM for d in depth.values())
        hits = tuple(sorted(depth))
        at = "" if src else f" at ({it['segs'][0][0][0]:.1f}, {it['segs'][0][0][1]:.1f})"
        g = groups.setdefault((src, it["layer"], it["kind"], at, hits, on_pad), [0, max(depth.values())])
        g[0] += 1
        g[1] = max(g[1], max(depth.values()))
    bad, edge = [], []
    for (src, layer, kind, at, hits, on_pad), (cnt, d) in groups.items():
        more = f" and {len(hits) - 4} more" if len(hits) > 4 else ""
        what = f"{cnt} {layer} {kind}s" if cnt > 1 else f"{layer} {kind}"
        verb = "cover" if cnt > 1 else "covers"
        text = f"{src + ': ' if src else ''}{what}{at} {verb} {', '.join(hits[:4])}{more}"
        if not on_pad:
            text += f" (ink edge only, {d:.2f} mm onto the copper edge: the fab clips it)"
        item = {"key": vkey("silk", src or "board", kind, hits[0]), "text": text}
        if on_pad and all(h in rings for h in hits):
            # a mounting hole's ring takes a screw, not solder: the ink thins no joint and the fab clips it
            item["text"] += " (a mounting hole's ring: no solder joint, the fab clips the ink)"
            item["status"] = WARN
        if not on_pad:
            item["status"] = WARN
        (bad if on_pad else edge).append(item)
    return bad, edge, n, gaps


def silk_text_over_pads(board, params):
    """PCB-SILK-002. Silkscreen text printed over an exposed pad lands on the pad's mask opening,
    where the fab clips the print at the copper edge: it arrives cut or unreadable, and KiCad's own
    DRC reports the same. Footprint fields (the reference designator among them) and board text on
    F.SilkS/B.SilkS are compared against the exposed copper by their estimated text box; a
    deliberate overlap is accepted per pad or footprint in params.pcb.silk_pads_ok. Advisory: the
    fab clips the print, so the joint is not at risk and the finding warns, never gates."""
    ok = {x.strip() for x in ((params.get("pcb") or {}).get("silk_pads_ok") or [])}

    def allowed(name):
        return name in ok or any(fnmatch(name, p) for p in ok)

    exposed, _ = _exposed_pads(board)
    bad, n = [], 0
    items = [(fp["ref"], it) for fp in board["footprints"] for it in fp.get("silk_text", [])]
    items += [("", it) for it in board.get("silk_text", [])]
    for src, it in items:
        n += 1
        hits = sorted({name for name, poly in exposed.get(it["layer"][0], [])
                       if _text_hits(it, poly)})
        hits = [h for h in hits if not allowed(h)]
        if not hits:
            continue
        label = (src + ": " if src else "") + "'" + (it["text"] or "?").strip()[:20] + "'"
        more = f" and {len(hits) - 4} more" if len(hits) > 4 else ""
        bad.append({"key": vkey("silktext", src or "board", hits[0]),
                    "text": f"{label} ({it['layer']}) covers {', '.join(hits[:4])}{more}"})
    return bad, n


# USB data pair nets: the last path component of the name is D+/D-, DP/DM, USB_D_P, USB0_DP... A pair
# named another way is declared in params.pcb.usb_pairs.
USB_PAIR_RE = re.compile(r"^(?:.*USB\d*[_\-.]?)?D[_\-.]?(P(?:LUS)?|M(?:INUS)?|N|[+\-])(\d*)$", re.I)
USB_MINUS = ("m", "minus", "n", "-")


def _usb_pair_key(net):
    """(group key, is_plus) of a USB-shaped data net name, or None. The key keeps everything but the
    polarity letter, so USB0_DP and USB0_DM group and DP1 pairs with DM1."""
    last = (net or "").rsplit("/", 1)[-1]
    m = USB_PAIR_RE.fullmatch(last)
    if not m:
        return None
    return last[:m.start(1)].rstrip("_-.") + "#" + m.group(2), m.group(1).lower() not in USB_MINUS


def usb_pairs(board, params):
    """(declared, found, lone) USB data pairs on the board. `found` pairs the nets matched by name;
    `declared` comes from params.pcb.usb_pairs ([plus, minus] each, or {plus, minus}) and is checked
    even when a side is missing from the board; `lone` holds the polarity nets without a partner."""
    declared = []
    for item in (params.get("pcb") or {}).get("usb_pairs") or []:
        if isinstance(item, dict):
            declared.append((str(item.get("plus") or ""), str(item.get("minus") or "")))
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            declared.append((str(item[0]), str(item[1])))
    nets = ({t["net"] for t in board["tracks"]} | {v["net"] for v in board["vias"]}
            | {p["net"] for fp in board["footprints"] for p in fp["pads"]})
    groups = {}
    for net in nets:
        if net:
            pair = _usb_pair_key(net)
            if pair:
                groups.setdefault(pair[0], []).append(net)
    found, lone = [], []
    for group in groups.values():
        sides = sorted((_usb_pair_key(n)[1], n) for n in group)
        if len(group) == 2 and sides[0][0] != sides[1][0]:
            found.append((sides[1][1], sides[0][1]))  # (plus, minus)
        else:
            lone += [n for _, n in sides]
    return declared, sorted(found), sorted(lone)


def _usb_route(board, net):
    """(routed length, layers, via count, has tracks) of one net on the copper: every segment the
    net carries, counted once (a segment drawn twice with the same ends is one piece of copper),
    detours included — the length the signal actually travels, not a shortest path across it."""
    segs = [t for t in board["tracks"] if t["net"] == net and t["start"] and t["end"]]
    seen, length = set(), 0.0
    for t in segs:
        key = (tuple(sorted([(round(t["start"][0], 3), round(t["start"][1], 3)),
                             (round(t["end"][0], 3), round(t["end"][1], 3))])), t["layer"])
        if key not in seen:
            seen.add(key)
            length += math.dist(t["start"], t["end"])
    return (length,
            {t["layer"] for t in segs},
            sum(1 for v in board["vias"] if v["net"] == net and v["pos"]),
            bool(segs))


# the chip on a USB pair sets its speed. Full-speed-only parts (12 Mb/s): MCUs with a built-in FS
# PHY and the common USB-serial bridges. High-speed parts (480 Mb/s): hubs, ULPI PHYs, HS bridges
# and SoCs. Protection arrays, connectors and passives say nothing about the speed
USB_FS_PART_RE = re.compile(
    r"ESP32-(S2|S3|C3|C5|C6|C61|H2)|RP20[34]0|RP2350|ATMEGA\d+U\d|AT90USB|ATSAMD|SAMD\d\d|"
    r"NRF52840|NRF5340|ISP18\d\d|MDBT50Q|CH340|CH341|CH343|CH9102|CH552|CH554|CP210\d|CP2102N|"
    r"FT23[0-4]X|FT232R|FT201X|MCP2200|MCP2221|PIC1[68]F\d+K50|STM32(F0|F1|F3|L0|L1|L4|G0|G4|C0|U0|WB)|"
    r"GD32F[13]|CH32V[012]0[0-3]|CH32X|ATTINY\d+|PL2303", re.I)
USB_HS_PART_RE = re.compile(
    r"USB25\d\d|USB24\d\d|USB26\d\d|USB57\d\d|USB33\d\d|CH33[4-9]|FE1\.1|GL85\d|SL2\.1|"
    r"FT2232H|FT4232H|FT232H|FT600|FT601|CYUSB|CY7C680|TUSB|CM\d{4}|ESP32-P4|SAMA[57]|IMX|AM335|"
    r"STM32(F72[23]|F73[23]|U5[9A]|H7R|N6)|CH32V30[57]|RK3\d{3}|ALLWINNER|A13|H3\b|CM[45]\b|CM5|"
    r"RTL815\d|AR9331|LAN95\d\d|LAN78\d\d", re.I)
USB_PASSIVE_RE = re.compile(r"USBLC|TPD\d|ESD|PRTR|SRV05|IP4220|RCLAMP|TVS|SP05|PESD", re.I)


def _usb_speed(board, nets):
    """'high', 'full', 'offboard' or None for the chips on a USB pair: high when any is a high-speed
    part, full when every chip on it is full-speed only, offboard when no chip is on it, None when a
    chip is not known either way."""
    chips = []
    for fp in board["footprints"]:
        if not any(p["net"] in nets for p in fp["pads"]):
            continue
        if not re.match(r"(U|IC|MOD|M)\d", fp["ref"]) or USB_PASSIVE_RE.search(fp["value"] or ""):
            continue
        chips.append(f"{fp['value']} {fp['name']}")
    if any(USB_HS_PART_RE.search(c) for c in chips):
        return "high"
    if chips and all(USB_FS_PART_RE.search(c) for c in chips):
        return "full"
    # no chip at all: the pair runs between connectors (a USB socket and a DevKit's header), and the
    # device that sets its speed sits on another board
    return "offboard" if not chips else None


def usb_skew(board, label, params):
    """PCB-USB-001. The two lines of a USB data pair reach the receiver as a matched set: the same
    routed length within the skew budget, the same layer changes (a via on one line only adds skew
    and a stub) and the same layers. The budget is 1.5 mm (params.pcb.usb_skew_mm) for a high-speed
    pair or one whose chip is not known. A pair whose chips are all full-speed only (ESP32-S3,
    RP2040, CH340, CP2102N...) gets 15 mm (params.pcb.usb_fs_skew_mm, about 100 ps, the pair skew
    USB 2.0 allows a cable), and beyond that a warning, not a FAIL: at 12 Mb/s a few centimetres of
    skew change nothing the receiver sees, as boards shipping with 24 mm show. Pairs are matched by
    name; a pair named another way is declared in params.pcb.usb_pairs."""
    pcb = params.get("pcb") or {}
    tol = float(pcb.get("usb_skew_mm", 1.5))
    fs_tol = float(pcb.get("usb_fs_skew_mm", 15))
    declared, found, lone = usb_pairs(board, params)
    bad, warn = [], []
    checked = 0
    for plus, minus in declared + found:
        checked += 1
        lp, ly_p, vp, has_p = _usb_route(board, plus)
        lm, ly_m, vm, has_m = _usb_route(board, minus)
        if not has_p or not has_m:
            missing = " and ".join(n for n, has in ((plus, has_p), (minus, has_m)) if not has)
            bad.append({"key": vkey("usb", plus, minus, "route"),
                        "text": f"{plus} and {minus}: {missing} not routed on the board"})
            continue
        skew = abs(lp - lm)
        speed = None if "usb_skew_mm" in pcb else _usb_speed(board, {plus, minus})
        if speed == "full":
            if skew > fs_tol:
                warn.append({"key": vkey("usb", plus, minus, "skew"),
                             "text": f"{plus} and {minus}: routed lengths {skew:.2f} mm apart on a full-speed "
                                     f"pair (guideline {fs_tol:g} mm, params.pcb.usb_fs_skew_mm; harmless at "
                                     "12 Mb/s, it would matter at high speed)"})
        elif speed == "offboard" and skew > tol:
            warn.append({"key": vkey("usb", plus, minus, "skew"),
                         "text": f"{plus} and {minus}: routed lengths {skew:.2f} mm apart; no chip on the pair "
                                 "(it runs between connectors), so its speed is set on another board: within "
                                 f"{tol:g} mm if that is high speed (params.pcb.usb_skew_mm)"})
        elif skew > tol:
            bad.append({"key": vkey("usb", plus, minus, "skew"),
                        "text": f"{plus} and {minus}: routed lengths {skew:.2f} mm apart (limit {tol:g} mm, "
                                "params.pcb.usb_skew_mm)"
                                + ("" if speed == "high" else "; the chip on the pair is not known as "
                                   "full-speed only")})
        if speed == "full":
            # a layer change on one line only adds a few picoseconds and a stub of a millimetre or
            # two: nothing a 12 Mb/s receiver sees (edges of several nanoseconds)
            continue
        if vp != vm:
            warn.append({"key": vkey("usb", plus, minus, "via"),
                         "text": f"{plus} and {minus}: {count(vp, 'via')} against {count(vm, 'via')} "
                                 "(an unmatched layer change adds skew and a stub)"})
        if ly_p != ly_m:
            warn.append({"key": vkey("usb", plus, minus, "layer"),
                         "text": f"{plus} and {minus}: routed on {', '.join(sorted(ly_p))} against "
                                 f"{', '.join(sorted(ly_m))}"})
    for net in lone:
        if any(net in pair for pair in declared):
            continue
        warn.append({"key": vkey("usb", net, "pair"),
                     "text": f"{net}: no matching {'D-' if _usb_pair_key(net)[1] else 'D+'} net on the board "
                             "(the pair's other line is missing or named differently; declare the pair in "
                             "params.pcb.usb_pairs)"})
    n_all = checked + len(lone)
    if not n_all:
        return Result("PCB-USB-001", PASS,
                      f"{label}: no USB data pair found (declare one in params.pcb.usb_pairs to check it)",
                      coverage=coverage("nets on the board",
                                        len({t["net"] for t in board["tracks"]})))
    soft = len({w["text"].split(":")[0] for w in warn})
    return Result("PCB-USB-001", FAIL if bad else WARN if warn else PASS,
                  f"{label}: {count(len(bad), 'USB data pair')} out of match"
                  + (f", {soft} to confirm" if soft else "") + f" over {count(checked, 'USB data pair')} "
                  f"({count(len(lone), 'line')} without its partner; declare unusual names in params.pcb.usb_pairs)",
                  violations=bad + warn, coverage=coverage("USB data pairs", n_all))


def drill_vs_pads(board, label):
    """PCB-DRILL-001: every drilled hole must leave copper to carry current on: a round drill wider
    than its pad's narrowest side, a slot wider than its pad, or a via whose drill fills its annulus
    has no annular ring left and the fab either rejects the board or etches the pad away."""
    bad, keys, total, gaps = [], [], 0, []
    for fp in board["footprints"]:
        for p in fp["pads"]:
            d, d2 = p["drill"], p["drill2"]
            if not d:
                continue
            total += 1
            w, h = p["size"] or (0.0, 0.0)
            if p["type"] == "np_thru_hole":
                continue
            if not w or not h:
                gaps.append({"key": vkey("drillgap", fp["ref"], p["number"]),
                             "text": f"{fp['ref']}.{p['number']}: pad size not readable, drill not compared"})
                continue
            if d2:
                # short side against short side, long against long: the slot is written in the pad's axes,
                # either way round (a 0.6 x 1.7 slot in a 1.0 x 2.1 pad keeps 0.2 mm of ring)
                if min(d, d2) > min(w, h) + 1e-9 or max(d, d2) > max(w, h) + 1e-9:
                    bad.append(f"{fp['ref']}.{p['number']} ({fp['name']}): slot {d} x {d2} mm fills the "
                               f"{w} x {h} mm pad, no annular ring left")
                    keys.append(f"{fp['ref']}.{p['number']}")
            elif d >= min(w, h):
                bad.append(f"{fp['ref']}.{p['number']} ({fp['name']}): drill Ø{d} mm fills the "
                           f"{w:g} x {h:g} mm pad, no annular ring left")
                keys.append(f"{fp['ref']}.{p['number']}")
    for v in board["vias"]:
        d, sz = v["drill"], v["size"]
        if not d or not sz:
            continue
        total += 1
        if d >= sz:
            bad.append(f"via {v['net'] or '?'} at ({v['pos'][0]:.2f}, {v['pos'][1]:.2f}): drill Ø{d} mm "
                       f"fills the Ø{sz} mm annulus")
            keys.append(f"via@{v['pos'][0]:.2f},{v['pos'][1]:.2f}")
    return Result("PCB-DRILL-001", FAIL if bad else PASS,
                  f"{label}: {count(len(bad), 'hole')} with no annular ring left (drill fills its pad; "
                  "the fab either rejects it or etches the copper away)",
                  violations=[{"key": vkey("drill2", k), "text": x} for x, k in zip(bad, keys, strict=False)],
                  coverage=coverage("drilled holes", total, gaps))


def _copper_maps(bd):
    """Copper per net of a board dict: pads by net, tracks by net as (start, end, width, layer),
    vias by net as (centre, diameter)."""
    pads, track_segs, via_pts = {}, {}, {}
    for fp in bd["footprints"]:
        for p in fp["pads"]:
            if p["net"]:
                pads.setdefault(p["net"], []).append(p)
    for t in bd["tracks"]:
        if t["net"] and t["start"] and t["end"]:
            track_segs.setdefault(t["net"], []).append(
                (t["start"], t["end"], t.get("width") or 0.0, t.get("layer") or ""))
    for v in bd["vias"]:
        if v["net"] and v["pos"]:
            via_pts.setdefault(v["net"], []).append((tuple(v["pos"]), v.get("size") or 0.0))
    return pads, track_segs, via_pts


def _on_layer(layers, layer):
    lys = set(layers or [])
    return (not lys or layer in lys or "*.Cu" in lys or "*" in lys
            or ("F&B.Cu" in lys and layer in ("F.Cu", "B.Cu")))


def _seg_seg_dist(a, b, c, d):
    if _seg_cross(a, b, c, d):
        return 0.0
    return min(_seg_dist(a, c, d), _seg_dist(b, c, d), _seg_dist(c, a, b), _seg_dist(d, a, b))


def _touches_net(net, pts, pads, track_segs, via_pts, layer=None):
    """Copper of `net` reaching the fill polygon on its layer. A thermal-relief pad connects through
    its spokes (the pad centre sits in the clearance hole), so pads are judged on their copper
    outline; a track counts with its width and a via with its ring, so copper that reaches the fill
    edge without its centre line or centre inside it still connects (blaustahl's GND via whose ring
    joins a small pour read as an island). A track or a single-layer pad on another layer does not
    connect; through vias reach every layer."""
    fx, fy = [p[0] for p in pts], [p[1] for p in pts]
    lo_x, hi_x, lo_y, hi_y = min(fx), max(fx), min(fy), max(fy)
    edges = _poly_edges(pts)
    for p in pads.get(net, []):
        if layer and not _on_layer(p.get("layers"), layer):
            continue
        r = max((p.get("size") or (0, 0))[0], (p.get("size") or (0, 0))[1]) / 2 + 1.0
        if p["x"] < lo_x - r or p["x"] > hi_x + r or p["y"] < lo_y - r or p["y"] > hi_y + r:
            continue
        poly = _pad_poly(p)
        if poly is None:
            if _pt_in_poly((p["x"], p["y"]), pts):
                return True
        elif _polys_touch(poly, pts):
            return True
    for (x1, y1), (x2, y2), w, ly in track_segs.get(net, []):
        if layer and ly and ly != layer:
            continue
        hw = w / 2
        if max(x1, x2) < lo_x - hw or min(x1, x2) > hi_x + hw or max(y1, y2) < lo_y - hw or min(y1, y2) > hi_y + hw:
            continue
        if _pt_in_poly((x1, y1), pts) or _pt_in_poly((x2, y2), pts):
            return True
        if min(_seg_seg_dist((x1, y1), (x2, y2), c, e) for c, e in edges) <= hw + 1e-6:
            return True
    for c, size in via_pts.get(net, []):
        if c[0] < lo_x - size or c[0] > hi_x + size or c[1] < lo_y - size or c[1] > hi_y + size:
            continue
        if _pt_in_poly(c, pts) or min(_seg_dist(c, e1, e2) for e1, e2 in edges) <= size / 2 + 1e-6:
            return True
    return False


def _floating_fills(bd):
    """Indexes of the zone fills that reach no copper of their net. Fills of one net on one layer
    that touch each other are one piece of copper, so a fill that only abuts another fill of its
    net is connected through it: two zones of one net drawn side by side leave such slivers at their
    common edge (werkzeug's and sergei's power pours read as islands where KiCad keeps them)."""
    pads, track_segs, via_pts = _copper_maps(bd)
    fills = bd.get("zone_fills") or []
    idx = [i for i, f in enumerate(fills) if f.get("pts") and str(f.get("layer") or "").endswith(".Cu")]
    parent = {i: i for i in idx}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    boxes = {i: _bbox(fills[i]["pts"], 0.001) for i in idx}
    for n, i in enumerate(idx):
        for j in idx[n + 1:]:
            fi, fj = fills[i], fills[j]
            if fi["net"] != fj["net"] or fi["layer"] != fj["layer"]:
                continue
            a, b = boxes[i], boxes[j]
            if a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1]:
                continue
            if _fills_join(fi["pts"], fj["pts"], a, b):
                parent[find(i)] = find(j)
    grounded = set()
    for i in idx:
        f = fills[i]
        if find(i) not in grounded and _touches_net(f["net"], f["pts"], pads, track_segs, via_pts, f["layer"]):
            grounded.add(find(i))
    return [i for i in idx if find(i) not in grounded]


def _clip_edges(poly, box):
    """The edges of `poly` with any part inside the box (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    return [(c, d) for c, d in _poly_edges(poly)
            if not (max(c[0], d[0]) < x0 or min(c[0], d[0]) > x1 or max(c[1], d[1]) < y0 or min(c[1], d[1]) > y1)]


def _fills_join(a, b, box_a, box_b, tol=0.002):
    """Two fill polygons of one net overlap or meet along an edge (within `tol` mm), as fills of
    two zones drawn side by side do. Only the edges inside the boxes' common area are compared,
    so two large pours cost what their shared border costs."""
    box = (max(box_a[0], box_b[0]) - tol, max(box_a[1], box_b[1]) - tol,
           min(box_a[2], box_b[2]) + tol, min(box_a[3], box_b[3]) + tol)
    if box[0] > box[2] or box[1] > box[3]:
        return False
    ea, eb = _clip_edges(a, box), _clip_edges(b, box)
    if not ea or not eb:
        # one polygon wholly inside the other's box without an edge there: containment
        return _pt_in_poly(a[0], b) or _pt_in_poly(b[0], a)
    for c, d in ea:
        for e, f in eb:
            if _seg_seg_dist(c, d, e, f) <= tol:
                return True
    return _pt_in_poly(a[0], b) or _pt_in_poly(b[0], a)


def _islands_of(bd):
    """(net, layer, first point) of every fill island on a board dict, the same rule zone_planes
    applies, used to judge the original run's islands against a refilled copy."""
    fills = bd.get("zone_fills") or []
    return [(fills[i]["net"], fills[i]["layer"], (fills[i]["pts"][0][0], fills[i]["pts"][0][1]))
            for i in _floating_fills(bd)]


def _kept_island(island, theirs, tol=5.0):
    """True when the refilled copy still has this island: same net and layer, first point within
    `tol` mm. The matched one is consumed, so two nearby islands do not claim the same partner."""
    for i, (net, layer, first) in enumerate(theirs):
        if (net == island["net"] and layer == island["layer"]
                and math.hypot(first[0] - island["first"][0], first[1] - island["first"][1]) <= tol):
            theirs.pop(i)
            return True
    return False


def zone_planes(board, label, refilled=None, shipping=False):
    """PCB-ZONE-001: the plane story as drawn: every copper zone carries a net and copper on each
    layer it claims, and no fill floats: a fill whose net touches no pad, track or via is a copper
    island. A thermal-relief pad connects through its spokes, so pads are judged on their copper
    outline, not their centre. When `refilled` holds the board after a refill by KiCad's own
    filler, it is the authority on the islands: one the refill keeps is what the board's
    island-removal policy allows (a note, not a defect); one the refill clears was stale
    committed fill. Without a refill the findings stand as drawn."""
    zones, fills = board.get("zones") or [], board.get("zone_fills") or []
    issues, keys, total, gaps, islands = [], [], 0, [], []
    unfilled, ukeys, refill_only = [], [], []
    for z in zones:
        if z.get("keepout"):
            continue
        layers = [lay for lay in (z.get("layers") or []) if str(lay).endswith(".Cu")]
        if not layers:
            continue  # a zone that only cuts mask or paste layers is not a copper concern
        net = z.get("net")
        if not net:
            issues.append(f"zone on {', '.join(z.get('layers') or ['?'])} has no net assigned")
            keys.append(f"nonet@{'+'.join(z.get('layers') or ['?'])}")
            continue
        total += len(layers)
        for lay in layers:
            if not any(f["net"] == net and f["layer"] == lay for f in fills):
                # saved without its fill (megadesk, upsy-desky: boards that ship): the Gerbers
                # KiCad plots refill it, so this is a warning; with the engine's refill at hand, a
                # zone that still fills nothing is a FAIL
                if refilled is not None:
                    if any(f["net"] == net and f["layer"] == lay for f in refilled.get("zone_fills") or []):
                        if shipping:
                            # `ship` plots its Gerbers after KiCad's refill: the package has the fill
                            refill_only.append(f"{net} on {lay}")
                            continue
                        unfilled.append(f"zone for {net} on {lay} is saved without its fill; KiCad's "
                                        "refill fills it (refill and save before exporting)")
                        ukeys.append(f"unfilled@{(net or '?')[:14]}@{lay}")
                        continue
                    issues.append(f"zone for {net} on {lay} has no copper fill, even after KiCad's refill")
                    keys.append(f"unfilled@{(net or '?')[:14]}@{lay}")
                    continue
                unfilled.append(f"zone for {net} on {lay} is saved without its fill (refill and save "
                                "before exporting; the full mode refills it to check)")
                ukeys.append(f"unfilled@{(net or '?')[:14]}@{lay}")
    floating = set(_floating_fills(board))
    for i, f in enumerate(fills):
        pts = f.get("pts") or []
        if not pts or not str(f.get("layer") or "").endswith(".Cu"):
            continue
        total += 1
        if i in floating:
            islands.append({"net": f["net"], "layer": f["layer"], "first": (pts[0][0], pts[0][1]),
                            "text": f"zone fill for {f['net']} on {f['layer']} near "
                                    f"({pts[0][0]:.2f}, {pts[0][1]:.2f}) touches no pad, track or "
                                    "via of its net - unconnected island",
                            "key": f"island@{(f['net'] or '?')[:14]}@{f['layer']}"
                                   f"@{pts[0][0]:.1f},{pts[0][1]:.1f}"})
    kept, stale, drawn = [], 0, list(islands)
    if refilled is not None and islands:
        theirs = _islands_of(refilled)
        for isl in islands:
            if _kept_island(isl, theirs):
                kept.append(isl)
            else:
                stale += 1
        drawn = []
    n_zone = len(issues) + len(drawn) + len(kept) + len(unfilled)  # islands are zone problems too
    detail = (f"{label}: {count(n_zone, 'zone problem')} (net assigned and filled on every layer "
              "it claims, no unconnected fill island)")
    if kept or stale:
        parts = []
        if kept:
            parts.append(f"{count(len(kept), 'fill island')} the engine's own refill keeps "
                         "(island removal allows them)")
        if stale:
            parts.append(f"{count(stale, 'stale fill finding')} a refill clears")
        detail += "; " + ", ".join(parts)
    if refill_only:
        detail += f"; {count(len(refill_only), 'zone layer')} saved unfilled, filled in the package by KiCad's refill"
    violations = [{"key": vkey("zone", k), "text": x} for x, k in zip(issues, keys, strict=False)]
    violations += [{"key": vkey("zone", k), "text": x, "status": WARN}
                   for x, k in zip(unfilled, ukeys, strict=False)]
    # without the engine's refill an island as drawn may be stale fill a refill clears or one the
    # board's island-removal setting keeps (five public boards: every fast-mode island was one or the
    # other): a warning, and the full mode's refill decides
    violations += [{"key": vkey("zone", isl["key"]), "status": WARN,
                    "text": isl["text"] + " [as saved; the full mode's refill decides]"} for isl in drawn]
    violations += [{"key": vkey("zone", isl["key"]),
                    "text": isl["text"] + " [KiCad refill keeps it: island removal allows it]"}
                   for isl in kept]
    return Result("PCB-ZONE-001",
                  FAIL if issues else (WARN if drawn or kept or unfilled else PASS), detail,
                  violations=violations, coverage=coverage("copper zones and fills", total, gaps))



GROUND_NET_RE = re.compile(r"^(.*[/_\-])?(A|D|P|S|SIG)?GND(A|D|PWR|\d)?$|^/?(VSS|GROUND|EARTH|0V)$", re.I)


def _keepout_net(text, board):
    """The net of a keep-out finding: the one written after 'track'/'via', or the pad's net."""
    m = re.match(r"[^:]+: (?:track|via) (\S+)", text)
    if m:
        return m.group(1)
    m = re.match(r"[^:]+: pad ([^.\s]+)\.(\S+) inside", text)
    if m:
        for fp in board["footprints"]:
            if fp["ref"] == m.group(1):
                return next((p["net"] or "" for p in fp["pads"] if p["number"] == m.group(2)), "")
    return ""


def _norm(n):
    return (n or "").lstrip("/").upper()


def run(board, label, proj, pcb=None, nl=None, refill=False):
    root, params, pins = proj["root"], proj["params"], proj["pins"]
    res = []

    approved, patterns = approved_footprints(root)
    user_list = Path(root) / "verification" / "pcb" / "approved_footprints.txt"

    def is_approved(name):
        return name in approved or any(fnmatch(name, p) for p in patterns)

    # a footprint with no copper pad (a logo, a certification mark, a board name) connects nothing
    # and has no datasheet to be checked against
    used = sorted({fp["name"] for fp in board["footprints"]
                   if any(p["type"] != "np_thru_hole" for p in fp["pads"])})
    unapproved = [n for n in used if not is_approved(n)]
    if not user_list.exists():
        res.append(Result("PCB-FOOT-001", WARN if unapproved else PASS,
                          f"{label}: no project approved-footprint list; {count(len(unapproved), 'footprint')} "
                          "beyond the built-in KiCad-library defaults awaiting approval "
                          "(add them to verification/pcb/approved_footprints.txt once checked against the datasheet)",
                          violations=[{"key": vkey("foot", n), "text": n} for n in unapproved],
                          outcome=NOT_VERIFIABLE if unapproved else None,
                          coverage=coverage("footprints", len(used),
                                            [{"key": vkey("foot", n), "text": f"{n}: not approved yet"}
                                             for n in unapproved])))
    else:
        res.append(Result("PCB-FOOT-001", FAIL if unapproved else PASS,
                          f"{label}: {count(len(unapproved), 'footprint')} not approved",
                          violations=[{"key": vkey("foot", n), "text": n} for n in unapproved],
                          coverage=coverage("footprints", len(used))))

    nomodel = [fp for fp in board["footprints"] if not fp["models"] and needs_model(fp)]
    res.append(Result("PCB-MODEL-001", WARN if nomodel else PASS,
                      f"{label}: {count(len(nomodel), 'footprint')} without a 3D model (missing from the board STEP, "
                      "so enclosure fit cannot be checked for them)",
                      violations=[{"key": vkey("model", fp["ref"]), "text": f"{fp['ref']} ({fp['name']})"}
                                  for fp in nomodel],
                      coverage=coverage("footprints", len(board["footprints"]))))

    # a pad that is no pin of its symbol is PCB-PINMAP-001's finding; reported once, there
    sym = {ref: set(c["pins"]) for ref, c in (nl or {}).get("components", {}).items() if c.get("pins")}
    electrical = [(fp["ref"], p) for fp in board["footprints"] for p in fp["pads"]
                  if p["type"] in ("smd", "thru_hole") and p["number"]
                  and "mountinghole" not in fp["name"].lower()  # a plated mounting hole is not a pin
                  and (fp["ref"] not in sym or p["number"] in sym[fp["ref"]])]
    declared_nc = {x.strip().upper() for x in ((params.get("pcb") or {}).get("nc_pads") or [])}
    nonet = [(r, p["number"]) for r, p in electrical if not p["net"]
             and f"{r}.{p['number']}".upper() not in declared_nc]
    res.append(Result("PCB-PADNET-001", WARN if nonet else PASS,
                      f"{label}: {count(len(nonet), 'pad')} without a net (fine only if the pin is NC; "
                      "declare known NC pads in params.pcb.nc_pads to clear them)",
                      violations=[{"key": vkey("padnet", r, n), "text": f"{r}.{n}"} for r, n in nonet],
                      coverage=coverage("electrical pads", len(electrical))))

    res.append(power_width(board, label, params))

    if not pins:
        res.append(not_verifiable("PCB-PINS-001", f"{label}: no critical pins listed in verification/pcb/pins.yaml",
                                  "copy the critical pins of each IC/connector from its datasheet into pins.yaml"))
    else:
        byref = {fp["ref"]: fp for fp in board["footprints"]}
        bad = []
        for ref, table in pins.items():
            fp = byref.get(ref)
            if not fp:
                bad.append((f"{ref}: not on the board", ref))
                continue
            padnet = {}
            for p in fp["pads"]:
                padnet.setdefault(p["number"], p["net"])
            for pin, expected in (table or {}).items():
                got = padnet.get(str(pin))
                exp = str(expected)
                pat = exp[1:] if exp.startswith("~") else re.escape(_norm(exp))
                ok = got is not None and re.fullmatch(pat, _norm(got) if not exp.startswith("~") else got, re.I)
                if not ok:
                    bad.append((f"{ref}.{pin}: expected {expected}, found {got}", f"{ref}.{pin}"))
        npins = sum(len(t or {}) for t in pins.values())
        res.append(Result("PCB-PINS-001", FAIL if bad else PASS,
                          f"{label}: {count(len(bad), 'pin')} not matching pins.yaml",
                          violations=[{"key": vkey("pins", k), "text": t} for t, k in bad],
                          coverage=coverage("pins listed in pins.yaml", npins),
                          evidence=[proj["dir"] / "pins.yaml"]))

    mh = params.get("mounting_holes")
    if not mh:
        res.append(not_verifiable("PCB-HOLE-001", f"{label}: no expected mounting holes (params.mounting_holes)",
                                  "set params.mounting_holes from the enclosure drawing"))
    else:
        tol = float(mh.get("tol_mm", 0.1))
        holes = [p for fp in board["footprints"] for p in fp["pads"] if p["drill"]]
        bad = []
        for ex in mh.get("expected", []):
            near = min(holes, key=lambda h: math.hypot(h["x"] - ex[0], h["y"] - ex[1]), default=None)
            if near is None or math.hypot(near["x"] - ex[0], near["y"] - ex[1]) > tol:
                bad.append(f"{ex}: no hole within ±{tol} mm")
            elif mh.get("drill_mm") and abs((near["drill"] or 0) - mh["drill_mm"]) > tol:
                bad.append(f"{ex}: drill {near['drill']} mm, expected {mh['drill_mm']} mm")
        res.append(Result("PCB-HOLE-001", FAIL if bad else PASS,
                          f"{label}: {count(len(bad), 'mounting hole')} out of tolerance",
                          violations=[{"key": vkey("hole", b), "text": b} for b in bad],
                          coverage=coverage("expected mounting holes", len(mh.get("expected", [])))))

    mhs = mounting_holes(board, params)
    extra_r = float(params.get("hole_keepout_extra_mm", 1.4))
    # footprints made only of holes of a screw's size: mounting holes drawn under another name
    lookalike = [fp["ref"] for fp in board["footprints"]
                 if fp["pads"] and all(p["drill"] and p["drill"] >= 2.5 for p in fp["pads"])]
    if not mhs and not lookalike:
        res.append(Result("PCB-KEEPOUT-001", PASS,
                          f"{label}: the board has no mounting hole (no MountingHole footprint and no footprint "
                          "made only of holes of 2.5 mm or more): nothing to keep clear",
                          coverage=coverage("mounting holes", 0)))
    elif not mhs:
        res.append(not_verifiable("PCB-KEEPOUT-001", f"{label}: no mounting holes identified",
                                  "use MountingHole* footprints or list them in params.mounting_refs; "
                                  "exclude the requirement with a reason if the board has none"))
    else:
        bad = []
        for h in mhs:
            rk = h["drill"] / 2 + extra_r
            c = (h["x"], h["y"])
            for t in board["tracks"]:  # an inner-layer track cannot touch a washer or a screw head
                if t["layer"] not in ("F.Cu", "B.Cu"):
                    continue
                if t["start"] and t["end"] and (t["net"] != h["net"] or not h["net"]):
                    if _seg_dist(c, t["start"], t["end"]) - t["width"] / 2 < rk:
                        bad.append(f"{h['ref']}: track {t['net']} ({t['layer']}) inside the Ø{2 * rk:.1f} mm keep-out")
            for v in board["vias"]:
                if v["pos"] and (v["net"] != h["net"] or not h["net"]):
                    if math.hypot(v["pos"][0] - c[0], v["pos"][1] - c[1]) - v["size"] / 2 < rk:
                        bad.append(f"{h['ref']}: via {v['net']} inside the Ø{2 * rk:.1f} mm keep-out")
            for fp in board["footprints"]:
                if fp["ref"] == h["ref"]:
                    continue
                for p in fp["pads"]:
                    if p["net"] and p["net"] == h["net"]:
                        continue
                    if math.hypot(p["x"] - c[0], p["y"] - c[1]) - max(p["size"]) / 2 < rk:
                        bad.append(f"{h['ref']}: pad {fp['ref']}.{p['number']} inside the Ø{2 * rk:.1f} mm keep-out")
        bad = list(dict.fromkeys(bad))
        # ground copper under the head of a screw that is not on any net (stitching vias around an
        # unplated hole, ESP32S3 plant monitor's H1 to H4): at worst the screw is grounded, which is
        # usually wanted. A warning; any other net there is a short waiting for worn solder mask
        gnd = [b for b in bad if GROUND_NET_RE.search(_keepout_net(b, board))]
        # a track under the head is covered by solder mask: the short needs the mask worn through
        # first (keyboards and drone boards that ship route under their M2 screws). A review note;
        # exposed copper there (a pad, a via) is the short itself
        masked = [b for b in bad if ": track " in b and b not in gnd]
        soft = set(gnd) | set(masked)
        for i, b in enumerate(bad):
            if b in masked:
                bad[i] = b + " [a track, under solder mask]"
                soft.add(bad[i])
        res.append(Result("PCB-KEEPOUT-001", FAIL if any(b not in soft for b in bad) else WARN if bad else PASS,
                          f"{label}: {count(len(bad), 'item')} inside the mounting-hole keep-out (washer/screw head)"
                          + (f", {len(gnd)} of them ground" if gnd else "")
                          + (f", {len(masked)} of them tracks under solder mask" if masked else ""),
                          violations=[{"key": vkey("keepout", b.split(" [")[0]), "text": b,
                                       **({"status": WARN} if b in soft else {})} for b in bad],
                          coverage=coverage("mounting holes", len(mhs))))
    bad, edge, n_silk, silk_gaps = silk_over_pads(board, params)
    # ink that only grazes a pad's edge is clipped by the fab from the mask opening: a note in the
    # detail, not a finding to accept one by one
    edge_note = (f", {len(edge)} more only grazing a pad edge, which the fab clips "
                 f"({'; '.join(e['text'].split(' (ink edge')[0] for e in edge[:3])}{' ...' if len(edge) > 3 else ''})"
                 if edge else "")
    res.append(Result("PCB-SILK-001", FAIL if any(b.get("status") != WARN for b in bad) else WARN if bad else PASS,
                      f"{label}: {count(len(bad), 'silkscreen item')} over exposed pads{edge_note} "
                      f"({count(n_silk, 'silkscreen item')} checked; accept deliberate overlaps with "
                      "params.pcb.silk_pads_ok)",
                      violations=bad, coverage=coverage("silkscreen items", n_silk, silk_gaps)))
    bad_text, n_text = silk_text_over_pads(board, params)
    res.append(Result("PCB-SILK-002", WARN if bad_text else PASS,
                      f"{label}: {count(len(bad_text), 'silkscreen text')} over exposed pads, printed "
                      f"cut at the mask opening ({count(n_text, 'text item')} checked; accept deliberate "
                      "overlaps with params.pcb.silk_pads_ok)",
                      violations=bad_text, coverage=coverage("silkscreen text items", n_text)))
    # a lazy import: spatial reads this module's helpers, so the cycle stays at call time
    from .spatial import decoupling, diff_skew, gnd_return
    res.append(usb_skew(board, label, params))
    res.append(diff_skew(board, label, params))
    res.append(decoupling(board, label, params))
    res.append(gnd_return(board, label, params))
    from .impedance import impedance
    res.append(impedance(board, label, params))
    # the vision pass: what the eye sees in the renders, recorded by vision-review
    from .vision import visual_review
    res.extend(visual_review(board, label, proj, pcb))
    res.append(drill_vs_pads(board, label))
    rf = refill_src.load_refilled(Path(pcb)) if refill and pcb else None
    res.append(zone_planes(board, label, rf, shipping=bool(proj.get("shipping"))))
    for r in res:
        r.evidence = [pcb or label] + list(r.evidence)
    return res
