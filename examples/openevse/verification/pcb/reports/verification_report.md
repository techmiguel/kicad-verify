# Verification report: openevse

Design `81a2c6d2d9f7ecea` · mode `fast` · 2026-12-19T21:14:28+00:00 · kicad-verify 0.6.0 · unavailable

## Gates

| Gate | Result | Blockers | Blocks on |
|---|---|---|---|
| dev | BLOCKED | 1 | FAILED (+ error-severity FAILED) |
| fab | BLOCKED | 17 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |
| release | BLOCKED | 28 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |

### What blocks `dev`

| Requirement | Status | Reason | Action |
|---|---|---|---|
| PCB-PARITY-001 | FAILED | v6_6layer: 121 schematic/PCB differences | fix the findings, or waive each one in waivers.yaml with a reason |

## Summary

39 applicable requirements: ✅ VERIFIED 9, ❌ FAILED 3, ❔ NOT_VERIFIABLE 11, ⏸️ NOT_RUN 16. Verified 23.1%. 1 excluded, 0 waived deviations. Scope items checked: 1052/1107.

| Method | VERIFIED | FAILED | NOT_VERIFIABLE | NOT_RUN |
|---|---|---|---|---|
| auto | 9 | 3 | 11 | 6 |
| model | 0 | 0 | 0 | 6 |
| human | 0 | 0 | 0 | 4 |

## Traceability matrix

