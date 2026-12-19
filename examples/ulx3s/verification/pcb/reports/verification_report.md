# Verification report: ulx3s

Design `74417d31d5df53a3` · mode `fast` · 2026-12-19T21:14:19+00:00 · kicad-verify 0.6.0 · unavailable

## Gates

| Gate | Result | Blockers | Blocks on |
|---|---|---|---|
| dev | BLOCKED | 3 | FAILED (+ error-severity FAILED) |
| fab | BLOCKED | 24 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |
| release | BLOCKED | 34 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |

### What blocks `dev`

| Requirement | Status | Reason | Action |
|---|---|---|---|
| KH-* | FAILED | ulx3s: kicad-happy PM-001: 50 findings | fix the findings, or waive each one in waivers.yaml with a reason |
| FAB-DRILL-001 | FAILED | ulx3s: 2 PCB/.drl drill mismatches in 2 drill sets (slots not compared) | fix the findings, or waive each one in waivers.yaml with a reason |
| FAB-BOM-001 | FAILED | ulx3s: 51 BOM/PCB mismatches, 0 warnings; ulx3s_bom_3.0.3_gore.csv checked, also found ulx3s_bom_3.0.3_dolje.csv (params.fab chooses one) | fix the findings, or waive each one in waivers.yaml with a reason |

## Summary

39 applicable requirements: ✅ VERIFIED 3, ❌ FAILED 4, ❔ NOT_VERIFIABLE 16, ⏸️ NOT_RUN 16. Verified 7.7%. 1 excluded, 0 waived deviations. Scope items checked: 2735/2791.

| Method | VERIFIED | FAILED | NOT_VERIFIABLE | NOT_RUN |
|---|---|---|---|---|
| auto | 3 | 4 | 16 | 6 |
| model | 0 | 0 | 0 | 6 |
| human | 0 | 0 | 0 | 4 |

## Traceability matrix

