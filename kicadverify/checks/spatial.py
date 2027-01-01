"""Spatial heuristics the board's own geometry can answer: differential-pair skew, bypass-cap
placement next to the pin it feeds, and ground return under the route."""
import math
import re

from ..netlist import parse_value
from ..report import FAIL, PASS, WARN, Result, count, coverage
from ..waivers import vkey
from .board import POWER_RE, SIGNAL_RE, USB_PAIR_RE, _pt_in_poly, _usb_route

# Differential pair naming, matched on the whole net name so a sheet path never pairs two
# different interfaces: ETH_TX_P pairs with ETH_TX_N, CLK0_P with CLK0_N, TX+ with TX-.
# The polarity letter must follow a separator, so SDA, MISO and VBUS_EN stay out.
DIFF_PAIR_RE = re.compile(r"^(?P<base>.+?)(?P<sep>[_\-+.])(?P<pol>P|M|N|\+|\-)$", re.I)
# Interfaces whose skew budget is measured in fractions of a millimetre.
DIFF_FAST_RE = re.compile(r"USB|HDMI|DPI|PCI|PCIE|LVDS|MIPI|DSI|CSI|ETH|ENET|RGMI|GMII|SGMII"
                          r"|SATA|DDR|SDIO|SFP|SERDES|JESD|XAUI|CPRI|ADC|DAC", re.I)
GND_RE = re.compile(r"GND|VSS", re.I)


def _last(net):
    return (net or "").rsplit("/", 1)[-1]


def _is_gnd(net):
    return bool(GND_RE.search(_last(net).upper()))


def _is_rail(net):
    """A supply rail, not its control or sense side (VBUS_EN, VIN_SENSE are signals)."""
    last = _last(net)
    return bool(POWER_RE.search(last)) and not GND_RE.search(last.upper()) \
        and not SIGNAL_RE.search(last)


def _is_diff_net(net):
    last = _last(net)
    if USB_PAIR_RE.fullmatch(last):  # PCB-USB-001 owns the USB data pairs
        return None
    m = DIFF_PAIR_RE.fullmatch(net or "")
    if not m:
        return None
    return m.group("base").rstrip("_-.+").upper(), m.group("pol").upper() in ("P", "+")


def diff_pairs(board, params):
    """(declared, found, lone) differential pairs on the board, as (plus, minus). `found` pairs the
    nets matched by name; `declared` comes from params.pcb.diff_pairs and is checked even when a
    side is missing; `lone` holds polarity nets without a partner."""
    declared = []
    for item in (params.get("pcb") or {}).get("diff_pairs") or []:
        if isinstance(item, dict):
            declared.append((str(item.get("plus") or ""), str(item.get("minus") or "")))
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            declared.append((str(item[0]), str(item[1])))
    nets = ({t["net"] for t in board["tracks"]} | {v["net"] for v in board["vias"]}
            | {p["net"] for fp in board["footprints"] for p in fp["pads"]})
    groups = {}
    for net in nets:
        if net:
            pair = _is_diff_net(net)
            if pair:
                groups.setdefault(pair[0], []).append(net)
    found, lone = [], []
    for group in groups.values():
        sides = sorted((_is_diff_net(n)[1], n) for n in group)
        if len(group) == 2 and sides[0][0] != sides[1][0]:
            found.append((sides[1][1], sides[0][1]))  # (plus, minus)
        else:
            lone += [n for _, n in sides]
    return declared, sorted(found), sorted(lone)