| Requirement | Status | Source | Method | Verified by | Gate | Coverage | Reason |
|---|---|---|---|---|---|---|---|
| **PCB-ERC-001** ERC has no errors; warnings fixed or waived one by one | ⏸️ NOT_RUN | tool: KiCad electrical rules check (kicad-cli sch erc --severity-all) | auto | PCB-ERC-001 | fab | - | verifier runs only in full mode |
| **PCB-DRC-001** DRC has no errors against the board design rules | ⏸️ NOT_RUN | tool: KiCad design rules check (kicad-cli pcb drc --severity-all --refill-zones) | auto | PCB-DRC-001 | fab | - | verifier runs only in full mode |
| **PCB-HYGIENE-001** Symbols and footprints match their installed libraries and wires end on the grid (advisory) | ⏸️ NOT_RUN | tool: KiCad ERC/DRC library and grid checks; they depend on the library tables of the machine that runs them, not on the design that is built | auto | PCB-HYGIENE-001 | none | - | verifier runs only in full mode |
| **PCB-CONN-001** Every schematic connection is routed | ⏸️ NOT_RUN | tool: KiCad DRC unconnected items | auto | PCB-CONN-001 | fab | - | verifier runs only in full mode |
| **PCB-PARITY-001** Schematic and PCB have the same parts, values, footprints and net per pin | ❌ FAILED | best_practice: Board built from the reviewed schematic (KiCad 'Update PCB from Schematic' parity) | auto | PCB-PARITY-001 | dev | 108/108 schematic components | v6_6layer: 121 schematic/PCB differences |
| **PCB-PINMAP-001** Every symbol pin has a pad in its footprint and no electrical pad is left without a pin | ✅ VERIFIED | lesson_learned: Footprint pad renumbered: symbol pin silently without a pad (seeded bank, pinmap_pad_renumbered) | auto | PCB-PINMAP-001 | dev | 304/304 symbol pins | v6_6layer: 0 symbol-pin/footprint-pad mismatches |
| **PCB-FOOT-001** Only approved footprints (each checked against its datasheet) | ❔ NOT_VERIFIABLE | best_practice: Footprint approval list, verification/pcb/approved_footprints.txt | auto | PCB-FOOT-001 | fab | 0/34 footprints | v6_6layer: no approved-footprint list; 34 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet) |
| **PCB-MODEL-001** Every footprint has a 3D model (needed for the enclosure fit check) | ❌ FAILED | best_practice: Mechanical fit is checked on the board STEP; parts without a model are invisible to it | auto | PCB-MODEL-001 | release | 111/111 footprints | v6_6layer: 109 footprints without a 3D model (missing from the board STEP, so enclosure fit cannot be checked for them) |
| **PCB-PADNET-001** No electrical pad without a net unless the pin is NC (each NC pad waived with its reason) | ❌ FAILED | best_practice: Unintended open pads are a common assembly-review finding | auto | PCB-PADNET-001 | fab | 304/304 electrical pads | v6_6layer: 8 pads without a net (fine only if the pin is NC) |
| **PCB-WIDTH-001** Power tracks are wide enough for their current (IPC-2221) or the project's min_power_width_mm | ✅ VERIFIED | standard: IPC-2221 conductor sizing (I = k dT^0.44 A^0.725), currents from params.net_currents | auto | PCB-WIDTH-001 | fab | 4/4 routed power nets | v6_6layer: 0 power tracks too narrow for its current or limit |
| **PCB-PINS-001** Critical pins match verification/pcb/pins.yaml (copied from the datasheets) | ❔ NOT_VERIFIABLE | datasheet: Pin tables transcribed into verification/pcb/pins.yaml | auto | PCB-PINS-001 | fab | - | v6_6layer: no critical pins listed in verification/pcb/pins.yaml |
| **PCB-HOLE-001** Mounting holes at the expected position and diameter | ❔ NOT_VERIFIABLE | customer: Enclosure / mechanical drawing (params.mounting_holes) | auto | PCB-HOLE-001 | fab | - | v6_6layer: no expected mounting holes (params.mounting_holes) |
| **PCB-KEEPOUT-001** No track, via or pad of another net inside the mounting-hole keep-out | ❔ NOT_VERIFIABLE | lesson_learned: Screw washer shorting copper near a mounting hole (seeded bank, track_in_MH1_keepout) | auto | PCB-KEEPOUT-001 | fab | - | v6_6layer: no mounting holes identified |
| **CIR-POL-001** LEDs, diodes, clamps and polarized capacitors are not reversed | ❔ NOT_VERIFIABLE | lesson_learned: Reversed LED and flyback diode pass ERC and DRC (seeded bank) | auto | CIR-POL-001 | dev | 0/14 polarized parts | partial coverage: 0/14 polarized parts verified, 14 not checkable |
| **CIR-REG-001** Fixed regulators output the voltage of the rail they drive, with enough input headroom | ✅ VERIFIED | datasheet: Regulator output voltage and dropout (from the part value and min_dropout_v) | auto | CIR-REG-001 | dev | 0/0 fixed regulators recognised | v6_6layer: 0 fixed-regulator output/input mismatches (0 regulators recognised) |
| **CIR-LED-001** LED current within led_min_ma..led_max_ma | ✅ VERIFIED | datasheet: LED absolute maximum forward current (project limits led_min_ma/led_max_ma) | auto | CIR-LED-001 | fab | 0/0 LEDs | v6_6layer: 0 LED current problems (0 LEDs computed) |
| **CIR-BJT-001** Bipolar transistors have a base resistor and base current within gpio_max_ma | ✅ VERIFIED | datasheet: MCU GPIO source current limit (project limit gpio_max_ma) | auto | CIR-BJT-001 | fab | 0/0 NPN transistors | v6_6layer: 0 transistor base-drive problems |
| **CIR-FLOAT-001** Enable/reset/boot pins are not floating | ✅ VERIFIED | best_practice: Floating control inputs cause random resets and start-up failures | auto | CIR-FLOAT-001 | fab | 1/1 enable/reset/boot pins | v6_6layer: 0 enable/reset pins floating |
| **KH-*** kicad-happy detectors: no error-level finding | ✅ VERIFIED | tool: kicad-happy v2.3.1 detectors (MIT), pinned | auto | KH-* | fab | - | v6_6layer: kicad-happy DFM-001: 1 finding (warnings accepted by the requirement's criterion); v6_6layer: kicad-happy DFM-002: 1 finding (warnings accepted by the requirement's criterion); v6_6layer: kicad-happy DS-001: 1 |
| **FAB-RULES-001** Board design rules are at least as strict as the target fab's capabilities, so a clean DRC means manufacturable spacing | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-RULES-001 | fab | - | v6_6layer: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **FAB-DFM-001** Measured board geometry (tracks, vias, holes, annular rings, edge distance, size, layers, thickness) within the target fab's capabilities | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-DFM-001 | fab | - | v6_6layer: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **ISO-SEP-001** Copper on each side of every declared isolation barrier (mains to low voltage, between mains conductors...) is at least the required distance apart on every layer | ❔ NOT_VERIFIABLE | regulatory: Each barrier in params.isolation.barriers cites the standard and table its distance comes from | auto | ISO-SEP-001 | fab | - | v6_6layer: no isolation barriers declared (params.isolation.barriers) |
| **FAB-GERBER-001** Gerber set has every mandatory layer | ⏸️ NOT_RUN | fab_capability: Fab order requirements: copper, mask and outline layers (Gerber X2) | auto | FAB-GERBER-001 | fab | - | verifier runs only in full mode |
| **FAB-STALE-001** Gerbers match the current PCB | ⏸️ NOT_RUN | lesson_learned: Gerbers exported before a track moved (seeded bank, gerbers_stale) | auto | FAB-STALE-001 | fab | - | verifier runs only in full mode |
| **FAB-DRILL-001** Drill diameters, counts and positions in the .drl files match the PCB | ✅ VERIFIED | lesson_learned: Drill diameter changed after export on a real board revision | auto | FAB-DRILL-001 | fab | 220/220 drilled holes | v6_6layer: 0 PCB/.drl drill mismatches (slots not compared) |
| **FAB-BOM-001** BOM lists exactly the assembled parts, with matching footprints and supplier codes | ❔ NOT_VERIFIABLE | fab_capability: Assembly order: BOM per reference with supplier part numbers | auto | FAB-BOM-001 | fab | - | v6_6layer: no BOM |
| **FAB-CPL-001** CPL lists every assembled part at its pad centre, on the right side | ❔ NOT_VERIFIABLE | lesson_learned: CPL at the body centre instead of the pad centre (parts offset 3.8 mm and 1.4 mm on a real board) | auto | FAB-CPL-001 | fab | - | v6_6layer: no CPL |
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