| Requirement | Status | Source | Method | Verified by | Gate | Coverage | Reason |
|---|---|---|---|---|---|---|---|
| **PCB-ERC-001** ERC has no errors; warnings fixed or waived one by one | ⏸️ NOT_RUN | tool: KiCad electrical rules check (kicad-cli sch erc --severity-all) | auto | PCB-ERC-001 | fab | - | verifier runs only in full mode |
| **PCB-DRC-001** DRC has no errors against the board design rules | ⏸️ NOT_RUN | tool: KiCad design rules check (kicad-cli pcb drc --severity-all --refill-zones) | auto | PCB-DRC-001 | fab | - | verifier runs only in full mode |
| **PCB-HYGIENE-001** Symbols and footprints match their installed libraries and wires end on the grid (advisory) | ⏸️ NOT_RUN | tool: KiCad ERC/DRC library and grid checks; they depend on the library tables of the machine that runs them, not on the design that is built | auto | PCB-HYGIENE-001 | none | - | verifier runs only in full mode |
| **PCB-CONN-001** Every schematic connection is routed | ⏸️ NOT_RUN | tool: KiCad DRC unconnected items | auto | PCB-CONN-001 | fab | - | verifier runs only in full mode |
| **PCB-PARITY-001** Schematic and PCB have the same parts, values, footprints and net per pin | ❔ NOT_VERIFIABLE | best_practice: Board built from the reviewed schematic (KiCad 'Update PCB from Schematic' parity) | auto | PCB-PARITY-001 | dev | - | ulx3s: no schematic netlist |
| **PCB-PINMAP-001** Every symbol pin has a pad in its footprint and no electrical pad is left without a pin | ❔ NOT_VERIFIABLE | lesson_learned: Footprint pad renumbered: symbol pin silently without a pad (seeded bank, pinmap_pad_renumbered) | auto | PCB-PINMAP-001 | dev | - | ulx3s: no schematic netlist |
| **PCB-FOOT-001** Only approved footprints (each checked against its datasheet) | ❔ NOT_VERIFIABLE | best_practice: Footprint approval list, verification/pcb/approved_footprints.txt | auto | PCB-FOOT-001 | fab | 0/45 footprints | ulx3s: no approved-footprint list; 45 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet) |
| **PCB-MODEL-001** Every footprint has a 3D model (needed for the enclosure fit check) | ✅ VERIFIED | best_practice: Mechanical fit is checked on the board STEP; parts without a model are invisible to it | auto | PCB-MODEL-001 | release | 235/235 footprints | ulx3s: 0 footprints without a 3D model (missing from the board STEP, so enclosure fit cannot be checked for them) |
| **PCB-PADNET-001** No electrical pad without a net unless the pin is NC (each NC pad waived with its reason) | ❌ FAILED | best_practice: Unintended open pads are a common assembly-review finding | auto | PCB-PADNET-001 | fab | 1167/1167 electrical pads | ulx3s: 11 pads without a net (fine only if the pin is NC) |
| **PCB-WIDTH-001** Power tracks are wide enough for their current (IPC-2221) or the project's min_power_width_mm | ❔ NOT_VERIFIABLE | standard: IPC-2221 conductor sizing (I = k dT^0.44 A^0.725), currents from params.net_currents | auto | PCB-WIDTH-001 | fab | 2/6 routed power nets | partial coverage: 2/6 routed power nets verified, 4 not checkable |
| **PCB-PINS-001** Critical pins match verification/pcb/pins.yaml (copied from the datasheets) | ❔ NOT_VERIFIABLE | datasheet: Pin tables transcribed into verification/pcb/pins.yaml | auto | PCB-PINS-001 | fab | - | ulx3s: no critical pins listed in verification/pcb/pins.yaml |
| **PCB-HOLE-001** Mounting holes at the expected position and diameter | ❔ NOT_VERIFIABLE | customer: Enclosure / mechanical drawing (params.mounting_holes) | auto | PCB-HOLE-001 | fab | - | ulx3s: no expected mounting holes (params.mounting_holes) |
| **PCB-KEEPOUT-001** No track, via or pad of another net inside the mounting-hole keep-out | ✅ VERIFIED | lesson_learned: Screw washer shorting copper near a mounting hole (seeded bank, track_in_MH1_keepout) | auto | PCB-KEEPOUT-001 | fab | 4/4 mounting holes | ulx3s: 0 items inside the mounting-hole keep-out (washer/screw head) |
| **CIR-POL-001** LEDs, diodes, clamps and polarized capacitors are not reversed | ❔ NOT_VERIFIABLE | lesson_learned: Reversed LED and flyback diode pass ERC and DRC (seeded bank) | auto | CIR-POL-001 | dev | - | ulx3s: no schematic netlist |
| **CIR-REG-001** Fixed regulators output the voltage of the rail they drive, with enough input headroom | ❔ NOT_VERIFIABLE | datasheet: Regulator output voltage and dropout (from the part value and min_dropout_v) | auto | CIR-REG-001 | dev | - | ulx3s: no schematic netlist |
| **CIR-LED-001** LED current within led_min_ma..led_max_ma | ❔ NOT_VERIFIABLE | datasheet: LED absolute maximum forward current (project limits led_min_ma/led_max_ma) | auto | CIR-LED-001 | fab | - | ulx3s: no schematic netlist |
| **CIR-BJT-001** Bipolar transistors have a base resistor and base current within gpio_max_ma | ❔ NOT_VERIFIABLE | datasheet: MCU GPIO source current limit (project limit gpio_max_ma) | auto | CIR-BJT-001 | fab | - | ulx3s: no schematic netlist |
| **CIR-FLOAT-001** Enable/reset/boot pins are not floating | ❔ NOT_VERIFIABLE | best_practice: Floating control inputs cause random resets and start-up failures | auto | CIR-FLOAT-001 | fab | - | ulx3s: no schematic netlist |
| **KH-*** kicad-happy detectors: no error-level finding | ❌ FAILED | tool: kicad-happy v2.3.1 detectors (MIT), pinned | auto | KH-* | fab | - | ulx3s: kicad-happy PM-001: 50 findings |
| **FAB-RULES-001** Board design rules are at least as strict as the target fab's capabilities, so a clean DRC means manufacturable spacing | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-RULES-001 | fab | - | ulx3s: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **FAB-DFM-001** Measured board geometry (tracks, vias, holes, annular rings, edge distance, size, layers, thickness) within the target fab's capabilities | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-DFM-001 | fab | - | ulx3s: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **ISO-SEP-001** Copper on each side of every declared isolation barrier (mains to low voltage, between mains conductors...) is at least the required distance apart on every layer | ❔ NOT_VERIFIABLE | regulatory: Each barrier in params.isolation.barriers cites the standard and table its distance comes from | auto | ISO-SEP-001 | fab | - | ulx3s: no isolation barriers declared (params.isolation.barriers) |
| **FAB-GERBER-001** Gerber set has every mandatory layer | ⏸️ NOT_RUN | fab_capability: Fab order requirements: copper, mask and outline layers (Gerber X2) | auto | FAB-GERBER-001 | fab | - | verifier runs only in full mode |
| **FAB-STALE-001** Gerbers match the current PCB | ⏸️ NOT_RUN | lesson_learned: Gerbers exported before a track moved (seeded bank, gerbers_stale) | auto | FAB-STALE-001 | fab | - | verifier runs only in full mode |
| **FAB-DRILL-001** Drill diameters, counts and positions in the .drl files match the PCB | ❌ FAILED | lesson_learned: Drill diameter changed after export on a real board revision | auto | FAB-DRILL-001 | fab | 1326/1326 drilled holes | ulx3s: 2 PCB/.drl drill mismatches in 2 drill sets (slots not compared) |
| **FAB-BOM-001** BOM lists exactly the assembled parts, with matching footprints and supplier codes | ❌ FAILED | fab_capability: Assembly order: BOM per reference with supplier part numbers | auto | FAB-BOM-001 | fab | 1/1 assembled parts | ulx3s: 51 BOM/PCB mismatches, 0 warnings; ulx3s_bom_3.0.3_gore.csv checked, also found ulx3s_bom_3.0.3_dolje.csv (params.fab chooses one) |
| **FAB-CPL-001** CPL lists every assembled part at its pad centre, on the right side | ❔ NOT_VERIFIABLE | lesson_learned: CPL at the body centre instead of the pad centre (parts offset 3.8 mm and 1.4 mm on a real board) | auto | FAB-CPL-001 | fab | - | ulx3s: no CPL |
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

