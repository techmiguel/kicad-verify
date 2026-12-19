# Verification report: ohdsp

Design `2fc1ca54b08d0418` · mode `fast` · 2026-12-19T21:13:28+00:00 · kicad-verify 0.6.0 · unavailable

## Gates

| Gate | Result | Blockers | Blocks on |
|---|---|---|---|
| dev | BLOCKED | 1 | FAILED (+ error-severity FAILED) |
| fab | BLOCKED | 20 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |
| release | BLOCKED | 31 | FAILED, NOT_RUN, NOT_VERIFIABLE (+ error-severity FAILED) |

### What blocks `dev`

| Requirement | Status | Reason | Action |
|---|---|---|---|
| PCB-PARITY-001 | FAILED | DSP-ADAU1452: 128 schematic/PCB differences | fix the findings, or waive each one in waivers.yaml with a reason |

## Summary

39 applicable requirements: ✅ VERIFIED 6, ❌ FAILED 3, ❔ NOT_VERIFIABLE 14, ⏸️ NOT_RUN 16. Verified 15.4%. 1 excluded, 0 waived deviations. Scope items checked: 2637/2684.

| Method | VERIFIED | FAILED | NOT_VERIFIABLE | NOT_RUN |
|---|---|---|---|---|
| auto | 6 | 3 | 14 | 6 |
| model | 0 | 0 | 0 | 6 |
| human | 0 | 0 | 0 | 4 |

## Traceability matrix

