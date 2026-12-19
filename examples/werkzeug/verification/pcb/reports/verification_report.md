# Verification report: werkzeug

Design `3e23cca5e7af418e` · mode `fast` · 2026-12-19T21:14:04+00:00 · kicad-verify 0.6.0 · unavailable

## Gates

| Gate | Result | Blockers | Blocks on |
|---|---|---|---|
| dev | BLOCKED | 4 | FAILED (+ error-severity FAILED) |
| fab | BLOCKED | 16 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |
| release | BLOCKED | 27 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |

### What blocks `dev`

| Requirement | Status | Reason | Action |
|---|---|---|---|
| PCB-PARITY-001 | FAILED | werkzeug: 1 schematic/PCB difference | fix the findings, or waive each one in waivers.yaml with a reason |
| PCB-PINMAP-001 | FAILED | werkzeug: 1 symbol-pin/footprint-pad mismatch | fix the findings, or waive each one in waivers.yaml with a reason |
| FAB-BOM-001 | FAILED | werkzeug: 64 BOM/PCB mismatches, 0 warnings | fix the findings, or waive each one in waivers.yaml with a reason |
| FAB-CPL-001 | FAILED | werkzeug: 55 CPL/PCB mismatches, 11 warnings (rotations NOT verified) | fix the findings, or waive each one in waivers.yaml with a reason |

## Summary

39 applicable requirements: ✅ VERIFIED 10, ❌ FAILED 5, ❔ NOT_VERIFIABLE 8, ⏸️ NOT_RUN 16. Verified 25.6%. 1 excluded, 0 waived deviations. Scope items checked: 684/709.

| Method | VERIFIED | FAILED | NOT_VERIFIABLE | NOT_RUN |
|---|---|---|---|---|
| auto | 10 | 5 | 8 | 6 |
| model | 0 | 0 | 0 | 6 |
| human | 0 | 0 | 0 | 4 |

## Traceability matrix

