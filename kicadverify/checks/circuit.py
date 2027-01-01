"""Deterministic circuit checks on the schematic netlist (kicad-cli export, independent of the
kicad-happy parser). They cover gaps measured on seeded errors that kicad-happy v2.3.1 does not flag:
reversed LEDs and diodes, fixed-regulator output vs rail, LED and BJT base current, floating
enable/reset pins, crystals without their load capacitors (or load caps that do not reach ground,
or values that contradict a declared load capacitance).

Net voltages come from net names (+3V3, 5V, VBUS, GND...), fixed-regulator outputs and the
`net_voltages` parameter. Anything that cannot be resolved is left unknown and never guessed.
"""
import re

from ..netlist import parse_value
from ..report import FAIL, PASS, WARN, Result, count, coverage, not_verifiable
from ..waivers import vkey

GND_RE = re.compile(r"^(/)?(A|D|P|S|C)?GND[A-Z0-9_]*$|^(/)?VSS[A-Z]?$|^(/)?0V$|^(/)?EARTH$", re.I)
NAMED_V = {"VBUS": 5.0, "USB_VBUS": 5.0, "VUSB": 5.0}
CONTROL_PIN = re.compile(r"^(~\{)?(N?RST|RESET|NRESET|N?EN|ENABLE|CHIP_?PU|CE|SHDN|~SHDN|N?MCLR|BOOT0?|PWRKEY)\}?$",
                         re.I)
VF = [(re.compile(r"\b(ir|infrared)\b", re.I), 1.2), (re.compile(r"red|rojo|amber|orange|yellow|amarillo", re.I), 2.0),
      (re.compile(r"blue|azul|white|blanco|uv|violet|pure ?green|verde puro", re.I), 3.0),
      (re.compile(r"green|verde", re.I), 2.2)]


E12 = (10, 12, 15, 18, 22, 27, 33, 39, 47, 56, 68, 82)


def _e12_up(ohms):
    """Smallest E12 value at or above `ohms`, so the suggested resistor cannot overshoot the target."""
    if ohms <= 0:
        return None
    v, decade = ohms, 0
    while v > 82:
        v /= 10
        decade += 1
    return next((e * 10 ** decade for e in E12 if e >= v), 10 * 10 ** (decade + 1))


def _series_suggestion(cir, ref, a, kk, vf, logic_v, target_ma):
    """Text for an LED with no series resistor: the resistor to add, or why none can light it."""
    va, ha = cir.drive_level(a, ref)
    va = logic_v if ha == "logic" else va
    vk, hk = cir.drive_level(kk, ref)
    vk = 0.2 if hk == "switch" else (0.0 if hk == "logic" else vk)
    if va is None or vk is None:
        return "no series resistor found (constant-current driver?)"
    drop = va - vk - vf
    if drop <= 0:
        return (f"no series resistor found and none can work: {va:g} V against Vf≈{vf:g} V leaves "
                f"{drop:+.1f} V headroom; drive it from a higher rail or a current source")
    return (f"no series resistor found: a ~{_e12_up(drop * 1000 / target_ma):g} Ω one (E12) gives "
            f"≈{target_ma:g} mA from {va:g} V (Vf≈{vf:g} V)")


# a net named as the negative side of a supply: V-, VEE, POE_V-, VNEG, -12V
NEG_NET = re.compile(r"(?:^|[/_.\s])(?:V-|VEE|VNEG|V_NEG|NEG|-\d+(?:V\d*|\.\d+V)?)$|(?:^|/)-\d", re.I)


def ONE_WAY(c):  # noqa: N802
    """A clamp known to conduct one way: a zener or unidirectional TVS symbol, or a TVS part number without
    the bidirectional C (SMBJ18A, P6KE6.8A)."""
    part, val = c["part"].lower(), c["value"].upper().strip()
    if "bidir" in part or re.search(r"\d(?:\.\d+)?CA$", val):
        return False
    return "zener" in part or part.startswith("d_tvs") or bool(
        re.match(r"^(SMAJ|SMBJ|SMCJ|SMDJ|P4SMA|P6SMB|1\.5SMC|P6KE|1\.5KE|SMF|SMLJ|5KP|15KP)\d+(?:\.\d+)?A$", val))


def net_voltage_from_name(name):
    n = (name or "").split("/")[-1].strip()
    if not n:
        return None
    if GND_RE.match(n):
        return 0.0
    u = n.upper()
    for k, v in NAMED_V.items():
        if u == k or u.endswith("_" + k):
            return v
    # an analog or digital negative rail written with a one-letter prefix: A-2V5, D-5V, AVSS_-5V
    # (AnyShake Explorer's A-2V5 was read as +2.5 V and its LED to it as reversed)
    m = re.fullmatch(r"(?:[AD]|[A-Z0-9]+_)-(\d+)(?:V(\d+)|(?:\.(\d+))?V)", u)
    if m:
        return -float(m.group(1) + "." + (m.group(2) or m.group(3) or "0"))
    # a minus sign right before the number is a negative rail: -12V, -3V3, V-12V (it was read as +12 V)
    m = re.search(r"(?:^|[_/])(?:VCC|VDD|VIN|V)_?(-?)(\d+)V(\d+)?$", u)  # VCC_3V3, V-12V, VDD_-5V
    if m:
        return float(m.group(1) + m.group(2) + ("." + m.group(3) if m.group(3) else ""))
    m = re.search(r"(?<![A-Z0-9])([+-]?)(\d+)V(\d+)(?![0-9])", u)          # 3V3, 1V8, +12V0, -3V3
    if m:
        return float(f"{m.group(1) if m.group(1) == '-' else ''}{m.group(2)}.{m.group(3)}")
    m = re.search(r"(?<![A-Z0-9.])([+-]?)(\d+(?:\.\d+)?)V(?![A-Z0-9])", u)  # +5V, 12V, 3.3V, -12V
    if m:
        return float(("-" if m.group(1) == "-" else "") + m.group(2))
    return None