| Requirement | Status | Source | Method | Verified by | Gate | Coverage | Reason |
|---|---|---|---|---|---|---|---|
| **PCB-ERC-001** ERC has no errors; warnings fixed or waived one by one | ⏸️ NOT_RUN | tool: KiCad electrical rules check (kicad-cli sch erc --severity-all) | auto | PCB-ERC-001 | fab | - | verifier runs only in full mode |
| **PCB-DRC-001** DRC has no errors against the board design rules | ⏸️ NOT_RUN | tool: KiCad design rules check (kicad-cli pcb drc --severity-all --refill-zones) | auto | PCB-DRC-001 | fab | - | verifier runs only in full mode |
| **PCB-HYGIENE-001** Symbols and footprints match their installed libraries and wires end on the grid (advisory) | ⏸️ NOT_RUN | tool: KiCad ERC/DRC library and grid checks; they depend on the library tables of the machine that runs them, not on the design that is built | auto | PCB-HYGIENE-001 | none | - | verifier runs only in full mode |
| **PCB-CONN-001** Every schematic connection is routed | ⏸️ NOT_RUN | tool: KiCad DRC unconnected items | auto | PCB-CONN-001 | fab | - | verifier runs only in full mode |
| **PCB-PARITY-001** Schematic and PCB have the same parts, values, footprints and net per pin | ❌ FAILED | best_practice: Board built from the reviewed schematic (KiCad 'Update PCB from Schematic' parity) | auto | PCB-PARITY-001 | dev | 371/371 schematic components | DSP-ADAU1452: 128 schematic/PCB differences |
| **PCB-PINMAP-001** Every symbol pin has a pad in its footprint and no electrical pad is left without a pin | ✅ VERIFIED | lesson_learned: Footprint pad renumbered: symbol pin silently without a pad (seeded bank, pinmap_pad_renumbered) | auto | PCB-PINMAP-001 | dev | 933/933 symbol pins | DSP-ADAU1452: 0 symbol-pin/footprint-pad mismatches |
| **PCB-FOOT-001** Only approved footprints (each checked against its datasheet) | ❔ NOT_VERIFIABLE | best_practice: Footprint approval list, verification/pcb/approved_footprints.txt | auto | PCB-FOOT-001 | fab | 0/28 footprints | DSP-ADAU1452: no approved-footprint list; 28 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet) |
| **PCB-MODEL-001** Every footprint has a 3D model (needed for the enclosure fit check) | ❌ FAILED | best_practice: Mechanical fit is checked on the board STEP; parts without a model are invisible to it | auto | PCB-MODEL-001 | release | 377/377 footprints | DSP-ADAU1452: 375 footprints without a 3D model (missing from the board STEP, so enclosure fit cannot be checked for them) |
| **PCB-PADNET-001** No electrical pad without a net unless the pin is NC (each NC pad waived with its reason) | ❌ FAILED | best_practice: Unintended open pads are a common assembly-review finding | auto | PCB-PADNET-001 | fab | 941/941 electrical pads | DSP-ADAU1452: 7 pads without a net (fine only if the pin is NC) |
| **PCB-WIDTH-001** Power tracks are wide enough for their current (IPC-2221) or the project's min_power_width_mm | ❔ NOT_VERIFIABLE | standard: IPC-2221 conductor sizing (I = k dT^0.44 A^0.725), currents from params.net_currents | auto | PCB-WIDTH-001 | fab | 2/3 routed power nets | partial coverage: 2/3 routed power nets verified, 1 not checkable |
| **PCB-PINS-001** Critical pins match verification/pcb/pins.yaml (copied from the datasheets) | ❔ NOT_VERIFIABLE | datasheet: Pin tables transcribed into verification/pcb/pins.yaml | auto | PCB-PINS-001 | fab | - | DSP-ADAU1452: no critical pins listed in verification/pcb/pins.yaml |
| **PCB-HOLE-001** Mounting holes at the expected position and diameter | ❔ NOT_VERIFIABLE | customer: Enclosure / mechanical drawing (params.mounting_holes) | auto | PCB-HOLE-001 | fab | - | DSP-ADAU1452: no expected mounting holes (params.mounting_holes) |
| **PCB-KEEPOUT-001** No track, via or pad of another net inside the mounting-hole keep-out | ❔ NOT_VERIFIABLE | lesson_learned: Screw washer shorting copper near a mounting hole (seeded bank, track_in_MH1_keepout) | auto | PCB-KEEPOUT-001 | fab | - | DSP-ADAU1452: no mounting holes identified |
| **CIR-POL-001** LEDs, diodes, clamps and polarized capacitors are not reversed | ❔ NOT_VERIFIABLE | lesson_learned: Reversed LED and flyback diode pass ERC and DRC (seeded bank) | auto | CIR-POL-001 | dev | 9/19 polarized parts | partial coverage: 9/19 polarized parts verified, 10 not checkable |
| **CIR-REG-001** Fixed regulators output the voltage of the rail they drive, with enough input headroom | ✅ VERIFIED | datasheet: Regulator output voltage and dropout (from the part value and min_dropout_v) | auto | CIR-REG-001 | dev | 0/0 fixed regulators recognised | DSP-ADAU1452: 0 fixed-regulator output/input mismatches (0 regulators recognised) |
| **CIR-LED-001** LED current within led_min_ma..led_max_ma | ❔ NOT_VERIFIABLE | datasheet: LED absolute maximum forward current (project limits led_min_ma/led_max_ma) | auto | CIR-LED-001 | fab | 0/1 LEDs | partial coverage: 0/1 LEDs verified, 1 not checkable |
| **CIR-BJT-001** Bipolar transistors have a base resistor and base current within gpio_max_ma | ✅ VERIFIED | datasheet: MCU GPIO source current limit (project limit gpio_max_ma) | auto | CIR-BJT-001 | fab | 0/0 NPN transistors | DSP-ADAU1452: 0 transistor base-drive problems |
| **CIR-FLOAT-001** Enable/reset/boot pins are not floating | ✅ VERIFIED | best_practice: Floating control inputs cause random resets and start-up failures | auto | CIR-FLOAT-001 | fab | 4/4 enable/reset/boot pins | DSP-ADAU1452: 0 enable/reset pins floating |
| **KH-*** kicad-happy detectors: no error-level finding | ✅ VERIFIED | tool: kicad-happy v2.3.1 detectors (MIT), pinned | auto | KH-* | fab | - | DSP-ADAU1452: kicad-happy CC-002: 20 findings (warnings accepted by the requirement's criterion); DSP-ADAU1452: kicad-happy DS-001: 1 finding (warnings accepted by the requirement's criterion); DSP-ADAU1452: kicad-happy  |
| **FAB-RULES-001** Board design rules are at least as strict as the target fab's capabilities, so a clean DRC means manufacturable spacing | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-RULES-001 | fab | - | DSP-ADAU1452: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **FAB-DFM-001** Measured board geometry (tracks, vias, holes, annular rings, edge distance, size, layers, thickness) within the target fab's capabilities | ❔ NOT_VERIFIABLE | fab_capability: Target fab capability profile (params.fab.profile) | auto | FAB-DFM-001 | fab | - | DSP-ADAU1452: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones |
| **ISO-SEP-001** Copper on each side of every declared isolation barrier (mains to low voltage, between mains conductors...) is at least the required distance apart on every layer | ❔ NOT_VERIFIABLE | regulatory: Each barrier in params.isolation.barriers cites the standard and table its distance comes from | auto | ISO-SEP-001 | fab | - | DSP-ADAU1452: no isolation barriers declared (params.isolation.barriers) |
| **FAB-GERBER-001** Gerber set has every mandatory layer | ⏸️ NOT_RUN | fab_capability: Fab order requirements: copper, mask and outline layers (Gerber X2) | auto | FAB-GERBER-001 | fab | - | verifier runs only in full mode |
| **FAB-STALE-001** Gerbers match the current PCB | ⏸️ NOT_RUN | lesson_learned: Gerbers exported before a track moved (seeded bank, gerbers_stale) | auto | FAB-STALE-001 | fab | - | verifier runs only in full mode |
| **FAB-DRILL-001** Drill diameters, counts and positions in the .drl files match the PCB | ❔ NOT_VERIFIABLE | lesson_learned: Drill diameter changed after export on a real board revision | auto | FAB-DRILL-001 | fab | - | DSP-ADAU1452: no drill files |
| **FAB-BOM-001** BOM lists exactly the assembled parts, with matching footprints and supplier codes | ❔ NOT_VERIFIABLE | fab_capability: Assembly order: BOM per reference with supplier part numbers | auto | FAB-BOM-001 | fab | - | DSP-ADAU1452: no BOM |
| **FAB-CPL-001** CPL lists every assembled part at its pad centre, on the right side | ❔ NOT_VERIFIABLE | lesson_learned: CPL at the body centre instead of the pad centre (parts offset 3.8 mm and 1.4 mm on a real board) | auto | FAB-CPL-001 | fab | - | DSP-ADAU1452: no CPL |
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