v6_6layer: 121 schematic/PCB differences

- finding `359be42a0e` (PCB-PARITY-001): AC0.P$3: net ACNIN on PCB vs /ACNIN in schematic
- finding `42a4eeba13` (PCB-PARITY-001): AC0.P$1: net ACLIN on PCB vs /ACLIN in schematic
- finding `09e302095b` (PCB-PARITY-001): AC0.P$6: net ACTEST1 on PCB vs /ACTEST1 in schematic
- finding `9d3683678e` (PCB-PARITY-001): AC0.P$2: net ACNIN on PCB vs /ACNIN in schematic
- finding `e146378949` (PCB-PARITY-001): AC0.P$5: net ACTEST2 on PCB vs /ACTEST2 in schematic
- finding `1c7db92d91` (PCB-PARITY-001): AC0.P$4: net ACRELAY on PCB vs /ACRELAY in schematic
- finding `29be6e309a` (PCB-PARITY-001): AMP_CT0.2: net AMP_READ on PCB vs /AMP_READ in schematic
- finding `1de90c7e87` (PCB-PARITY-001): C9: in the schematic, missing on the PCB
- finding `91f5ecce57` (PCB-PARITY-001): C12.1: net AREF on PCB vs /AREF in schematic
- finding `b3c6d1a01c` (PCB-PARITY-001): C17.+: net VCC on PCB vs /VCC in schematic
- finding `8106484605` (PCB-PARITY-001): C18.2: net VCC on PCB vs /VCC in schematic
- finding `24a3362485` (PCB-PARITY-001): C19.2: net VCC on PCB vs /VCC in schematic
- finding `fd7e35a932` (PCB-PARITY-001): C20.1: net AREF on PCB vs /AREF in schematic
- finding `f383ff5434` (PCB-PARITY-001): C27.2: net RESET on PCB vs /RESET in schematic
- finding `af01999493` (PCB-PARITY-001): C29: footprint OpenEVSE_PLUS_v6.5RC2:0805_510 on PCB vs OpenEVSE_PLUS_v6.5RC2:0805 in schematic
- does not cover: Errors present in both. Fields other than the value (MPN, voltage or tolerance fields). PCB-only parts (MountingHole, Fiducial, TestPoint, board_only) are ignored

