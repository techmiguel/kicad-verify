# Verification report: apfaudio

Design `7c0c8ac2c68537d1` · mode `fast` · 2026-12-19T21:13:43+00:00 · kicad-verify 0.6.0 · unavailable

## Gates

| Gate | Result | Blockers | Blocks on |
|---|---|---|---|
| dev | BLOCKED | 1 | FAILED (+ error-severity FAILED) |
| fab | BLOCKED | 18 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |
| release | BLOCKED | 29 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |

### What blocks `dev`

| Requirement | Status | Reason | Action |
|---|---|---|---|
| PCB-PINMAP-001 | FAILED | eurorack-pmod-pcb: 1 symbol-pin/footprint-pad mismatch | fix the findings, or waive each one in waivers.yaml with a reason |

## Summary

39 applicable requirements: ✅ VERIFIED 8, ❌ FAILED 2, ❔ NOT_VERIFIABLE 13, ⏸️ NOT_RUN 16. Verified 20.5%. 1 excluded, 0 waived deviations. Scope items checked: 1474/1564.

| Method | VERIFIED | FAILED | NOT_VERIFIABLE | NOT_RUN |
|---|---|---|---|---|
| auto | 8 | 2 | 13 | 6 |
| model | 0 | 0 | 0 | 6 |
| human | 0 | 0 | 0 | 4 |

## Traceability matrix