def diff_skew(board, label, params):
    """PCB-DIFF-001. The two lines of a differential pair reach their receiver as one signal: the
    same routed length within the pair's skew budget, the same layer changes (a via on one line
    only adds skew and a stub) and the same layers. Fast interfaces (USB, Ethernet, PCIe, MIPI,
    DDR and friends) default to a 0.5 mm budget; everything else to 3 mm. A pair named another
    way is declared in params.pcb.diff_pairs; the budgets are params.pcb.diff_skew_fast_mm and
    params.pcb.diff_skew_mm. USB data pairs keep their own budget under PCB-USB-001."""
    pcb = params.get("pcb") or {}
    tol = float(pcb.get("diff_skew_mm", 3.0))
    tol_fast = float(pcb.get("diff_skew_fast_mm", 0.5))
    declared, found, lone = diff_pairs(board, params)
    bad, warn = [], []
    checked = 0
    pads_on = {}
    for fp in board["footprints"]:
        for p in fp["pads"]:
            if p.get("net"):
                pads_on[p["net"]] = pads_on.get(p["net"], 0) + 1
    unused = 0
    for plus, minus in declared + found:
        lp, ly_p, vp, has_p = _usb_route(board, plus)
        lm, ly_m, vm, has_m = _usb_route(board, minus)
        if ((plus, minus) not in declared and not has_p and not has_m
                and pads_on.get(plus, 0) < 2 and pads_on.get(minus, 0) < 2):
            # a pair whose lines each end on one pad and carry no copper (sergei's spare FPGA
            # outputs DS0..DS2, labelled at the FPGA and wired nowhere) has nothing to route
            unused += 1
            continue
        checked += 1
        fast = bool(DIFF_FAST_RE.search(plus) or DIFF_FAST_RE.search(minus))
        budget = tol_fast if fast else tol
        if not has_p or not has_m:
            missing = " and ".join(n for n, has in ((plus, has_p), (minus, has_m)) if not has)
            bad.append({"key": vkey("diff", plus, minus, "route"),
                        "text": f"{plus} and {minus}: {missing} not routed on the board"})
            continue
        skew = abs(lp - lm)
        if skew > budget:
            bad.append({"key": vkey("diff", plus, minus, "skew"),
                        "text": f"{plus} and {minus}: routed lengths {skew:.2f} mm apart "
                                f"(limit {budget:g} mm, "
                                f"params.pcb.{'diff_skew_fast_mm' if fast else 'diff_skew_mm'})"})
        if vp != vm:
            warn.append({"key": vkey("diff", plus, minus, "via"),
                         "text": f"{plus} and {minus}: {count(vp, 'via')} against {count(vm, 'via')} "
                                 "(an unmatched layer change adds skew and a stub)"})
        if ly_p != ly_m:
            warn.append({"key": vkey("diff", plus, minus, "layer"),
                         "text": f"{plus} and {minus}: routed on {', '.join(sorted(ly_p))} against "
                                 f"{', '.join(sorted(ly_m))}"})
    n_all = checked + len(lone)
    # A lone polarity net is a naming guess, not a defect (COIL_N has no COIL_P and needs
    # none): it belongs in the detail, never in the violations, so it can never gate a fab.
    loose = [net for net in lone if not any(net in pair for pair in declared)]
    if not n_all and not unused:
        return Result("PCB-DIFF-001", PASS,
                      f"{label}: no differential pair found (declare one in params.pcb.diff_pairs "
                      "to check it)",
                      coverage=coverage("nets on the board",
                                        len({t["net"] for t in board["tracks"]})))
    return Result("PCB-DIFF-001", FAIL if bad else WARN if warn else PASS,
                  f"{label}: {count(len(bad) + len(warn), 'differential pair')} out of match over "
                  f"{count(checked, 'differential pair')}"
                  + (f"; {count(unused, 'pair')} wired to one pad per line skipped (nothing to route)"
                     if unused else "")
                  + (f" ({count(len(loose), 'line')} without its partner on the board: "
                     f"{', '.join(loose)}; declare unusual names in params.pcb.diff_pairs)"
                     if loose else ""),
                  violations=bad + warn, coverage=coverage("differential pairs", n_all))


ESD_ARRAY_RE = re.compile(r"^(USBLC6|TPD\d?E|PRTR5V|ESD\d|IP4220|SRV05|RCLAMP|TPD2E|NUP\d|PESD)", re.I)