DSP-ADAU1452: 128 schematic/PCB differences

- finding `2d03a38a60` (PCB-PARITY-001): C239.1: net /ADAU1452/MAN_RST_IN on PCB vs /MAN_RESET in schematic
- finding `223b5eb6c0` (PCB-PARITY-001): P202.1: net /ADAU1452/MAN_RST_IN on PCB vs /MAN_RESET in schematic
- finding `8033685de5` (PCB-PARITY-001): R209.1: net /ADAU1452/I2C_SDA on PCB vs /I2C_SDA in schematic
- finding `e69e980a92` (PCB-PARITY-001): R210.1: net /ADAU1452/I2C_SCL on PCB vs /I2C_SCL in schematic
- finding `2d455ef08e` (PCB-PARITY-001): R211.1: net /ADAU1452/SPI_MISO on PCB vs /SPI_MISO in schematic
- finding `5842a86458` (PCB-PARITY-001): R212.1: net /ADAU1452/SPI_SCLK on PCB vs /SPI_SCLK in schematic
- finding `2914795ec9` (PCB-PARITY-001): R213.1: net /ADAU1452/SPI_MOSI on PCB vs /SPI_MOSI in schematic
- finding `72d359b568` (PCB-PARITY-001): R214.1: net /ADAU1452/SPI_SS on PCB vs /SPI_SS in schematic
- finding `97b8bcbf59` (PCB-PARITY-001): R225.2: net /ADAU1452/MAN_RST_IN on PCB vs /MAN_RESET in schematic
- finding `0d419dae94` (PCB-PARITY-001): R227.1: net /Connectors/M_SPI_MISO on PCB vs /SPI_M_MISO in schematic
- finding `89c249de1e` (PCB-PARITY-001): R228.2: net /Connectors/M_SPI_SCLK on PCB vs /SPI_M_CLK in schematic
- finding `64eded048b` (PCB-PARITY-001): R229.2: net /Connectors/M_SPI_MOSI on PCB vs /SPI_M_MOSI in schematic
- finding `0fa3602b3d` (PCB-PARITY-001): R231.1: net /ADAU1452/GLB_RESET on PCB vs /GLB_RESET in schematic
- finding `9c137e6319` (PCB-PARITY-001): R234.1: net /ADAU1452/MCLK2 on PCB vs /MCLK2 in schematic
- finding `be371ecec1` (PCB-PARITY-001): R235.1: net /ADAU1452/MCLK on PCB vs /MCLK in schematic
- does not cover: Errors present in both. Fields other than the value (MPN, voltage or tolerance fields). PCB-only parts (MountingHole, Fiducial, TestPoint, board_only) are ignored