| Requirement | Status | Source | Method | Verified by | Gate | Coverage | Reason |
|---|---|---|---|---|---|---|---|
| **PCB-ERC-001** ERC has no errors; warnings fixed or waived one by one | ⏸️ NOT_RUN | tool: KiCad electrical rules check (kicad-cli sch erc --severity-all) | auto | PCB-ERC-001 | fab | - | verifier runs only in full mode |
| **PCB-DRC-001** DRC has no errors against the board design rules | ⏸️ NOT_RUN | tool: KiCad design rules check (kicad-cli pcb drc --severity-all --refill-zones) | auto | PCB-DRC-001 | fab | - | verifier runs only in full mode |
| **PCB-HYGIENE-001** Symbols and footprints match their installed libraries and wires end on the grid (advisory) | ⏸️ NOT_RUN | tool: KiCad ERC/DRC library and grid checks; they depend on the library tables of the machine that runs them, not on the design that is built | auto | PCB-HYGIENE-001 | none | - | verifier runs only in full mode |
| **PCB-CONN-001** Every schematic connection is routed | ⏸️ NOT_RUN | tool: KiCad DRC unconnected items | auto | PCB-CONN-001 | fab | - | verifier runs only in full mode |
| **PCB-PARITY-001** Schematic and PCB have the same parts, values, footprints and net per pin | ✅ VERIFIED | best_practice: Board built from the reviewed schematic (KiCad 'Update PCB from Schematic' parity) | auto | PCB-PARITY-001 | dev | 151/151 schematic components | eurorack-pmod-pcb: 0 schematic/PCB differences |
| **PCB-PINMAP-001** Every symbol pin has a pad in its footprint and no electrical pad is left without a pin | ❌ FAILED | lesson_learned: Footprint pad renumbered: symbol pin silently without a pad (seeded bank, pinmap_pad_renumbered) | auto | PCB-PINMAP-001 | dev | 568/568 symbol pins | eurorack-pmod-pcb: 1 symbol-pin/footprint-pad mismatch |
| **PCB-FOOT-001** Only approved footprints (each checked against its datasheet) | ❔ NOT_VERIFIABLE | best_practice: Footprint approval list, verification/pcb/approved_footprints.txt | auto | PCB-FOOT-001 | fab | 0/29 footprints | eurorack-pmod-pcb: no approved-footprint list; 29 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet) |
| **PCB-MODEL-001** Every footprint has a 3D model (needed for the enclosure fit check) | ❌ FAILED | best_practice: Mechanical fit is checked on the board STEP; parts without a model are invisible to it | auto | PCB-MODEL-001 | release | 155/155 footprints | eurorack-pmod-pcb: 9 footprints without a 3D model (missing from the board STEP, so enclosure fit cannot be checked for them) |
| **PCB-PADNET-001** No electrical pad without a net unless the pin is NC (each NC pad waived with its reason) | ✅ VERIFIED | best_practice: Unintended open pads are a common assembly-review finding | auto | PCB-PADNET-001 | fab | 596/596 electrical pads | eurorack-pmod-pcb: 0 pads without a net (fine only if the pin is NC) |
| **PCB-WIDTH-001** Power tracks are wide enough for their current (IPC-2221) or the project's min_power_width_mm | ❔ NOT_VERIFIABLE | standard: IPC-2221 conductor sizing (I = k dT^0.44 A^0.725), currents from params.net_currents | auto | PCB-WIDTH-001 | fab | 1/4 routed power nets | partial coverage: 1/4 routed power nets verified, 3 not checkable |
| **PCB-PINS-001** Critical pins match verification/pcb/pins.yaml (copied from the datasheets) | ❔ NOT_VERIFIABLE | datasheet: Pin tables transcribed into verification/pcb/pins.yaml | auto | PCB-PINS-001 | fab | - | eurorack-pmod-pcb: no critical pins listed in verification/pcb/pins.yaml |
| **PCB-HOLE-001** Mounting holes at the expected position and diameter | ❔ NOT_VERIFIABLE | customer: Enclosure / mechanical drawing (params.mounting_holes) | auto | PCB-HOLE-001 | fab | - | eurorack-pmod-pcb: no expected mounting holes (params.mounting_holes) |
| **PCB-KEEPOUT-001** No track, via or pad of another net inside the mounting-hole keep-out | ✅ VERIFIED | lesson_learned: Screw washer shorting copper near a mounting hole (seeded bank, track_in_MH1_keepout) | auto | PCB-KEEPOUT-001 | fab | 2/2 mounting holes | eurorack-pmod-pcb: 0 items inside the mounting-hole keep-out (washer/screw head) |
| **CIR-POL-001** LEDs, diodes, clamps and polarized capacitors are not reversed | ❔ NOT_VERIFIABLE | lesson_learned: Reversed LED and flyback diode pass ERC and DRC (seeded bank) | auto | CIR-POL-001 | dev | 0/27 polarized parts | partial coverage: 0/27 polarized parts verified, 27 not checkable |
| **CIR-REG-001** Fixed regulators output the voltage of the rail they drive, with enough input headroom | ✅ VERIFIED | datasheet: Regulator output voltage and dropout (from the part value and min_dropout_v) | auto | CIR-REG-001 | dev | 0/0 fixed regulators recognised | eurorack-pmod-pcb: 0 fixed-regulator output/input mismatches (0 regulators recognised) |
| **CIR-LED-001** LED current within led_min_ma..led_max_ma | ❔ NOT_VERIFIABLE | datasheet: LED absolute maximum forward current (project limits led_min_ma/led_max_ma) | auto | CIR-LED-001 | fab | 0/24 LEDs | partial coverage: 0/24 LEDs verified, 24 not checkable |
| **CIR-BJT-001** Bipolar transistors have a base resistor and base current within gpio_max_ma | ✅ VERIFIED | datasheet: MCU GPIO source current limit (project limit gpio_max_ma) | auto | CIR-BJT-001 | fab | 0/0 NPN transistors | eurorack-pmod-pcb: 0 transistor base-drive problems |
| **CIR-FLOAT-001** Enable/reset/boot pins are not floating | ✅ VERIFIED | best_practice: Floating control inputs cause random resets and start-up failures | auto | CIR-FLOAT-001 | fab | 1/1 enable/reset/boot pins | eurorack-pmod-pcb: 0 enable/reset pins floating |
| **KH-*** kicad-happy detectors: no error-level finding | ✅ VERIFIED | tool: kicad-happy v2.3.1 detectors (MIT), pinned | auto | KH-* | fab | - | eurorack-pmod-pcb: kicad-happy DFM-001: 1 finding (warnings accepted by the requirement's criterion); eurorack-pmod-pcb: kicad-happy DFM-002: 1 finding (warnings accepted by the requirement's criterion); eurorack-pmod-pc |
| **FAB-RULES-001** Board design rules are at least as strict as the target fab's capabilities, so a clean DRC means manufacturable spacing | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-RULES-001 | fab | - | eurorack-pmod-pcb: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **FAB-DFM-001** Measured board geometry (tracks, vias, holes, annular rings, edge distance, size, layers, thickness) within the target fab's capabilities | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-DFM-001 | fab | - | eurorack-pmod-pcb: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **ISO-SEP-001** Copper on each side of every declared isolation barrier (mains to low voltage, between mains conductors...) is at least the required distance apart on every layer | ❔ NOT_VERIFIABLE | regulatory: Each barrier in params.isolation.barriers cites the standard and table its distance comes from | auto | ISO-SEP-001 | fab | - | eurorack-pmod-pcb: no isolation barriers declared (params.isolation.barriers) |
| **FAB-GERBER-001** Gerber set has every mandatory layer | ⏸️ NOT_RUN | fab_capability: Fab order requirements: copper, mask and outline layers (Gerber X2) | auto | FAB-GERBER-001 | fab | - | verifier runs only in full mode |
| **FAB-STALE-001** Gerbers match the current PCB | ⏸️ NOT_RUN | lesson_learned: Gerbers exported before a track moved (seeded bank, gerbers_stale) | auto | FAB-STALE-001 | fab | - | verifier runs only in full mode |
| **FAB-DRILL-001** Drill diameters, counts and positions in the .drl files match the PCB | ❔ NOT_VERIFIABLE | lesson_learned: Drill diameter changed after export on a real board revision | auto | FAB-DRILL-001 | fab | - | eurorack-pmod-pcb: no drill files |
| **FAB-BOM-001** BOM lists exactly the assembled parts, with matching footprints and supplier codes | ❔ NOT_VERIFIABLE | fab_capability: Assembly order: BOM per reference with supplier part numbers | auto | FAB-BOM-001 | fab | - | eurorack-pmod-pcb: no BOM |
| **FAB-CPL-001** CPL lists every assembled part at its pad centre, on the right side | ❔ NOT_VERIFIABLE | lesson_learned: CPL at the body centre instead of the pad centre (parts offset 3.8 mm and 1.4 mm on a real board) | auto | FAB-CPL-001 | fab | - | eurorack-pmod-pcb: no CPL |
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