| Requirement | Status | Source | Method | Verified by | Gate | Coverage | Reason |
|---|---|---|---|---|---|---|---|
| **PCB-ERC-001** ERC has no errors; warnings fixed or waived one by one | ⏸️ NOT_RUN | tool: KiCad electrical rules check (kicad-cli sch erc --severity-all) | auto | PCB-ERC-001 | fab | - | verifier runs only in full mode |
| **PCB-DRC-001** DRC has no errors against the board design rules | ⏸️ NOT_RUN | tool: KiCad design rules check (kicad-cli pcb drc --severity-all --refill-zones) | auto | PCB-DRC-001 | fab | - | verifier runs only in full mode |
| **PCB-HYGIENE-001** Symbols and footprints match their installed libraries and wires end on the grid (advisory) | ⏸️ NOT_RUN | tool: KiCad ERC/DRC library and grid checks; they depend on the library tables of the machine that runs them, not on the design that is built | auto | PCB-HYGIENE-001 | none | - | verifier runs only in full mode |
| **PCB-CONN-001** Every schematic connection is routed | ⏸️ NOT_RUN | tool: KiCad DRC unconnected items | auto | PCB-CONN-001 | fab | - | verifier runs only in full mode |
| **PCB-PARITY-001** Schematic and PCB have the same parts, values, footprints and net per pin | ❌ FAILED | best_practice: Board built from the reviewed schematic (KiCad 'Update PCB from Schematic' parity) | auto | PCB-PARITY-001 | dev | 55/55 schematic components | werkzeug: 1 schematic/PCB difference |
| **PCB-PINMAP-001** Every symbol pin has a pad in its footprint and no electrical pad is left without a pin | ❌ FAILED | lesson_learned: Footprint pad renumbered: symbol pin silently without a pad (seeded bank, pinmap_pad_renumbered) | auto | PCB-PINMAP-001 | dev | 223/223 symbol pins | werkzeug: 1 symbol-pin/footprint-pad mismatch |
| **PCB-FOOT-001** Only approved footprints (each checked against its datasheet) | ❔ NOT_VERIFIABLE | best_practice: Footprint approval list, verification/pcb/approved_footprints.txt | auto | PCB-FOOT-001 | fab | 0/18 footprints | werkzeug: no approved-footprint list; 18 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet) |
| **PCB-MODEL-001** Every footprint has a 3D model (needed for the enclosure fit check) | ❌ FAILED | best_practice: Mechanical fit is checked on the board STEP; parts without a model are invisible to it | auto | PCB-MODEL-001 | release | 56/56 footprints | werkzeug: 1 footprint without a 3D model (missing from the board STEP, so enclosure fit cannot be checked for them) |
| **PCB-PADNET-001** No electrical pad without a net unless the pin is NC (each NC pad waived with its reason) | ✅ VERIFIED | best_practice: Unintended open pads are a common assembly-review finding | auto | PCB-PADNET-001 | fab | 229/229 electrical pads | werkzeug: 0 pads without a net (fine only if the pin is NC) |
| **PCB-WIDTH-001** Power tracks are wide enough for their current (IPC-2221) or the project's min_power_width_mm | ✅ VERIFIED | standard: IPC-2221 conductor sizing (I = k dT^0.44 A^0.725), currents from params.net_currents | auto | PCB-WIDTH-001 | fab | 2/2 routed power nets | werkzeug: 0 power tracks too narrow for its current or limit |
| **PCB-PINS-001** Critical pins match verification/pcb/pins.yaml (copied from the datasheets) | ❔ NOT_VERIFIABLE | datasheet: Pin tables transcribed into verification/pcb/pins.yaml | auto | PCB-PINS-001 | fab | - | werkzeug: no critical pins listed in verification/pcb/pins.yaml |
| **PCB-HOLE-001** Mounting holes at the expected position and diameter | ❔ NOT_VERIFIABLE | customer: Enclosure / mechanical drawing (params.mounting_holes) | auto | PCB-HOLE-001 | fab | - | werkzeug: no expected mounting holes (params.mounting_holes) |
| **PCB-KEEPOUT-001** No track, via or pad of another net inside the mounting-hole keep-out | ✅ VERIFIED | lesson_learned: Screw washer shorting copper near a mounting hole (seeded bank, track_in_MH1_keepout) | auto | PCB-KEEPOUT-001 | fab | 4/4 mounting holes | werkzeug: 0 items inside the mounting-hole keep-out (washer/screw head) |
| **CIR-POL-001** LEDs, diodes, clamps and polarized capacitors are not reversed | ✅ VERIFIED | lesson_learned: Reversed LED and flyback diode pass ERC and DRC (seeded bank) | auto | CIR-POL-001 | dev | 2/2 polarized parts | werkzeug: 0 polarity errors |
| **CIR-REG-001** Fixed regulators output the voltage of the rail they drive, with enough input headroom | ✅ VERIFIED | datasheet: Regulator output voltage and dropout (from the part value and min_dropout_v) | auto | CIR-REG-001 | dev | 0/0 fixed regulators recognised | werkzeug: 0 fixed-regulator output/input mismatches (0 regulators recognised) |
| **CIR-LED-001** LED current within led_min_ma..led_max_ma | ✅ VERIFIED | datasheet: LED absolute maximum forward current (project limits led_min_ma/led_max_ma) | auto | CIR-LED-001 | fab | 2/2 LEDs | werkzeug: 2 LED current problems (4 LEDs computed) (warnings accepted by the requirement's criterion) |
| **CIR-BJT-001** Bipolar transistors have a base resistor and base current within gpio_max_ma | ✅ VERIFIED | datasheet: MCU GPIO source current limit (project limit gpio_max_ma) | auto | CIR-BJT-001 | fab | 0/0 NPN transistors | werkzeug: 0 transistor base-drive problems |
| **CIR-FLOAT-001** Enable/reset/boot pins are not floating | ✅ VERIFIED | best_practice: Floating control inputs cause random resets and start-up failures | auto | CIR-FLOAT-001 | fab | 1/1 enable/reset/boot pins | werkzeug: 0 enable/reset pins floating |
| **KH-*** kicad-happy detectors: no error-level finding | ✅ VERIFIED | tool: kicad-happy v2.3.1 detectors (MIT), pinned | auto | KH-* | fab | - | werkzeug: kicad-happy CC-002: 20 findings (warnings accepted by the requirement's criterion); werkzeug: kicad-happy DS-001: 1 finding (warnings accepted by the requirement's criterion); werkzeug: kicad-happy FD-001: 1 fi |
| **FAB-RULES-001** Board design rules are at least as strict as the target fab's capabilities, so a clean DRC means manufacturable spacing | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-RULES-001 | fab | - | werkzeug: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **FAB-DFM-001** Measured board geometry (tracks, vias, holes, annular rings, edge distance, size, layers, thickness) within the target fab's capabilities | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-DFM-001 | fab | - | werkzeug: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **ISO-SEP-001** Copper on each side of every declared isolation barrier (mains to low voltage, between mains conductors...) is at least the required distance apart on every layer | ❔ NOT_VERIFIABLE | regulatory: Each barrier in params.isolation.barriers cites the standard and table its distance comes from | auto | ISO-SEP-001 | fab | - | werkzeug: no isolation barriers declared (params.isolation.barriers) |
| **FAB-GERBER-001** Gerber set has every mandatory layer | ⏸️ NOT_RUN | fab_capability: Fab order requirements: copper, mask and outline layers (Gerber X2) | auto | FAB-GERBER-001 | fab | - | verifier runs only in full mode |
| **FAB-STALE-001** Gerbers match the current PCB | ⏸️ NOT_RUN | lesson_learned: Gerbers exported before a track moved (seeded bank, gerbers_stale) | auto | FAB-STALE-001 | fab | - | verifier runs only in full mode |
| **FAB-DRILL-001** Drill diameters, counts and positions in the .drl files match the PCB | ❔ NOT_VERIFIABLE | lesson_learned: Drill diameter changed after export on a real board revision | auto | FAB-DRILL-001 | fab | - | werkzeug: no drill files |
| **FAB-BOM-001** BOM lists exactly the assembled parts, with matching footprints and supplier codes | ❌ FAILED | fab_capability: Assembly order: BOM per reference with supplier part numbers | auto | FAB-BOM-001 | fab | 55/55 assembled parts | werkzeug: 64 BOM/PCB mismatches, 0 warnings |
| **FAB-CPL-001** CPL lists every assembled part at its pad centre, on the right side | ❌ FAILED | lesson_learned: CPL at the body centre instead of the pad centre (parts offset 3.8 mm and 1.4 mm on a real board) | auto | FAB-CPL-001 | fab | 55/55 assembled parts | werkzeug: 55 CPL/PCB mismatches, 11 warnings (rotations NOT verified) |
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
| **GEN-TRACE-001** No verifier reports a defect outside the requirement set (untraced failures) | ✅ VERIFIED | best_practice: Every finding is traced to a requirement or resolved | auto | @orphans | dev | - | 0 untraced verifier results, none failing |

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

### PCB-PARITY-001: FAILED

werkzeug: 1 schematic/PCB difference

- finding `d6a2b1d9b6` (PCB-PARITY-001): G***: on the PCB, not in the schematic
- does not cover: Errors present in both. Fields other than the value (MPN, voltage or tolerance fields). PCB-only parts (MountingHole, Fiducial, TestPoint, board_only) are ignored

### PCB-PINMAP-001: FAILED

werkzeug: 1 symbol-pin/footprint-pad mismatch

- finding `2b5a05bd7e` (PCB-PINMAP-001): SW1: footprint pads G1, G2, G3, G4 have no symbol pin (wrong footprint or pin numbering?)
- does not cover: A pin number that exists in both but means something else (MOD-PINOUT-001)

### PCB-FOOT-001: NOT_VERIFIABLE

werkzeug: no approved-footprint list; 18 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet)