### PCB-FOOT-001: NOT_VERIFIABLE

v6_6layer: no approved-footprint list; 34 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet)

- finding `f3469907ab` (PCB-FOOT-001): 
- finding `96ab08e1bb` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:0603-POLAR
- finding `b9c061c7c1` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:0805
- finding `3d0d1573ec` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:0805_510
- finding `ef972d9d32` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:1210
- finding `2d2f080484` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:1X01
- finding `e86405875b` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:AVRISP
- finding `852b744918` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:BELFUSE1A
- finding `3f855799e5` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:EIA3216
- finding `958cc59968` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:FIDUCIAL-1X2.5
- finding `70e05416b4` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:GFCI_4
- finding `34a180c252` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:HOLE
- finding `6ecce62990` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:INDC2012X87
- finding `b0e1a0bd87` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:IRM-10-5
- finding `7327e02bb4` (PCB-FOOT-001): OpenEVSE_PLUS_v6.5RC2:JST-4-PTH-VERT
- not checked `f3469907ab`: : not approved yet
- not checked `96ab08e1bb`: OpenEVSE_PLUS_v6.5RC2:0603-POLAR: not approved yet
- not checked `b9c061c7c1`: OpenEVSE_PLUS_v6.5RC2:0805: not approved yet
- not checked `3d0d1573ec`: OpenEVSE_PLUS_v6.5RC2:0805_510: not approved yet
- not checked `ef972d9d32`: OpenEVSE_PLUS_v6.5RC2:1210: not approved yet
- not checked `2d2f080484`: OpenEVSE_PLUS_v6.5RC2:1X01: not approved yet
- not checked `e86405875b`: OpenEVSE_PLUS_v6.5RC2:AVRISP: not approved yet
- not checked `852b744918`: OpenEVSE_PLUS_v6.5RC2:BELFUSE1A: not approved yet
- not checked `3f855799e5`: OpenEVSE_PLUS_v6.5RC2:EIA3216: not approved yet
- not checked `958cc59968`: OpenEVSE_PLUS_v6.5RC2:FIDUCIAL-1X2.5: not approved yet
- not checked `70e05416b4`: OpenEVSE_PLUS_v6.5RC2:GFCI_4: not approved yet
- not checked `34a180c252`: OpenEVSE_PLUS_v6.5RC2:HOLE: not approved yet
- not checked `6ecce62990`: OpenEVSE_PLUS_v6.5RC2:INDC2012X87: not approved yet
- not checked `b0e1a0bd87`: OpenEVSE_PLUS_v6.5RC2:IRM-10-5: not approved yet
- not checked `7327e02bb4`: OpenEVSE_PLUS_v6.5RC2:JST-4-PTH-VERT: not approved yet
- does not cover: Whether the approved list itself is right; approve each entry against the datasheet

### PCB-MODEL-001: FAILED

v6_6layer: 109 footprints without a 3D model (missing from the board STEP, so enclosure fit cannot be checked for them)

