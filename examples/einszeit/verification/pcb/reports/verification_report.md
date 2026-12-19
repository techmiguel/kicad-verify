# Verification report: einszeit

Design `62a5f27258b73abc` · mode `fast` · 2026-12-19T21:14:07+00:00 · kicad-verify 0.6.0 · unavailable

## Gates

| Gate | Result | Blockers | Blocks on |
|---|---|---|---|
| dev | BLOCKED | 3 | FAILED (+ error-severity FAILED) |
| fab | BLOCKED | 24 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |
| release | BLOCKED | 34 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |

### What blocks `dev`

| Requirement | Status | Reason | Action |
|---|---|---|---|
| FAB-BOM-001 | FAILED | einszeit: 60 BOM/PCB mismatches, 0 warnings | fix the findings, or waive each one in waivers.yaml with a reason |
| FAB-CPL-001 | FAILED | einszeit: 72 CPL/PCB mismatches, 0 warnings (rotations NOT verified) | fix the findings, or waive each one in waivers.yaml with a reason |
| GEN-TRACE-001 | FAILED | 1 verifier result outside every requirement reporting defects: PCB-NETLIST | fix the findings, or waive each one in waivers.yaml with a reason |

## Summary

39 applicable requirements: ✅ VERIFIED 3, ❌ FAILED 3, ❔ NOT_VERIFIABLE 17, ⏸️ NOT_RUN 16. Verified 7.7%. 1 excluded, 0 waived deviations. Scope items checked: 358/380.

| Method | VERIFIED | FAILED | NOT_VERIFIABLE | NOT_RUN |
|---|---|---|---|---|
| auto | 3 | 3 | 17 | 6 |
| model | 0 | 0 | 0 | 6 |
| human | 0 | 0 | 0 | 4 |

## Traceability matrix