REG_PATTERNS = [
    re.compile(r"(?:AMS|LM|LD|AP|TLV|MIC|NCP|SPX|RT|ME|HT|XC|LP|MCP|TPS|L)\w*?[-_](\d{1,2})\.(\d{1,2})\b", re.I),
    re.compile(r"(?:AMS|LM|LD|AP|TLV|MIC|NCP|SPX|RT|ME|LP|TPS)\w*?[-_](\d{1,2})(\d)\b", re.I),  # -33 -> 3.3, -50 -> 5.0
    re.compile(r"^(?:L|LM|MC)?78(?:L|M)?(\d{2})", re.I),                                      # 7805 -> 5
    re.compile(r"^HT7\d(\d)(\d)", re.I),  # HT7333 -> 3.3, HT7550 -> 5.0: HT7, the series digit, volts x 10
    re.compile(r"^XC62\d{2}[A-Z](\d)(\d)\d", re.I),                                          # XC6206P332 -> 3.3
]
VOUT_PIN = re.compile(r"^(VO|VOUT|OUT|OUTPUT|V_?OUT)$", re.I)
VIN_PIN = re.compile(r"^(VI|VIN|IN|INPUT|V_?IN)$", re.I)


def fixed_regulator_vout(value):
    v = (value or "").strip()
    for i, pat in enumerate(REG_PATTERNS):
        m = pat.search(v)
        if not m:
            continue
        if i == 0:
            return float(f"{m.group(1)}.{m.group(2)}")
        if i == 1:
            return float(f"{m.group(1)}.{m.group(2)}")
        if i == 2:
            return float(m.group(1))
        return float(f"{m.group(1)}.{m.group(2)}")
    return None


# an addressable LED is a chip with supply and data pins (VDD, GND, DIN, DOUT), not a two-terminal
# diode: its pins are checked against its library symbol, never as an anode and a cathode
ADDRESSABLE_LED = re.compile(r"WS28\d\d|SK68\d\d|SK98\d\d|APA10\d|APA102|WS2813|NEOPIXEL|SK6805|XL-?\d{4}RGBC|IN-PI55",
                             re.I)


def _kind(c):
    lib, part, val, ref = c["lib"].lower(), c["part"].lower(), c["value"].lower(), c["ref"]
    names = {(p.get("name") or "").upper() for p in c.get("pins", {}).values()}
    if ADDRESSABLE_LED.search(f"{c['part']} {c['value']}") or ({"DIN", "DOUT"} <= names or {"DI", "DO"} <= names):
        return "other"
    if "led" in part or ref.startswith("LED") or (ref.startswith("D") and "led" in val):
        return "led"
    if any(k in part for k in ("zener", "tvs", "d_tvs", "esd")) or \
            any(k in val for k in ("zener", "tvs", "smaj", "smbj", "esd")):
        return "clamp"
    # a bridge rectifier (Doorman's MB6S) has + and - outputs and two AC inputs: not one diode
    if "bridge" in part or "bridge" in lib or re.match(r"^(mb\d+[sf]|db\d+|df\d+[ms]|abs\d+|kbp|gbu|kbu|w0\d)", val):
        return "bridge"
    if ref.startswith("D") or part.startswith("d_") or part in ("d", "diode") or "diode" in lib:
        return "diode"
    # rescued symbols carry their library after a dash (CP_Small-Device); CP_ footprints are polarized
    base = re.sub(r"-(device|pspice|power)$", "", part)
    fp = c.get("footprint", "").split(":")[-1].lower()
    if ref.startswith(("C", "CP")) and ("polar" in base or base in ("cp", "c_polarized", "cp_small", "cp1", "cp1_small")
                                        or "elec" in val or fp.startswith(("cp_elec", "cp_tantalum", "cp_radial",
                                                                            "cp_axial"))):
        return "ecap"
    if ref.startswith("Q") and ("npn" in part or "npn" in val or "_bec" in part or "nbjt" in part):
        return "npn"
    if ref.startswith("R") and not ref.startswith("RV"):
        return "resistor"
    if ref.startswith("K") or "relay" in part:
        return "relay"
    if ref.startswith("L"):
        return "inductor"
    return "other"