def decoupling(board, label, params):
    """PCB-DEC-001. A bypass capacitor works only as close to the pin it feeds as its loop
    inductance allows: each ground-referenced capacitor on a supply rail sits within
    params.pcb.dec_max_mm (default 5 mm) of the nearest IC pin on that rail. Bulk capacitors
    (params.pcb.dec_bulk_uf, default 10 uF and up) store rail energy near the source instead of
    feeding a pin, so the pin-distance rule does not apply to them. Distance is pad-centre to
    pad-centre; the existence of a capacitor at all is the circuit layer's check."""
    pcb = (params.get("pcb") or {})
    tol = float(pcb.get("dec_max_mm", 5.0))
    bulk_uf = float(pcb.get("dec_bulk_uf", 10.0))

    def _cap_uf(value):
        # '10u', '100n', '4u7', '10uF 6.3V', '1u/16V': the unit F is often left out
        # '100NF', '10UF': a capacitor value has no mega, so case does not matter
        f = parse_value(re.split(r"[\s/]+", (value or "").strip())[0].lower() if value else "", "F")
        return f * 1e6 if f is not None and 0 < f < 1 else None

    caps = []
    for fp in board["footprints"]:
        if not (re.fullmatch(r"C\d+", fp["ref"] or "", re.I) and not fp["dnp"]):
            continue
        uf = _cap_uf(fp.get("value"))
        if uf is not None and uf >= bulk_uf:
            continue
        caps.append(fp)
    # an ESD array's VBUS pin (USBLC6, TPD4E, PRTR5V) is a clamp reference, not a supply a
    # capacitor feeds: the connector's input capacitor belongs near the connector
    ics = [fp for fp in board["footprints"]
           if (fp["ref"] or "").upper().startswith("U") and not fp["dnp"] and fp["pads"]
           and not ESD_ARRAY_RE.search(fp.get("value") or "")]
    bypass, skipped = [], []
    for c in caps:
        nets = {p["net"] for p in c["pads"] if p["net"]}
        rails = sorted(n for n in nets if _is_rail(n))
        if not rails or not any(_is_gnd(n) for n in nets):
            skipped.append(f"{c['ref']}")
            continue
        bypass.append((c, rails))
    bad, checked, behind = [], 0, []
    nearest = {}
    for c, rails in bypass:
        for rail in rails:
            anchors = [(fp, p) for fp in ics for p in fp["pads"] if p["net"] == rail]
            near = [p for p in c["pads"] if p["net"] == rail]
            if anchors and near:
                # two supply pins at the same distance (a capacitor between two pins of one IC)
                # must not fall back to comparing the pad dicts
                nearest[(c["ref"], rail)] = min(((math.hypot(a["x"] - n["x"], a["y"] - n["y"]), fp, a)
                                                 for fp, a in anchors for n in near), key=lambda t: t[0])
    for c, rails in bypass:
        for rail in rails:
            checked += 1
            if (c["ref"], rail) not in nearest:
                skipped.append(f"{c['ref']}")
                continue
            d, fp, a = nearest[(c["ref"], rail)]
            if d > tol:
                # a larger capacitor behind a smaller one that sits within reach of the same pin is
                # the next stage of a filter (Infineon's 100 nF -> 1 uF -> 10 uF lane per radar
                # domain), not the pin's bypass
                uf = _cap_uf(c.get("value"))
                ahead = [o for o, r in bypass for rl in r if rl == rail and o is not c
                         and (o["ref"], rl) in nearest and nearest[(o["ref"], rl)][0] <= tol
                         and nearest[(o["ref"], rl)][2] is a and uf is not None
                         and (_cap_uf(o.get("value")) or uf) < uf]
                if ahead:
                    behind.append(f"{c['ref']} behind {ahead[0]['ref']}")
                    continue
                bad.append({"key": vkey("dec", c["ref"], rail),
                            "text": f"{c['ref']}: {d:.1f} mm from its nearest supply pin "
                                    f"({fp['ref']}.{a['number']} on {rail}; limit {tol:g} mm, "
                                    "params.pcb.dec_max_mm)"})
    if not checked:
        return Result("PCB-DEC-001", PASS,
                      f"{label}: no bypass capacitor on a supply rail found "
                      "(ground-referenced capacitors on a power net are what this checks)",
                      coverage=coverage("capacitors", len(caps)))
    return Result("PCB-DEC-001", WARN if bad else PASS,
                  f"{label}: {count(len(bad), 'bypass capacitor')} beyond {tol:g} mm of every IC pin "
                  f"it could feed, over {count(checked, 'rail-side capacitor')} checked"
                  + (f"; {count(len(behind), 'larger capacitor')} behind a smaller one within reach of "
                     f"the same pin left alone ({', '.join(behind[:6])})" if behind else ""),
                  violations=bad, coverage=coverage("bypass capacitors", len(bypass)))


