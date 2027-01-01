"""Schematic <-> PCB parity and symbol-pin <-> footprint-pad mapping.

Own implementation because `kicad-cli pcb drc --schematic-parity` hangs (>10 min, growing memory)
with KiCad 10.0.5 on at least one real project, while the netlist export takes ~1 s.
"""
import fnmatch
import re

from ..netlist import norm_net, same_net_name, same_value
from ..report import FAIL, PASS, WARN, Result, count, coverage, not_verifiable
from ..waivers import vkey

PCB_ONLY = ("MountingHole", "Fiducial", "TestPoint", "NetTie", "Logo")
NON_ELECTRICAL_PAD = {"", "MP", "SH", "S", "0", "EP_MECH"}
CONNECTOR_REF = re.compile(r"(J|P|CN|USB|X|CON)\d", re.I)
AUTO_NET = ("Net-(", "unconnected-(")  # names KiCad derives from a pin; they change with connectivity


def _members(pin_net, pcb):
    """{schematic net: {(ref, pin)}} and {PCB net: {(ref, pad)}} over the schematic's parts."""
    sch, brd = {}, {}
    for (ref, pin), net in pin_net.items():
        sch.setdefault(norm_net(net), set()).add((ref, pin))
    refs = {ref for ref, _ in pin_net}
    for ref, fp in pcb.items():
        if ref in refs:
            for p in fp["pads"]:
                if p["net"]:
                    brd.setdefault(norm_net(p["net"]), set()).add((ref, p["number"]))
    return sch, brd


def _same_part_more_said(a, b):
    """'10uF' on one side and '10uF 25V' or '10uF (bulk)' on the other: the words of the shorter
    value, before any parenthesis, open the longer one. The same part with a rating or a note added
    on one side only: a value field to bring in step, not a different part ('BSS138' vs '2N7002')."""
    def words(v):
        return [w for w in re.split(r"[\s/,]+", (v or "").split("(")[0].strip()) if w]
    wa, wb = words(a), words(b)
    if not wa or not wb or wa == wb and (a or "").strip() == (b or "").strip():
        return False
    short, long_ = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    return same_value(" ".join(short), " ".join(long_[:len(short)]))


def _base_ref(ref):
    return ref.rstrip("0123456789").rstrip("_")


def _match_renamed_refs(comps, pcb):
    """[(schematic ref, PCB ref)] for parts annotated differently on each side: a schematic ref
    missing on the PCB and a PCB ref missing from the schematic with the same base name and
    footprint, the same value or none on the PCB (an Eagle import drops PCB values), and no other
    candidate (an Eagle import that annotated DC_RELAY as DC_RELAY0 in the
    schematic only). Without this, one renamed part read as two missing parts plus a net
    difference on every pin it shares."""
    sch_only = [r for r, c in comps.items() if r not in pcb and not r.startswith("#")
                and not c.get("exclude_from_board")]
    pcb_only = [r for r in pcb if r not in comps and not r.startswith("#")]
    pairs = []
    for s_ref in sch_only:
        c = comps[s_ref]
        cands = [p_ref for p_ref in pcb_only
                 if _base_ref(p_ref) == _base_ref(s_ref) and _base_ref(s_ref)
                 and (not c["footprint"] or c["footprint"] == pcb[p_ref]["name"])
                 and (same_value(c["value"], pcb[p_ref]["value"]) or not pcb[p_ref]["value"])
                 and len({p["number"] for p in pcb[p_ref]["pads"] if p["number"]}) >= len(c["pins"])]
        if len(cands) == 1 and sum(1 for r in sch_only if _base_ref(r) == _base_ref(s_ref)) == 1:
            pairs.append((s_ref, cands[0]))
            pcb_only.remove(cands[0])
    return pairs

# KiCad's own libraries follow one rule for polarized two-pad parts (KLC): pad 1 is the diode's or the
# LED's cathode, marked by the bar on the silkscreen and fab layer, and the polarized capacitor's +.
# The pad that a symbol pin lands on is the pin's number, so a symbol whose pin 1 is the anode puts
# the anode on the cathode pad: the schematic reads right and the board is built reversed.
_K1_LIBS = re.compile(r"^(Diode_SMD|Diode_THT|LED_SMD|LED_THT):")
_CP_LIBS = re.compile(r"^(Capacitor_SMD|Capacitor_THT):CP_")
_ANODE, _CATHODE = {"A", "ANODE"}, {"K", "CATHODE"}