class Circuit:
    def __init__(self, nl, params):
        self.c = nl["components"]
        self.nets = nl["nets"]
        self.pin_net = nl["pin_net"]
        self.kind = {r: _kind(c) for r, c in self.c.items()}
        self.v = {}
        overrides = params.get("net_voltages") or {}
        for n in self.nets:
            o = overrides.get(n, overrides.get(n.lstrip("/")))
            self.v[n] = float(o) if o is not None else net_voltage_from_name(n)
        self.named = {n: v for n, v in self.v.items() if v is not None}
        self.reg_out = {}
        for r, c in self.c.items():
            vout = fixed_regulator_vout(c["value"])
            if vout is None:
                continue
            for num, p in c["pins"].items():
                if VOUT_PIN.match(p["name"] or ""):
                    n = self.pin_net.get((r, num))
                    if n:
                        self.reg_out[r] = (n, vout, num)
                        if self.v.get(n) is None:
                            self.v[n] = vout
        self._carry()

    def _link(self, r):
        """A two-pin part that carries a rail's DC voltage unchanged: a 0 Ω resistor, a jumper or
        solder jumper, a ferrite bead or a fuse. Diodes are never links: a reversed diode would then
        look as right as a correct one."""
        c = self.c[r]
        if len(c["pins"]) != 2:
            return False
        val, part = (c["value"] or "").upper(), (c["part"] or "").lower()
        fp = (c.get("footprint") or "").lower()
        if r.startswith(("JP", "SJ")) or "jumper" in part:
            # a jumper joins its nets only when it is drawn closed (SolderJumper_2_Bridged): an open one
            # (WP_ON to ground) is the designer's option, not a connection
            return bool(re.search(r"bridged|closed", part + " " + fp)) or parse_value(val) == 0
        if r.startswith("FB") or "ferrite" in part or "bead" in part:
            return True
        if re.match(r"^F\d", r) or "fuse" in part or "polyfuse" in part:
            return True
        if self.kind.get(r) == "resistor" and parse_value(val) == 0:
            return True
        return r.startswith("L") and ("FERRITE" in val or "BEAD" in val or re.search(r"\d+R\d*@|@\s*100\s*MHZ", val))

    def _carry(self):
        """A rail keeps its voltage through series links: Net-(JP3-A) behind a regulator's output
        jumper, or the VBUS side of a polyfuse, is the rail. Only nets with no voltage of their own
        take one, and a net reached at two different voltages is left unknown."""
        links = [r for r in self.c if self._link(r)]
        for _ in range(4):
            changed = False
            for r in links:
                a, b = self.two_pins(r)
                if not a or not b:
                    continue
                va, vb = self.v.get(a), self.v.get(b)
                if va is not None and vb is None:
                    self.v[b], changed = va, True
                elif vb is not None and va is None:
                    self.v[a], changed = vb, True
            if not changed:
                break

    def rail_name_voltage(self, net):
        """The voltage a NAME declares for `net` or for a net joined to it through links (0 Ω,
        jumpers, ferrites, fuses): what a regulator's output is compared with."""
        seen, todo = {net}, [net]
        while todo:
            n = todo.pop()
            if self.named.get(n) is not None:
                return self.named[n], n
            for node in self.others(n, None):
                if self._link(node["ref"]):
                    a, b = self.two_pins(node["ref"])
                    far = b if a == n else a
                    if far and far not in seen:
                        seen.add(far)
                        todo.append(far)
        return None, None

    def pins(self, ref):
        return {num: (p["name"] or "", self.pin_net.get((ref, num))) for num, p in self.c[ref]["pins"].items()}

    def pin_by_name(self, ref, *names):
        for nm, net in self.pins(ref).values():
            if nm.upper() in names:
                return net
        return None

    def led_channels(self, ref):
        """[(colour, anode net, cathode net)] of an LED: one channel for A/K, one per colour for multi-colour
        packages with a common anode (A + RK/GK/BK) or cathode (RA/GA/BA + K). [] if the pins are not named."""
        an, ka = {}, {}
        for nm, net in self.pins(ref).values():
            m = LED_PIN.fullmatch(nm.upper())
            if m and net:
                col, side = m.group(1) or "", m.group(2)[0]
                (an if side in "A+" else ka)[col] = net
        if len(an) == 1 and len(ka) == 1:
            return [("", *an.values(), *ka.values())]
        if len(an) == 1 and "" in an:
            return [(col, an[""], net) for col, net in sorted(ka.items())]
        if len(ka) == 1 and "" in ka:
            return [(col, net, ka[""]) for col, net in sorted(an.items())]
        return [(col, an[col], ka[col]) for col in sorted(an) if col and col in ka] if set(an) == set(ka) else []

    def two_pins(self, ref):
        p = sorted(self.pins(ref).items(), key=lambda kv: kv[0])
        return (p[0][1][1], p[1][1][1]) if len(p) == 2 else (None, None)

    def others(self, net, exclude):
        return [n for n in self.nets.get(net, []) if n["ref"] != exclude]

    def through_resistor(self, net, exclude):
        """Nets reachable from `net` through exactly one series resistor: [(R ref, R ohms, far net)]."""
        out = []
        for node in self.others(net, exclude):
            if self.kind.get(node["ref"]) == "resistor":
                a, b = self.two_pins(node["ref"])
                far = b if a == net else a
                out.append((node["ref"], parse_value(self.c[node["ref"]]["value"]), far))
        return out

    def drive_level(self, net, exclude):
        """Best estimate of the voltage driving `net`: rail voltage, GND, or logic output."""
        if self.v.get(net) is not None:
            return self.v[net], "rail"
        for node in self.others(net, exclude):
            t = (node["type"] or "").lower()
            if t in ("output", "bidirectional", "tri_state") and self.kind.get(node["ref"]) == "other":
                return None, "logic"
            if self.kind.get(node["ref"]) == "npn" and (node["name"] or "").upper() == "C":
                return 0.2, "switch"
        return None, None


COLOUR = {"R": "red", "G": "green", "B": "blue", "W": "white", "Y": "yellow"}
LED_PIN = re.compile(r"([RGBWY])?[_-]?(A|K|ANODE|CATHODE|\+|-)")


def _vf(c, colour=""):
    txt = COLOUR.get(colour) or " ".join([c["value"], c["description"], c["fields"].get("Color", ""),
                                          c["fields"].get("Colour", "")])
    for pat, vf in VF:
        if pat.search(txt):
            return vf
    return 2.0


# ------------------------------------------------------------------ crystals
FREQ_RE = re.compile(r"\b\d+(?:\.\d+)?\s*[mk]?hz\b", re.I)
CAP_REF = re.compile(r"^C\d+$", re.I)