| Requirement | Status | Source | Method | Verified by | Gate | Coverage | Reason |
|---|---|---|---|---|---|---|---|
| **PCB-ERC-001** ERC has no errors; warnings fixed or waived one by one | ⏸️ NOT_RUN | tool: KiCad electrical rules check (kicad-cli sch erc --severity-all) | auto | PCB-ERC-001 | fab | - | verifier runs only in full mode |
| **PCB-DRC-001** DRC has no errors against the board design rules | ⏸️ NOT_RUN | tool: KiCad design rules check (kicad-cli pcb drc --severity-all --refill-zones) | auto | PCB-DRC-001 | fab | - | verifier runs only in full mode |
| **PCB-HYGIENE-001** Symbols and footprints match their installed libraries and wires end on the grid (advisory) | ⏸️ NOT_RUN | tool: KiCad ERC/DRC library and grid checks; they depend on the library tables of the machine that runs them, not on the design that is built | auto | PCB-HYGIENE-001 | none | - | verifier runs only in full mode |
| **PCB-CONN-001** Every schematic connection is routed | ⏸️ NOT_RUN | tool: KiCad DRC unconnected items | auto | PCB-CONN-001 | fab | - | verifier runs only in full mode |
| **PCB-PARITY-001** Schematic and PCB have the same parts, values, footprints and net per pin | ❔ NOT_VERIFIABLE | best_practice: Board built from the reviewed schematic (KiCad 'Update PCB from Schematic' parity) | auto | PCB-PARITY-001 | dev | - | einszeit: no schematic netlist |
| **PCB-PINMAP-001** Every symbol pin has a pad in its footprint and no electrical pad is left without a pin | ❔ NOT_VERIFIABLE | lesson_learned: Footprint pad renumbered: symbol pin silently without a pad (seeded bank, pinmap_pad_renumbered) | auto | PCB-PINMAP-001 | dev | - | einszeit: no schematic netlist |
| **PCB-FOOT-001** Only approved footprints (each checked against its datasheet) | ❔ NOT_VERIFIABLE | best_practice: Footprint approval list, verification/pcb/approved_footprints.txt | auto | PCB-FOOT-001 | fab | 0/13 footprints | einszeit: no approved-footprint list; 13 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet) |
| **PCB-MODEL-001** Every footprint has a 3D model (needed for the enclosure fit check) | ✅ VERIFIED | best_practice: Mechanical fit is checked on the board STEP; parts without a model are invisible to it | auto | PCB-MODEL-001 | release | 48/48 footprints | einszeit: 0 footprints without a 3D model (missing from the board STEP, so enclosure fit cannot be checked for them) |
| **PCB-PADNET-001** No electrical pad without a net unless the pin is NC (each NC pad waived with its reason) | ✅ VERIFIED | best_practice: Unintended open pads are a common assembly-review finding | auto | PCB-PADNET-001 | fab | 214/214 electrical pads | einszeit: 0 pads without a net (fine only if the pin is NC) |
| **PCB-WIDTH-001** Power tracks are wide enough for their current (IPC-2221) or the project's min_power_width_mm | ❔ NOT_VERIFIABLE | standard: IPC-2221 conductor sizing (I = k dT^0.44 A^0.725), currents from params.net_currents | auto | PCB-WIDTH-001 | fab | 0/2 routed power nets | partial coverage: 0/2 routed power nets verified, 2 not checkable |
| **PCB-PINS-001** Critical pins match verification/pcb/pins.yaml (copied from the datasheets) | ❔ NOT_VERIFIABLE | datasheet: Pin tables transcribed into verification/pcb/pins.yaml | auto | PCB-PINS-001 | fab | - | einszeit: no critical pins listed in verification/pcb/pins.yaml |
| **PCB-HOLE-001** Mounting holes at the expected position and diameter | ❔ NOT_VERIFIABLE | customer: Enclosure / mechanical drawing (params.mounting_holes) | auto | PCB-HOLE-001 | fab | - | einszeit: no expected mounting holes (params.mounting_holes) |
| **PCB-KEEPOUT-001** No track, via or pad of another net inside the mounting-hole keep-out | ❔ NOT_VERIFIABLE | lesson_learned: Screw washer shorting copper near a mounting hole (seeded bank, track_in_MH1_keepout) | auto | PCB-KEEPOUT-001 | fab | - | einszeit: no mounting holes identified |
| **CIR-POL-001** LEDs, diodes, clamps and polarized capacitors are not reversed | ❔ NOT_VERIFIABLE | lesson_learned: Reversed LED and flyback diode pass ERC and DRC (seeded bank) | auto | CIR-POL-001 | dev | - | einszeit: no schematic netlist |
| **CIR-REG-001** Fixed regulators output the voltage of the rail they drive, with enough input headroom | ❔ NOT_VERIFIABLE | datasheet: Regulator output voltage and dropout (from the part value and min_dropout_v) | auto | CIR-REG-001 | dev | - | einszeit: no schematic netlist |
| **CIR-LED-001** LED current within led_min_ma..led_max_ma | ❔ NOT_VERIFIABLE | datasheet: LED absolute maximum forward current (project limits led_min_ma/led_max_ma) | auto | CIR-LED-001 | fab | - | einszeit: no schematic netlist |
| **CIR-BJT-001** Bipolar transistors have a base resistor and base current within gpio_max_ma | ❔ NOT_VERIFIABLE | datasheet: MCU GPIO source current limit (project limit gpio_max_ma) | auto | CIR-BJT-001 | fab | - | einszeit: no schematic netlist |
| **CIR-FLOAT-001** Enable/reset/boot pins are not floating | ❔ NOT_VERIFIABLE | best_practice: Floating control inputs cause random resets and start-up failures | auto | CIR-FLOAT-001 | fab | - | einszeit: no schematic netlist |
| **KH-*** kicad-happy detectors: no error-level finding | ✅ VERIFIED | tool: kicad-happy v2.3.1 detectors (MIT), pinned | auto | KH-* | fab | - | einszeit: kicad-happy CC-002: 19 findings (warnings accepted by the requirement's criterion); einszeit: kicad-happy DFM-001: 1 finding (warnings accepted by the requirement's criterion); einszeit: kicad-happy DFM-002: 1  |
| **FAB-RULES-001** Board design rules are at least as strict as the target fab's capabilities, so a clean DRC means manufacturable spacing | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-RULES-001 | fab | - | einszeit: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **FAB-DFM-001** Measured board geometry (tracks, vias, holes, annular rings, edge distance, size, layers, thickness) within the target fab's capabilities | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-DFM-001 | fab | - | einszeit: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **ISO-SEP-001** Copper on each side of every declared isolation barrier (mains to low voltage, between mains conductors...) is at least the required distance apart on every layer | ❔ NOT_VERIFIABLE | regulatory: Each barrier in params.isolation.barriers cites the standard and table its distance comes from | auto | ISO-SEP-001 | fab | - | einszeit: no isolation barriers declared (params.isolation.barriers) |
| **FAB-GERBER-001** Gerber set has every mandatory layer | ⏸️ NOT_RUN | fab_capability: Fab order requirements: copper, mask and outline layers (Gerber X2) | auto | FAB-GERBER-001 | fab | - | verifier runs only in full mode |
| **FAB-STALE-001** Gerbers match the current PCB | ⏸️ NOT_RUN | lesson_learned: Gerbers exported before a track moved (seeded bank, gerbers_stale) | auto | FAB-STALE-001 | fab | - | verifier runs only in full mode |
| **FAB-DRILL-001** Drill diameters, counts and positions in the .drl files match the PCB | ❔ NOT_VERIFIABLE | lesson_learned: Drill diameter changed after export on a real board revision | auto | FAB-DRILL-001 | fab | - | einszeit: no drill files |
| **FAB-BOM-001** BOM lists exactly the assembled parts, with matching footprints and supplier codes | ❌ FAILED | fab_capability: Assembly order: BOM per reference with supplier part numbers | auto | FAB-BOM-001 | fab | 48/48 assembled parts | einszeit: 60 BOM/PCB mismatches, 0 warnings |
| **FAB-CPL-001** CPL lists every assembled part at its pad centre, on the right side | ❌ FAILED | lesson_learned: CPL at the body centre instead of the pad centre (parts offset 3.8 mm and 1.4 mm on a real board) | auto | FAB-CPL-001 | fab | 48/48 assembled parts | einszeit: 72 CPL/PCB mismatches, 0 warnings (rotations NOT verified) |
| **GEN-INTENT-001** The design intent the board is judged against is declared (every field of design_intent.md filled or waived) | ❔ NOT_VERIFIABLE | best_practice: A board can only be judged against what it is for: supply, loads, environment, fab | auto | GEN-INTENT-001 | release | 0/7 design intent fields | partial coverage: 0/7 design intent fields verified, 7 not checkable |
| **MOD-PINOUT-001** Every IC, module and connector pin assignment matches its datasheet pinout (supply, ground, enable, boot strapping, signal direction) | ⏸️ NOT_RUN | datasheet: Component datasheets (datasheets/, Datasheet fields) | model | MOD-PINOUT-001 | release | - | independent review not run for this design and requirement set (`kicadverify review`) (no review report) |
| **MOD-STRAP-001** Boot/strapping, enable and reset pins sit at the levels the datasheet requires for normal start-up | ⏸️ NOT_RUN | datasheet: Start-up / strapping tables of the MCU and module datasheets | model | MOD-STRAP-001 | release | - | independent review not run for this design and requirement set (`kicadverify review`) (no review report) |
| **MOD-POWER-001** Every rail source can supply its load and no part sees a voltage above its absolute maximum rating | ⏸️ NOT_RUN | datasheet: Absolute maximum ratings and regulator current limits | model | MOD-POWER-001 | release | - | independent review not run for this design and requirement set (`kicadverify review`) (no review report) |
| **MOD-PROT-001** External inputs have protection sized for the application (fuse rating vs load current, surge/ESD, reverse polarity where relevant) | ⏸️ NOT_RUN | design_intent: verification/pcb/design_intent.md (supply, loads, environment) | model | MOD-PROT-001 | release | - | independent review not run for this design and requirement set (`kicadverify review`) (no review report) |
| **MOD-VALUE-001** Component values fit their function and ratings (pull-ups, LED/base resistors, timing RCs, voltage/power ratings) | ⏸️ NOT_RUN | datasheet: Component datasheets and design intent | model | MOD-VALUE-001 | release | - | independent review not run for this design and requirement set (`kicadverify review`) (no review report) |
| **MOD-FOOT-001** Each footprint matches the package of the ordered part (MPN or supplier code), including pin-1 orientation | ⏸️ NOT_RUN | datasheet: Package drawings of the ordered parts | model | MOD-FOOT-001 | release | - | independent review not run for this design and requirement set (`kicadverify review`) (no review report) |
| **HUM-FIT-001** 1:1 print of the board checked with the real parts | ⏸️ NOT_RUN | best_practice: Paper fit check before ordering | human | HUM-FIT-001 | release | - | no sign-off for the current design (`kicadverify signoff HUM-FIT-001 --by <name>`) |
| **HUM-POL-001** Polarity and pin 1 of ICs, diodes, LEDs and connectors checked against datasheets | ⏸️ NOT_RUN | best_practice: Assembly polarity review | human | HUM-POL-001 | release | - | no sign-off for the current design (`kicadverify signoff HUM-POL-001 --by <name>`) |
| **HUM-CPL-001** CPL rotations checked in the fab house viewer | ⏸️ NOT_RUN | fab_capability: Each fab house applies its own rotation offsets | human | HUM-CPL-001 | release | - | no sign-off for the current design (`kicadverify signoff HUM-CPL-001 --by <name>`) |
| **HUM-PROTO-001** Prototype assembled and working to specification | ⏸️ NOT_RUN | best_practice: Validation on hardware; advisory for the first order of a new design | human | HUM-PROTO-001 | none | - | no sign-off for the current design (`kicadverify signoff HUM-PROTO-001 --by <name>`) |
| **GEN-TRACE-001** No verifier reports a defect outside the requirement set (untraced failures) | ❌ FAILED | best_practice: Every finding is traced to a requirement or resolved | auto | @orphans | dev | - | 1 verifier result outside every requirement reporting defects: PCB-NETLIST |