### PCB-PARITY-001: NOT_VERIFIABLE

ulx3s: no schematic netlist

- does not cover: Errors present in both. Fields other than the value (MPN, voltage or tolerance fields). PCB-only parts (MountingHole, Fiducial, TestPoint, board_only) are ignored

### PCB-PINMAP-001: NOT_VERIFIABLE

ulx3s: no schematic netlist

- does not cover: A pin number that exists in both but means something else (MOD-PINOUT-001)

### PCB-FOOT-001: NOT_VERIFIABLE

ulx3s: no approved-footprint list; 45 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet)

- finding `ddcc309f75` (PCB-FOOT-001): Button_Switch_SMD:SW_SPST_PTS645
- finding `cc20d25198` (PCB-FOOT-001): Capacitor_SMD:C_0603_1608Metric
- finding `c061a66c5a` (PCB-FOOT-001): Capacitor_SMD:C_0805_2012Metric
- finding `82782598bc` (PCB-FOOT-001): Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical
- finding `3b381cf631` (PCB-FOOT-001): Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical
- finding `bf20ca7ffb` (PCB-FOOT-001): Diode_SMD:D_SMA
- finding `dd89c476da` (PCB-FOOT-001): Diode_SMD:D_SOD-323_HandSoldering
- finding `c1a0ccb48a` (PCB-FOOT-001): ESP32:ESP32
- finding `89ac1483d7` (PCB-FOOT-001): Inductor_SMD:L_0805_2012Metric_Pad1.15x1.40mm_HandSolder
- finding `7540885425` (PCB-FOOT-001): Keystone_3000_1x12mm-CoinCell:Keystone_3000_1x12mm-CoinCell
- finding `cb3ee650c9` (PCB-FOOT-001): LED_SMD:LED_0805_2012Metric
- finding `5b539cd145` (PCB-FOOT-001): L_1008_1210:L_1008_1210
- finding `50e5da4f9a` (PCB-FOOT-001): Mounting_Holes:MountingHole_3.2mm_M3_ISO14580_Pad
- finding `76bc680f2a` (PCB-FOOT-001): Package_TO_SOT_SMD:SOT-23
- finding `f202954afd` (PCB-FOOT-001): Resistor_SMD:R_0603_1608Metric
- not checked `ddcc309f75`: Button_Switch_SMD:SW_SPST_PTS645: not approved yet
- not checked `cc20d25198`: Capacitor_SMD:C_0603_1608Metric: not approved yet
- not checked `c061a66c5a`: Capacitor_SMD:C_0805_2012Metric: not approved yet
- not checked `82782598bc`: Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical: not approved yet
- not checked `3b381cf631`: Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical: not approved yet
- not checked `bf20ca7ffb`: Diode_SMD:D_SMA: not approved yet
- not checked `dd89c476da`: Diode_SMD:D_SOD-323_HandSoldering: not approved yet
- not checked `c1a0ccb48a`: ESP32:ESP32: not approved yet
- not checked `89ac1483d7`: Inductor_SMD:L_0805_2012Metric_Pad1.15x1.40mm_HandSolder: not approved yet
- not checked `7540885425`: Keystone_3000_1x12mm-CoinCell:Keystone_3000_1x12mm-CoinCell: not approved yet
- not checked `cb3ee650c9`: LED_SMD:LED_0805_2012Metric: not approved yet
- not checked `5b539cd145`: L_1008_1210:L_1008_1210: not approved yet
- not checked `50e5da4f9a`: Mounting_Holes:MountingHole_3.2mm_M3_ISO14580_Pad: not approved yet
- not checked `76bc680f2a`: Package_TO_SOT_SMD:SOT-23: not approved yet
- not checked `f202954afd`: Resistor_SMD:R_0603_1608Metric: not approved yet
- does not cover: Whether the approved list itself is right; approve each entry against the datasheet