def _is_crystal(c, ref=""):
    """A crystal symbol: a Crystal footprint (Resonator and Oscillator modules are not), or a
    two-pin part whose value is a frequency (8 MHz, 32.768 kHz)."""
    fp, val = (c.get("footprint") or "").lower(), (c.get("value") or "").lower()
    if "resonator" in fp or "osc" in fp or "osc" in val:
        return False
    # a clock oscillator (XO, TCXO, MEMS) drawn on a 4-pad crystal footprint, as Stillpoint's 80 MHz
    # KC2016K is: it has a supply and an output, not two crystal terminals, and needs no load capacitors
    desc = (c.get("description") or "").lower()
    pins = c.get("pins") if isinstance(c.get("pins"), dict) else {}
    names = {str((p or {}).get("name") or "").upper() for p in pins.values() if isinstance(p, dict)}
    if (c.get("lib") or "").lower().startswith("oscillator") or re.search(r"\boscillator\b|\b(?:tc|vc)?xo\b", desc) \
            or names & {"VDD", "VCC", "OUT", "OE", "EN", "ST"}:
        return False
    if fp.startswith("crystal:"):
        return True
    # a ferrite bead's impedance is quoted at a frequency (600R@100MHz, 120 ohm @ 100 MHz): the
    # frequency in its value does not make it a crystal, nor does it for an inductor or a filter
    if "@" in val or "ohm" in val or "ferrite" in fp or "inductor" in fp or re.match(r"^(L|FB|FL)\d", ref, re.I):
        return False
    return FREQ_RE.search(val) is not None and len(c.get("pins") or {}) == 2


def _farads(c):
    v = parse_value(c["value"])
    return v if v is not None and 0 < v < 1e-3 else None


def _fmt_f(f):
    return f"{f * 1e12:.4g} pF" if f < 1e-9 else f"{f * 1e9:.4g} nF"


def _crystal_signal_nets(cir, ref):
    """Nets that carry the crystal, skipping ground pins (4-pad SMD crystals ground half their pads)
    and unconnected pins."""
    out = []
    for num in cir.c[ref]["pins"]:
        n = cir.pin_net.get((ref, num))
        if not n or n.startswith("unconnected-"):
            continue
        if GND_RE.match(n.split("/")[-1]) or cir.v.get(n) == 0.0:
            continue
        out.append(n)
    return out


def _load_caps(cir, net, crystal_ref):
    """Capacitors on `net` besides the crystal: [(ref, farads, ground?)], ground judged by net name
    or resolved 0 V."""
    out = []
    for node in cir.others(net, crystal_ref):
        r = node["ref"]
        if not CAP_REF.match(r) or r == crystal_ref:
            continue
        f = _farads(cir.c[r])
        if f is None:
            continue
        a, b = cir.two_pins(r)
        far = b if a == net else a
        gnd = far is not None and (cir.v.get(far) == 0.0 or GND_RE.match(far.split("/")[-1]))
        out.append((r, f, gnd))
    return out



FET_N = re.compile(r"N-?CH|NMOS|Q_NMOS|_NMOS|NFET|N_FET|\bNCH", re.I)
FET_P = re.compile(r"P-?CH|PMOS|Q_PMOS|_PMOS|PFET|P_FET|\bPCH", re.I)
_CONNECTOR = re.compile(r"^(J|P|CN|X|BT|CON)\d", re.I)


def _fet_channel(c):
    """'N', 'P' or None: from the symbol (Q_NMOS, Q_PMOS_GSD) or, for a part number, from the KiCad
    library's description of it (AO3400A: N-Channel MOSFET)."""
    txt = f"{c['lib']} {c['part']}"
    if FET_N.search(txt):
        return "N"
    if FET_P.search(txt):
        return "P"
    try:
        from .. import partdata as pd
        lib = pd.Library.load(None)
    except Exception:
        lib = None
    for lid in (lib.find(c["value"]) if lib else [])[:3]:
        d = (lib.get(lid) or {}).get("description") or ""
        if re.search(r"N-Channel", d, re.I):
            return "N"
        if re.search(r"P-Channel", d, re.I):
            return "P"
    return None


def fet_orientation(cir):
    """MOSFETs fitted so their body diode defeats them. A low-side N-MOSFET switch with its drain on
    ground and its source on the load: the body diode conducts from ground into the load, so the
    switch never turns it off. A reverse-polarity P-MOSFET (gate to ground, one side on the input
    connector) with its source on the connector: the body diode passes a reversed supply straight
    through. Both are a pin order the part's symbol allows and the circuit does not."""
    out, n = [], 0
    for r, c in cir.c.items():
        if not r.upper().startswith("Q") or c.get("dnp"):
            continue
        names = {pd_canon(p["name"]): num for num, p in c["pins"].items()}
        if not {"G", "S", "D"} <= set(names):
            continue
        ch = _fet_channel(c)
        if ch is None:
            continue
        n += 1
        g, s, d = (cir.pin_net.get((r, names[k])) for k in ("G", "S", "D"))
        # two MOSFETs back to back (common source or common drain, one gate signal) block both ways on
        # purpose: one of them always sits with its drain or source "the wrong way"
        if _back_to_back(cir, r, s, d):
            continue
        vs, vd = cir.v.get(s), cir.v.get(d)
        if ch == "N" and vd == 0 and s and vs is None and not _ground_like(cir, s, r):
            out.append(f"{r} ({c['value']}): N-MOSFET with its drain on {d} and its source on {s}: the body "
                       "diode conducts from ground into the load, so the switch cannot turn it off (source and "
                       "drain swapped)")
        if ch == "P" and g and _gate_to_ground(cir, g, r):
            s_in, d_in = _on_connector(cir, s, r), _on_connector(cir, d, r)
            if s_in and not d_in:
                out.append(f"{r} ({c['value']}): reverse-polarity P-MOSFET (gate to ground) with its source on the "
                           f"input {s} ({s_in}) and its drain on {d}: the body diode passes a reversed supply "
                           "through, so it protects nothing (source and drain swapped)")
    return out, n