## Details

### PCB-ERC-001: NOT_RUN

verifier runs only in full mode

- does not cover: Wrong symbol pinout vs the datasheet; component values; function

### PCB-DRC-001: NOT_RUN

verifier runs only in full mode

- does not cover: Whether those rules are the right ones for the fab or the application (FAB-RULES-001 checks the fab side; mains isolation is a project requirement); signal integrity; thermal

### PCB-HYGIENE-001: NOT_RUN

verifier runs only in full mode

- does not cover: Depends on the libraries installed where the check runs (a CI without the project's libraries reports every part); the design is checked on its embedded copies by PCB-ERC-001 and PCB-DRC-001

### PCB-CONN-001: NOT_RUN

verifier runs only in full mode

- does not cover: Whether the netlist is the intended one

### PCB-PARITY-001: NOT_VERIFIABLE

einszeit: no schematic netlist

- does not cover: Errors present in both. Fields other than the value (MPN, voltage or tolerance fields). PCB-only parts (MountingHole, Fiducial, TestPoint, board_only) are ignored

### PCB-PINMAP-001: NOT_VERIFIABLE

einszeit: no schematic netlist

- does not cover: A pin number that exists in both but means something else (MOD-PINOUT-001)

### PCB-FOOT-001: NOT_VERIFIABLE

einszeit: no approved-footprint list; 13 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet)