- finding `098efa4242` (PCB-FOOT-001): Button_Switch_THT:SW_Tactile_SPST_Angled_PTS645Vx39-2LFS
- finding `cc20d25198` (PCB-FOOT-001): Capacitor_SMD:C_0603_1608Metric
- finding `82782598bc` (PCB-FOOT-001): Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical
- finding `3b381cf631` (PCB-FOOT-001): Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical
- finding `aa9e89546a` (PCB-FOOT-001): Connector_PinHeader_2.54mm:PinHeader_2x10_P2.54mm_Horizontal
- finding `c267337ac4` (PCB-FOOT-001): Connector_USB:USB_A_Stewart_SS-52100-001_Horizontal
- finding `4b3fcb01eb` (PCB-FOOT-001): LD-CONNECTORS:USB_C_Receptacle_HRO_TYPE-C-31-M-12-BIG-PADS
- finding `d03573fb9f` (PCB-FOOT-001): LD-CRYSTALS:XTAL_ECS-240-8-33-AGN-TR
- finding `01485dca46` (PCB-FOOT-001): LD-LOGO:ld-kicad
- finding `4c7766ead1` (PCB-FOOT-001): LD-MCUS:RP2040-QFN-56-OFFICIAL
- finding `8e453c2b2f` (PCB-FOOT-001): LD-PMOD:PMOD_2x06_HOST
- finding `7e79eebd2d` (PCB-FOOT-001): LD-SWITCH:SW_MLL1200S
- finding `8646584364` (PCB-FOOT-001): LED_SMD:LED_0603_1608Metric
- finding `439ce55fcb` (PCB-FOOT-001): MountingHole:MountingHole_3.2mm_M3_Pad
- finding `d46d7f8c6b` (PCB-FOOT-001): Package_SO:SOIC-8_3.9x4.9mm_P1.27mm
- not checked `098efa4242`: Button_Switch_THT:SW_Tactile_SPST_Angled_PTS645Vx39-2LFS: not approved yet
- not checked `cc20d25198`: Capacitor_SMD:C_0603_1608Metric: not approved yet
- not checked `82782598bc`: Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical: not approved yet
- not checked `3b381cf631`: Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical: not approved yet
- not checked `aa9e89546a`: Connector_PinHeader_2.54mm:PinHeader_2x10_P2.54mm_Horizontal: not approved yet
- not checked `c267337ac4`: Connector_USB:USB_A_Stewart_SS-52100-001_Horizontal: not approved yet
- not checked `4b3fcb01eb`: LD-CONNECTORS:USB_C_Receptacle_HRO_TYPE-C-31-M-12-BIG-PADS: not approved yet
- not checked `d03573fb9f`: LD-CRYSTALS:XTAL_ECS-240-8-33-AGN-TR: not approved yet
- not checked `01485dca46`: LD-LOGO:ld-kicad: not approved yet
- not checked `4c7766ead1`: LD-MCUS:RP2040-QFN-56-OFFICIAL: not approved yet
- not checked `8e453c2b2f`: LD-PMOD:PMOD_2x06_HOST: not approved yet
- not checked `7e79eebd2d`: LD-SWITCH:SW_MLL1200S: not approved yet
- not checked `8646584364`: LED_SMD:LED_0603_1608Metric: not approved yet
- not checked `439ce55fcb`: MountingHole:MountingHole_3.2mm_M3_Pad: not approved yet
- not checked `d46d7f8c6b`: Package_SO:SOIC-8_3.9x4.9mm_P1.27mm: not approved yet
- does not cover: Whether the approved list itself is right; approve each entry against the datasheet