### PCB-FOOT-001: NOT_VERIFIABLE

DSP-ADAU1452: no approved-footprint list; 28 footprints awaiting approval (add them to verification/pcb/approved_footprints.txt once checked against the datasheet)

- finding `df25193dd8` (PCB-FOOT-001): MyKiCadLibs-Footprints:CAP-TH-D6.3mmP2.5mm
- finding `f4a19eb07f` (PCB-FOOT-001): MyKiCadLibs-Footprints:CONN-2WAY-2.54mm-3.81mm-SPACING
- finding `d61e9d33b4` (PCB-FOOT-001): MyKiCadLibs-Footprints:CONN_DIL_2X5_BOX_1MM
- finding `5290be16c8` (PCB-FOOT-001): MyKiCadLibs-Footprints:CONN_DIL_2X6_1MM
- finding `29430a98c6` (PCB-FOOT-001): MyKiCadLibs-Footprints:CONN_DIL_2X6_BOX_1MM
- finding `2cdaa1e305` (PCB-FOOT-001): MyKiCadLibs-Footprints:CONN_SIL_2_1MM
- finding `396b206ed2` (PCB-FOOT-001): MyKiCadLibs-Footprints:CONN_SIL_3_1MM
- finding `2cc97789c3` (PCB-FOOT-001): MyKiCadLibs-Footprints:DIODE-SMA
- finding `c462a24583` (PCB-FOOT-001): MyKiCadLibs-Footprints:DIODE-SOD-123
- finding `cafd2aa787` (PCB-FOOT-001): MyKiCadLibs-Footprints:FID-1MM-3MM
- finding `a8fe7b81f1` (PCB-FOOT-001): MyKiCadLibs-Footprints:IC-LFCSP72-HANDFIT
- finding `d55538a925` (PCB-FOOT-001): MyKiCadLibs-Footprints:IC-SC70-6
- finding `11c9fd998c` (PCB-FOOT-001): MyKiCadLibs-Footprints:IC-SOT-223
- finding `45a0ebf1eb` (PCB-FOOT-001): MyKiCadLibs-Footprints:IC-SOT23-6
- finding `27896815fd` (PCB-FOOT-001): MyKiCadLibs-Footprints:IC_DIP_8
- not checked `df25193dd8`: MyKiCadLibs-Footprints:CAP-TH-D6.3mmP2.5mm: not approved yet
- not checked `f4a19eb07f`: MyKiCadLibs-Footprints:CONN-2WAY-2.54mm-3.81mm-SPACING: not approved yet
- not checked `d61e9d33b4`: MyKiCadLibs-Footprints:CONN_DIL_2X5_BOX_1MM: not approved yet
- not checked `5290be16c8`: MyKiCadLibs-Footprints:CONN_DIL_2X6_1MM: not approved yet
- not checked `29430a98c6`: MyKiCadLibs-Footprints:CONN_DIL_2X6_BOX_1MM: not approved yet
- not checked `2cdaa1e305`: MyKiCadLibs-Footprints:CONN_SIL_2_1MM: not approved yet
- not checked `396b206ed2`: MyKiCadLibs-Footprints:CONN_SIL_3_1MM: not approved yet
- not checked `2cc97789c3`: MyKiCadLibs-Footprints:DIODE-SMA: not approved yet
- not checked `c462a24583`: MyKiCadLibs-Footprints:DIODE-SOD-123: not approved yet
- not checked `cafd2aa787`: MyKiCadLibs-Footprints:FID-1MM-3MM: not approved yet
- not checked `a8fe7b81f1`: MyKiCadLibs-Footprints:IC-LFCSP72-HANDFIT: not approved yet
- not checked `d55538a925`: MyKiCadLibs-Footprints:IC-SC70-6: not approved yet
- not checked `11c9fd998c`: MyKiCadLibs-Footprints:IC-SOT-223: not approved yet
- not checked `45a0ebf1eb`: MyKiCadLibs-Footprints:IC-SOT23-6: not approved yet
- not checked `27896815fd`: MyKiCadLibs-Footprints:IC_DIP_8: not approved yet
- does not cover: Whether the approved list itself is right; approve each entry against the datasheet