- finding `91ab2cdc51` (PCB-FOOT-001): Capacitor_SMD:C_0402_1005Metric
- finding `39765a9553` (PCB-FOOT-001): Connector_USB:USB_A_CNCTech_1001-011-01101_Horizontal
- finding `146148e338` (PCB-FOOT-001): Inductor_SMD:L_Murata_DFE201610P
- finding `d03573fb9f` (PCB-FOOT-001): LD-CRYSTALS:XTAL_ECS-240-8-33-AGN-TR
- finding `eaf12db9e3` (PCB-FOOT-001): LD-MCUS:RP2350-QFN-60-1EP_7x7_P0.4mm_EP3.4x3.4mm_ThermalVias
- finding `0dc4b5056f` (PCB-FOOT-001): LD-SDCARD:TF-018B-H15-HAND-SOLDER
- finding `37c19b6f6b` (PCB-FOOT-001): LD-SWITCH:Button_2P_3x4mm
- finding `8646584364` (PCB-FOOT-001): LED_SMD:LED_0603_1608Metric
- finding `090a6d3d18` (PCB-FOOT-001): Package_DFN_QFN:Diodes_UDFN-10_1.0x2.5mm_P0.5mm
- finding `d46d7f8c6b` (PCB-FOOT-001): Package_SO:SOIC-8_3.9x4.9mm_P1.27mm
- finding `5e7ba9cd6e` (PCB-FOOT-001): Package_SO:TSOP-5_1.65x3.05mm_P0.95mm
- finding `c2602c6cad` (PCB-FOOT-001): Resistor_SMD:R_0402_1005Metric
- finding `1eff84e2ee` (PCB-FOOT-001): Resistor_SMD:R_Array_Convex_4x0402
- not checked `91ab2cdc51`: Capacitor_SMD:C_0402_1005Metric: not approved yet
- not checked `39765a9553`: Connector_USB:USB_A_CNCTech_1001-011-01101_Horizontal: not approved yet
- not checked `146148e338`: Inductor_SMD:L_Murata_DFE201610P: not approved yet
- not checked `d03573fb9f`: LD-CRYSTALS:XTAL_ECS-240-8-33-AGN-TR: not approved yet
- not checked `eaf12db9e3`: LD-MCUS:RP2350-QFN-60-1EP_7x7_P0.4mm_EP3.4x3.4mm_ThermalVias: not approved yet
- not checked `0dc4b5056f`: LD-SDCARD:TF-018B-H15-HAND-SOLDER: not approved yet
- not checked `37c19b6f6b`: LD-SWITCH:Button_2P_3x4mm: not approved yet
- not checked `8646584364`: LED_SMD:LED_0603_1608Metric: not approved yet
- not checked `090a6d3d18`: Package_DFN_QFN:Diodes_UDFN-10_1.0x2.5mm_P0.5mm: not approved yet
- not checked `d46d7f8c6b`: Package_SO:SOIC-8_3.9x4.9mm_P1.27mm: not approved yet
- not checked `5e7ba9cd6e`: Package_SO:TSOP-5_1.65x3.05mm_P0.95mm: not approved yet
- not checked `c2602c6cad`: Resistor_SMD:R_0402_1005Metric: not approved yet
- not checked `1eff84e2ee`: Resistor_SMD:R_Array_Convex_4x0402: not approved yet
- does not cover: Whether the approved list itself is right; approve each entry against the datasheet