### PCB-MODEL-001: FAILED

werkzeug: 1 footprint without a 3D model (missing from the board STEP, so enclosure fit cannot be checked for them)

- finding `958e41f2d5` (PCB-MODEL-001): J4 (Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical)
- does not cover: A model of the wrong part or wrongly oriented

### PCB-PINS-001: NOT_VERIFIABLE

werkzeug: no critical pins listed in verification/pcb/pins.yaml

- finding `missing-input` (PCB-PINS-001): copy the critical pins of each IC/connector from its datasheet into pins.yaml
- does not cover: Pins not listed; transcription errors in pins.yaml

### PCB-HOLE-001: NOT_VERIFIABLE

werkzeug: no expected mounting holes (params.mounting_holes)

- finding `missing-input` (PCB-HOLE-001): set params.mounting_holes from the enclosure drawing
- does not cover: Whether the expected values match the enclosure (the board interface lets a mechanical tool check that)

### FAB-RULES-001: NOT_VERIFIABLE

werkzeug: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-RULES-001): choose the target fab: params.fab.profile
- does not cover: Rule conditions are not evaluated (a custom rule is compared by its value only); the fab profile values themselves (check its source)

### FAB-DFM-001: NOT_VERIFIABLE

werkzeug: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-DFM-001): choose the target fab: params.fab.profile
- does not cover: Copper-to-copper spacing (FAB-RULES-001 + DRC); arcs approximated by 16 segments; non-rectangular custom pads approximated by their bounding box; silkscreen and solder mask

### ISO-SEP-001: NOT_VERIFIABLE

werkzeug: no isolation barriers declared (params.isolation.barriers)

- finding `missing-input` (ISO-SEP-001): declare each barrier with its required distance and source, or exclude the requirement with a reason (e.g. no hazardous voltage on the board)
- does not cover: Component bodies and leads above the board, relay/transformer internals, distance through the insulation between layers, creepage around slots (a shortfall on a board with cutouts is an unchecked item, not a FAIL), pollution degree and material group (they are in the required value the project declares). kicad-verify ships no normative distances

### FAB-GERBER-001: NOT_RUN

verifier runs only in full mode

- does not cover: Paste and silkscreen (optional); Gerbers without X2 attributes

### FAB-STALE-001: NOT_RUN

verifier runs only in full mode

- does not cover: Legend (silkscreen) layers; aperture sizes (a pad resized in place, a mask expansion change); mask openings over non-plated holes (KiCad versions plot them differently); drill marks and other function-less apertures