def gnd_return(board, label, params=None):
    """PCB-GNDREF-001. Every signal's current comes home: along its route, the copper layers
    adjacent to the one it runs on should carry ground. Each signal net is sampled along its
    routed length and judged on the share of samples with ground copper on an adjacent layer and
    on the longest run without one (params.pcb.gnd_return_min_pct, default 80%; and
    params.pcb.gnd_gap_max_mm, default 5 mm; nets shorter than params.pcb.gnd_return_min_len_mm,
    default 10 mm, are left alone). Zone fills carry the ground copper; pour polygons and
    stitching vias are not modelled."""
    pcb = (params or {}).get("pcb") or {}
    min_pct = float(pcb.get("gnd_return_min_pct", 80.0))
    gap_max = float(pcb.get("gnd_gap_max_mm", 5.0))
    min_len = float(pcb.get("gnd_return_min_len_mm", 10.0))
    step = 2.0
    layers = board.get("copper_layers") or []
    if len(layers) < 2:
        return Result("PCB-GNDREF-001", PASS,
                      f"{label}: fewer than two copper layers; every route already sits on ground",
                      coverage=coverage("signal nets", 0))
    idx = {ly: i for i, ly in enumerate(layers)}
    gnd = {}
    for f in board.get("zone_fills") or []:
        if f["layer"] not in idx or not f["pts"] or not _is_gnd(f["net"]):
            continue
        xs = [p[0] for p in f["pts"]]
        ys = [p[1] for p in f["pts"]]
        gnd.setdefault(f["layer"], []).append(((min(xs), min(ys), max(xs), max(ys)), f["pts"]))

    def covered(x, y, lay):
        i = idx[lay]
        for nb in (layers[i - 1], layers[i + 1]) if 0 < i < len(layers) - 1 else \
                (layers[1],) if i == 0 else (layers[-2],):
            for (x0, y0, x1, y1), pts in gnd.get(nb, ()):
                if x0 <= x <= x1 and y0 <= y <= y1 and _pt_in_poly((x, y), pts):
                    return True
        return False

    bad, checked = [], 0
    nets = {}
    for t in board["tracks"]:
        net, s, e = t["net"], t.get("start"), t.get("end")
        if not net or not s or not e or t["layer"] not in idx:
            continue
        last = _last(net)
        if _is_gnd(net) or _is_rail(net) or SIGNAL_RE.search(last):
            continue
        nets.setdefault(net, []).append((s, e, t["layer"]))
    for net, segs in sorted(nets.items()):
        total = sum(math.dist(s, e) for s, e, _ in segs)
        if total < min_len:
            continue
        checked += 1
        hit, tot, gap_best = 0.0, 0.0, 0.0
        where = None
        for s, e, lay in segs:
            d = math.dist(s, e)
            n = max(1, int(d / step))
            run = 0.0
            for i in range(n + 1):
                x = s[0] + (e[0] - s[0]) * i / n
                y = s[1] + (e[1] - s[1]) * i / n
                seg = d / n
                tot += seg
                if covered(x, y, lay):
                    hit += seg
                    run = 0.0
                else:
                    run += seg
                    if run > gap_best:
                        gap_best = run
                        where = (x, y)
        pct = 100.0 * hit / tot if tot else 100.0
        if pct < min_pct:
            bad.append({"key": vkey("gndref", net, "pct"),
                        "text": f"{net}: {pct:.0f}% of its {total:.1f} mm routed length has ground "
                                f"copper on an adjacent layer (limit {min_pct:g}%, "
                                "params.pcb.gnd_return_min_pct)"})
        if gap_best > gap_max:
            bad.append({"key": vkey("gndref", net, "gap"),
                        "text": f"{net}: {gap_best:.1f} mm of its route without ground on an "
                                f"adjacent layer around ({where[0]:.1f}, {where[1]:.1f}) "
                                f"(limit {gap_max:g} mm, params.pcb.gnd_gap_max_mm)"})
    if not checked:
        return Result("PCB-GNDREF-001", PASS,
                      f"{label}: no signal net long enough to judge (nets under {min_len:g} mm are "
                      "left alone)",
                      coverage=coverage("signal nets", 0))
    short = {b["text"].split(":")[0] for b in bad}  # a net can fall short on both counts
    return Result("PCB-GNDREF-001", WARN if bad else PASS,
                  f"{label}: {count(len(short), 'signal net')} short of ground return over "
                  f"{count(checked, 'signal net')} routed",
                  violations=bad, coverage=coverage("signal nets", checked))