### PCB-PINMAP-001: FAILED

eurorack-pmod-pcb: 1 symbol-pin/footprint-pad mismatch

- finding `59e905c4c9` (PCB-PINMAP-001): U5: footprint pads 6 have no symbol pin (wrong footprint or pin numbering?)
- does not cover: A pin number that exists in both but means something else (MOD-PINOUT-001)

### PCB-FOOT-001: NOT_VERIFIABLE

eurorack-pmod-pcb: no approved-footprint list; 29 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet)

- finding `33179aad6f` (PCB-FOOT-001): AudioJacksFixed:pj324m
- finding `91ab2cdc51` (PCB-FOOT-001): Capacitor_SMD:C_0402_1005Metric
- finding `cc20d25198` (PCB-FOOT-001): Capacitor_SMD:C_0603_1608Metric
- finding `c061a66c5a` (PCB-FOOT-001): Capacitor_SMD:C_0805_2012Metric
- finding `6fab6ef178` (PCB-FOOT-001): Capacitor_SMD:C_1206_3216Metric
- finding `debcc63b01` (PCB-FOOT-001): Connector_PinHeader_2.54mm:PinHeader_2x05_P2.54mm_Horizontal
- finding `90049d7e2d` (PCB-FOOT-001): Connector_PinHeader_2.54mm:PinHeader_2x06_P2.54mm_Horizontal
- finding `8f07935cf8` (PCB-FOOT-001): Diode_SMD:D_SOD-123F
- finding `502f483e8e` (PCB-FOOT-001): Fuse:Fuse_0805_2012Metric
- finding `f1e7b84048` (PCB-FOOT-001): Inductor_SMD:L_0603_1608Metric
- finding `85b7e023db` (PCB-FOOT-001): LED_SMD:LED_0402_1005Metric
- finding `41f6666a67` (PCB-FOOT-001): LLP1006-2M:VISHAY-LLP1006-2M
- finding `b110767706` (PCB-FOOT-001): MountingHole:MountingHole_2.2mm_M2_Pad_Via
- finding `e9ee57f903` (PCB-FOOT-001): Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm
- finding `ab1cc4faa3` (PCB-FOOT-001): Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.7x3.7mm_ThermalVias
- not checked `33179aad6f`: AudioJacksFixed:pj324m: not approved yet
- not checked `91ab2cdc51`: Capacitor_SMD:C_0402_1005Metric: not approved yet
- not checked `cc20d25198`: Capacitor_SMD:C_0603_1608Metric: not approved yet
- not checked `c061a66c5a`: Capacitor_SMD:C_0805_2012Metric: not approved yet
- not checked `6fab6ef178`: Capacitor_SMD:C_1206_3216Metric: not approved yet
- not checked `debcc63b01`: Connector_PinHeader_2.54mm:PinHeader_2x05_P2.54mm_Horizontal: not approved yet
- not checked `90049d7e2d`: Connector_PinHeader_2.54mm:PinHeader_2x06_P2.54mm_Horizontal: not approved yet
- not checked `8f07935cf8`: Diode_SMD:D_SOD-123F: not approved yet
- not checked `502f483e8e`: Fuse:Fuse_0805_2012Metric: not approved yet
- not checked `f1e7b84048`: Inductor_SMD:L_0603_1608Metric: not approved yet
- not checked `85b7e023db`: LED_SMD:LED_0402_1005Metric: not approved yet
- not checked `41f6666a67`: LLP1006-2M:VISHAY-LLP1006-2M: not approved yet
- not checked `b110767706`: MountingHole:MountingHole_2.2mm_M2_Pad_Via: not approved yet
- not checked `e9ee57f903`: Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm: not approved yet
- not checked `ab1cc4faa3`: Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.7x3.7mm_ThermalVias: not approved yet
- does not cover: Whether the approved list itself is right; approve each entry against the datasheet