### FAB-DRILL-001: NOT_VERIFIABLE

werkzeug: no drill files

- finding `missing-input` (FAB-DRILL-001): export the drill files
- does not cover: Slots; plated/non-plated mix-ups; Excellon without a decimal point (diameters only, positions listed as unchecked)

### FAB-BOM-001: FAILED

werkzeug: 64 BOM/PCB mismatches, 0 warnings

- finding `715ad8f770` (FAB-BOM-001): U1: footprint ISP1807 in BOM vs RP2040-QFN-56-OFFICIAL on PCB
- finding `af7dbc3a3a` (FAB-BOM-001): J1: footprint USB_C_Receptacle_HRO_TYPE-C-31-M-12 in BOM vs USB_C_Receptacle_HRO_TYPE-C-31-M-12-BIG-PADS on PCB
- finding `8ba4366985` (FAB-BOM-001): R1: footprint R_0402_1005Metric in BOM vs R_0603_1608Metric on PCB
- finding `aa77dbb94b` (FAB-BOM-001): R2: footprint R_0402_1005Metric in BOM vs R_0603_1608Metric on PCB
- finding `8ee54cef13` (FAB-BOM-001): U6: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `a6f0d61b29` (FAB-BOM-001): U4: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `1b4e481379` (FAB-BOM-001): R17: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `784e367ef6` (FAB-BOM-001): R18: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `45ae9148bd` (FAB-BOM-001): R13: footprint R_0402_1005Metric in BOM vs R_0603_1608Metric on PCB
- finding `e642fd4593` (FAB-BOM-001): R3: footprint R_0402_1005Metric in BOM vs R_0603_1608Metric on PCB
- finding `7df84fad70` (FAB-BOM-001): C2: footprint C_0402_1005Metric in BOM vs C_0603_1608Metric on PCB
- finding `a9d1be72a1` (FAB-BOM-001): U5: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `1ef396c280` (FAB-BOM-001): C3: footprint C_0402_1005Metric in BOM vs C_0603_1608Metric on PCB
- finding `89fc373016` (FAB-BOM-001): C4: footprint C_0402_1005Metric in BOM vs C_0603_1608Metric on PCB
- finding `2967b54267` (FAB-BOM-001): C9: footprint C_0402_1005Metric in BOM vs C_0603_1608Metric on PCB
- does not cover: Whether the supplier code is the right part (value, voltage, tolerance); stock

### FAB-CPL-001: FAILED

werkzeug: 55 CPL/PCB mismatches, 11 warnings (rotations NOT verified)

- finding `9d8888dc9c` (FAB-CPL-001): C15: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `7601d56912` (FAB-CPL-001): FB2: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `55a72d78d7` (FAB-CPL-001): C12: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `1cc8ef1292` (FAB-CPL-001): C19: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `6e6b373385` (FAB-CPL-001): C14: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `e09e4395d8` (FAB-CPL-001): Y1: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `41b549689a` (FAB-CPL-001): D2: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `7d76c3ea14` (FAB-CPL-001): C17: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `613add2f4b` (FAB-CPL-001): C18: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `5814e74eda` (FAB-CPL-001): C16: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `ea984c2376` (FAB-CPL-001): SW1: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `1db47f3ac2` (FAB-CPL-001): FB1: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `6a84fba97b` (FAB-CPL-001): C13: missing from the CPL (wrong SMD/THT or 'exclude from position files' attribute?)
- finding `446b43923e` (FAB-CPL-001): LED1: in the CPL but not assembled according to the PCB
- finding `ffa2e425a2` (FAB-CPL-001): MK1: in the CPL but not assembled according to the PCB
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

## Excluded requirements

| Requirement | Reason |
|---|---|
| BRD-LINK-001 | no board-to-board connection declared (params.interconnects) |

## Provenance

| What | Identity |
|---|---|
| Design | `3e23cca5e7af418e` (4 files) |
| Artifacts | `sha256:7006fb0d5505d1ff` (4 design, 2 fabrication, 0 datasheets, 5 config) |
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
- `verification/pcb/design_intent.md` `0f3f03a07841b5e4`
- `werkzeug.kicad_pcb` `0aaddfc9e1ce3afc`
- `werkzeug.kicad_sch` `59368b6cb6ea8fd9`

A VERIFIED requirement means its verifiers found no defect within their coverage, not that the board is correct. Each requirement's limits are listed above and in docs/COVERAGE.md.