### PCB-WIDTH-001: NOT_VERIFIABLE

partial coverage: 0/2 routed power nets verified, 2 not checkable

- not checked `689a344b7b`: /VBUS: tracks down to 0.2 mm (thin tracks reach U5.5, U5.6); declare the net's current in params.net_currents to check them against IPC-2221
- not checked `21f43d94bf`: GND: tracks down to 0.15 mm (thin tracks reach J2.6, SW3.2, U3.47); declare the net's current in params.net_currents to check them against IPC-2221
- does not cover: Which branch of a net carries the declared current (every non-stub thin chain is judged against the whole net current); planes and zones; via current; power nets with unusual names (power_net_patterns); IPC-2221 is conservative for short tracks

### PCB-PINS-001: NOT_VERIFIABLE

einszeit: no critical pins listed in verification/pcb/pins.yaml

- finding `missing-input` (PCB-PINS-001): copy the critical pins of each IC/connector from its datasheet into pins.yaml
- does not cover: Pins not listed; transcription errors in pins.yaml

### PCB-HOLE-001: NOT_VERIFIABLE

einszeit: no expected mounting holes (params.mounting_holes)

- finding `missing-input` (PCB-HOLE-001): set params.mounting_holes from the enclosure drawing
- does not cover: Whether the expected values match the enclosure (the board interface lets a mechanical tool check that)