- finding `af91be45ad` (PCB-MODEL-001): D2 (OpenEVSE_PLUS_v6.5RC2:SOD123)
- finding `6fc65b9a7d` (PCB-MODEL-001): IC8 (OpenEVSE_PLUS_v6.5RC2:SIL8-2)
- finding `121a45762c` (PCB-MODEL-001): C12 (OpenEVSE_PLUS_v6.5RC2:0805)
- finding `0a50e01354` (PCB-MODEL-001): L3 (OpenEVSE_PLUS_v6.5RC2:INDC2012X87)
- finding `b02949ef53` (PCB-MODEL-001): R34 (OpenEVSE_PLUS_v6.5RC2:1210)
- finding `9e70446f00` (PCB-MODEL-001): C1 (OpenEVSE_PLUS_v6.5RC2:0805)
- finding `1fea97bbb9` (PCB-MODEL-001): C18 (OpenEVSE_PLUS_v6.5RC2:0805)
- finding `2d884d9b4e` (PCB-MODEL-001): R23 (OpenEVSE_PLUS_v6.5RC2:0805)
- finding `bfeb81b4d5` (PCB-MODEL-001): R15 (OpenEVSE_PLUS_v6.5RC2:0805)
- finding `ad4fe2a52f` (PCB-MODEL-001): D6 (OpenEVSE_PLUS_v6.5RC2:SOD123)
- finding `600b6f66e3` (PCB-MODEL-001): C20 (OpenEVSE_PLUS_v6.5RC2:0805)
- finding `88a8668b65` (PCB-MODEL-001): C4 (OpenEVSE_PLUS_v6.5RC2:0805)
- finding `ec88f67b5e` (PCB-MODEL-001): R32 (OpenEVSE_PLUS_v6.5RC2:1210)
- finding `e636b4583e` (PCB-MODEL-001): IC3 (OpenEVSE_PLUS_v6.5RC2:SO08_520)
- finding `a075ee1a5d` (PCB-MODEL-001): D9 (OpenEVSE_PLUS_v6.5RC2:SMA)
- does not cover: A model of the wrong part or wrongly oriented

### PCB-PADNET-001: FAILED

v6_6layer: 8 pads without a net (fine only if the pin is NC)

- finding `a23867b6ab` (PCB-PADNET-001): FID3.1
- finding `2483783958` (PCB-PADNET-001): FID1.1
- finding `b4ee50372a` (PCB-PADNET-001): IC7.P$5
- finding `e816abb934` (PCB-PADNET-001): D11.3
- finding `78aedd6f06` (PCB-PADNET-001): IC4.6
- finding `6439c46677` (PCB-PADNET-001): IC4.7
- finding `0dcaa1d8c8` (PCB-PADNET-001): D1.3
- finding `c6fca18c5c` (PCB-PADNET-001): JP2.2
- does not cover: Whether the pin was meant to be NC (each one must be waived with the reason)

### PCB-PINS-001: NOT_VERIFIABLE

v6_6layer: no critical pins listed in verification/pcb/pins.yaml

- finding `missing-input` (PCB-PINS-001): copy the critical pins of each IC/connector from its datasheet into pins.yaml
- does not cover: Pins not listed; transcription errors in pins.yaml

### PCB-HOLE-001: NOT_VERIFIABLE

v6_6layer: no expected mounting holes (params.mounting_holes)

- finding `missing-input` (PCB-HOLE-001): set params.mounting_holes from the enclosure drawing
- does not cover: Whether the expected values match the enclosure (the board interface lets a mechanical tool check that)

### PCB-KEEPOUT-001: NOT_VERIFIABLE

v6_6layer: no mounting holes identified

- finding `missing-input` (PCB-KEEPOUT-001): use MountingHole* footprints or list them in params.mounting_refs; exclude the requirement with a reason if the board has none
- does not cover: Copper zones; screw heads larger than the configured radius

### CIR-POL-001: NOT_VERIFIABLE

partial coverage: 0/14 polarized parts verified, 14 not checkable

- not checked `08e327d904`: C17 (10uF): voltage of /VCC / GND unknown
- not checked `23877b23b9`: D1 (AZ23C5V6-7-F): pins not named A/K
- not checked `9e87d07298`: D2 (1N4148): pins not named A/K
- not checked `c3e8f9c1a5`: D3 (1N4148): pins not named A/K
- not checked `bb8ed12347`: D4 (1N4148): pins not named A/K
- not checked `158f49f54f`: D5 (1N4148): pins not named A/K
- not checked `2deb52b047`: D6 (1N4148): pins not named A/K
- not checked `6c49e9ef8c`: D7 (1N4004): pins not named A/K
- not checked `7a62d5e3f9`: D8 (1N4004): pins not named A/K
- not checked `d9215a7b27`: D9 (1N4004): pins not named A/K
- not checked `684d3cd522`: D10 (1N4004): pins not named A/K
- not checked `a19792239d`: D11 (AZ23C2V7-7-F): pins not named A/K
- not checked `46298a40b3`: D12 (1N4148): pins not named A/K
- not checked `85cbd166b3`: DC_RELAY0 (DC_RELAY): pins not named A/K
- does not cover: Parts on nets of unknown voltage (listed as unchecked in the coverage); footprint pin 1 vs symbol (MOD-FOOT-001, HUM-POL-001)