### PCB-PADNET-001: FAILED

ulx3s: 11 pads without a net (fine only if the pin is NC)

- finding `bc0238a3d3` (PCB-PADNET-001): ?.W10
- finding `0610d75af0` (PCB-PADNET-001): ?.W11
- finding `6747dcdbb3` (PCB-PADNET-001): ?.X
- finding `6747dcdbb3` (PCB-PADNET-001): ?.X
- finding `6747dcdbb3` (PCB-PADNET-001): ?.X
- finding `6747dcdbb3` (PCB-PADNET-001): ?.X
- finding `6747dcdbb3` (PCB-PADNET-001): ?.X
- finding `6747dcdbb3` (PCB-PADNET-001): ?.X
- finding `6747dcdbb3` (PCB-PADNET-001): ?.X
- finding `6747dcdbb3` (PCB-PADNET-001): ?.X
- finding `5b4794f06e` (PCB-PADNET-001): ?.40
- does not cover: Whether the pin was meant to be NC (each one must be waived with the reason)

### PCB-WIDTH-001: NOT_VERIFIABLE

partial coverage: 2/6 routed power nets verified, 4 not checkable

- not checked `8f484a92ac`: +1V1: tracks down to 0.127 mm (thin tracks reach ?.1, ?.H10, ?.H11, ?.H12, ?.H13, ?.H8, ?.H9, ?.J13 and 25 more); declare the net's current in params.net_currents to check them against IPC-2221
- not checked `b3181136f4`: +2V5: tracks down to 0.127 mm (thin tracks reach ?.1, ?.F15, ?.F6, ?.P15, ?.P6, ?.V10, ?.V11, ?.V17 and 1 more); declare the net's current in params.net_currents to check them against IPC-2221
- not checked `f07cd0394b`: +3V3: tracks down to 0.127 mm (thin tracks reach ?.1, ?.49, ?.8, ?.F11, ?.F12, ?.H14, ?.H15, ?.J15 and 12 more); declare the net's current in params.net_currents to check them against IPC-2221
- not checked `21f43d94bf`: GND: tracks down to 0.127 mm (thin tracks reach ?.0, ?.1, ?.10, ?.11, ?.13, ?.14, ?.15, ?.16 and 99 more); declare the net's current in params.net_currents to check them against IPC-2221
- does not cover: Which branch of a net carries the declared current (every non-stub thin chain is judged against the whole net current); planes and zones; via current; power nets with unusual names (power_net_patterns); IPC-2221 is conservative for short tracks

### PCB-PINS-001: NOT_VERIFIABLE

ulx3s: no critical pins listed in verification/pcb/pins.yaml

- finding `missing-input` (PCB-PINS-001): copy the critical pins of each IC/connector from its datasheet into pins.yaml
- does not cover: Pins not listed; transcription errors in pins.yaml

### PCB-HOLE-001: NOT_VERIFIABLE

ulx3s: no expected mounting holes (params.mounting_holes)

- finding `missing-input` (PCB-HOLE-001): set params.mounting_holes from the enclosure drawing
- does not cover: Whether the expected values match the enclosure (the board interface lets a mechanical tool check that)

### CIR-POL-001: NOT_VERIFIABLE

ulx3s: no schematic netlist

- does not cover: Parts on nets of unknown voltage (listed as unchecked in the coverage); footprint pin 1 vs symbol (MOD-FOOT-001, HUM-POL-001)

### CIR-REG-001: NOT_VERIFIABLE

ulx3s: no schematic netlist