def floating_gates(cir):
    """Low-side N-MOSFETs (source on ground) whose gate only a connector drives, with no pull-down: a
    header unplugged, or a host GPIO still an input at power-up, leaves the gate floating and the load
    can switch on. [(ref, text)], checked."""
    out, n = [], 0
    for r, c in cir.c.items():
        if not r.upper().startswith("Q") or c.get("dnp"):
            continue
        names = {pd_canon(p["name"]): num for num, p in c["pins"].items()}
        if not {"G", "S", "D"} <= set(names) or _fet_channel(c) != "N":
            continue
        g, s = cir.pin_net.get((r, names["G"])), cir.pin_net.get((r, names["S"]))
        if cir.v.get(s) != 0 or not g:
            continue
        n += 1
        fl = _floating_gate(cir, g, r)
        if fl:
            out.append((r, f"{r} ({c['value']}): its gate is driven only from {fl}, with no pull-down to its "
                           "source: unplugged, or while the other side's pin is still an input at power-up, the "
                           "gate floats and the MOSFET can turn on (add a pull-down, 10k to 100k)"))
    return out, n


def _back_to_back(cir, ref, s, d):
    for net, role in ((s, "S"), (d, "D")):
        if not net or cir.v.get(net) is not None:
            continue  # a rail or ground shared by many switches does not pair them
        for nd in cir.others(net, ref):
            if nd["ref"].upper().startswith("Q") and pd_canon(nd.get("name")) == role:
                return True
    return False


def pd_canon(name):
    return re.sub(r"[\s_~{}]", "", (name or "").upper())


def _ground_like(cir, net, exclude):
    """A net that is the board's ground under another name: three or more IC ground pins on it."""
    gnd = sum(1 for nd in cir.others(net, exclude) if re.fullmatch(r"(A|D|P)?GND\d?|VSS|VEE|GROUND|0V",
                                                                     pd_canon(nd.get("name"))))
    return gnd >= 3


def _gate_to_ground(cir, net, exclude):
    """The gate is tied to ground directly, through a resistor, or through a zener, and no chip drives it."""
    nodes = cir.others(net, exclude)
    if any(cir.kind.get(nd["ref"]) == "other" and len(cir.c[nd["ref"]]["pins"]) > 3 for nd in nodes):
        return False
    if cir.v.get(net) == 0:
        return True
    hop = [far for _, _, far in cir.through_resistor(net, exclude)]  # a gate resistor, then the pull-down
    hop += [f2 for far in hop for rr, _, f2 in cir.through_resistor(far, None) if f2 != net]
    return any(cir.v.get(far) == 0 for far in hop)


def _floating_gate(cir, net, fet):
    """The connector pins a low-side MOSFET's gate reaches (directly or through its gate resistor) when
    nothing else drives it and no resistor pulls it to ground; None otherwise."""
    nets = [net] + [far for _, _, far in cir.through_resistor(net, fet)]
    conn, pulled = [], False
    for n in nets:
        if cir.v.get(n) == 0:
            return None
        for nd in cir.others(n, fet):
            k = cir.kind.get(nd["ref"])
            if k == "resistor":
                a, b = cir.two_pins(nd["ref"])
                far = b if a == n else a
                if cir.v.get(far) == 0:
                    pulled = True
                continue
            if _CONNECTOR.match(nd["ref"]):
                conn.append(f"{nd['ref']}.{nd['pin']}")
            elif nd["ref"].startswith(("TP", "C", "D")):
                continue
            else:
                return None  # a chip, a transistor or a gate driver drives it
    return ", ".join(conn) if conn and not pulled else None


def _on_connector(cir, net, exclude):
    """The connector pin a net reaches directly: the board's power input side."""
    for nd in cir.others(net, exclude):
        if _CONNECTOR.match(nd["ref"]):
            return f"{nd['ref']}.{nd['pin']}"
    return None