### FAB-RULES-001: NOT_VERIFIABLE

v6_6layer: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-RULES-001): choose the target fab: params.fab.profile
- does not cover: Rule conditions are not evaluated (a custom rule is compared by its value only); the fab profile values themselves (check its source)

### FAB-DFM-001: NOT_VERIFIABLE

v6_6layer: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-DFM-001): choose the target fab: params.fab.profile
- does not cover: Copper-to-copper spacing (FAB-RULES-001 + DRC); arcs approximated by 16 segments; non-rectangular custom pads approximated by their bounding box; silkscreen and solder mask

### ISO-SEP-001: NOT_VERIFIABLE

v6_6layer: no isolation barriers declared (params.isolation.barriers)

- finding `missing-input` (ISO-SEP-001): declare each barrier with its required distance and source, or exclude the requirement with a reason (e.g. no hazardous voltage on the board)
- does not cover: Component bodies and leads above the board, relay/transformer internals, distance through the insulation between layers, creepage around slots (a shortfall on a board with cutouts is an unchecked item, not a FAIL), pollution degree and material group (they are in the required value the project declares). kicad-verify ships no normative distances

### FAB-GERBER-001: NOT_RUN

verifier runs only in full mode

- does not cover: Paste and silkscreen (optional); Gerbers without X2 attributes

### FAB-STALE-001: NOT_RUN

verifier runs only in full mode

- does not cover: Legend (silkscreen) layers; aperture sizes (a pad resized in place, a mask expansion change); mask openings over non-plated holes (KiCad versions plot them differently); drill marks and other function-less apertures

### FAB-BOM-001: NOT_VERIFIABLE

v6_6layer: no BOM

- finding `missing-input` (FAB-BOM-001): export the BOM (or set params.fab.bom)
- does not cover: Whether the supplier code is the right part (value, voltage, tolerance); stock

### FAB-CPL-001: NOT_VERIFIABLE

v6_6layer: no CPL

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
| Design | `81a2c6d2d9f7ecea` (4 files) |
| Artifacts | `sha256:b0d22052eb6e31ec` (4 design, 15 fabrication, 0 datasheets, 5 config) |
| Policy | `sha256:e2d8012126b6e81b`: 39 requirements, 0 waivers, 1 excluded, fab profile none |
| Design intent | `sha256:b797c430afcc9908`: 0 fields declared, 7 missing (Purpose of the board, Supply input (voltage range, source, max current), Loads and their currents (motors, relays, LEDs, radios), External connectors and what plugs into them, Environment (temperature, humidity, mains, battery, enclosure), Target fab/assembly house and process, Decisions that look wrong but are intentional) |
| kicad-verify | 0.6.0 `sha256:fa4d2d3d6f885e72` git 275ba834c6be |
| kicad-cli | None |
| kicad-happy | v2.3.1 06840467ad0f |
| Python / platform | 3.11.14 / Linux-4.19.0-gvisor-x86_64-with-glibc2.41 |

Policy components: requirements `77eec4bb`, params `466d601f`, gates `df3ae10b`, waivers `4f53cda1`, excluded `1c49f244`, fab_profile `74234e98`, verifier_registry `bf9c7218`, reviewer_prompt `6df56f89`, pins `44136fa3`

## Evidence

Files read by the verifiers, with their SHA-256 at verification time:

- `v6_6layer-NPTH.drl` `a5e181220200b5f3`
- `v6_6layer-PTH.drl` `b101dd6aa8a05f03`
- `v6_6layer.kicad_pcb` `261b53af9a3a3478`
- `v6_6layer.kicad_sch` `835d283068127bff`
- `verification/pcb/design_intent.md` `0f3f03a07841b5e4`

A VERIFIED requirement means its verifiers found no defect within their coverage, not that the board is correct. Each requirement's limits are listed above and in docs/COVERAGE.md.