### PCB-MODEL-001: FAILED

eurorack-pmod-pcb: 9 footprints without a 3D model (missing from the board STEP, so enclosure fit cannot be checked for them)

- finding `01b497c860` (PCB-MODEL-001): D33 (LLP1006-2M:VISHAY-LLP1006-2M)
- finding `344ba63043` (PCB-MODEL-001): D27 (LLP1006-2M:VISHAY-LLP1006-2M)
- finding `8757208d16` (PCB-MODEL-001): D34 (LLP1006-2M:VISHAY-LLP1006-2M)
- finding `4d3b2e840c` (PCB-MODEL-001): D30 (LLP1006-2M:VISHAY-LLP1006-2M)
- finding `72ab9019e3` (PCB-MODEL-001): D29 (LLP1006-2M:VISHAY-LLP1006-2M)
- finding `521bb81c7e` (PCB-MODEL-001): D28 (LLP1006-2M:VISHAY-LLP1006-2M)
- finding `63a2b77712` (PCB-MODEL-001): J3 (ffc-ctxj:FFC_0.5-14P_CTXJ-H2.0_1)
- finding `8270591765` (PCB-MODEL-001): D31 (LLP1006-2M:VISHAY-LLP1006-2M)
- finding `ef1294f97a` (PCB-MODEL-001): D32 (LLP1006-2M:VISHAY-LLP1006-2M)
- does not cover: A model of the wrong part or wrongly oriented

### PCB-WIDTH-001: NOT_VERIFIABLE

partial coverage: 1/4 routed power nets verified, 3 not checkable

- not checked `8b2d6b205f`: +3.3VA: tracks down to 0.1524 mm (thin tracks reach R43.2, RN7.8); declare the net's current in params.net_currents to check them against IPC-2221
- not checked `21f43d94bf`: GND: tracks down to 0.152 mm (thin tracks reach C10.2, C12.2, C14.2, D27.1, D28.1, D29.1, D30.1, D31.1 and 25 more); declare the net's current in params.net_currents to check them against IPC-2221
- not checked `bc292e1065`: VDD: tracks down to 0.152 mm (thin tracks reach C29.1, C3.1, R11.2, R29.2, R3.2, R5.2, R8.2, RN9.1 and 7 more); declare the net's current in params.net_currents to check them against IPC-2221
- does not cover: Which branch of a net carries the declared current (every non-stub thin chain is judged against the whole net current); planes and zones; via current; power nets with unusual names (power_net_patterns); IPC-2221 is conservative for short tracks