def polarity_pads(comps, pcb):
    """(findings, parts checked): polarized parts on stock KiCad footprints whose symbol pin 1 is the
    anode (diodes, LEDs) or the - lead (capacitors)."""
    found, n = [], 0
    for ref, c in sorted(comps.items()):
        fp = pcb.get(ref)
        if ref.startswith("#") or fp is None or c.get("exclude_from_board"):
            continue
        lib = fp.get("name") or ""
        pads = {str(p.get("number")) for p in fp.get("pads") or [] if p.get("number") not in (None, "")}
        if pads != {"1", "2"}:
            continue
        names = {num: (p.get("name") or "").strip().upper() for num, p in (c.get("pins") or {}).items()}
        if _K1_LIBS.match(lib):
            if names.get("1") in _ANODE | _CATHODE and names.get("2") in _ANODE | _CATHODE:
                n += 1
                if names["1"] in _ANODE and names["2"] in _CATHODE:
                    found.append(f"{ref} ({c.get('value') or fp.get('value')}): symbol pin 1 is the anode, but "
                                 f"{lib} has the cathode on pad 1 (the bar on its silkscreen): the part is placed "
                                 "reversed. Use a symbol with K on pin 1 (Device:D, Device:LED) or swap its pin "
                                 "numbers")
        elif _CP_LIBS.match(lib):
            if {names.get("1"), names.get("2")} == {"+", "-"}:
                n += 1
                if names["1"] == "-":
                    found.append(f"{ref} ({c.get('value') or fp.get('value')}): symbol pin 1 is -, but {lib} has "
                                 "+ on pad 1: the capacitor is placed reversed")
    return found, n


NC_PIN = re.compile(r"^(N\.?C\.?|DNC|NC\d*|RESERVED|RSVD|SBU\d?)$", re.I)


def _library_pairing(c, fp, lib):
    """True when the part is a KiCad library symbol drawn as the library draws it (same pin numbers)
    on a footprint that the library symbol names or whose filters match: the pads the symbol leaves
    out (a sensor's do-not-connect pads, a USB 2.0 receptacle's SBU pads) are the library's choice"""
    if lib is None or not c.get("lib") or not c.get("part"):
        return False
    e = lib.get(f"{c['lib']}:{c['part']}")
    if not e or set(e.get("pins") or {}) != set(c["pins"]):
        return False
    name = fp["name"].split(":")[-1]
    if e.get("footprint") and e["footprint"].split(":")[-1] == name:
        return True
    return any(fnmatch.fnmatch(name, f) for f in e.get("fp_filters") or [])


def _library(params):
    try:
        from .. import partdata
        return partdata.Library.load(params)
    except Exception:
        return None