### PCB-KEEPOUT-001: NOT_VERIFIABLE

einszeit: no mounting holes identified

- finding `missing-input` (PCB-KEEPOUT-001): use MountingHole* footprints or list them in params.mounting_refs; exclude the requirement with a reason if the board has none
- does not cover: Copper zones; screw heads larger than the configured radius

### CIR-POL-001: NOT_VERIFIABLE

einszeit: no schematic netlist

- does not cover: Parts on nets of unknown voltage (listed as unchecked in the coverage); footprint pin 1 vs symbol (MOD-FOOT-001, HUM-POL-001)

### CIR-REG-001: NOT_VERIFIABLE

einszeit: no schematic netlist

- does not cover: Adjustable regulators and part values the patterns do not recognise; thermal dissipation

### CIR-LED-001: NOT_VERIFIABLE

einszeit: no schematic netlist

- does not cover: LEDs driven by constant-current drivers or through more than one resistor (listed as unchecked)

### CIR-BJT-001: NOT_VERIFIABLE

einszeit: no schematic netlist

- does not cover: PNP and MOSFET drive; saturation margin vs collector load

### CIR-FLOAT-001: NOT_VERIFIABLE

einszeit: no schematic netlist

- does not cover: Pins tied to the wrong level (MOD-STRAP-001)

### FAB-RULES-001: NOT_VERIFIABLE

einszeit: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-RULES-001): choose the target fab: params.fab.profile
- does not cover: Rule conditions are not evaluated (a custom rule is compared by its value only); the fab profile values themselves (check its source)

### FAB-DFM-001: NOT_VERIFIABLE

einszeit: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-DFM-001): choose the target fab: params.fab.profile
- does not cover: Copper-to-copper spacing (FAB-RULES-001 + DRC); arcs approximated by 16 segments; non-rectangular custom pads approximated by their bounding box; silkscreen and solder mask

### ISO-SEP-001: NOT_VERIFIABLE

einszeit: no isolation barriers declared (params.isolation.barriers)

- finding `missing-input` (ISO-SEP-001): declare each barrier with its required distance and source, or exclude the requirement with a reason (e.g. no hazardous voltage on the board)
- does not cover: Component bodies and leads above the board, relay/transformer internals, distance through the insulation between layers, creepage around slots (a shortfall on a board with cutouts is an unchecked item, not a FAIL), pollution degree and material group (they are in the required value the project declares). kicad-verify ships no normative distances

### FAB-GERBER-001: NOT_RUN

verifier runs only in full mode

- does not cover: Paste and silkscreen (optional); Gerbers without X2 attributes

### FAB-STALE-001: NOT_RUN

verifier runs only in full mode

- does not cover: Legend (silkscreen) layers; aperture sizes (a pad resized in place, a mask expansion change); mask openings over non-plated holes (KiCad versions plot them differently); drill marks and other function-less apertures

### FAB-DRILL-001: NOT_VERIFIABLE

einszeit: no drill files

- finding `missing-input` (FAB-DRILL-001): export the drill files
- does not cover: Slots; plated/non-plated mix-ups; Excellon without a decimal point (diameters only, positions listed as unchecked)

### FAB-BOM-001: FAILED

einszeit: 60 BOM/PCB mismatches, 0 warnings

