"""PCB-IMP-001: controlled-impedance geometry, judged on the board itself.

A differential pair is built twice the same way or it is not a pair: the same trace width (a width
difference is an impedance difference by construction, and that one is measured, not estimated),
the same layer, and a coupling gap whose differential impedance sits near the target the interface
calls for. The impedance is the edge-coupled microstrip estimate from the board's own stackup; it
does not see coplanar copper, stitching or the fab's solver, so its findings advise. Width
symmetry fails: there is nothing to estimate about it.
"""
import math
import re

from ..report import FAIL, PASS, WARN, Result, count, coverage
from ..waivers import vkey
from .board import usb_pairs
from .spatial import DIFF_FAST_RE, diff_pairs

# interfaces and the differential impedance their specs call for, when params.pcb.imp_targets does
# not name the pair
DEFAULT_TARGETS = (("^.*USB", 90.0), ("USB", 90.0))
FAST_TARGET = 100.0


def _target(net, params_pcb):
    """Ohms a pair's differential impedance should land at: params.pcb.imp_targets by exact name
    or '~regex', else the interface defaults (USB 90, the fast families 100), else None."""
    for k, v in (params_pcb.get("imp_targets") or {}).items():
        k = str(k)
        if (k.startswith("~") and re.fullmatch(k[1:], net)) or k == net:
            return float(v)
    last = (net or "").rsplit("/", 1)[-1]
    if "USB" in last.upper():
        return 90.0
    if DIFF_FAST_RE.search(last):
        return FAST_TARGET
    return None


def _line_geometry(board, net):
    """(dominant (layer, width), width classes by routed length, total routed length) of one net."""
    classes = {}
    for t in board["tracks"]:
        if t.get("net") == net and t.get("start") and t.get("end"):
            key = (t["layer"], round(t["width"], 4))
            classes[key] = classes.get(key, 0.0) + math.dist(t["start"], t["end"])
    total = sum(classes.values())
    dom = max(classes, key=classes.get) if classes else None
    return dom, classes, total


def _dielectric(stackup, layer):
    """(thickness, epsilon_r) of the dielectric the trace of `layer` looks at: the thinner side of
    the stack, because the nearer reference plane carries the coupling. None without a stackup."""
    seq = [s for s in (stackup or []) if isinstance(s, dict)]
    try:
        i = next(j for j, s in enumerate(seq) if s.get("kind") == "copper" and s.get("name") == layer)
    except StopIteration:
        return None
    sides = []
    for step in (1, -1):
        th = er = None
        j = i + step
        while 0 <= j < len(seq):
            s = seq[j]
            if s.get("kind") == "copper":
                break
            if s.get("kind") == "dielectric":
                th = th if th is not None else s.get("thickness")
                er = er if er is not None else s.get("er")
            j += step
        if th and er:
            sides.append((th, er))
    return min(sides, key=lambda x: x[0]) if sides else None


def z_microstrip(w, h, er, t=None):
    """Single-ended impedance (ohm) of a microstrip, the IPC-D-317/Wheeler form; w, h, t in mm."""
    if w <= 0 or h <= 0 or not er:
        return None
    u = w / h
    if u <= 1:
        return 60 / math.sqrt(er) * math.log(8 * h / (0.8 * w + (t or 0.0)))
    return 120 * math.pi / (math.sqrt(er) * (u + 1.39 + 0.667 * math.log(u + 1.444)))


def z_diff(zse, s, h):
    """Edge-coupled differential impedance from the single-ended one (Bahl): the coupling lowers
    it. `s` the edge-to-edge gap, `h` the dielectric height; `s` beyond 3 h is uncoupled."""
    if s is None or zse is None or not h:
        return None
    if s > 3 * h:
        return 2 * zse
    return 2 * zse * (1 - 0.48 * math.exp(-0.96 * s / h))