### PCB-PINS-001: NOT_VERIFIABLE

eurorack-pmod-pcb: no critical pins listed in verification/pcb/pins.yaml

- finding `missing-input` (PCB-PINS-001): copy the critical pins of each IC/connector from its datasheet into pins.yaml
- does not cover: Pins not listed; transcription errors in pins.yaml

### PCB-HOLE-001: NOT_VERIFIABLE

eurorack-pmod-pcb: no expected mounting holes (params.mounting_holes)

- finding `missing-input` (PCB-HOLE-001): set params.mounting_holes from the enclosure drawing
- does not cover: Whether the expected values match the enclosure (the board interface lets a mechanical tool check that)

### CIR-POL-001: NOT_VERIFIABLE

partial coverage: 0/27 polarized parts verified, 27 not checkable

- not checked `5dd480f0ef`: D27 (VBUS05L1): pins not named A/K
- not checked `ac1c540670`: D29 (VBUS05L1): pins not named A/K
- not checked `feb57cb764`: D28 (VBUS05L1): pins not named A/K
- not checked `8b6dce32a8`: D30 (VBUS05L1): pins not named A/K
- not checked `b78992c2de`: D31 (VBUS05L1): pins not named A/K
- not checked `2df59668da`: D33 (VBUS05L1): pins not named A/K
- not checked `939382959a`: D32 (VBUS05L1): pins not named A/K
- not checked `43a8e6e4d6`: D34 (VBUS05L1): pins not named A/K
- not checked `84809dd1f8`: C28 (22.0uF): voltage of VDD / GND unknown
- not checked `c3e8f9c1a5`: D3 (LED 0402 GREEN): voltage of Net-(D3-A) / Net-(D3-K) unknown (name the rail or set net_voltages)
- not checked `bb8ed12347`: D4 (LED 0402 RED): voltage of Net-(D4-A) / Net-(D4-K) unknown (name the rail or set net_voltages)
- not checked `158f49f54f`: D5 (LED 0402 GREEN): voltage of Net-(D5-A) / Net-(D5-K) unknown (name the rail or set net_voltages)
- not checked `2deb52b047`: D6 (LED 0402 RED): voltage of Net-(D6-A) / Net-(D6-K) unknown (name the rail or set net_voltages)
- not checked `6c49e9ef8c`: D7 (LED 0402 GREEN): voltage of Net-(D7-A) / Net-(D7-K) unknown (name the rail or set net_voltages)
- not checked `7a62d5e3f9`: D8 (LED 0402 RED): voltage of Net-(D8-A) / Net-(D8-K) unknown (name the rail or set net_voltages)
- does not cover: Parts on nets of unknown voltage (listed as unchecked in the coverage); footprint pin 1 vs symbol (MOD-FOOT-001, HUM-POL-001)

### CIR-LED-001: NOT_VERIFIABLE

partial coverage: 0/24 LEDs verified, 24 not checkable

- not checked `14f3290164`: D27: pins not named A/K
- not checked `0ccfb8117c`: D29: pins not named A/K
- not checked `e08a3f65bc`: D28: pins not named A/K
- not checked `5e40006bc6`: D30: pins not named A/K
- not checked `bdfc44296b`: D31: pins not named A/K
- not checked `553a5d47f4`: D33: pins not named A/K
- not checked `c2a6659fbf`: D32: pins not named A/K
- not checked `3128c9cd48`: D34: pins not named A/K
- not checked `c38fd7973a`: D3: current not computable (drive level or resistor value unknown)
- not checked `91f0062a22`: D4: current not computable (drive level or resistor value unknown)
- not checked `3c3f6926cf`: D5: current not computable (drive level or resistor value unknown)
- not checked `5324586d5f`: D6: current not computable (drive level or resistor value unknown)
- not checked `061f67db77`: D7: current not computable (drive level or resistor value unknown)
- not checked `70f0406821`: D8: current not computable (drive level or resistor value unknown)
- not checked `7c0537489b`: D9: current not computable (drive level or resistor value unknown)
- does not cover: LEDs driven by constant-current drivers or through more than one resistor (listed as unchecked)