- finding `1749600be1` (FAB-BOM-001): U1: footprint ISP1807 in BOM vs SOIC-8_3.9x4.9mm_P1.27mm on PCB
- finding `b56a826e92` (FAB-BOM-001): J1: footprint USB_C_Receptacle_HRO_TYPE-C-31-M-12 in BOM vs USB_A_CNCTech_1001-011-01101_Horizontal on PCB
- finding `8ca45bca64` (FAB-BOM-001): R1: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `8ee54cef13` (FAB-BOM-001): U6: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `a6f0d61b29` (FAB-BOM-001): U4: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `1b4e481379` (FAB-BOM-001): R17: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `784e367ef6` (FAB-BOM-001): R18: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `b9855e491a` (FAB-BOM-001): R13: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `ccfd03f419` (FAB-BOM-001): C1: footprint C_0603_1608Metric in BOM vs C_0402_1005Metric on PCB
- finding `6896264746` (FAB-BOM-001): U5: footprint Texas_X2SON-4_1x1mm_P0.65mm in BOM vs Diodes_UDFN-10_1.0x2.5mm_P0.5mm on PCB
- finding `900b722db7` (FAB-BOM-001): C3: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `58bd389c9a` (FAB-BOM-001): R4: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `b3131c695b` (FAB-BOM-001): R5: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `40782e7e69` (FAB-BOM-001): C7: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `796c0afe0b` (FAB-BOM-001): C8: in the BOM but not assembled on the PCB (or excluded from BOM)
- does not cover: Whether the supplier code is the right part (value, voltage, tolerance); stock

### FAB-CPL-001: FAILED

einszeit: 72 CPL/PCB mismatches, 0 warnings (rotations NOT verified)

- finding `ca4e790066` (FAB-CPL-001): RN1: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `d2de8dedcd` (FAB-CPL-001): C29: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `0267ca3818` (FAB-CPL-001): U9: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `4c4a888bf4` (FAB-CPL-001): C27: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `b43537576f` (FAB-CPL-001): C21: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `1cc8ef1292` (FAB-CPL-001): C19: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `e4584635eb` (FAB-CPL-001): C28: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `55a72d78d7` (FAB-CPL-001): C12: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `6e6b373385` (FAB-CPL-001): C14: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `b18e77d7a9` (FAB-CPL-001): L1: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `0bf0e43dae` (FAB-CPL-001): SW3: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `cbcd0a79c5` (FAB-CPL-001): R33: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `d805a8f7e1` (FAB-CPL-001): C26: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `d0d564ba63` (FAB-CPL-001): C20: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `4baf0970bf` (FAB-CPL-001): C30: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- does not cover: Rotations - every fab house applies its own offsets (HUM-CPL-001)

### GEN-INTENT-001: NOT_VERIFIABLE

partial coverage: 0/7 design intent fields verified, 7 not checkable

- not checked `ef859aaf09`: Purpose of the board: not declared
- not checked `60184613e8`: Supply input (voltage range, source, max current): not declared
- not checked `29596af372`: Loads and their currents (motors, relays, LEDs, radios): not declared
- not checked `ea3f023e3f`: External connectors and what plugs into them: not declared
- not checked `12846764d4`: Environment (temperature, humidity, mains, battery, enclosure): not declared
- not checked `d4370daa2f`: Target fab/assembly house and process: not declared
- not checked `5b3c34c2df`: Decisions that look wrong but are intentional: not declared
- does not cover: Whether what is declared is true or complete beyond the listed fields

### MOD-PINOUT-001: NOT_RUN

independent review not run for this design and requirement set (`kicadverify review`) (no review report)

- does not cover: Only what is in the bundle and project files (no web); non-deterministic; can share blind spots with the tools that generated the design

### MOD-STRAP-001: NOT_RUN

independent review not run for this design and requirement set (`kicadverify review`) (no review report)

- does not cover: Only what is in the bundle and project files (no web); non-deterministic; can share blind spots with the tools that generated the design

### MOD-POWER-001: NOT_RUN

independent review not run for this design and requirement set (`kicadverify review`) (no review report)