### PCB-MODEL-001: FAILED

DSP-ADAU1452: 375 footprints without a 3D model (missing from the board STEP, so enclosure fit cannot be checked for them)

- finding `09935904ed` (PCB-MODEL-001): C301 (MyKiCadLibs-Footprints:SMD-0805)
- finding `53669f66fc` (PCB-MODEL-001): C302 (MyKiCadLibs-Footprints:SMD-0805)
- finding `67ebcebe27` (PCB-MODEL-001): C308 (MyKiCadLibs-Footprints:SMD-0805)
- finding `0709f9714b` (PCB-MODEL-001): C314 (MyKiCadLibs-Footprints:SMD-0805)
- finding `1131bf44cb` (PCB-MODEL-001): D304 (MyKiCadLibs-Footprints:SMD-1206)
- finding `7f121b0afb` (PCB-MODEL-001): L201 (MyKiCadLibs-Footprints:SMD-0805)
- finding `bf45be58ce` (PCB-MODEL-001): R201 (MyKiCadLibs-Footprints:SMD-0805)
- finding `ba1fc2caaf` (PCB-MODEL-001): R202 (MyKiCadLibs-Footprints:SMD-0805)
- finding `4b8da29745` (PCB-MODEL-001): R241 (MyKiCadLibs-Footprints:SMD-0805)
- finding `1e8a8287b5` (PCB-MODEL-001): R243 (MyKiCadLibs-Footprints:SMD-0805)
- finding `64a010d47f` (PCB-MODEL-001): R245 (MyKiCadLibs-Footprints:SMD-0805)
- finding `c001819286` (PCB-MODEL-001): R304 (MyKiCadLibs-Footprints:SMD-0805)
- finding `137ae26bb6` (PCB-MODEL-001): R305 (MyKiCadLibs-Footprints:SMD-0805)
- finding `3d46541fac` (PCB-MODEL-001): R306 (MyKiCadLibs-Footprints:SMD-0805)
- finding `d3433f3622` (PCB-MODEL-001): R309 (MyKiCadLibs-Footprints:SMD-0805)
- does not cover: A model of the wrong part or wrongly oriented

### PCB-PADNET-001: FAILED

DSP-ADAU1452: 7 pads without a net (fine only if the pin is NC)

- finding `39a088b3a9` (PCB-PADNET-001): P506.2
- finding `c94c662e80` (PCB-PADNET-001): P506.4
- finding `2483783958` (PCB-PADNET-001): FID1.1
- finding `8768f5a030` (PCB-PADNET-001): FID2.1
- finding `c13bfb51ba` (PCB-PADNET-001): P511.10
- finding `a23867b6ab` (PCB-PADNET-001): FID3.1
- finding `44c727a017` (PCB-PADNET-001): FID4.1
- does not cover: Whether the pin was meant to be NC (each one must be waived with the reason)