- does not cover: Adjustable regulators and part values the patterns do not recognise; thermal dissipation

### CIR-LED-001: NOT_VERIFIABLE

ulx3s: no schematic netlist

- does not cover: LEDs driven by constant-current drivers or through more than one resistor (listed as unchecked)

### CIR-BJT-001: NOT_VERIFIABLE

ulx3s: no schematic netlist

- does not cover: PNP and MOSFET drive; saturation margin vs collector load

### CIR-FLOAT-001: NOT_VERIFIABLE

ulx3s: no schematic netlist

- does not cover: Pins tied to the wrong level (MOD-STRAP-001)

### KH-*: FAILED

ulx3s: kicad-happy PM-001: 50 findings

- finding `pcb:PM-001:bat1` (KH-PM-001): Courtyard overlap between BAT1 and C22 (2.39mm²) [BAT1, C22] (deterministic)
- finding `pcb:PM-001:bat1#1` (KH-PM-001): Courtyard overlap between BAT1 and Y2 (12.124mm²) [BAT1, Y2] (deterministic)
- finding `pcb:PM-001:c10` (KH-PM-001): Courtyard overlap between C10 and RA2 (0.562mm²) [C10, RA2] (deterministic)
- finding `pcb:PM-001:c14` (KH-PM-001): Courtyard overlap between C14 and R5 (0.562mm²) [C14, R5] (deterministic)
- finding `pcb:PM-001:c17` (KH-PM-001): Courtyard overlap between C17 and C27 (0.221mm²) [C17, C27] (deterministic)
- finding `pcb:PM-001:c17#1` (KH-PM-001): Courtyard overlap between C17 and C28 (0.221mm²) [C17, C28] (deterministic)
- finding `pcb:PM-001:c2` (KH-PM-001): Courtyard overlap between C2 and C22 (0.233mm²) [C2, C22] (deterministic)
- finding `pcb:PM-001:c2#1` (KH-PM-001): Courtyard overlap between C2 and RA1 (0.562mm²) [C2, RA1] (deterministic)
- finding `pcb:PM-001:c34` (KH-PM-001): Courtyard overlap between C34 and R31 (0.164mm²) [C34, R31] (deterministic)
- finding `pcb:PM-001:c39` (KH-PM-001): Courtyard overlap between C39 and C40 (0.186mm²) [C39, C40] (deterministic)
- finding `pcb:PM-001:c40` (KH-PM-001): Courtyard overlap between C41 and C40 (0.186mm²) [C40, C41] (deterministic)
- finding `pcb:PM-001:c41` (KH-PM-001): Courtyard overlap between C41 and C42 (0.186mm²) [C41, C42] (deterministic)
- finding `pcb:PM-001:c42` (KH-PM-001): Courtyard overlap between C43 and C42 (0.186mm²) [C42, C43] (deterministic)
- finding `pcb:PM-001:c44` (KH-PM-001): Courtyard overlap between C45 and C44 (0.186mm²) [C44, C45] (deterministic)
- finding `pcb:PM-001:c45` (KH-PM-001): Courtyard overlap between C45 and R55 (0.186mm²) [C45, R55] (deterministic)
- does not cover: See kicad-happy's own documentation. error gates as FAIL, warning as WARN, info goes to the reviewer only

### FAB-RULES-001: NOT_VERIFIABLE

ulx3s: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-RULES-001): choose the target fab: params.fab.profile
- does not cover: Rule conditions are not evaluated (a custom rule is compared by its value only); the fab profile values themselves (check its source)

### FAB-DFM-001: NOT_VERIFIABLE

ulx3s: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-DFM-001): choose the target fab: params.fab.profile
- does not cover: Copper-to-copper spacing (FAB-RULES-001 + DRC); arcs approximated by 16 segments; non-rectangular custom pads approximated by their bounding box; silkscreen and solder mask

### ISO-SEP-001: NOT_VERIFIABLE

ulx3s: no isolation barriers declared (params.isolation.barriers)

- finding `missing-input` (ISO-SEP-001): declare each barrier with its required distance and source, or exclude the requirement with a reason (e.g. no hazardous voltage on the board)
- does not cover: Component bodies and leads above the board, relay/transformer internals, distance through the insulation between layers, creepage around slots (a shortfall on a board with cutouts is an unchecked item, not a FAIL), pollution degree and material group (they are in the required value the project declares). kicad-verify ships no normative distances

### FAB-GERBER-001: NOT_RUN

verifier runs only in full mode