def run(board, nl, label, params=None):
    if nl is None or not nl.get("components"):
        return [not_verifiable("PCB-PARITY-001", f"{label}: no schematic netlist"),
                not_verifiable("PCB-PINMAP-001", f"{label}: no schematic netlist"),
                not_verifiable("PCB-POLPAD-001", f"{label}: no schematic netlist")]
    comps, pin_net = nl["components"], nl["pin_net"]
    pcb = {fp["ref"]: fp for fp in board["footprints"]}
    relabelled = _match_renamed_refs(comps, pcb)
    for sch_ref, pcb_ref in relabelled:
        pcb[sch_ref] = pcb.pop(pcb_ref)
    sch_members, pcb_members = _members(pin_net, pcb)
    diffs, pinmap, n_comp, n_pins = [], [], 0, 0
    pin_warn = set()
    lib = None  # KiCad's symbol library, loaded on the first footprint with pads the symbol leaves out
    value_warn = []
    renamed = set()
    for ref, c in comps.items():
        if ref.startswith("#") or c.get("exclude_from_board"):
            continue
        n_comp += 1
        n_pins += len(c["pins"])
        if ref not in pcb:
            diffs.append(f"{ref}: in the schematic, missing on the PCB")
            continue
        fp = pcb[ref]
        # KiCad 8 and later carry the schematic's do-not-populate flag onto the footprint, and the
        # placement file and BOM follow the footprint: a part fitted in the schematic but DNP on the
        # PCB is left off by the fab. The reverse fits a part the schematic leaves out; on a board
        # that marks no footprint DNP at all (KiCad 7 had no PCB flag) it is only a note
        if fp.get("dnp") and not c.get("dnp"):
            diffs.append(f"{ref}: do-not-populate on the PCB, fitted in the schematic (the fab would leave it off)")
        elif c.get("dnp") and not fp.get("dnp") and not fp.get("dnp_value"):
            text = f"{ref}: do-not-populate in the schematic, fitted on the PCB (update the PCB from the schematic)"
            (diffs if any(f.get("dnp") for f in board["footprints"]) else value_warn).append(text)
        if c["footprint"] and c["footprint"] != fp["name"]:
            diffs.append(f"{ref}: footprint {fp['name']} on PCB vs {c['footprint']} in schematic")
        if not same_value(c["value"], fp["value"]):
            text = f"{ref}: value {fp['value'] or '(empty)'} on PCB vs {c['value'] or '(empty)'} in schematic"
            if _same_part_more_said(c["value"], fp["value"]):
                value_warn.append(text + " (the same part; one side says more)")
            else:
                diffs.append(text)
        padnet, pad_count = {}, {}
        for p in fp["pads"]:
            padnet.setdefault(p["number"], p["net"])
            pad_count[p["number"]] = pad_count.get(p["number"], 0) + 1
        sym_pins = set(c["pins"])
        for pin in sym_pins:
            want = pin_net.get((ref, pin))
            if pin not in padnet:
                # a symbol drawing one contact as several pins on the same net, on a footprint drawing
                # that contact as several pads with ONE number (a 4-pin switch symbol on the KMR2's
                # pads 1, 1, 2, 2), is fine. A pad that is not a symbol pin (a renumbered pad) does not
                # count, nor does a single pad of the same net: a QFN footprint without its exposed
                # pad still fails although another GND pin has a pad
                if want and not want.startswith("unconnected-") and any(
                        q != pin and q in padnet and pin_net.get((ref, q)) == want and padnet[q]
                        and norm_net(padnet[q]) == norm_net(want) and pad_count[q] > 1 for q in sym_pins):
                    continue
                text = f"{ref}: symbol pin {pin} ({c['pins'][pin]['name'] or '-'}) has no pad in {fp['name']}"
                if (not want or want.startswith("unconnected-")) and (
                        NC_PIN.match((c["pins"][pin]["name"] or "").strip())
                        or c["pins"][pin].get("type") == "no_connect"):
                    # a pin the part does not use (NC, a USB-C receptacle's SBU on a USB 2.0 board), left
                    # open in the schematic, needs no pad: nothing is lost and nothing has to fit
                    continue
                if not want or want.startswith("unconnected-"):
                    # nothing is lost electrically; whether the part still fits (a module row
                    # without holes) is for a person to confirm
                    text += " (the pin is unconnected in the schematic)"
                    pin_warn.add(text)
                else:
                    carrier = next((q for q in sorted(sym_pins) if q != pin and q in padnet and padnet[q]
                                    and pin_net.get((ref, q)) == want and norm_net(padnet[q]) == norm_net(want)), None)
                    # a connector whose footprint merges contacts the symbol draws apart (a 16-pin USB-C
                    # receptacle: VBUS on A4 and A9, the symbol's B4 and B9 with no pad of their own), or
                    # an exposed pad drawn as pins 41_2.. beside pad 41: the net still reaches the part
                    if carrier and (CONNECTOR_REF.match(ref) or pin.split("_")[0] == carrier):
                        text += f" (pin {carrier} carries {want} on a pad: contacts merged in the footprint?)"
                        pin_warn.add(text)
                pinmap.append(text)
                continue
            got = padnet.get(pin)
            if want is None:
                continue
            if got is None:
                if not want.startswith("unconnected-"):
                    diffs.append(f"{ref}.{pin}: pad has no net on the PCB (schematic: {want})")
            elif not same_net_name(got, want):
                # a name KiCad derived from a pin is not design intent: the same pins on both sides
                # are the same net (an 'unconnected-(J3-VBUS-PadA4)' of four stacked pins in the
                # schematic becomes 'Net-(J3-VBUS-PadA4)' once a track joins them on the PCB)
                same_pins = sch_members.get(norm_net(want)) == pcb_members.get(norm_net(got))
                if (got.startswith(AUTO_NET) or want.startswith(AUTO_NET)) and same_pins:
                    continue
                # a net renamed in the schematic and not yet updated on the PCB: the same pins on both
                # sides, so the copper is right and only the name is stale. Reported once per net as
                # a warning, not as a difference per pin (a renamed bus of 38 nets read as 94 FAILs).
                # A single-pin net carries no connectivity to compare and stays a difference
                if same_pins and len(sch_members.get(norm_net(want)) or ()) > 1:
                    renamed.add((got, want))
                    continue
                diffs.append(f"{ref}.{pin}: net {got} on PCB vs {want} in schematic")
        extra = sorted({p["number"] for p in fp["pads"] if p["type"] != "np_thru_hole"} - sym_pins - NON_ELECTRICAL_PAD)
        unused = [n for n in extra if not padnet.get(n)]
        if unused and sym_pins and lib is not False:
            if lib is None:
                lib = _library(params) or False
            if lib and _library_pairing(c, fp, lib):
                unused = []
        if unused and sym_pins:
            # pads with no symbol pin and no net on the PCB (a tactile switch's second pair, a
            # connector's shell tabs) lose no connection: a warning to confirm the footprint
            text = f"{ref}: footprint pads {', '.join(unused)} have no symbol pin (wrong footprint or pin numbering?)"
            pinmap.append(text)
            pin_warn.add(text)
    for ref, fp in pcb.items():
        no_nets = not any(p["net"] for p in fp["pads"])
        mech_only = all(p["type"] == "np_thru_hole" or p["number"] in NON_ELECTRICAL_PAD for p in fp["pads"])
        # fiducials drawn in a project library (FID-1MM-3MM, Eagle's FIDUCIAL-1X2.5) carry a copper
        # pad without a net: placed on the PCB only, like the standard library's Fiducial
        fiducial = no_nets and ("fiducial" in fp["name"].lower() or ref.upper().startswith("FID"))
        pcb_only = ("board_only" in fp["attr"] or fp["name"].split(":")[-1].startswith(PCB_ONLY)
                    or fiducial or (no_nets and (mech_only or "exclude_from_bom" in fp["attr"])))
        if ref not in comps and not ref.startswith("#") and not pcb_only:
            diffs.append(f"{ref}: on the PCB, not in the schematic")
    renames = [f"net {got} on PCB is {want} in the schematic, same pins (rename not applied to the PCB)"
               for got, want in sorted(renamed)]
    renames += [f"{p_ref} on the PCB is {s_ref} in the schematic (same footprint; "
                "annotation not applied to the PCB)" for s_ref, p_ref in relabelled]
    polpad, n_polpad = polarity_pads(comps, pcb)
    detail = f"{label}: {count(len(diffs), 'schematic/PCB difference')}"
    if renamed:
        detail += f", {count(len(renamed), 'renamed net')} with the same pins"
    if relabelled:
        detail += f", {count(len(relabelled), 'part')} annotated differently"
    if value_warn:
        detail += f", {count(len(value_warn), 'value')} worded differently for the same part"
    return [
        Result("PCB-PARITY-001", FAIL if diffs else WARN if renames or value_warn else PASS, detail,
               violations=[{"key": vkey("parity", d), "text": d} for d in diffs]
               + [{"key": vkey("parity", d), "text": d, "status": WARN} for d in renames + value_warn],
               coverage=coverage("schematic components", n_comp)),
        Result("PCB-PINMAP-001", FAIL if any(p not in pin_warn for p in pinmap) else WARN if pinmap else PASS,
               f"{label}: {count(len(pinmap), 'symbol-pin/footprint-pad mismatch')}",
               violations=[{"key": vkey("pinmap", p), "text": p, **({"status": WARN} if p in pin_warn else {})}
                           for p in pinmap],
               coverage=coverage("symbol pins", n_pins)),
        Result("PCB-POLPAD-001", FAIL if polpad else PASS,
               f"{label}: {count(len(polpad), 'polarized part')} reversed by the symbol's pin numbers",
               violations=[{"key": vkey("polpad", p.split(" ")[0]), "text": p} for p in polpad],
               coverage=coverage("diodes, LEDs and polarized capacitors on KiCad-library footprints", n_polpad)),
    ]