- does not cover: Only what is in the bundle and project files (no web); non-deterministic; can share blind spots with the tools that generated the design

### MOD-PROT-001: NOT_RUN

independent review not run for this design and requirement set (`kicadverify review`) (no review report)

- does not cover: Only what is in the bundle and project files (no web); non-deterministic; can share blind spots with the tools that generated the design

### MOD-VALUE-001: NOT_RUN

independent review not run for this design and requirement set (`kicadverify review`) (no review report)

- does not cover: Only what is in the bundle and project files (no web); non-deterministic; can share blind spots with the tools that generated the design

### MOD-FOOT-001: NOT_RUN

independent review not run for this design and requirement set (`kicadverify review`) (no review report)

- does not cover: Only what is in the bundle and project files (no web); non-deterministic; can share blind spots with the tools that generated the design

### HUM-FIT-001: NOT_RUN

no sign-off for the current design (`kicadverify signoff HUM-FIT-001 --by <name>`)

- does not cover: The care of the person signing

### HUM-POL-001: NOT_RUN

no sign-off for the current design (`kicadverify signoff HUM-POL-001 --by <name>`)

- does not cover: The care of the person signing

### HUM-CPL-001: NOT_RUN

no sign-off for the current design (`kicadverify signoff HUM-CPL-001 --by <name>`)

- does not cover: The care of the person signing

### HUM-PROTO-001: NOT_RUN

no sign-off for the current design (`kicadverify signoff HUM-PROTO-001 --by <name>`)

- does not cover: The care of the person signing

### GEN-TRACE-001: FAILED

1 verifier result outside every requirement reporting defects: PCB-NETLIST

- finding `-` (PCB-NETLIST): einszeit: netlist export failed: [Errno 2] No such file or directory: '/nonexistent/kicad-cli'
- does not cover: Only findings reported by the verifiers that ran

## Excluded requirements

| Requirement | Reason |
|---|---|
| BRD-LINK-001 | no board-to-board connection declared (params.interconnects) |

## Provenance

| What | Identity |
|---|---|
| Design | `62a5f27258b73abc` (6 files) |
| Artifacts | `sha256:4eccea803c3721fb` (6 design, 2 fabrication, 0 datasheets, 5 config) |
| Policy | `sha256:a93a22daac627a85`: 39 requirements, 0 waivers, 1 excluded, fab profile none |
| Design intent | `sha256:b797c430afcc9908`: 0 fields declared, 7 missing (Purpose of the board, Supply input (voltage range, source, max current), Loads and their currents (motors, relays, LEDs, radios), External connectors and what plugs into them, Environment (temperature, humidity, mains, battery, enclosure), Target fab/assembly house and process, Decisions that look wrong but are intentional) |
| kicad-verify | 0.6.0 `sha256:fa4d2d3d6f885e72` git 275ba834c6be |
| kicad-cli | None |
| kicad-happy | v2.3.1 06840467ad0f |
| Python / platform | 3.11.14 / Linux-4.19.0-gvisor-x86_64-with-glibc2.41 |

Policy components: requirements `77eec4bb`, params `05926a0c`, gates `df3ae10b`, waivers `4f53cda1`, excluded `1c49f244`, fab_profile `74234e98`, verifier_registry `bf9c7218`, reviewer_prompt `6df56f89`, pins `44136fa3`

## Evidence

Files read by the verifiers, with their SHA-256 at verification time:

- `../ohmyomi/jlcpcb/omi-bom.csv` `70394c842b884756`
- `../ohmyomi/jlcpcb/omi-cpl.csv` `9422cd238c8f64b4`
- `einszeit.kicad_pcb` `462b71cb0a144371`
- `einszeit.kicad_sch` `ace6ce5440830f94`
- `verification/pcb/design_intent.md` `0f3f03a07841b5e4`

A VERIFIED requirement means its verifiers found no defect within their coverage, not that the board is correct. Each requirement's limits are listed above and in docs/COVERAGE.md.