### PCB-WIDTH-001: NOT_VERIFIABLE

partial coverage: 2/3 routed power nets verified, 1 not checkable

- not checked `f5f4252966`: GNDD: tracks down to 0.135 mm (thin tracks reach C222.2, C241.2, C263.2, C264.2, C319.2, C321.2, D302.1, D307.1 and 52 more); declare the net's current in params.net_currents to check them against IPC-2221
- does not cover: Which branch of a net carries the declared current (every non-stub thin chain is judged against the whole net current); planes and zones; via current; power nets with unusual names (power_net_patterns); IPC-2221 is conservative for short tracks

### PCB-PINS-001: NOT_VERIFIABLE

DSP-ADAU1452: no critical pins listed in verification/pcb/pins.yaml

- finding `missing-input` (PCB-PINS-001): copy the critical pins of each IC/connector from its datasheet into pins.yaml
- does not cover: Pins not listed; transcription errors in pins.yaml

### PCB-HOLE-001: NOT_VERIFIABLE

DSP-ADAU1452: no expected mounting holes (params.mounting_holes)

- finding `missing-input` (PCB-HOLE-001): set params.mounting_holes from the enclosure drawing
- does not cover: Whether the expected values match the enclosure (the board interface lets a mechanical tool check that)

### PCB-KEEPOUT-001: NOT_VERIFIABLE

DSP-ADAU1452: no mounting holes identified

- finding `missing-input` (PCB-KEEPOUT-001): use MountingHole* footprints or list them in params.mounting_refs; exclude the requirement with a reason if the board has none
- does not cover: Copper zones; screw heads larger than the configured radius

### CIR-POL-001: NOT_VERIFIABLE

partial coverage: 9/19 polarized parts verified, 10 not checkable

- not checked `23ecb405cf`: D501 (SS14L): voltage of /AUXADC1 / VAA unknown (name the rail or set net_voltages)
- not checked `fb1d9a16bb`: D503 (SS14L): voltage of /AUXADC2 / VAA unknown (name the rail or set net_voltages)
- not checked `eb58234f31`: D505 (SS14L): voltage of /AUXADC3 / VAA unknown (name the rail or set net_voltages)
- not checked `e8c008a4a7`: D507 (SS14L): voltage of /AUXADC4 / VAA unknown (name the rail or set net_voltages)
- not checked `84320ee704`: D509 (SS14L): voltage of /AUXADC5 / VAA unknown (name the rail or set net_voltages)
- not checked `50d5dff938`: D511 (SS14L): voltage of /AUXADC6 / VAA unknown (name the rail or set net_voltages)
- not checked `371718631e`: D301 (B240A): voltage of Net-(D301-A) / Net-(D301-K) unknown (name the rail or set net_voltages)
- not checked `ee8b9909b8`: D303 (SS14L): voltage of VAA / VCC unknown (name the rail or set net_voltages)
- not checked `8a86ee2492`: D304 (Green LED 1206): voltage of Net-(D304-A) / GNDD unknown (name the rail or set net_voltages)
- not checked `387c322284`: D306 (SS14L): voltage of VDD / /Power Supply/2V1 unknown (name the rail or set net_voltages)
- does not cover: Parts on nets of unknown voltage (listed as unchecked in the coverage); footprint pin 1 vs symbol (MOD-FOOT-001, HUM-POL-001)

### CIR-LED-001: NOT_VERIFIABLE

partial coverage: 0/1 LEDs verified, 1 not checkable

- not checked `8a973f7e27`: D304: current not computable (drive level or resistor value unknown)
- does not cover: LEDs driven by constant-current drivers or through more than one resistor (listed as unchecked)

### FAB-RULES-001: NOT_VERIFIABLE