### FAB-RULES-001: NOT_VERIFIABLE

eurorack-pmod-pcb: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-RULES-001): choose the target fab: params.fab.profile
- does not cover: Rule conditions are not evaluated (a custom rule is compared by its value only); the fab profile values themselves (check its source)

### FAB-DFM-001: NOT_VERIFIABLE

eurorack-pmod-pcb: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-DFM-001): choose the target fab: params.fab.profile
- does not cover: Copper-to-copper spacing (FAB-RULES-001 + DRC); arcs approximated by 16 segments; non-rectangular custom pads approximated by their bounding box; silkscreen and solder mask

### ISO-SEP-001: NOT_VERIFIABLE

eurorack-pmod-pcb: no isolation barriers declared (params.isolation.barriers)

- finding `missing-input` (ISO-SEP-001): declare each barrier with its required distance and source, or exclude the requirement with a reason (e.g. no hazardous voltage on the board)
- does not cover: Component bodies and leads above the board, relay/transformer internals, distance through the insulation between layers, creepage around slots (a shortfall on a board with cutouts is an unchecked item, not a FAIL), pollution degree and material group (they are in the required value the project declares). kicad-verify ships no normative distances

### FAB-GERBER-001: NOT_RUN

verifier runs only in full mode

- does not cover: Paste and silkscreen (optional); Gerbers without X2 attributes

### FAB-STALE-001: NOT_RUN

verifier runs only in full mode

- does not cover: Legend (silkscreen) layers; aperture sizes (a pad resized in place, a mask expansion change); mask openings over non-plated holes (KiCad versions plot them differently); drill marks and other function-less apertures

### FAB-DRILL-001: NOT_VERIFIABLE

eurorack-pmod-pcb: no drill files

- finding `missing-input` (FAB-DRILL-001): export the drill files
- does not cover: Slots; plated/non-plated mix-ups; Excellon without a decimal point (diameters only, positions listed as unchecked)

### FAB-BOM-001: NOT_VERIFIABLE

eurorack-pmod-pcb: no BOM

- finding `missing-input` (FAB-BOM-001): export the BOM (or set params.fab.bom)
- does not cover: Whether the supplier code is the right part (value, voltage, tolerance); stock

### FAB-CPL-001: NOT_VERIFIABLE

eurorack-pmod-pcb: no CPL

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
| Design | `7c0c8ac2c68537d1` (8 files) |
| Artifacts | `sha256:d041bceac241de36` (8 design, 0 fabrication, 0 datasheets, 5 config) |
| Policy | `sha256:e2d8012126b6e81b`: 39 requirements, 0 waivers, 1 excluded, fab profile none |
| Design intent | `sha256:b797c430afcc9908`: 0 fields declared, 7 missing (Purpose of the board, Supply input (voltage range, source, max current), Loads and their currents (motors, relays, LEDs, radios), External connectors and what plugs into them, Environment (temperature, humidity, mains, battery, enclosure), Target fab/assembly house and process, Decisions that look wrong but are intentional) |
| kicad-verify | 0.6.0 `sha256:fa4d2d3d6f885e72` git 275ba834c6be |
| kicad-cli | None |
| kicad-happy | v2.3.1 06840467ad0f |
| Python / platform | 3.11.14 / Linux-4.19.0-gvisor-x86_64-with-glibc2.41 |

Policy components: requirements `77eec4bb`, params `466d601f`, gates `df3ae10b`, waivers `4f53cda1`, excluded `1c49f244`, fab_profile `74234e98`, verifier_registry `bf9c7218`, reviewer_prompt `6df56f89`, pins `44136fa3`

## Evidence

Files read by the verifiers, with their SHA-256 at verification time:

- `eurorack-pmod-pcb.kicad_pcb` `05ea68bc27b8fc58`
- `eurorack-pmod-pcb.kicad_sch` `bab85484cdab531a`
- `verification/pcb/design_intent.md` `0f3f03a07841b5e4`

A VERIFIED requirement means its verifiers found no defect within their coverage, not that the board is correct. Each requirement's limits are listed above and in docs/COVERAGE.md.