def _median_gap(board, net_a, net_b, layer, w_a, w_b):
    """Median edge-to-edge gap (mm) between the two nets where they run side by side on `layer`,
    or None when they never come near each other. Near-parallel segment pairs only."""
    segs = {n: [(t["start"], t["end"]) for t in board["tracks"]
                if t.get("net") == n and t["layer"] == layer and t.get("start") and t.get("end")]
            for n in (net_a, net_b)}
    gaps = []
    for p1, p2 in segs[net_a]:
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        la = math.hypot(dx, dy)
        if la == 0:
            continue
        ux, uy = dx / la, dy / la
        for q1, q2 in segs[net_b]:
            ex, ey = q2[0] - q1[0], q2[1] - q1[1]
            lb = math.hypot(ex, ey)
            if lb == 0:
                continue
            if abs(ux * ey / lb - uy * ex / lb) > 0.25:  # not near-parallel
                continue
            d1 = abs((q1[0] - p1[0]) * uy - (q1[1] - p1[1]) * ux)
            d2 = abs((q2[0] - p1[0]) * uy - (q2[1] - p1[1]) * ux)
            d = (d1 + d2) / 2 - (w_a + w_b) / 2
            if 0 < d < 4 * max(w_a, w_b):
                gaps.append(d)
    if not gaps:
        return None
    gaps.sort()
    return gaps[len(gaps) // 2]


def impedance(board, label, params):
    """PCB-IMP-001. Every differential pair on the board (named like one, or declared in
    params.pcb.pcb.diff_pairs / usb_pairs) and every single-ended controlled net named in
    params.pcb.imp_nets: the pair's two lines carry the same dominant trace width, and when the
    board declares its stackup the coupled geometry's estimated differential impedance lands
    within params.pcb.imp_tol_pct (default 15%) of the target (params.pcb.imp_targets, else USB
    90 ohm, the other fast families 100). The estimate is advisory; a width mismatch fails."""
    pcb = params.get("pcb") or {}
    tol_pct = float(pcb.get("imp_tol_pct", 15.0))
    width_rel = float(pcb.get("imp_width_rel", 0.05))
    _, found, lone = usb_pairs(board, params)
    declared, found_diff, _lone_diff = diff_pairs(board, params)
    pairs = list(dict.fromkeys(declared + found + found_diff))
    singles = [(str(k), float(v)) for k, v in (pcb.get("imp_nets") or {}).items()]

    bad, warn, gaps = [], [], []
    checked = 0
    for plus, minus in pairs:
        dp, cp, tp = _line_geometry(board, plus)
        dm, cm, tm = _line_geometry(board, minus)
        if not tp or not tm:
            gaps.append({"key": vkey("imp", plus, minus, "route"),
                         "text": f"{plus}/{minus}: not routed on the board"})
            continue
        checked += 1
        wp, wm = dp[1], dm[1]
        if abs(wp - wm) > max(0.02, width_rel * max(wp, wm)):
            bad.append({"key": vkey("imp", plus, minus, "width"),
                        "text": f"{plus} and {minus}: trace widths {wp:g} mm against {wm:g} mm "
                                "(the pair's two lines differ; the impedance differs by construction)"})
        for net, dom, classes, total in ((plus, dp, cp, tp), (minus, dm, cm, tm)):
            for (lay, w), ln in classes.items():
                if (lay, w) != dom and ln / total > 0.25 and abs(w - dom[1]) > 0.1 * dom[1]:
                    warn.append({"key": vkey("imp", net, lay, w),
                                 "text": f"{net}: {ln:.1f} mm of its route on {lay} at {w:g} mm "
                                         f"against the dominant {dom[1]:g} mm"})
                    break
        if dp[0] == dm[0]:  # both dominant on the same layer: a coupled pair is judgeable
            lay = dp[0]
            st = _dielectric(board.get("stackup"), lay)
            if not st:
                gaps.append({"key": vkey("imp", plus, minus, "stackup"),
                             "text": f"{plus}/{minus}: the board declares no stackup, impedance not "
                                     "estimated (width symmetry still checked)"})
                continue
            h, er = st
            zse = z_microstrip(wp, h, er, (board.get("copper_mm") or {}).get(lay))
            s = _median_gap(board, plus, minus, lay, wp, wm)
            z = z_diff(zse, s, h)
            target = _target(plus, pcb)
            if z and target and abs(z - target) / target > tol_pct / 100:
                warn.append({"key": vkey("imp", plus, minus, "z"),
                             "text": f"{plus}/{minus}: estimated differential impedance {z:.0f} ohm "
                                     f"against the {target:g} ohm target ({tol_pct:g}% tolerance, "
                                     f"width {wp:g} mm, gap {s:.2f} mm, h {h:g} mm, er {er:g}; "
                                     "estimate, params.pcb.imp_targets)"})
    for net, target in singles:
        dom, classes, total = _line_geometry(board, net)
        if not total:
            gaps.append({"key": vkey("imp", net, "route"), "text": f"{net}: not routed on the board"})
            continue
        checked += 1
        st = _dielectric(board.get("stackup"), dom[0])
        zse = z_microstrip(dom[1], st[0], st[1], (board.get("copper_mm") or {}).get(dom[0])) if st else None
        if zse and target and abs(zse - target) / target > tol_pct / 100:
            warn.append({"key": vkey("imp", net, "z"),
                         "text": f"{net}: estimated single-ended impedance {zse:.0f} ohm against the "
                                 f"{target:g} ohm target (estimate, params.pcb.imp_tol_pct)"})
        elif not st:
            gaps.append({"key": vkey("imp", net, "stackup"),
                         "text": f"{net}: the board declares no stackup, impedance not estimated"})
    if not checked and not pairs and not singles:
        return Result("PCB-IMP-001", PASS,
                      f"{label}: no differential pair found (declare one in params.pcb.diff_pairs "
                      "to check it)",
                      coverage=coverage("nets on the board",
                                        len({t["net"] for t in board["tracks"]})))
    status = FAIL if bad else (WARN if warn else PASS)
    detail = (f"{label}: {count(checked, 'controlled line')} checked for impedance geometry "
              f"(width symmetry measured; the impedance estimate is advisory)")
    if lone:
        detail += f"; {count(len(lone), 'polarity net')} without its partner"
    return Result("PCB-IMP-001", status, detail, violations=bad + warn,
                  coverage=coverage("differential and controlled lines", checked, gaps))