DSP-ADAU1452: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-RULES-001): choose the target fab: params.fab.profile
- does not cover: Rule conditions are not evaluated (a custom rule is compared by its value only); the fab profile values themselves (check its source)

### FAB-DFM-001: NOT_VERIFIABLE

DSP-ADAU1452: no target fab profile (params.fab.profile); `kicadverify profiles` lists the built-in ones

- finding `missing-input` (FAB-DFM-001): choose the target fab: params.fab.profile
- does not cover: Copper-to-copper spacing (FAB-RULES-001 + DRC); arcs approximated by 16 segments; non-rectangular custom pads approximated by their bounding box; silkscreen and solder mask

### ISO-SEP-001: NOT_VERIFIABLE

DSP-ADAU1452: no isolation barriers declared (params.isolation.barriers)

- finding `missing-input` (ISO-SEP-001): declare each barrier with its required distance and source, or exclude the requirement with a reason (e.g. no hazardous voltage on the board)
- does not cover: Component bodies and leads above the board, relay/transformer internals, distance through the insulation between layers, creepage around slots (a shortfall on a board with cutouts is an unchecked item, not a FAIL), pollution degree and material group (they are in the required value the project declares). kicad-verify ships no normative distances

### FAB-GERBER-001: NOT_RUN

verifier runs only in full mode

- does not cover: Paste and silkscreen (optional); Gerbers without X2 attributes

### FAB-STALE-001: NOT_RUN

verifier runs only in full mode

- does not cover: Legend (silkscreen) layers; aperture sizes (a pad resized in place, a mask expansion change); mask openings over non-plated holes (KiCad versions plot them differently); drill marks and other function-less apertures

### FAB-DRILL-001: NOT_VERIFIABLE

DSP-ADAU1452: no drill files

- finding `missing-input` (FAB-DRILL-001): export the drill files
- does not cover: Slots; plated/non-plated mix-ups; Excellon without a decimal point (diameters only, positions listed as unchecked)

### FAB-BOM-001: NOT_VERIFIABLE

DSP-ADAU1452: no BOM

- finding `missing-input` (FAB-BOM-001): export the BOM (or set params.fab.bom)
- does not cover: Whether the supplier code is the right part (value, voltage, tolerance); stock

### FAB-CPL-001: NOT_VERIFIABLE

DSP-ADAU1452: no CPL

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
| Design | `2fc1ca54b08d0418` (7 files) |
| Artifacts | `sha256:ec5793594e022368` (7 design, 0 fabrication, 0 datasheets, 5 config) |
| Policy | `sha256:e2d8012126b6e81b`: 39 requirements, 0 waivers, 1 excluded, fab profile none |
| Design intent | `sha256:b797c430afcc9908`: 0 fields declared, 7 missing (Purpose of the board, Supply input (voltage range, source, max current), Loads and their currents (motors, relays, LEDs, radios), External connectors and what plugs into them, Environment (temperature, humidity, mains, battery, enclosure), Target fab/assembly house and process, Decisions that look wrong but are intentional) |
| kicad-verify | 0.6.0 `sha256:fa4d2d3d6f885e72` git 275ba834c6be |
| kicad-cli | None |
| kicad-happy | v2.3.1 06840467ad0f |
| Python / platform | 3.11.14 / Linux-4.19.0-gvisor-x86_64-with-glibc2.41 |

Policy components: requirements `77eec4bb`, params `466d601f`, gates `df3ae10b`, waivers `4f53cda1`, excluded `1c49f244`, fab_profile `74234e98`, verifier_registry `bf9c7218`, reviewer_prompt `6df56f89`, pins `44136fa3`

## Evidence

Files read by the verifiers, with their SHA-256 at verification time:

- `DSP-ADAU1452.kicad_pcb` `06f8a54b4361fbab`
- `DSP-ADAU1452.kicad_sch` `78ec2d6daa81cb24`
- `verification/pcb/design_intent.md` `0f3f03a07841b5e4`

A VERIFIED requirement means its verifiers found no defect within their coverage, not that the board is correct. Each requirement's limits are listed above and in docs/COVERAGE.md.
