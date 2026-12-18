# Seeded-error results

Fixture: [smartRele](https://github.com/techmiguel/smartRele) at commit `6053b84d`, a two-layer KiCad 10 board that was fabricated and assembled. Each defect is injected into a fresh copy; the unmodified copy is the baseline. Reproduce with `python tests/seeded/run_seeded.py` (add `--reviewer opus sonnet --only circuit` for the reviewer columns).

A layer catches a defect when it reports a new FAIL/WARN for it that the baseline did not have. For the reviewer, the finding must name the modified component (or value) and be new or more severe than on the baseline.

**Deterministic checks: 21/23** defects caught. **Fab gate: 21/23** defects block it (the two that do not are judgement calls with no rule: they are the reviewer's job, at the release gate).

Requirement-level run: the fixture is configured with the reference verification set in [tests/reference/rele](../tests/reference/rele) (fab profile, pins from the datasheets, mounting holes, approved footprints, waivers with reasons, three project assertions). On the unmodified board the fab gate passes; requirements FAILED at baseline: PCB-MODEL-001 (release gate only). "Requirements newly FAILED" lists the requirements whose verdict changed to FAILED with the defect.

## Layout and footprints

| Defect | Expected check | Deterministic checks | Fab gate | Requirements newly FAILED | Other checks that also fired |
|---|---|---|---|---|---|
| pcb_pin_swap_U1 | PCB-PARITY-001 | caught | blocked | PCB-CONN-001, PCB-DRC-001, PCB-PARITY-001, PCB-PINS-001 | PCB-CONN-001, PCB-DRC-001, PCB-PINS-001 |
| footprint_swapped | PCB-PARITY-001 | caught | blocked | FAB-BOM-001, PCB-FOOT-001, PCB-PARITY-001 | FAB-BOM-001, PCB-FOOT-001 |
| track_in_MH1_keepout | PCB-KEEPOUT-001 | caught | blocked | FAB-STALE-001, PCB-CONN-001, PCB-DRC-001, PCB-KEEPOUT-001 | FAB-STALE-001, PCB-CONN-001, PCB-DRC-001 |
| pinmap_pad_renumbered | PCB-PINMAP-001 | caught | blocked | PCB-PINMAP-001, PCB-PINS-001 | PCB-PINS-001 |
| gnd_track_near_mains | ISO-SEP-001 | caught | blocked | FAB-STALE-001, ISO-SEP-001, PCB-DRC-001 | FAB-STALE-001, PCB-DRC-001 |
| gnd_near_mains_no_dru_rule | ISO-SEP-001 | caught | blocked | FAB-STALE-001, ISO-SEP-001 | FAB-STALE-001, PCB-DRC-001 |
| value_R9_schematic_only | PCB-PARITY-001 | caught | blocked | PCB-PARITY-001 | KH-XV-002 |

## Fabrication outputs

| Defect | Expected check | Deterministic checks | Fab gate | Requirements newly FAILED | Other checks that also fired |
|---|---|---|---|---|---|
| gerbers_stale | FAB-STALE-001 | caught | blocked | FAB-STALE-001, PCB-CONN-001, PCB-DRC-001 | PCB-CONN-001, PCB-DRC-001 |
| drill_J1_1.3mm | FAB-DRILL-001 | caught | blocked | FAB-DRILL-001 | - |
| MH1_moved_1mm | FAB-DRILL-001 | caught | blocked | FAB-DRILL-001, FAB-STALE-001, PCB-HOLE-001, PCB-KEEPOUT-001 | FAB-STALE-001, PCB-HOLE-001, PCB-KEEPOUT-001 |
| cpl_body_centre_U2 | FAB-CPL-001 | caught | blocked | FAB-CPL-001 | - |
| cpl_missing_K1 | FAB-CPL-001 | caught | blocked | FAB-CPL-001 | - |
| bom_missing_C9 | FAB-BOM-001 | caught | blocked | FAB-BOM-001 | - |
| rules_clearance_relaxed | FAB-RULES-001 | caught | blocked | FAB-RULES-001 | - |
| track_0.1mm | FAB-DFM-001 | caught | blocked | FAB-DFM-001, PCB-DRC-001 | KH-CC-002, KH-DFM-001, PCB-DRC-001 |

## Circuit

| Defect | Expected check | Deterministic checks | Fab gate | Requirements newly FAILED | Other checks that also fired | Reviewer Opus 5.5 | Reviewer Sonnet 5.5 |
|---|---|---|---|---|---|---|---|
| led_D2_reversed | CIR-POL-001 | caught | blocked | CIR-POL-001, PCB-CONN-001, PCB-DRC-001 | CIR-LED-001, PCB-CONN-001, PCB-DRC-001 | FAIL (MOD-VALUE-001) | FAIL (MOD-PINOUT-001) |
| flyback_D1_reversed | CIR-POL-001 | caught | blocked | CIR-POL-001, PCB-CONN-001, PCB-DRC-001 | PCB-CONN-001, PCB-DRC-001 | FAIL (MOD-PINOUT-001) | FAIL (REV-EXTRA) |
| regulator_U1_1V8 | CIR-REG-001 | caught | blocked | CIR-REG-001 | - | FAIL (MOD-POWER-001) | FAIL (MOD-POWER-001) |
| led_resistor_R9_10R | CIR-LED-001 | caught | blocked | CIR-LED-001 | - | FAIL (MOD-VALUE-001) | FAIL (MOD-VALUE-001) |
| base_resistor_R6_10R | CIR-BJT-001 | caught | blocked | CIR-BJT-001 | - | FAIL (MOD-VALUE-001) | FAIL (MOD-VALUE-001) |
| cap_C1_rated_4V | KH-VD-001 | caught | blocked | KH-* | - | FAIL (MOD-POWER-001) | FAIL (MOD-POWER-001) |
| en_pullup_R1_10M | MOD-VALUE-001 | missed | passes | - | - | FAIL (MOD-STRAP-001) | FAIL (MOD-STRAP-001) |
| fuse_F1_50A | MOD-PROT-001 | missed | passes | - | - | FAIL (MOD-PROT-001) | FAIL (MOD-PROT-001) |

## Reviewer cost

- Opus 5.5: 8 reviews, mean $0.54 per review (list price reported by the CLI).
- Sonnet 5.5: 8 reviews, mean $0.21 per review (list price reported by the CLI).

## Reviewer caveats

- One run per defect and model. The reviewer is non-deterministic and repeated runs can differ.
- The reviewer sees the deterministic report. For the six defects the gate already catches, it may have confirmed the gate's finding rather than found it alone.
- In the fuse case the BOM and README still said T500mA, so the inconsistency helped. A value that is wrong everywhere is harder to spot.
- False positives on the unmodified board: Opus 5.5 gave none. Sonnet 5.5 failed the 07D221K varistor as if the mains were 230 VAC. After design intent (README, `design_intent.md`) was added to the bundle, two more Sonnet runs gave no FAIL.
- A PASS without a quote that kicad-verify finds in the cited file becomes FAIL. This strictness also produced one FAIL on an unrelated requirement, where the model claimed PASS without citing evidence.

## Not measured here

- Real defects from other boards, multi-sheet schematics and four-layer boards.
- Rotation errors in the CPL (left to the fab house viewer and a human sign-off).
- False-positive rate across many designs. On this fixture, the unmodified board gives no deterministic FAIL.

# LoadPilot board (LP-H1)

Second fixture: the LoadPilot LP-H1 board, a two-layer KiCad 10 design (90 × 70 mm, ESP32-S3-WROOM-1, MAX3232, SP3485, USB-A host, RJ45 with a 35-jumper solder matrix). Design only: not fabricated, not assembled. Run of 18/12/2026, full mode, profile `jlcpcb-1-2-layer-standard`, design hash `3e11c9d89576`.

The configuration (requirements, pins from the datasheets, design intent) was written before the first run; nothing was relaxed to make it pass.

## Result

43 applicable requirements: **28 VERIFIED, 2 FAILED, 3 NOT_VERIFIABLE, 10 NOT_RUN** (the six MOD-* reviewer requirements and the four human sign-offs). Dev gate BLOCKED by the 2 FAILED.

After three waivers accepted by the designer (the J3 LED pads, and the U1 and J1 CPL offsets until the fab house preview is checked, expiring 2027-06-18): **30 VERIFIED, 0 FAILED**, dev gate PASS. The waived findings stay in the report as deviations.

| Requirement | Verdict | Finding | Real defect? |
|---|---|---|---|
| PCB-PINMAP-001 | FAILED | J3 pads 9–12 have no symbol pin | No. The RJ45 chosen (DS1128-09-S8B8X) has two LEDs; the board does not use them and the symbol has only the 8 contacts and shield. Needs a waiver with that reason. |
| FAB-CPL-001 | FAILED | U1 3.62 mm and J1 1.50 mm between the CPL position and the pad centroid | Open. The CPL uses the KiCad footprint origin; for the module (antenna included in the body) and the USB-C (pads offset from the body) the origin is not the pad centroid. Only the fab house preview settles it (HUM-CPL-001). |
| FAB-CPL-001 (earlier run) | FAILED | C1, J2, J3, J4 3.75–6.35 mm off | **Yes, fixed.** The CPL exporter wrote the footprint origin, which for THT parts is pin 1. Changed to the centre of the plated pads; the four went to PASS. |

## Defects found during the design, before kicad-verify

Caught by the KiCad DRC and parity checks that the gate also runs:

- 12 vias in the ESP32-S3-WROOM-1 library footprint have a 0.2 mm drill, under the 0.3 mm profile minimum. Fixed with a local copy at 0.3 mm.
- The footprint attributes (exclude from BOM / position files, solder-mask bridges) were lost when the footprints were placed by the editing tool; 36 solder-mask-bridge errors and 40 jumpers and holes in the BOM. Restored from the libraries.
- The 40 schematic symbols carried `in_bom yes` while the library says `no`: 40 parity differences. Fixed in the schematic editor.

## Coverage gaps observed

- **PCB-MODEL-001 passed with four models missing on disk.** J1, J2, J3, SW1 and SW2 reference `.step` files that the KiCad 10 installation does not ship. The check counts footprints that declare a model; it does not open the path. The board STEP therefore lacks the connectors, so the enclosure could not be checked against them.
- PCB-FOOT-001 cannot pass without a human-approved footprint list (18 footprints pending).
- ISO-SEP-001 skipped: no isolation barriers on this board.

## Not measured here

- The board has not been manufactured: no defect found later can be compared with what the gate reported.
- Reviewer columns (MOD-*): `kicadverify review` was not run.