def run(nl, label, params):
    if nl is None:
        return [not_verifiable(c, f"{label}: no schematic netlist") for c in
                ("CIR-POL-001", "CIR-REG-001", "CIR-LED-001", "CIR-BJT-001", "CIR-FLOAT-001", "CIR-XTAL-001")], None
    cir = Circuit(nl, params)
    logic_v = float(params.get("logic_high_v", 3.3))
    led_max = float(params.get("led_max_ma", 20))
    led_min = float(params.get("led_min_ma", 0.3))
    led_target = min(max(float(params.get("led_target_ma", 10)), led_min), led_max)
    gpio_max = float(params.get("gpio_max_ma", 12))
    res = []

    # ------------------------------------------------------------ polarity
    pol, pol_total, pol_gap = [], 0, []

    def bidir_tvs(value):
        """A TVS whose part number ends in digits + CA (SMBJ5.0CA, P6KE6.8CA) is bidirectional:
        it has no polarity to get wrong, so the polarity check skips it entirely."""
        return bool(re.search(r"\d(?:\.\d+)?CA$", value.strip(), re.I))

    def side_v(net, ref):
        """Voltage of a pin's side: its net, or the far end of one series resistor; a logic output or a
        transistor switch counts as a known (non-negative) drive."""
        for n, excl in [(net, ref)] + [(f, rr) for rr, _, f in cir.through_resistor(net, ref)]:
            v, how = cir.drive_level(n, excl)
            if v is not None or how in ("logic", "switch"):
                return v if v is not None else logic_v
        return None

    for r, k in cir.kind.items():
        c = cir.c[r]
        bidir = k == "clamp" and bidir_tvs(c["value"])
        if k in ("led", "diode", "clamp", "ecap") and not bidir:
            pol_total += 1
        if k in ("led", "diode", "clamp") and not bidir:
            chans = cir.led_channels(r) if k == "led" else \
                [("", cir.pin_by_name(r, "A", "ANODE", "+"), cir.pin_by_name(r, "K", "CATHODE", "-")
                  or (cir.pin_by_name(r, "C") if {nm.upper() for nm, _ in cir.pins(r).values()} == {"A", "C"}
                      else None))]
            if not chans or not all(a and kk for _, a, kk in chans):
                pol_gap.append({"key": vkey("polgap", r), "text": f"{r} ({c['value']}): pins not named A/K"})
                continue
            for ch, a, kk in chans:
                name = f"{r}.{ch}" if ch else r
                va, vk = cir.v.get(a), cir.v.get(kk)
                across = {n["ref"] for n in cir.others(a, r) if cir.kind.get(n["ref"]) in ("relay", "inductor")} & \
                    {n["ref"] for n in cir.others(kk, r)}
                if k == "led":
                    decided = side_v(a, r) is not None and side_v(kk, r) is not None
                elif k == "diode":
                    # a flyback across a coil with its cathode on a known rail is decided too
                    decided = va is not None or bool(across and vk is not None)
                else:
                    decided = va is not None and vk is not None
                if not decided:
                    pol_gap.append({"key": vkey("polgap", name),
                                    "text": f"{name} ({c['value']}): voltage of {a} / {kk} unknown "
                                            "(name the rail or set net_voltages)"})
                if k == "led":
                    # anode pulled to GND (directly or through its series resistor) => reversed / never lights
                    a_low = va == 0 or any(cir.v.get(f) == 0 for _, _, f in cir.through_resistor(a, r))
                    k_high = (vk or 0) > 0 or any((cir.v.get(f) or 0) > 0 for _, _, f in cir.through_resistor(kk, r))
                    # an anode on ground lights when its cathode returns to a negative rail (A-2V5)
                    k_neg = (vk is not None and vk < 0) or any((cir.v.get(f) or 0) < 0
                                                              for _, _, f in cir.through_resistor(kk, r))
                    if (a_low or (k_high and (va == 0 or a_low))) and not k_neg:
                        pol.append(f"{name} ({c['value']}): LED anode on {a} resolves to GND - reversed, "
                                   "it will never light")
                    elif va is not None and vk is not None and va < vk:
                        pol.append(f"{name} ({c['value']}): LED reverse-biased ({a}={va} V < {kk}={vk} V)")
                elif k == "diode":
                    if va and va > 0 and vk == 0:
                        pol.append(f"{name} ({c['value']}): anode on {a} ({va} V), cathode on GND - "
                                   "forward short across the supply")
                    coil = [n["ref"] for n in cir.others(a, r) if cir.kind.get(n["ref"]) in ("relay", "inductor")]
                    coil = [x for x in coil if x in {n["ref"] for n in cir.others(kk, r)}]
                    if coil and va and va > 0:
                        pol.append(f"{name} ({c['value']}): flyback diode across {coil[0]} is reversed "
                                   f"(anode on supply {a}); "
                                   "it shorts the supply when the switch turns on")
                elif k == "clamp":
                    if va and va > 0 and vk == 0:
                        pol.append(f"{name} ({c['value']}): clamp/zener forward-biased (anode {a}={va} V, cathode GND)")
                    elif not ONE_WAY(c):
                        pass  # an ESD part drawn as a plain diode may be bidirectional: no polarity to judge
                    elif vk == 0 and va is None and not NEG_NET.search(a or "") and not GND_RE.match(
                            (a or "").split("/")[-1]):
                        # a one-way TVS or zener with its cathode on ground conducts as soon as the line it
                        # guards goes 0.7 V above ground: on any positive signal it is a short, not a clamp
                        pol.append(f"{name} ({c['value']}): clamp cathode on GND, anode on {a} - forward-biased "
                                   "by any positive voltage on the line; the cathode goes on the line")
                    elif NEG_NET.search(kk or "") and not NEG_NET.search(a or "") and (va is None or va >= 0):
                        pol.append(f"{name} ({c['value']}): clamp cathode on the negative rail {kk}, anode on {a} - "
                                   "reversed; the cathode goes on the more positive side")
        elif k == "ecap":
            pins = cir.pins(r)
            plus = next((net for num, (nm, net) in pins.items() if nm == "+" or (not nm and num == "1")), None)
            minus = next((net for num, (nm, net) in pins.items() if nm == "-" or (not nm and num == "2")), None)
            vp, vm = cir.v.get(plus), cir.v.get(minus)
            if vp is None or vm is None:
                pol_gap.append({"key": vkey("polgap", r),
                                "text": f"{r} ({c['value']}): voltage of {plus} / {minus} unknown"})
            if vp is not None and vm is not None and vp < vm:
                pol.append(f"{r} ({c['value']}): polarized capacitor reversed "
                           f"(+ on {plus}={vp} V, - on {minus}={vm} V)")
    fets, n_fets = fet_orientation(cir)
    pol += fets
    pol_total += n_fets
    res.append(Result("CIR-POL-001", FAIL if pol else PASS, f"{label}: {count(len(pol), 'polarity error')}",
                      violations=[{"key": vkey("pol", p.split(':')[0]), "text": p} for p in pol],
                      coverage=coverage("polarized parts", pol_total, pol_gap)))

    # ------------------------------------------------------------ fixed regulators vs rail
    reg, reg_gap = [], []
    unnamed = []
    for r, (net, vout, _) in cir.reg_out.items():
        named, via = cir.rail_name_voltage(net)
        over = (params.get("net_voltages") or {}).get(net)
        expected = float(over) if over is not None else named
        if expected is None:
            # nothing names the rail a voltage: no declaration to contradict, and the rail takes the
            # regulator's own voltage in every other check (capacitor ratings, LED currents)
            unnamed.append(f"{r} on {net}")
        rail = net if via in (None, net) else f"{net} (joined to {via})"
        if expected is not None and abs(expected - vout) > max(0.05 * expected, 0.1):
            reg.append(f"{r} ({cir.c[r]['value']}) outputs {vout} V on rail {rail} ({expected} V)")
        vin_net = next((cir.pin_net.get((r, num)) for num, p in cir.c[r]["pins"].items()
                        if VIN_PIN.match(p["name"] or "")), None)
        vin = cir.v.get(vin_net) if vin_net else None
        if vin is not None and vin < vout + float(params.get("min_dropout_v", 0.3)):
            reg.append(f"{r} ({cir.c[r]['value']}): input {vin_net}={vin} V cannot regulate {vout} V (dropout)")
    res.append(Result("CIR-REG-001", FAIL if reg else PASS,
                      f"{label}: {count(len(reg), 'fixed-regulator output/input mismatch')} "
                      f"({count(len(cir.reg_out), 'regulator')} recognised"
                      + (f"; {len(unnamed)} on a rail no name gives a voltage to: {', '.join(unnamed[:3])}"
                         if unnamed else "") + ")",
                      violations=[{"key": vkey("reg", x.split(' ')[0], x[-20:]), "text": x} for x in reg],
                      coverage=coverage("fixed regulators recognised", len(cir.reg_out), reg_gap)))

    # ------------------------------------------------------------ LED current
    led_issues, led_info, led_total, led_gap = [], [], 0, []
    for r, k in cir.kind.items():
        if k != "led":
            continue
        chans = cir.led_channels(r)
        led_total += len(chans) or 1
        if not chans:
            led_gap.append({"key": vkey("ledgap", r), "text": f"{r}: pins not named A/K"})
            continue
        for ch, a, kk in chans:
            name = f"{r}.{ch}" if ch else r
            vf = _vf(cir.c[r], ch)
            found = False
            for side, net, other in (("anode", a, kk), ("cathode", kk, a)):
                if cir.v.get(net) is not None:
                    continue  # pin straight on a rail: its other resistors (pull-ups...) are not in series
                for rref, ohms, far in cir.through_resistor(net, r):
                    if not ohms:
                        continue
                    if side == "anode":
                        vtop, how = cir.drive_level(far, rref)
                        vtop = logic_v if how == "logic" else vtop
                        vbot, how2 = cir.drive_level(other, r)
                        vbot = 0.0 if vbot is None and how2 in (None, "logic", "switch") else vbot
                    else:
                        vbot, how = cir.drive_level(far, rref)
                        vbot = 0.2 if how == "switch" else (0.0 if how == "logic" else vbot)
                        vtop, how2 = cir.drive_level(other, r)
                        vtop = logic_v if how2 == "logic" else vtop
                    if vtop is None or vbot is None:
                        continue
                    i_ma = (vtop - vbot - vf) / ohms * 1000
                    found = True
                    txt = f"{name}: {i_ma:.1f} mA through {rref} ({cir.c[rref]['value']}) from {vtop} V, Vf≈{vf} V"
                    led_info.append(txt)
                    if i_ma <= 0:
                        led_issues.append((WARN, f"{name}: no forward current through {rref} "
                                                 f"({vtop} V to {vbot} V, Vf≈{vf} V): not lit (see CIR-POL-001)"))
                    elif i_ma > led_max:
                        led_issues.append((FAIL, txt + f" > {led_max} mA"))
                    elif i_ma < led_min:
                        led_issues.append((WARN, txt + f" < {led_min} mA (too dim or not lit)"))
            near = cir.others(a, r) + cir.others(kk, r)
            if not found and not any(cir.kind.get(n["ref"]) == "resistor" for n in near):
                led_issues.append((WARN, f"{name}: {_series_suggestion(cir, r, a, kk, vf, logic_v, led_target)}"))
            elif not found:
                led_gap.append({"key": vkey("ledgap", name), "text": f"{name}: current not computable (drive level or "
                                                                  "resistor value unknown)"})
    st = FAIL if any(s == FAIL for s, _ in led_issues) else WARN if led_issues else PASS
    res.append(Result("CIR-LED-001", st,
                      f"{label}: {count(len(led_issues), 'LED current problem')} "
                      f"({count(len(led_info), 'LED')} computed)",
                      violations=[{"key": vkey("led", t.split(':')[0], s), "text": t} for s, t in led_issues],
                      coverage=coverage("LEDs", led_total, led_gap)))

    # ------------------------------------------------------------ BJT base drive
    bjt, bjt_total, bjt_gap = [], 0, []
    for r, k in cir.kind.items():
        if k != "npn":
            continue
        bjt_total += 1
        b = cir.pin_by_name(r, "B")
        if not b:
            bjt_gap.append({"key": vkey("bjtgap", r), "text": f"{r}: no pin named B"})
            continue
        rs = cir.through_resistor(b, r)
        direct = [n for n in cir.others(b, r) if (n["type"] or "") in ("output", "bidirectional", "tri_state")
                  and cir.kind.get(n["ref"]) == "other"]
        if direct and not rs:
            drv = f"{direct[0]['ref']}.{direct[0]['name'] or direct[0]['pin']}"
            bjt.append(f"{r}: base driven directly by {drv} without a resistor")
        if not direct and not rs:
            bjt_gap.append({"key": vkey("bjtgap", r), "text": f"{r}: base drive not recognised"})
        for rref, ohms, far in rs:
            vdrv, how = cir.drive_level(far, rref)
            vdrv = logic_v if how == "logic" else vdrv
            if not ohms or vdrv is None:
                bjt_gap.append({"key": vkey("bjtgap", r), "text": f"{r}: base current through {rref} not "
                                                                        "computable (drive level or value unknown)"})
            if ohms and vdrv and vdrv > 0:
                ib = (vdrv - 0.7) / ohms * 1000
                if ib > gpio_max:
                    bjt.append(f"{r}: base current {ib:.1f} mA through {rref} ({cir.c[rref]['value']}) "
                               f"exceeds {gpio_max} mA")
    res.append(Result("CIR-BJT-001", FAIL if bjt else PASS,
                      f"{label}: {count(len(bjt), 'transistor base-drive problem')}",
                      violations=[{"key": vkey("bjt", x.split(':')[0], x[-25:]), "text": x} for x in bjt],
                      coverage=coverage("NPN transistors", bjt_total,
                                        list({g["text"].split(":")[0]: g for g in bjt_gap}.values()))))

    # ------------------------------------------------------------ floating control pins
    flo, ctl_total = [], 0
    for r, c in cir.c.items():
        if r.startswith("#") or cir.kind.get(r) != "other":
            continue
        for num, p in c["pins"].items():
            nm = (p["name"] or "").replace("~{", "").replace("}", "")
            if not CONTROL_PIN.match(nm) or (p["type"] or "") not in ("input", "bidirectional", "passive", ""):
                continue
            ctl_total += 1
            net = cir.pin_net.get((r, num))
            if net is None or net.startswith("unconnected-"):
                flo.append(f"{r}.{nm} (pin {num}) is not connected")
                continue
            if cir.v.get(net) is not None:
                continue
            others = cir.others(net, r)
            if not others:
                flo.append(f"{r}.{nm} on {net} has no other connection (floating)")
    res.append(Result("CIR-FLOAT-001", WARN if flo else PASS,
                      f"{label}: {count(len(flo), 'enable/reset pin')} floating",
                      violations=[{"key": vkey("float", x.split(' ')[0]), "text": x} for x in flo],
                      coverage=coverage("enable/reset/boot pins", ctl_total)))

    # ------------------------------------------------------------ crystals
    xtal, xt_total, xt_gap = [], 0, []
    no_caps = {str(r).strip() for r in (params.get("xtal_no_caps") or [])}
    cls = params.get("crystal_cl") or {}
    cstray = float(params.get("crystal_cstray_pf", 3.0))
    tol = float(params.get("crystal_cl_tol", 0.3))
    for r, c in cir.c.items():
        if r.startswith("#") or c.get("dnp") or c.get("exclude_from_board") or not _is_crystal(c, r):
            continue
        xt_total += 1
        if r in no_caps:
            continue
        freq = c["value"].strip() or "crystal"
        sig = _crystal_signal_nets(cir, r)
        dead = [num for num, p in c["pins"].items()
                if cir.pin_net.get((r, num)) is None or cir.pin_net.get((r, num), "").startswith("unconnected-")]
        if dead:
            xtal.append(f"{r} ({freq}): pin {', '.join(dead)} is not connected")
        if len(sig) != 2:
            xt_gap.append({"key": vkey("xtalgap", r),
                           "text": f"{r} ({freq}): {count(len(sig), 'signal net')} recognised, the load-capacitor "
                                   "check needs exactly 2"})
            continue
        if sig[0] == sig[1]:
            xtal.append(f"{r} ({freq}): both pins on {sig[0]} - shorted")
            continue
        for n in dict.fromkeys(sig):
            caps = _load_caps(cir, n, r)
            gnd_caps = [(cr, f) for cr, f, g in caps if g]
            if not gnd_caps:
                xtal.append(f"{r} ({freq}): {caps[0][0]} on {n} does not reach ground on its other pin - "
                            "not a load capacitor" if caps else f"{r} ({freq}): no load capacitor on {n}")
                continue
            cl = cls.get(r, cls.get(r.lstrip("/")))
            if cl is None:
                continue
            want = 2.0 * (float(cl) - cstray) * 1e-12
            near = min(gnd_caps, key=lambda cf: abs(cf[1] - want))
            if abs(near[1] - want) > tol * want and want > 0:
                xtal.append(f"{r} ({freq}): load cap {near[0]} = {_fmt_f(near[1])} on {n}, but CL = {cl} pF "
                            f"wants about {_fmt_f(want)} per side (2 x (CL - stray {cstray:g} pF))")
    n_problems = count(len(xtal), 'crystal wiring problem')
    res.append(Result("CIR-XTAL-001", FAIL if xtal else PASS,
                      f"{label}: {n_problems} ({count(xt_total, 'crystal')} recognised)",
                      violations=[{"key": vkey("xtal", x.split(" ")[0], x[-18:]),
                                   "text": x} for x in xtal],
                      coverage=coverage("crystals", xt_total, xt_gap)))
    return res, cir
