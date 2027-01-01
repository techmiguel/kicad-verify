# Changelog

## Unreleased

- PCB-DEC-001 reads capacitor values written without the F or in capitals ('10u', '4u7', '100NF'): '10u' was not recognised as bulk, and '100NF' was read as 100 uF and skipped. A larger capacitor behind a smaller one that sits within reach of the same pin is the next stage of a filter (Infineon's 100 nF, 1 uF, 10 uF lane per radar domain) and is left alone, as is an ESD array's VBUS pin as the pin to reach. On Stillpoint, 16 findings become 6, all on three of the radar's domains; over the public bench boards 162 become 118, and guitarpedalstm32 gains one real 100 nF capacitor 7 to 10 mm from its pin.

- `ship` keeps the rotation the designer's own placement file gives a part at the same place and side, and says so: on smartRele v3.1 the package's CPL is now the one its working JLCPCB order used, all 32 lines (K1: 270 in KiCad, 180 in the order).
- A clock oscillator drawn on a 4-pad crystal footprint (an oscillator library symbol, "oscillator" or XO in its description, or a supply, output or enable pin) is not judged as a crystal (CIR-XTAL-001); Stillpoint's 80 MHz KC2016K asked for load capacitors.
- PCB-GNDREF-001 counts nets, not findings, in its summary ("19 signal nets short over 16 routed" on Stillpoint was 11).

- Part data for any board (`kicadverify/partdata.py`): KiCad's own symbol libraries are indexed once per KiCad version (pins, alternate pin functions, default footprint, datasheet link), and each part's datasheet is found by its Datasheet field, the library symbol's link, a PDF shipped in the project or its LCSC number, downloaded once and cached across boards (`parts.fetch: false` turns downloads off). The datasheet's pin tables and pinout drawings are read from `pdftotext -layout` text.
- Datasheet extraction agent (`kicadverify/partfacts.py`): where the table reader cannot settle a part, `claude -p` reads the datasheet and returns each package's pins, each with a verbatim quote; a pin whose quote is not in the PDF's text, or does not hold its number and name, is dropped, so a misreading cannot reach a verdict. Facts are cached per datasheet and part (`parts.agent: off|auto|all`). Standing in for the agent on 10 datasheets shipped in bench projects: no pin kept wrong, 11 of 20 seeded pin swaps caught; five datasheets had no numbered pin table to read.
- PART-PINOUT-001 (new requirement, fab gate): an IC whose symbol numbers its pins differently from the KiCad library symbol of the same part number or from its datasheet's pin table (a swap or rotation among pins both name), or a transistor on a SOT-223, SOT-89, DPAK or D2PAK footprint whose tab pad is not the drain or collector.
- PART-PKG-001 (new requirement, fab gate): a chip resistor or capacitor whose part number codes another case size than its footprint, in any part-number field.
- CIR-ROLE-001 (new requirement, fab gate): bus signals wired to their partner (SDA to SCL, D+ to D-, MOSI to MISO, TX to TX), also through one small series resistor; MCU pins judged by the functions KiCad's library symbol lists for them, found even when the board draws its own symbol of the chip; RP2040 and Pico GPIOs by their fixed I2C and UART functions; nets named for one signal that reach only its partner; loads on the ESP32's input-only pins; LEDs reversed on a MAX7219 matrix.
- PART-PINOUT-001 also compares parts that are not in KiCad's library, or not in the board's package, with how the library numbers every part with the same pin names in that package (a simulation NPN symbol, 1=C 2=B 3=E, on a SOT-23 where all 75 library transistors are 1=B 2=E 3=C; a quad op-amp with + and - swapped in two units) and with the part's own variants in that package (an L7805 symbol on a SOT-89, where the 78L05 is 1=OUT 3=IN). Only a clear majority counts, and never when some library part is numbered like the symbol. A value that only names a generic symbol (Q_PMOS_GDS) is no longer taken for the part.
- PART-PKG-001 also finds a power part the library offers only in TO-220, TO-247, DPAK or D2PAK on a TO-92, SOT-23 or SOD footprint; a D-sub symbol of one gender on the other's footprint; an IC on the back copper whose pads are not mirrored; pads inside an exposed pad that the symbol does not list, which get no net; the lead pitch and span the extraction agent reads from the datasheet's dimension table against the footprint's pads (numbers must be quoted from the PDF's text); and warns when the library draws the part in another SOIC or SSOP body width.
- CIR-ROLE-001 also finds an SPI peripheral's SDI or SDO on the controller's other line (pins named PC11_SPI_MISO are read too), QSPI and memory lines whose net number is not the pin's (a warning for a data swap inside one SDRAM byte lane; one offset on every line, as word-addressed memories have, is left alone), a 6-pin FTDI header with TX and RX crossed, the two poles of a relay that switch the halves of a pair wired to different contacts, ESP8266 and ESP32 module flash pins wired to other parts and boot straps held the wrong way, ESP32-S2 GPIO46 driving a load, I2C lines without a pull-up (a warning when the line leaves the board), a battery or thermistor divider on a pin without an ADC input and on the ESP32-C3's ADC2, and a net name that crosses SDA and SCL at a connector (MAG-SCL into the sensor's SDA is now a FAIL: the name is what the other board drives).
- CIR-PIN-001 (new requirement, fab gate): a regulator's enable pin left unconnected, both crystal pins of a chip without its own oscillator left open, a USB-C sink's CC pull-down other than 5.1 kohm.
- CIR-POL-001 also finds a one-way TVS or zener with its cathode on ground or on a negative rail, and polarized capacitors drawn with rescued (CP_Small-Device) symbols or on CP_ footprints.
- KiCad 10 netlists write a pin's number after its name ("SDA_5"); kicad-verify now reads the name alone.
- `ship` on a project without a board file says so instead of crashing.
- The GitHub Action copies KiCad's symbol libraries out of the KiCad image for the part checks.
- Errata bench, re-run with these checks: 18 of 57 (13 of 19 in the stated coverage). Two corrections to the first run: bled#42 is excluded (the board it reports is not in the repository at that commit) and sisuassistant#279 was already caught by 0.11.0 but its pattern did not match the finding's words. The 18 are not independent of the errata the checks were written from. On 35 held-out errata chosen and labelled before the run, the same code catches 3 of 34 (3 of 16 in coverage); that is the honest figure. On the 53 public bench boards nothing changes (recall 61 of 62, noise 0 of 20, 0 of 13 controls with a false FAIL) except two unlabelled FAILs that are real: 55 capacitors on 0805 pads whose part numbers are 0603 and 0402 parts, and a net named BME280_SDA on the sensor's clock pin.
- Two more rounds against held-out errata. Second set (35, chosen before the run): 3 of 34 at first, 14 of 34 after its misses were worked on. Third set (36, chosen and labelled by a reviewer that did not read the code, run once with the checks frozen): 1 of 36, the independent figure for the second round's code; 8 of 36 after its misses were worked on. The first 57 errata still give 18, none lost; the public bench is unchanged.
- What a new user sees first. `ship` was run, as someone new would run it, with no configuration, on the 12 public boards their owners report fabricated and working: all 12 came out NOT READY with 4 to 13 blockers each, most of them questions the board could answer itself or warnings shown as defects, each blocker a one-line summary without its findings. Now:
  - `ship` lists each blocker with its findings and the key of each (FAIL first), in three groups: failed requirements to fix, requirements with warnings to review, and checks waiting on an input or a decision. The manifest records them as `blockers`.
  - `kicadverify accept KEY ... --reason ... --by ...` writes one waiver per finding to waivers.yaml (keeping its comments); `--check ID` takes every finding and unchecked item of a requirement, `--warnings` every warning that blocks the fab gate but never a FAIL. Keys from a report of an earlier design are refused.
  - Requirements that only compare what the designer declares are listed as not checked when nothing is declared, with the reason, instead of blocking: PCB-PINS-001 without critical pins in pins.yaml (every IC's pinout is still checked by PART-PINOUT-001) and PCB-HOLE-001 without params.mounting_holes. `ship` prints them under "Not checked on this board".
  - ISO-SEP-001 passes with no barrier declared when nothing on the board points to more than 60 V (net names for mains or a voltage over 60 V; relays, triacs, AC-DC modules, varistors, X/Y capacitors, transformers, offline converters, mains-pitch terminal blocks), and otherwise names what it saw. PCB-KEEPOUT-001 passes on a board without mounting holes.
  - Every footprint library shipped with KiCad 10 is approved by default (was a partial list), and a footprint with no copper pad (a logo, a CE mark) needs no approval.
  - Fewer false findings: an unused pin (NC, a USB-C receptacle's SBU) left open needs no pad, and pads a KiCad library symbol leaves out on the footprint it names are the library's choice (PCB-PINMAP-001); ink that only grazes a pad edge is a note and ink on a mounting hole's ring a warning (PCB-SILK-001); custom pads the silkscreen check cannot read are covered by kicad-cli DRC when the project's DRC reports silk over copper; a net carried by copper pour is not a width gap (PCB-WIDTH-001); a full-speed USB pair's unmatched layer change is not reported (PCB-USB-001); under `ship`, a zone saved unfilled that KiCad's refill fills is a note, since the package is plotted after the refill (PCB-ZONE-001); a board where no part carries a part number is one finding, not one per part (FAB-PKG-001); addressable LEDs (WS2812, SK6812) are not judged as two-terminal diodes (CIR-POL-001); bypass capacitor distance (PCB-DEC-001) blocks the release gate, not fab, since 8 of the 12 working boards put one beyond 5 mm.
  - CIR-ROLE-001's summary counts crossed signals apart from bus signals to confirm.
  - On the same 12 boards: about 5 blockers each instead of about 10, most of the rest errors KiCad's own DRC reports, schematic/PCB differences and footprints from project libraries to approve; one board (takto-one) reaches READY after accepting two pull-up warnings, smartRele asks only for its mains barriers.
- Rail voltages carry through 0 ohm links, closed jumpers, ferrites and fuses (never diodes, never open jumpers), so capacitor ratings and LED currents behind them are judged, and CIR-REG-001 compares a regulator's output with the rail named across them; a rail no name gives a voltage to is a note, not a gap.
- Checks written from the fourth held-out set's misses, after its one first run (each also run over 56 public bench boards and 125 boards of the earlier errata, every new FAIL read by hand):
  - CIR-POL-001: a low-side N-MOSFET with its drain on ground and its source on the load, and a reverse-polarity P-MOSFET (gate to ground) with its source on the input connector; both are defeated by their body diode. Back-to-back pairs (common source or drain) are left alone. Beyond the errata it found a shield board with 22 output MOSFETs fitted that way, which its owner later fixed ("swapped the 2N7002 drain and source").
  - CIR-PIN-001: a low-side N-MOSFET whose gate only a connector drives, with no pull-down; one of a chip's twin supply pins (GND, VSS, VDD, VCC) left open while another is connected (a warning on a module, or for a passive pin).
  - CIR-ROLE-001: a net named for a chip select, an interrupt or a reset that reaches a peripheral's pin of another of those (LORA_IRQ on a radio's NSS) and none of its own.
  - PART-PINOUT-001 reads an isolated converter's and an AC-DC module's pin names (Vo+ and +Vout, AC1 and AC/L) as the same pins, so a custom HLK-PM01 symbol with its outputs swapped is compared with KiCad's.
- Fourth held-out errata set: 41 errata from 40 repositories, chosen and labelled by a reviewer that did not read the code, run once with the checks frozen at main (fabbf63): 11 of 41 caught (11 of 33 in the stated coverage, 0 of 8 outside it, 5 of 22 found on a fabricated board), 4 more named only in a warning. That is the independent figure for the code on main at that commit; the families of this set overlapped more with the checks already written (crossed I2C, USB-C CC) than the third set's did.

## 0.11.0 — 2026-12-31

- `kicadverify mcp`: an MCP server (stdio) with the tools `verify`, `ship`, `explain` and `checks`, for agents that design boards with other MCP servers. Register it with `claude mcp add kicad-verify -- kicadverify mcp`.
- `ship` separates what it found from what it could not decide: "N defects found" (FAILED) and "N checks waiting on an input or a decision of yours" (NOT_VERIFIABLE). On the 58 errata boards, shipped with no configuration, the median board had 5 of the first and 6.5 of the second, and three of the second (critical pins, mounting holes, isolation barriers) on every board.
- `kicadverify exclude ID --reason ... --by ...` records that a requirement does not apply to the board in requirements.yaml (`disable:`), with who and when, keeping the file's comments; every report lists it.
- PCB-POLPAD-001 (new requirement, fab gate): a diode or LED on a KiCad-library footprint whose symbol puts the anode on pin 1, or a polarized capacitor with - on pin 1, is placed reversed, while the schematic reads right (public erratum pocketune-88#1: all five diodes).
- A USB-C sink whose CC pins have no 5.1k pull-down (kicad-happy KH-UC-003) now fails instead of warning, unless an IC sits on the CC line (a PMIC, charger or PD sink that sets Rd itself; four such boards on the public bench stay warnings).
- Written after the errata run and re-scored on it in fast mode, these two catch 3 more errata (pocketune-88#1, USB2CAN_HW#2, BrodBoost-C#2): 8 of 58. That figure is not independent of the errata it was learned from; the next errata set measures it. Neither adds a FAIL on the 53 public bench boards except one (a USB-C sink with 10k on CC, out of the 5.1k specification).
- Errata bench (`bench/errata.yaml`, `bench/errata.py`): 58 defects reported in public KiCad repositories, each board shipped at the commit before its report, families and coverage pre-registered, catches confirmed by hand. First result: 5 of 58 caught (5 of 20 in the stated coverage, 0 of 38 outside it).
- KiCad plugin (`plugin/`, KiCad 9+ IPC API): a "Check before ordering" button in the PCB editor runs `ship` on the saved board and opens READY or NOT READY with what to fix in the browser; `plugin/build_pcm.py` builds the Plugin and Content Manager zip.
- GitHub Action (`action.yml`): `uses: techmiguel/kicad-verify@vX` runs `verify`, `ship` or `pr-comment` on a board with kicad-cli from the KiCad image, with the verdict as an output, the report in the job summary and the package as an artifact. A workflow self-tests it on the reference board (READY, NOT READY with a reversed LED, fab gate PASS).

## 0.10.0 — 2026-12-30
**New: ready to order** (milestone M2.5)
- `kicadverify ship PATH --fab jlcpcb|pcbway [--no-assembly]` answers READY or NOT READY. It builds the
  package from the board (Gerbers with zones refilled, Excellon drill files, a BOM of the fitted parts
  with the fab's part number from the footprint, its symbol or the designer's BOM, a CPL with every
  ordered part at its pad centre), runs the full verification against it, and reads the zip back
  (FAB-PKG-001). READY needs the fab gate, a confirmed fab profile and kicad-cli; each blocker comes
  with what to do. `ship.json` records the verdict, the sha256 of every file and what READY does not
  cover.
- Fab profiles for JLCPCB and PCBWay, 1-2 layers and multilayer, at the base price, read from each fab's
  capability page on 2026-12-30. The JLCPCB 1-2 layer values change: track and spacing 0.10 mm (was
  0.127), vias from 0.2 mm with a 0.45 mm pad (was 0.3/0.5), copper to edge 0.2 mm (was 0.3), board up
  to 670 x 600 mm. A profile whose `checked` date is more than 183 days old is unconfirmed again.
- `bench/seed.py` plants 14 kinds of defect, one at a time, in each negative control and counts how many
  `ship` stops (174 of 174 on 2026-12-30, 95% interval 98 to 100%).

**Fixed** (the last false FAILs on the bench's negative controls, 15 on 4 boards)
- FAB-CPL-001: KiCad's top and bottom placement files are read as one placement file; a CPL line for a
  part the PCB marks DNP and the BOM does not order warns, since the fab places only what the BOM orders.
- PCB-DRC-001 (full mode): a courtyard overlap where the two parts' bodies do not meet, and a keep-out
  hit only by holes with no copper, are warnings.
- PCB-PARITY-001: a part DNP on the PCB but fitted in the schematic fails (the fab would leave it off).

**Fixed** (false alarms found by labelling every FAIL on 37 third-party boards for the public bench)
- A checker that crashes no longer takes the other checks of its group with it, and a missing
  kicad-cli leaves the netlist checks not verifiable instead of failing them.
- USB: a pair whose chips are all full-speed (CH340, CP210x, ESP32-S2/S3/C3/C6, RP2040, nRF52840,
  STM32F0/F1/L0 and others) is judged against a full-speed budget (`params.pcb.usb_fs_skew_mm`,
  15 mm) and warns beyond it; the December skew "defects" on four boards were all full speed.
- Fabrication outputs: exports of other revisions (a `revisions/` folder, a file named for another
  rev) are not compared with this board; Gerbers exported with another origin match; region
  contours (zone fills) are left out of the freshness comparison, because their vertices move
  between KiCad releases; an unversioned stale archive beside a matching one still fails.
- BOM and CPL: a `Refs` column names the parts and a CSV with no designators is not a BOM; parts
  excluded from position files are not expected in the CPL; a supplier's package name warns; a
  grouped line listing several library footprints matches any of them; a part valued DNP, NC or
  similar may be left out of the BOM or listed for the fab to skip.
- PCB-PARITY-001: the same part with more said on one side ('10uF' against '10uF 25V') warns.
- PCB-PINMAP-001: merged connector contacts and spare pads warn, each on its own line.
- PCB-KEEPOUT-001: a track under a screw head, covered by solder mask, warns (a pad or a via there
  still fails); tooling holes have no keep-out; ground copper under an unplated hole warns.
- PCB-ZONE-001: a zone saved without its fill, or an island as saved in fast mode, warns; the
  full mode's refill decides.
- PCB-SILK-001: a pad tented on one side is not exposed on that side.
- PCB-DRC-001 (full mode): a clearance inside one footprint, a thermal relief with fewer spokes
  than asked but still connected, a violation within 5 µm of its rule, and an SMD part with plated
  pegs or thermal vias that KiCad calls through-hole are warnings.
- PCB-ERC-001 (full mode): a power symbol on a rail a connector feeds, one symbol's ground pins
  drawn as power outputs, an input driven by an unspecified or bidirectional pin, a power symbol
  alone on its net and two same-named hierarchical labels on one sheet are drawing hygiene.
- Circuit: HT75xx regulators read as their volts; a bridge rectifier is not one diode; a rail
  written A-2V5 is negative, and an LED from ground to a negative rail is not reversed.
- kicad-happy: an SPI pair read as I2C needs no pull-up; I2C lines with a resistor to a rail
  kicad-happy does not read are suppressed, and a bus that leaves the board through a connector
  warns; a free pin needs no track; generic DFM limits warn.

**New**
- The public bench (milestone M2): `bench/boards.yaml` holds 43 third-party boards pinned by
  commit, 13 of them negative controls (fabricated and reported working by their owners, with the
  owner's words in `verdict_source`), and takes in the ten examples with `include:`. Every label
  carries its evidence and the date it was checked; `require_evidence: true` refuses one without.
- `kicadverify bench --results docs/RESULTS.md` writes recall over defect labels, the FAIL rate on
  noise labels and false FAILs per negative control, each with a 95% Wilson interval, per family
  and per KiCad version, with the bench commit and the KiCad version.
- Negative controls count false FAILs per finding, may carry noise labels (a leaked one counts as
  a false FAIL), and take a tolerance per mode. A defect label marked `known_miss` (found without
  the tool, not seen by any check yet) counts in the recall as missed without failing the bench.
- Bench manifests: `kicad:` per board, `sparse:` for a sparse clone, a full-mode run whose engine
  produced no report is an error, not a clean board.
- CI runs the public bench in fast mode on every change to the checks and fails on a lost defect
  label or a new noise FAIL.

### Earlier in this release
**Fixed** (false alarms found by labelling every FAIL on the ten example boards)
- Boards saved by KiCad 6 and 7 keep a footprint's reference and value in `fp_text`; they were read
  as "?" for every footprint (ulx3s), which broke the BOM, CPL and silkscreen checks on them.
- PCB-ZONE-001 read fills as unconnected islands that KiCad's refill keeps (nine on five boards):
  vias now count with their ring, tracks with their width and only on the fill's layer, and fills
  of one net on one layer that meet are one piece of copper. A track on another layer no longer
  connects a pour.
- PCB-SILK-001 compared only a pad's corners with each silkscreen line and missed lines crossing a
  pad between them (five SOIC and SOT-23 outlines on DSP-ADAU1452). The stroke is now sampled;
  ink whose centre line enters the copper fails, a stroke that only grazes the pad edge with half
  its width warns, and identical strokes of one footprint are one finding.
- PCB-PARITY-001: a part annotated differently on each side (OpenEVSE's DC_RELAY0 against
  DC_RELAY) is one warning instead of two missing parts and a net difference per pin, and netless
  fiducials from a project library are PCB-only parts.
- FAB-BOM-001 and FAB-CPL-001 no longer pick exports from folders named old, archive, obsolete,
  deprecated, backup or previous (ulx3s's 3.0.3 BOMs under `old/`), and a BOM's package shorthand
  (603, SOD-323) matches the footprint that carries it.
- PCB-DIFF-001 skips a pair found by name whose lines end on one pad each and carry no copper
  (sergei's spare FPGA outputs): there is nothing to route.
- PCB-ERC-001 (full mode) gated on everything KiCad lists, warnings included. It now gates only
  on KiCad's errors; a power input on a net that another pin already feeds (a missing PWR_FLAG),
  a part's own repeated power pins, a PWR_FLAG on a driven rail and a pin reported alone on its
  net are drawing hygiene, and so is a sheet pin with no label inside and no wire outside (KiCad
  reports it twice). Sheet pin names quoted by KiCad 10.0.9 are read.
- PCB-DRC-001 and PCB-CONN-001 (full mode): a board whose project stores no design rules (ulx3s
  ships a KiCad 5 `.pro`) is checked against KiCad's defaults, so its rule findings warn and say
  so instead of failing; two zones of the same net that intersect warn.
- KH-GR-005, kicad-happy's count of closed outline contours, warns: it counts a round outline
  drawn as arcs (OhMyOmi) as open.

**New**
- A violation can carry its own status, so a WARN-level line (renamed net, edge graze) inside a
  failing check is judged as a warning by the bench and the agent review.
- Bench manifests: a relative `root:` resolves against the manifest's folder; boards can pin
  `commit:` and `kicadverify bench --fetch` clones the pinned sources; `intended` labels account
  for findings the designer chose; `strict: true` fails a board on any FAIL without a label.
- `bench/examples.yaml`: every FAIL on the ten example boards labelled by hand, run strict in CI.
  Labels can name a mode (`mode: full`), and the ERC and DRC findings of full mode are labelled
  too.
- `bench/boards.yaml` pins every board to a commit; `kicadverify bench bench/boards.yaml --fetch`
  rebuilds that bench from a fresh clone (sources go to `.bench-pool/`, ignored by git).

## 0.9.0 — 2026-12-22
**New**
- `kicadverify diff REV_A REV_B`: runs the verifiers on two revisions of the
  project and reports what the change introduced, resolved or moved (each
  finding named, not just counts). `--fast` skips ERC/DRC, Gerber re-plot and
  STEP export for cheap geometry-level runs.
- Controlled-impedance estimation (PCB-IMP-001): differential pair widths read
  from the board's own layer stackup, a width-symmetry audit between pair
  members, estimates with a real stackup, and the stackup captured in the
  result context so the agent sees the geometry behind the number.
- PCB-SILK-002: silkscreen text placed over pads, vias or thermal reliefs that
  survives to the assembled board.
- CIR-ERCSET-001: audits the project's own ERC and DRC settings. Rules the
  project muted back to the tool defaults are recorded in detail instead of
  flagged; exclusions without a comment still are.
- Agent review verdicts carry a severity: critical, functional, quality, advisory. The
  summary leads with severity counts, so a board with no critical finding reads that way
  first, and the agent can set the severity itself; an unlabelled real defect takes the
  check's known default, else functional.
- Agentic review: `kicadverify agent-review PATH` runs the deterministic verify, then one agent
  session (the `claude` CLI, as `review` uses) over the findings. The agent builds its own
  context in the review workspace (design context, datasheet text, project files) and classifies
  every finding: real_defect, noise, intended_design or needs_human, each with file+quote
  citations the harness validates verbatim; an unproven classification degrades to needs_human.
  The finding's measurement is fixed: the agent judges it, never rewrites it. The report lands
  in `review/agent_review.json` and `.md` with the session's tokens and cost. `--fix` applies
  validated real_defect fixes to a copy of the project and re-runs the full verifier on the copy
  as the gate: fixed findings gone and no new finding, or the copy is discarded.
- A hand-verified verdict bench: `kicadverify bench <manifest>` runs a folder of boards
  against a manifest of labels (known defects, known noise, negative controls) and reports
  recall, known noise still FAILing, and unlabelled findings, so every change is judged
  against boards whose verdicts were confirmed by hand.
- Zone fill islands are judged by KiCad's own refill. When the engine can run KiCad's
  `pcbnew` module, committed fill islands that KiCad's zone filler keeps are reported as
  notes with a WARN, not FAILs; an island the filler removes still fails. Every verdict
  names what it compared (`kept`, `removed`), the refilled copy is cached next to the
  report, and `verify.refill: off` disables the pass.

- Second-source verification: findings the engine also reports are tagged `[confirmed by kicad-cli
  DRC]` in the report, so agreement between the two independent readers is visible. The pass reuses
  the engine JSON the full run already keeps next to the report; `verify.second_source: off`
  disables it.

- Disagreement pass: the engine's DRC enumerates every unrouted connection, so a net it does not
  list is affirmatively routed, not merely unconfirmed. A claim it rules out is tagged
  `[kicad-cli DRC: net routed, contradicts]`, and a finding whose every claim is ruled out
  (kicad-happy RT-001 on PocketMage's keyboard board, for example) is demoted to a warning. No
  engine evidence still means nothing; the same `verify.second_source` switch governs both passes.

- On engines older than KiCad 10 the DRC call printed usage instead of a report (the
  `--severity-all` flag set is KiCad 10-only), which silently disabled the second-source oracle;
  the call now retries with the flags every version accepts.

- Committed copper pours count as routing copper. `board.load()` captures filled polygons on copper
  layers that carry a net, `board.net_copper()` returns every source of copper for one net (track
  length per layer, via count, pour layers), and `power_width` reports a power net routed only by a
  pour as examined with a coverage note instead of unrouted.

- ERC's `hier_label_mismatch` is judged by consequence: a sheet pin that is not wired on the parent
  sheet is drawing hygiene (PCB-HYGIENE-001); a wired pin whose label vanished stays a connection
  error. Extra ERC hygiene types are configurable with `params.erc_hygiene_types`.

- `verify.embedded_symbols()` reads symbol pins from the schematic's own `lib_symbols` block, for
  checks that need pin names or counts straight from the copy the schematic was drawn against.

**Changed**
- PCB-USB-001 routed-length metric: each distinct segment of a differential
  pair counts once instead of once per route entry, while real detours still
  count, so the skew number no longer inflates when the pair is drawn as
  repeated route entries.

**Tests**
- `tests/test_verify.py` locks out the false-positive classes behind each change: pour-only power
  nets, unwired versus wired sheet pins (probed on the reference fixture), symbol pin counts from
  the embedded library, and the gate's tagging and off switch. The two ERC end-to-end tests need
  kicad-cli; they run wherever the engine is available and skip otherwise.

**Fixed**
- CIR-XTAL-001 read a ferrite bead as a crystal when its value quoted an impedance at a
  frequency (600R@100MHz): DSP-ADAU1452's five beads were "crystals" and one failed for want
  of load capacitors. Values with an `@` or `ohm`, ferrite and inductor footprints, and L, FB
  and FL references are no longer crystals.
- PCB-PARITY-001 reported a net renamed in the schematic but not on the PCB as one difference
  per pin. When both names hold the same pins (two or more), it is now one warning per net
  ("same pins, rename not applied to the PCB"); DSP-ADAU1452 goes from 101 differences to 7
  real ones and 38 renamed nets. A rename with any pin moved is still a difference.
- Five example configs (blaustahl, einszeit, floptini, sergei, werkzeug) had been initialised
  with a sibling board's BOM and CPL, so their baselines locked in false FAB-BOM-001 and
  FAB-CPL-001 failures. The configs no longer name them and the baselines were regenerated.
- CI ran only two of the seven unit test files; it now runs every test file except the
  kicad-cli integration tests, which run in the integration job together with
  `tests/test_verify.py`.
- kicad-happy's LR-001 flagged a multi-colour LED with per-channel resistors (common anode or
  cathode, e.g. an RGB LED whose each cathode goes through its own resistor to an MCU pin) as
  "no current-limiting resistor": the rule assumes a two-pin LED and looks for the resistor on
  the power-rail side. A flagged LED is now cross-checked against the circuit netlist CIR-LED-001
  computes from: when every colour channel has a series resistor whose far end is driven (rail,
  logic output or switch), the finding is dropped with the reason in the report detail; a channel
  with no series resistor, or one ending on an undriven net, keeps the finding. Other rules'
  default severities are unchanged, and without a netlist the finding is kept.
- Gerbers exported without X2 attributes (KiCad's "Use extended X2 format" off, as JLCPCB asks)
  were read as empty: FAB-GERBER-001 failed and FAB-STALE-001 could not compare. Attributes written
  as `G04 #@!` comments are now read like the X2 form.
- PCB-DRILL-001 compared an oval slot's long side with its pad's short side and failed USB-C shell
  slots that keep their annular ring; sides are now compared short with short and long with long.

## 0.8.0 — 2026-12-20
**New**
- The PR bot: `kicadverify pr-comment` (wired by `init --ci github-pr`) verifies the boards a pull
  request actually changes and posts the findings - the gate verdict, the blockers and what it could
  not check - as one PR comment that updates itself on every push instead of piling up comments. It
  runs in GitHub Actions with the default token (`pull-requests: write`) and only reports;
  `--fail-on-blocked` makes the job red when the gate does not pass.

- PCB-USB-001 checks each USB data pair as a matched set: routed length within the skew budget
  (`params.pcb.usb_skew_mm`, 1.5 mm default, sized for full-speed USB; a high-speed design sets its
  own tighter budget), the same number of vias and the same layers on both
  lines. Pairs are matched by name (D+/D-, DP/DM, USB_D_P, USB0_DP...); a pair under another naming
  is declared in `params.pcb.usb_pairs`.

- PCB-SILK-001 flags silkscreen graphics that cover exposed copper pads (footprint art and
  board-level art on F.SilkS and B.SilkS): each finding names the item and the pads it touches,
  so ink thinning the solder is caught in fast mode, before the fab's DFM review. A deliberate
  overlap (a label printed across connector pads) is accepted per pad or footprint in
  `params.pcb.silk_pads_ok`; pad shapes the check does not parse are counted as unchecked
  coverage instead of being guessed.

- CIR-XTAL-001 checks crystals on the schematic netlist: both load capacitors present and
  reaching ground, the two pins not shorted onto one net, no unconnected pin, and a declared
  load capacitance (`crystal_cl`: ref to CL in pF) verified against 2 x (CL - stray,
  `crystal_cstray_pf` 3 pF) within `crystal_cl_tol` 30%. Oscillator modules and resonators
  (built-in caps) are skipped; a crystal wired without ground-referenced load caps by design
  is declared in `xtal_no_caps`.

- PCB-DRILL-001 compares every drilled hole with its pad: a round drill at or wider than
  the pad's narrowest side, a slot wider or longer than its pad, or a via whose drill fills
  its annulus leaves no annular ring and the fab rejects the board (or etches the pad away).
  Mounting-hole pads are skipped; drill position is not modelled (KiCad centres the hole),
  annulus width below the fab minimum stays FAB-RULES-001/DRC territory.

- PCB-ZONE-001 checks the plane story as drawn: every copper zone carries a net, is filled
  on each copper layer it claims, and every fill touches a pad, track or via of that net.
  An unconnected island or an unfilled zone in the file is copper the next DRC refill
  deletes from the Gerbers. Keepout zones are skipped.

**Changed**
- PCB-FOOT-001 now ships the standard KiCad library prefixes as pre-approved defaults
  (`kicadverify/data/approved_footprints_default.txt`): a design without a project list only gets
  flagged for footprints beyond those defaults, and a project list adds to or narrows them as before.

**Fixed**
- PCB-ZONE-001 no longer flags an unconnected island where a fill connects through thermal-relief
  spokes: the pad centre sits in the fill's clearance hole, so the check now judges the pad's
  copper outline and a track's whole run, not just pad centres and track ends.
- The CPL check no longer flags a part whose placement file carries the footprint origin while
  the pad centre sits elsewhere (a USB-C mid-mount at the board edge, a module with asymmetric
  pads): the placement invariant is the origin, so a line matching either reference passes, and
  a real mismatch now reports both distances.
- A bidirectional TVS (part number ending in digits + CA, e.g. SMBJ5.0CA, P6KE6.8CA) no longer
  reports a reversed clamp: a bidirectional part has no polarity to get wrong, so CIR-POL-001
  skips it instead of flagging the anode-on-rail orientation every board actually wants.
- A KiCad 5 project (`.pro`, no `.kicad_pro`) no longer fails dry: verify now names the file
  it found and says how to migrate it (open once in KiCad 6+ and save) before running again.
**Improved**
- Pads without a net can be declared once instead of being flagged every run: list them as
  `REF.pin` strings in `params.pcb.nc_pads` (pins left open on purpose, like unused connector
  pins) and PCB-PADNET-001 clears them while still reporting every other open pad.
- An LED with no series resistor now gets the resistor it needs: the report suggests the smallest
  E12 value that keeps the current at or under the target (`led_target_ma`, default 10 mA) from the
  estimated drive voltage, or says when no resistor value can light the LED from that rail.
- Parity no longer reports artwork and mechanical footprints (a logo with no pads, screw holes with
  unplated drills) as parts missing from the schematic: a footprint that carries no electrical
  connection cannot create a schematic/PCB difference. Parts with nets, connectors included, are
  still reported.
## 0.7.1 — 2026-12-20
**Fixed**
- The README demo GIF renders again on PyPI: the image now uses an absolute raw.githubusercontent URL instead of a repository-relative path, which PyPI cannot resolve.

## 0.7.0 — 2026-12-20
**New**
- Token usage accounting for AI-driven verification: the installed hooks record an up-front
  estimate of the context kicad-verify hands the agent (skill instructions, project config,
  hook and report text) and a running total of the session's actual consumption, read
  incrementally from the Claude Code transcript into `verification/pcb/usage.json`.
  `kicadverify tokens` prints the estimate against the running total; hook messages carry a
  one-line summary.

## 0.6.0 — 2026-10-08
Run on public KiCad 8/9/10 boards. Every finding was checked against pcbnew and the design files; findings that were checker bugs are fixed below, each with a regression test. Seeded bank unchanged: 21 of 23.

**Breaking**
- The policy digest changes: sign-offs made under 0.5.1 or earlier must be renewed.
- One board per verification. With several boards and none chosen, `init` lists them and exits 2, and `verify` reports DISCOVER FAIL. Choose one with `init PATH --board X.kicad_pro`.
- `min_power_width_mm` has no base default: declare `params.net_currents` or set the limit (see PCB-WIDTH-001 below).
- ERC/DRC waivers for library or off-grid findings are reported as stale: those findings moved to PCB-HYGIENE-001.

**New**
- BRD-LINK-001 checks declared board-to-board connections pin by pin on both schematics: voltage, role (ground, supply, signal), two outputs on one net, pin count. Declared in `params.interconnects`; excluded with a reason when nothing is declared.
- `kicadverify profiles --from FILE` builds a fab profile from the fab's own KiCad rules (`.kicad_pro`, KiCad 5 template `.kicad_pcb`, `.kicad_dru`), citing the source of each value.
- Built-in `oshpark-4-layer` profile (unconfirmed). No JLCPCB multilayer profile: the sources disagree; use `profiles --from` with JLCPCB's rules.
- PCB-WIDTH-001 checks current capacity with IPC-2221 for the currents in `params.net_currents` (exact name or `~regex`), using the stackup copper thickness. Dead-end stubs to one capacitor or test point are not judged. Without a current, a thin power track is a coverage gap that names the net and the pads it reaches.
- PCB-HYGIENE-001 (advisory): library-table and off-grid findings no longer block ERC/DRC. They depend on the machine, not the design.
- Gerber and drill zip archives are checked. Each export set (folder or archive) is compared with the board on its own and hashed into the release manifest.
- `init` finds fabrication outputs outside the KiCad folder (`hardware/fab/`), matched by board name.

**Blind spots fixed** (checks that passed without looking)
- KiCad ≤ 9 boards: track, via and zone nets were read as numbers, so ISO-SEP-001, PCB-WIDTH-001 and PCB-KEEPOUT-001 saw no named nets.
- Arc tracks were measured as their chord; a mains arc 1.8 mm from low voltage measured 7 mm.
- Negative rails (`-12V`) were read as positive.
- FAB-STALE-001 re-plotted with the board's last plot settings: after a PDF plot nothing was compared. Layers are now re-plotted explicitly as Gerber, compared in mm, mask and paste included.
- `pin_net` assertions fell back to the schematic net when the PCB pad had none.
- A failed reviewer run was reused by the next `release`.

**False FAILs fixed**
- FAB-DRILL-001: holes matched by rounding; now within 0.02 mm.
- FAB-DFM-001: slots measured as circles; via arrays in exposed pads judged as through-hole leads; 0.1 mil tolerance on fab limits (4 mil = 0.1016 mm); identical findings grouped.
- FAB-BOM-001 / FAB-CPL-001: grouped designators (`R1-3`), DNP columns, every part-number column, KiCad ASCII `.pos`, fiducials and padless parts, SMD-only placement files, best match among several files.
- PCB-PARITY-001 / PCB-PINMAP-001: auto-generated net names compared by pins; shared pads (KMR2); unconnected pins without a pad are warnings.
- PCB-MODEL-001 / PCB-PADNET-001 / PCB-KEEPOUT-001: logos and jumpers, mounting holes, pads that are no pin of the symbol, inner layers.
- Courtyard overlaps with a DNP alternative part are warnings.
- kicad-happy FD-001, PP-001 and VM-001 default to warn.
- A board at the top of a folder no longer picks up the Gerbers and drill files of another board in a sub-folder.
- A BOM whose rows end with a trailing comma no longer crashes the fabrication checks.
- `V-12V` is read as -12 V; `init --board` pre-fills outside outputs regardless of file-system order.

## 0.5.1 — 2026-10-07
Usability and code-health release; no verifier logic changes (seeded bank unchanged, 21 of 23).
- `kicadverify --version`; every command has a description in `--help`, listed in workflow order.
- A clear notice when `kicad-cli` is not found, instead of one `[Errno 2]` per requirement.
- Report summaries use singular and plural correctly ("1 polarity error", "3 DRC violations").
- CIR-LED-001 reports a reverse-biased LED as not lit instead of a negative current.
- Code checked with ruff in CI; tests also run on Python 3.13.
- README rewritten around a quick start with real output; docs/VERIFICATION.md shows a project fab profile for other fabs and layer counts.

## 0.5.0 — 2026-10-07
First tagged release: install a fixed version with `pip install "git+https://github.com/techmiguel/kicad-verify@v0.5.0"`.
- `init --ci github` pins the workflow to the kicad-verify version that wrote it (`@v<version>`) instead of the development branch.
- PCB-PARITY-001 compares component values between schematic and PCB. A value changed in only one of them (the board would be built with a value the circuit checks never saw) is FAILED and blocks every gate; each difference can be waived with a reason. Values are compared as numbers when both parse (`4k7` = `4.7k` = `4700`, `100n` = `100nF`, `220` = `220Ω`), the rest of the value (`10V`, `X7R`) as text ignoring case and spacing. Found by testing on smartRele: R9 changed to 330 Ω in the schematic alone passed the fab gate with only a kicad-happy warning.
- The requirement text of PCB-PARITY-001 now names values, so the policy digest changes: sign-offs made under 0.4.0 or earlier must be renewed.
- Seeded defect `value_R9_schematic_only` added to the bank (23 defects with the 0.4.0 isolation cases).
- False FAILs found by running on a second real board (private; 4 layers, BGA, RGB LED), all of which blocked the fab gate:
  - FAB-DRILL-001 counted a routed slot in the .drl (`G85`, KiCad's default slot mode) as a round hole, while slots on the PCB side were already skipped. Slots are now skipped on both sides.
  - kicad-happy KO-001 (via/track inside a rule area) ignores what the area forbids (vias flagged in areas with `vias allowed`) and LR-001 misses per-cathode resistors of RGB LEDs: both default to warn. KiCad DRC enforces rule areas (PCB-DRC-001) and CIR-LED-001 computes LED current.
- CIR-POL-001 and CIR-LED-001 handle multi-colour LEDs (common anode `A` + `RK/GK/BK`, or common cathode `RA/GA/BA` + `K`): one channel per colour, with the colour's forward voltage. They were NOT_VERIFIABLE (pins not named A/K).
- CIR-LED-001 no longer follows resistors on an LED pin that sits straight on a rail (a pull-up on +3V3 next to a common anode is not a series resistor).

## 0.4.0 — 2026-10-06
- ISO-SEP-001: copper separation across declared isolation barriers (mains to low voltage, line to neutral...), selected by net class (from the `.kicad_pro` patterns) or nets, measured per copper layer over tracks, vias, pads and zone fills, independently of the board's DRC rules. A shortfall on a board with cutouts or slots is NOT_VERIFIABLE (creepage around slots is not computed). The required distances and their sources are declared by the project; none are shipped. Breaking: projects without a hazardous voltage exclude the requirement with that reason, otherwise it is NOT_VERIFIABLE at the fab gate.
- Seeded bank: ground copper 2.8 mm from mains with and without the designer's mains rule in `.kicad_dru`; without it the DRC requirement stays VERIFIED and only ISO-SEP-001 fails. 20 of 22 defects block the fab gate.

## 0.3.0 — 2026-10-06
Provenance: the system can show exactly what it verified, what it could not verify, under which policy and tool versions, over which artifacts and against which design intent.
- `provenance` block in every report: policy digest with one digest per component (requirements, params, gates, waivers, exclusions, fab profile, verifier registry, reviewer prompt, pins) and the hashed policy files; tools (kicad-verify version, code digest and git commit, kicad-cli, kicad-happy pinned tag and installed commit, Python, platform, CI variables); every artifact (design, fabrication, datasheets, config) with SHA-256; the design intent (declared and empty fields, context files). Markdown report gains a Provenance table.
- GEN-INTENT-001: the design intent must be declared; each empty field of design_intent.md is a coverage gap (NOT_VERIFIABLE at the release gate).
- The independent review is reused only while the design hash and the review key (requirements, design intent, datasheets, reviewer prompt) are unchanged; the review report records the bundle digest, the `claude` CLI version and the model that answered.
- In-toto attestations (`verify --attest`, always on for `release`), signable with `ssh-keygen -Y sign` (`--sign-key`, `KICAD_VERIFY_SIGN_KEY`); `check-attestation` verifies the signature and recomputes every digest against the files on disk; `explain <REQ>` prints the chain of proof behind one verdict.
- Human sign-offs are bound to the policy digest as well as the design hash: a sign-off made under another policy is NOT_RUN, naming the policy components that changed. Breaking: sign-offs from 0.2 must be renewed.
- Release manifest records the policy, intent and artifacts digests and the attestation.

## 0.2.0 — 2026-10-06
From a verification gate to a requirements-based verification framework.
- Every requirement has a source (`kind`, `ref`, `url`, `confirmed`), a method (auto / model / human), the verifiers that decide it (`verified_by`), an acceptance criterion and a gate, and ends VERIFIED, FAILED, NOT_VERIFIABLE or NOT_RUN. Nothing is VERIFIED by default.
- Explicit coverage: every verifier reports `checked/total` items and the items it could not check; partial coverage is NOT_VERIFIABLE until each gap is waived by a person. A verifier registry (`data/checks.yaml`) states what each one covers and does not; docs/COVERAGE.md is generated from it.
- Evidence: input files hashed with SHA-256, raw ERC/DRC JSON kept in `reports/evidence/`, reviewer quotes with the hashed cited file, sign-offs with outcome (`--fail`) and design hash.
- Gates `dev`, `fab` (ready to fabricate) and `release`, with configurable policies; `verify --gate`. Error-severity FAILED blocks every gate.
- Manufacturability against a target fab profile: FAB-RULES-001 (board rules at least as strict as the fab, so a clean DRC means manufacturable spacing) and FAB-DFM-001 (measured tracks, vias, holes, annular rings, hole-to-hole, copper to edge including zones, board size, layers, thickness). Built-in JLCPCB profile, marked unconfirmed.
- Declarative project assertions (`check:` with pin_net, value, footprint, field, net_exists, board_size, layer_count, track_width).
- GEN-TRACE-001: a verifier result outside every requirement that reports a defect fails the gates.
- Waivers keep the waived items as deviations (reason, date, author, expiry), apply to coverage gaps too, and stale waivers are reported.
- The reviewer's verdicts map to the four states (an unproven PASS is NOT_VERIFIABLE, not FAIL); a review is reused while the design hash and the reviewed requirement set are unchanged.
- Reports: Markdown traceability matrix with the blockers and the action for each, JUnit XML, JSON schema `kicad-verify/verification-report@2`.
- `release` writes a manifest with the SHA-256 of every design, fabrication and config file and every verdict; `audit` detects any later change.
- `init --ci github` writes a GitHub Actions workflow (kicad-cli from the official KiCad image); the repository's own CI runs the integration tests the same way.
- Commands: `requirements --lint/--markdown`, `checks`, `profiles`, `audit`; `disable:` entries take a reason; `params.fab.assembly: false` excludes BOM/CPL requirements.
- Fixes: FAB-STALE-001 reported PASS when kicad-cli produced no Gerbers to compare with; an empty plotted layer is no longer a missing export.
- Breaking: the design hash is now SHA-256 and includes `.kicad_pro` and `.kicad_dru` (design rules), so 0.1 sign-offs must be renewed; missing inputs (pins.yaml, mounting holes, outputs) are NOT_VERIFIABLE instead of SKIP and block the fab gate until provided or excluded with a reason.
- Seeded bank: reference configuration for the fixture, fab gate and requirement verdict per defect, two new defects (relaxed clearance rules, 0.1 mm track). Measured with KiCad 10.0.6: 18 of 20 defects block the fab gate; the unmodified board passes it.

## 0.1.0 — 2026-10-06
First public release.
- Deterministic gate: kicad-cli ERC/DRC, schematic/PCB parity and symbol-pin/pad mapping, board checks (approved footprints, 3D models, pad nets, power track width, critical pins, mounting holes and keep-out), circuit checks (polarity, fixed regulators, LED and BJT base current, floating enable/reset pins), kicad-happy v2.3.1 detectors, and fabrication outputs re-derived from the board (Gerber freshness, drill, BOM, CPL).
- Independent reviewer in a clean `claude -p` session with evidence re-checked against the cited files.
- Human sign-offs bound to the design content hash; `release` command.
- Board interface (STEP + JSON) for mechanical checks.
- Claude Code hooks and skills; per-finding waivers with expiry.
- Seeded-error bank on a public fabricated board.