- does not cover: Paste and silkscreen (optional); Gerbers without X2 attributes

### FAB-STALE-001: NOT_RUN

verifier runs only in full mode

- does not cover: Legend (silkscreen) layers; aperture sizes (a pad resized in place, a mask expansion change); mask openings over non-plated holes (KiCad versions plot them differently); drill marks and other function-less apertures

### FAB-DRILL-001: FAILED

ulx3s: 2 PCB/.drl drill mismatches in 2 drill sets (slots not compared)

- finding `be57cba8bc` (FAB-DRILL-001): [gerbers] Ø0.4 mm: 9 on the PCB vs 10 in the .drl files
- finding `2a2d5f3eb2` (FAB-DRILL-001): [ulx3s] Ø0.4 mm: 9 on the PCB vs 10 in the .drl files
- does not cover: Slots; plated/non-plated mix-ups; Excellon without a decimal point (diameters only, positions listed as unchecked)

### FAB-BOM-001: FAILED

ulx3s: 51 BOM/PCB mismatches, 0 warnings; ulx3s_bom_3.0.3_gore.csv checked, also found ulx3s_bom_3.0.3_dolje.csv (params.fab chooses one)

- finding `eac7936192` (FAB-BOM-001): AUDIO1: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `9086ce9d6b` (FAB-BOM-001): B0: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `a6c5e495d9` (FAB-BOM-001): B1: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `f90a03ee80` (FAB-BOM-001): B2: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `518b5186b6` (FAB-BOM-001): B3: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `ae09d3cf54` (FAB-BOM-001): B4: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `cd5e7c791e` (FAB-BOM-001): B5: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `ffa9065e7c` (FAB-BOM-001): B6: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `d0b9fe87de` (FAB-BOM-001): C36: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `ecb1ba394e` (FAB-BOM-001): C37: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `7d949ceb82` (FAB-BOM-001): C38: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `a526726e6b` (FAB-BOM-001): C39: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `a4fb5c023b` (FAB-BOM-001): C40: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `7fea756889` (FAB-BOM-001): C41: in the BOM but not assembled on the PCB (or excluded from BOM)
- finding `0a2425152d` (FAB-BOM-001): C42: in the BOM but not assembled on the PCB (or excluded from BOM)
- does not cover: Whether the supplier code is the right part (value, voltage, tolerance); stock

### FAB-CPL-001: NOT_VERIFIABLE

ulx3s: no CPL

- finding `missing-input` (FAB-CPL-001): export the placement file (or set params.fab.cpl)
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
| Design | `74417d31d5df53a3` (2 files) |
| Artifacts | `sha256:16a93e2e3fac1aee` (2 design, 26 fabrication, 0 datasheets, 5 config) |
| Policy | `sha256:e2d8012126b6e81b`: 39 requirements, 0 waivers, 1 excluded, fab profile none |
| Design intent | `sha256:c78f7198013b0a2e`: 0 fields declared, 7 missing (Purpose of the board, Supply input (voltage range, source, max current), Loads and their currents (motors, relays, LEDs, radios), External connectors and what plugs into them, Environment (temperature, humidity, mains, battery, enclosure), Target fab/assembly house and process, Decisions that look wrong but are intentional) |
| kicad-verify | 0.6.0 `sha256:fa4d2d3d6f885e72` git 275ba834c6be |
| kicad-cli | None |
| kicad-happy | v2.3.1 06840467ad0f |
| Python / platform | 3.11.14 / Linux-4.19.0-gvisor-x86_64-with-glibc2.41 |

Policy components: requirements `77eec4bb`, params `466d601f`, gates `df3ae10b`, waivers `4f53cda1`, excluded `1c49f244`, fab_profile `74234e98`, verifier_registry `bf9c7218`, reviewer_prompt `6df56f89`, pins `44136fa3`

## Evidence

Files read by the verifiers, with their SHA-256 at verification time:

- `old/plot/koncar/ulx3s_bom_3.0.3_gore.csv` `76fa7835a05d41e2`
- `plot/gerbers/ulx3s-NPTH.drl` `97f38206f8fd9755`
- `plot/gerbers/ulx3s-PTH.drl` `f0fdb7577bda48a4`
- `ulx3s.kicad_pcb` `1172f7b0fc262422`
- `verification/pcb/design_intent.md` `0f3f03a07841b5e4`

A VERIFIED requirement means its verifiers found no defect within their coverage, not that the board is correct. Each requirement's limits are listed above and in docs/COVERAGE.md.
