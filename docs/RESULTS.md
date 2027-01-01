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
| track_0.08mm | FAB-DFM-001 | caught | blocked | FAB-DFM-001, PCB-DRC-001 | KH-CC-002, KH-DFM-001, PCB-DRC-001 |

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
- Reviewer columns (MOD-*) for rev A: `kicadverify review` was not run. See rev B below.

## Rev B: independent review and fixes

Runs of 18/12/2026, full mode, same profile and requirements. Five reviewer runs (Opus), each in a clean session, 186–241 s each. Total cost $6.50 as reported by the tool: $0.88 (rev A), $1.24 (rev B, superseded by a field edit while it ran, not used), $1.23 (rev B before C13), $1.79 (rev B) and $1.36 (rev B after the footprint approval, which is a review input).

**First review, rev A, no local datasheets.** The six MOD-* requirements came back NOT_VERIFIABLE: without datasheets the reviewer cannot quote evidence, and the code discards claims it cannot match to a file. It still reported five extra findings from the netlist alone:

| Reviewer finding | Real defect? | Action |
|---|---|---|
| J4 pin 2 (3V3) ties an external adapter straight to the regulator output | **Yes** | Solder jumper JP37, open by default |
| No TVS on the USB-C VBUS | **Yes** | SMF5.0A (D5) |
| No TVS on the RS485 A/B lines | **Yes** | SM712 (D6) |
| USB-A VBUS has only 22 µF | No | 470 µF (C1) sits upstream on the same rail |
| The board does not read the USB-C current advertisement | Known limit | Documented: charger of at least 1.5 A |

**Final review, rev B, with 13 datasheets in `datasheets/`.** 4 of 6 MOD-* PASS (straps, power, protection, values); MOD-PINOUT-001 and MOD-FOOT-001 stay NOT_VERIFIABLE only for the parts whose datasheets are image-only PDFs. One more real defect was found on the way, in the review between the two:

| Reviewer finding | Real defect? | Action |
|---|---|---|
| MAX3232E in the D package needs at least 1 µF on VCC for its IEC ESD rating (TI datasheet, note to the IEC table); the board had 100 nF | **Yes** | C13 changed to 1 µF |
| J3 footprint is the "with shrapnel" variant, the ordered part is "without" | No | The drill pattern in the part's own drawing matches the footprint hole for hole |
| AMS1117 dropout vs. USB VBUS minimum; ceramic output capacitors where AMS specifies tantalum; SMF5.0A stand-off at the top of the USB range | Open, design judgement | Documented as limits; to be checked on the prototype |
| kicad-happy UC-002 "no TVS on J1 VBUS" is a false positive | Yes, a detector bug | Reported here; the TVS symbol's pins are named A1/A2, not A/K |

Result for rev B before the human checks: **33 VERIFIED, 0 FAILED, 6 NOT_VERIFIABLE, 4 NOT_RUN**, dev gate PASS, design hash `0d66606e3f6d`. ERC 0, DRC 0 errors with 4 silkscreen-at-edge warnings.

After the designer approved the 20 footprints (each compared with the drawing of the ordered part) and signed HUM-POL-001: **35 VERIFIED, 0 FAILED, 5 NOT_VERIFIABLE, 3 NOT_RUN** (1:1 fit check with real parts, fab-house placement preview, prototype test). The last review added one more open point: the PTC fuse F1 can be up to 1 Ω before it trips, about 0.5 V lost at the 500 mA port budget.

Defects found in total on this board: 4 by the reviewer (JP37, D5, D6, C13), 1 by the deterministic gate (CPL origin of THT parts), 3 by KiCad's own checks run by the gate (via drill, lost footprint attributes, `in_bom` parity).

### Coverage gaps observed in rev B

- **Image-only datasheets are invisible to the reviewer.** The SM712 and DS1095 PDFs are scanned drawings; text extraction gives nothing, so their pinout and footprint stay NOT_VERIFIABLE. The SM712 pinout was checked by hand from the drawing. There is no OCR step.
- **CIR-POL-001 cannot check TVS parts whose pins are not named A/K** (D5 uses A1/A2, D6 is a three-pin array): 5 of 7 polarized parts checked.
- **kicad-happy UC-002** does not recognise a TVS with pins named A1/A2 and reports a missing VBUS TVS that is on the board.
- **Datasheet download.** `kicadverify datasheets` and plain HTTP clients get an HTML page instead of a PDF from LCSC's datasheet links; the PDF is behind a second URL (`datasheet.lcsc.com/...?productCode=`) found in that page.

## Real boards: NEO Lite and NEO Compact

Two unfabricated boards of the [NEO voice assistant](https://github.com/techmiguel/neo-robot), designed to be ordered from JLCPCB, at commit `6cfc423` for NEO Lite and `b35faf0` for NEO Compact (branch `hw/NE-H3-placa-compacta`). They are run with `kicadverify verify <board>/kicad --gate fab` and the fixes below, on KiCad 10.0.5. Each board's `verification/pcb/` holds its requirements; the per-blocker detail is in `hardware/neo-lite/docs/fase6b-puerta-fab.md` § 5 and `hardware/neo-compact/docs/fase6-fabricacion.md`.

| Board | Layers | Applicable | Verified | Failed | Not verifiable | Not run | Fab gate |
|---|---|---|---|---|---|---|---|
| NEO Lite (31 × 43 mm, rev. C) | 2 | 53 | 37 | 2 | 4 | 10 | blocked by 6 |
| NEO Compact (30 × 51 mm) | 4 | 55 | 39 | 0 | 6 | 10 | blocked by 6 |

"Not run" is the independent reviewer (6) and the human sign-offs (4) in both rows. Neither board has a waiver yet: the blockers are left for the designer to fix or accept.

| Blocker | NEO Lite | NEO Compact | Real defect? |
|---|---|---|---|
| PCB-USB-001 | pass | pass after a hand re-route; the auto-routed pair FAILED (3.36 mm apart, 3 vs 2 vias) | yes, fixed on the board |
| PCB-KEEPOUT-001 | FAILED: 4 tracks and 1 via under the M2 washers | pass (stitching vias moved out after the first run) | yes, mechanical |
| PCB-SILK-001 | FAILED: silkscreen over D1 pads and R7.2 in the PCB (the Gerbers clip it at the mask) | 1 pad shape not parsed | yes, cosmetic |
| PCB-FOOT-001 | 2 footprints to approve | 6 footprints to approve | review task |
| PCB-WIDTH-001 | pass | GND necks into the planes, no current declared | review task |
| CIR-POL-001 | D1 has no A/K pins | D1 no A/K pins, D2 rail voltage unknown | review task |
| ISO-SEP-001, PCB-HOLE-001 | no barriers / no enclosure positions declared | same | inputs not given |

### False positives found on these boards

Both are fixed with a regression test; the table above already uses the fix.

- **Gerbers without X2 read as empty** (FAB-GERBER-001 FAILED, FAB-STALE-001 not verifiable). KiCad with "Use extended X2 format" off, as JLCPCB's KiCad guide asks, writes the attributes as `G04 #@! TF.FileFunction,...` comments. They are now read like the X2 form. On NEO Lite this cleared 2 of 8 blockers; FAB-CPL-001, its third false FAIL, already passes on 0.8.0.
- **Oval slots compared crosswise** (PCB-DRILL-001 FAILED on NEO Compact). The slot's long side was compared with the pad's short side, so a USB-C shell slot of 0.6 × 1.7 mm in a 1.0 × 2.1 mm pad (0.2 mm of ring) read as having no ring. Short side is now compared with short side, and long with long.

# barnowl-lp board (BO-H1)

Another unfabricated board: the low-power board of the [barnowl](https://github.com/techmiguel/barnowl) weather station, a two-layer KiCad 10 design (60 × 42 mm, ESP32-WROOM-32E, MCP73831 charger, RT9080 regulator, CH340C, USB-C, AHT20 and BMP280 on a slotted corner). Design only: not fabricated, not assembled. Runs of 21/12/2026, full mode, profile `jlcpcb-1-2-layer-standard`, KiCad 10.0.9, with `kicadverify verify hardware/barnowl-lp --gate fab`. The requirements in `hardware/barnowl-lp/verification/pcb/` were written with the layout on 19/12/2026 and were not relaxed for these runs.

Boards: branch `hw/BO-H1-placa-bajo-consumo` at `5bba0f3` (design hash `b3a74315b913`), and the same board after the fixes below, branch `hw/BO-KV-fab-gate-fixes` at `28822e5` (design hash `3c552ba69136`).

| Board | kicad-verify | Applicable | Verified | Failed | Not verifiable | Not run | Fab gate |
|---|---|---|---|---|---|---|---|
| `5bba0f3` | v0.6.0 (pinned in the board's CI) | 46 | 34 | 1 | 1 | 10 | PASS |
| `5bba0f3` | v0.8.0 | 51 | 36 | 4 | 1 | 10 | blocked by 3 |
| `5bba0f3` | main `d04d2d2` | 51 | 37 | 3 | 1 | 10 | blocked by 2 |
| `28822e5` | v0.8.0 | 51 | 38 | 2 | 1 | 10 | blocked by 1 |
| `28822e5` | main `d04d2d2` | 51 | 39 | 1 | 1 | 10 | PASS |
| `28822e5` | v0.6.0 | 46 | 34 | 1 | 1 | 10 | PASS |

"Not run" is the independent reviewer (6) and the human sign-offs (4) in every row. The one FAILED left is PCB-MODEL-001, outside the fab gate: the AHT20 footprint has no 3D model. ERC 0 errors (3 warnings, waived), DRC 0 errors and 0 unconnected, 79 warnings before the fixes and 78 after.

The v0.6.0 pin saw none of the blockers: PCB-SILK-001, PCB-USB-001 and PCB-DRILL-001 are three of the five requirements added after it (with CIR-XTAL-001 and PCB-ZONE-001).

| Blocker | Finding | Real defect? |
|---|---|---|
| PCB-DRILL-001 (v0.8.0 only) | J1 USB-C shell slots 0.6 × 1.7 mm and 0.6 × 1.2 mm read as filling their pads | No. The crosswise slot comparison found on NEO Compact, fixed on main after v0.8.0. |
| PCB-USB-001 | `/USB_DP` and `/USB_DN` 1.54 mm apart, limit 1.5 mm | **Yes, fixed**, though harmless for a 12 Mbps link: one `/USB_DN` segment was drawn twice with the same ends and counted twice. Removed; the copper is unchanged and the pair is 1.27 mm apart. KiCad's DRC does not report duplicate segments. |
| PCB-SILK-001, U7 | Silkscreen line over pad 5 of the BMP280 | **Yes, fixed**, cosmetic. The KiCad 10 library footprint `Bosch_LGA-8_2x2.5mm_P0.65mm_ClockwisePinNumbering` has one corner mark 0.025 mm into the pad; KiCad's DRC reports it too. Moved to the corner on the board. |
| PCB-SILK-001, U4 | CH340C pin-1 triangle over pad 1 | No, a false positive (below). Waived on the board with the reason. |

The two FAB-CPL-001 waivers of the board (U3 and J1 placement origin) are needed by v0.6.0 and show as stale on v0.8.0, which passes both parts.

### False positive found on this board

- **Pad outlines of rotated footprints turned twice** (PCB-SILK-001 FAILED on U4). The board loader sets a pad's angle to the footprint rotation plus the pad's own angle, but a `.kicad_pcb` file stores the pad angle already including the footprint rotation. On a footprint at 90° or 270° every non-square pad is read turned 90°: the 1.95 × 0.6 mm SOIC pad of U4 was read lying across the pin-1 triangle, which is 0.27 mm from the real pad. PCB-SILK-001 and the zone-island test of PCB-ZONE-001 read pad outlines this way, so the same error can also hide a real overlap. Fixed after this run: the loader now keeps the angle the file stores instead of adding the footprint rotation again, with a regression test on a footprint at 90°.

### Coverage gaps observed

- **PCB-SILK-001 checks silkscreen graphics, not text.** KiCad's DRC reports 41 reference designators printed over pads of nearby parts; kicad-verify reports none of them. The board's Gerbers are plotted with the solder mask subtracted, so those references print cut, not over the pads.
- **PCB-USB-001 adds up all the copper of each net,** not the path from the connector to the receiver: the bridges between the duplicated D+/D− pads of the USB-C receptacle and any duplicated segment count as length. Here that difference was the whole failure.
- MOD-* reviewer not run and no human sign-off recorded; no datasheets in the project (kicad-happy DS-002).

### Not measured here

- The board has not been manufactured, so no later defect can be compared with what the gate reported.
- Cost: kicad-verify does not estimate it. The board's own README gives a rough figure from the part count, about USD 25 for 5 assembled boards at JLCPCB before shipping and extended-part fees; it has not been quoted.

# machine-copilot board (MC-H1)

Another unfabricated board: the sensor module of [machine-copilot](https://github.com/techmiguel/machine-copilot), a two-layer KiCad 10 design (60 × 46 mm, ESP32-S3-WROOM-1, ICS-43434 microphone, ICM-42688-P IMU, 6–28 V buck, MCP73831 charger, RT9080 regulator, USB-C). Design only: not fabricated, not assembled. Runs of 21/12/2026, full mode, profile `jlcpcb-1-2-layer-standard`, KiCad 10.0.5 on Windows and 10.0.9 in the board's CI, kicad-verify main `c6a2602`, with `kicadverify verify hardware/machine-copilot --gate fab`. The requirements in `hardware/machine-copilot/verification/pcb/` were written with the layout. After the first run they gained one declared net voltage and one design-intent line; no limit was relaxed.

The gate ran as the last step of the layout, so runs 1 and 2 are working states that were not committed. Runs 3 and 4 are branch `feat/MC-H1-pcb` at `37214ab`, run 5 is `d7df882`, and runs 6 and 7 are `fcc7f34`.

| Run | Design hash | Applicable | Verified | Failed | Not verifiable | Not run | Fab gate |
|---|---|---|---|---|---|---|---|
| 1, first complete layout | `7d746692f1e1` | 55 | 35 | 6 | 4 | 10 | blocked by 7 |
| 2, after the layout fixes | `6d83a102d0f3` | 55 | 39 | 4 | 2 | 10 | blocked by 4 |
| 3, same board with four waivers | `6d83a102d0f3` | 55 | 43 | 1 | 1 | 10 | PASS |
| 4, the same commit in CI (KiCad 10.0.9) | `09a78e351264` | 55 | 42 | 2 | 1 | 10 | blocked by 1 |
| 5, CI, with four more waivers for run 4 | `09a78e351264` | 55 | 42 | 2 | 1 | 10 | blocked by 1 |
| 6, power labels made global, those four waivers removed | `1157a87e5523` | 55 | 43 | 1 | 1 | 10 | PASS |
| 7, the same commit in CI (KiCad 10.0.9) | `ee85be99ddd1` | 55 | 43 | 1 | 1 | 10 | PASS |

"Not run" is the independent reviewer (6) and the human sign-offs (4) in every row. The design hash of the CI differs from the local one for the same commit; the cause was not investigated. The FAILED left in runs 3, 6 and 7 is PCB-GNDREF-001, outside the fab gate: 12 signal nets run part of their route without ground copper on the adjacent layer. PCB-VIS-001 has no visual review on record. In runs 6 and 7: ERC 0 violations, DRC 0 errors and 0 unconnected, 83 warnings, all silkscreen.

KiCad's DRC already reported 0 errors on the layout of run 1.

| Blocker | Finding | Real defect? |
|---|---|---|
| PCB-KEEPOUT-001 | A +3V3 track on the bottom layer inside the keep-out of the centre mounting hole H1 | **Yes, fixed.** This is the screw that couples the module to the machine. Track rerouted. |
| PCB-ZONE-001 | Six pieces of GND fill that touch no pad, track or via | **Yes, fixed** with vias, tracks and a new outline of the microphone ground patch. One numeric sliver of 2.4e-8 mm² is left and waived. |
| FAB-DFM-001 | Two pairs of vias 0.472 and 0.467 mm apart hole to hole, limit 0.5 mm | **Yes, fixed.** The board's own DRC rule was 0.25 mm, so KiCad accepted them. |
| CIR-POL-001 | Voltage of the buzzer's low side unknown, so the polarity of D8 could not be checked | No, a missing input. Declared in `net_voltages`. |
| PCB-PINMAP-001 | Buzzer pads 3 and 4 have no symbol pin | No. They are mechanical anchor pads. Waived. |
| PCB-DEC-001 | C15 is 9.5 mm from the nearest supply pin | No. It decouples the microphone MK1, about 2 mm away (below). Waived. |
| PCB-ERC-001 (runs 4 and 5) | Local labels +3V3, +BATT, VBUS and GND share their name with a power symbol | No, the netlist and the board have one net for each name. **Fixed anyway** by using global labels, because the waivers did not hold (below). |
| PCB-WIDTH-001 | GND not checkable: thin tracks from pads to vias and planes | No. The planes carry the return current. Waived. |

The waivers were written with the layout and are pending the owner's review.

### Problems found in kicad-verify

- **PCB-DEC-001 only looks at parts with a U reference.** The supply pin of a microphone named MK1 is not a candidate, so its capacitor is reported as far from every IC.
- **A waiver on some ERC warnings does not hold between runs.** For `same_local_global_label`, KiCad 10.0.9 names one symbol per net, and on the same schematic it named different ones in runs 4 and 5. The finding key depends on that text, so three of the four waivers no longer matched. The barnowl-lp board has two waivers of this kind.
- **`init` run in a subfolder can write to another folder.** A parent folder of the repository already had a `verification/pcb/`, and `init --ci github` took it as the project root and wrote its workflow there, outside the repository. Creating `verification/pcb/project.yaml` in the board folder first avoids it.
- **The report can name the wrong version.** It reads the version of the installed package, not of the code that runs: these runs used a checkout of main and the report says 0.6.0, the version installed on that machine.

### Coverage gaps observed

- **PCB-SILK-001 checks silkscreen graphics, not text,** as on the barnowl-lp board: reference designators over pads are reported only by KiCad's DRC.
- The 90 Ω impedance of the USB pair is not checked. On this 2-layer board it is not met by design, and the board's README says so.
- MOD-* reviewer not run and no human sign-off recorded; no datasheets in the project (kicad-happy DS-001).

### Not measured here

- The board has not been manufactured, so no later defect can be compared with what the gate reported.
- Cost: kicad-verify does not estimate it. The board's own README gives about USD 253 for 5 assembled boards, from a parts list snapshot and assumed fees, before shipping; it has not been quoted.

## Public bench (milestone M2)

[`bench/boards.yaml`](../bench/boards.yaml): third-party KiCad boards pinned by commit, with the ten
`examples/` taken in. Every label carries what was checked in the files and when; negative controls
are boards their owners report fabricated and working, quoted in the manifest. Reproduce with
`kicadverify bench bench/boards.yaml --fetch --init --results docs/RESULTS.md` (KiCad 10 for the full
mode). The block between the markers is written by that command.

How to read it. 91 of the 92 defect labels began as a finding kicad-verify printed that a person then
confirmed against the board files, so the recall says the tool keeps catching what it caught; it does
not say what it misses. The one defect found without the tool, the Koppar LTE modem's SIM card-detect
switch wired backwards (from its owner's bring-up notes), is missed. The noise rate rests on 42
findings a person cleared, and the controls on 13 boards that work, which makes them the harder
numbers. The fast mode (no KiCad, what CI runs) on the same commit: recall 61/62, noise 0/20, no
control with a false FAIL (on 2026-12-22, before the four fixes of 2026-12-30: 2 of 13, 11 false FAILs).
The 92nd label is abn6502's R14 line in the placement file, the same out-of-date DNP mark as its BOM line.

## Defects planted in working boards (milestone M2.5)

[`bench/seed.py`](../bench/seed.py) takes each negative control, ships it clean with
`kicadverify ship`, then plants one defect at a time with the operators of
[`kicadverify/seeding.py`](../kicadverify/seeding.py) and ships each copy. A defect counts as stopped
when the copy has a new FAIL, under a requirement that blocks the fab gate, that names the part the
operator changed (or comes from the checks that own that kind of defect, for one that changes no part).
An operator with nothing to change on a board (no plated hole, an outline drawn as one rectangle) is not
scored there. Reproduce with `python bench/seed.py bench/boards.yaml --results docs/RESULTS.md`
(KiCad 10, about 40 minutes with four jobs). Every planted defect, with the findings that stopped it, is in [`bench/seeded-results.json`](../bench/seeded-results.json).

How to read it. None of these defects came from the tool, which is what the labelled recall lacks; but
they are planted by rule, one at a time, and blunt (a 0.05 mm track, a part 300 mm off the board), so
they show that whole classes of error stop an order, not how often a designer's real mistake is caught.
Building it found two gaps in the tool, both fixed before this run: a part DNP on the PCB but fitted in
the schematic went unseen, and the CPL put through-hole parts at pin 1 instead of their middle.

<!-- bench:start -->
Bench run: 2026-12-30, mode full, KiCad 10.0.9, kicad-verify commit `0fb3eb5`.
53 boards from 53 repositories (KiCad 7, 8, 9, 10 files).

| Rate | Value |
|---|---|
| Recall over labelled defects | 91/92 (99%, 95% CI 94-100%) |
| Noise labels still FAILing | 0/42 (0%, 95% CI 0-8%) |
| Negative controls with a false FAIL | 0/13 (0%, 95% CI 0-23%) |
| False FAILs on negative controls | 0 over 13 boards |
| Intended-design labels | 26 |

| Family | Defects caught |
|---|---|
| FAB-BOM | 1/1 (100%, 95% CI 21-100%) |
| FAB-CPL | 1/1 (100%, 95% CI 21-100%) |
| FAB-DRILL | 1/1 (100%, 95% CI 21-100%) |
| FAB-STALE | 1/1 (100%, 95% CI 21-100%) |
| PCB-CONN | 3/3 (100%, 95% CI 44-100%) |
| PCB-DRC | 18/18 (100%, 95% CI 82-100%) |
| PCB-ERC | 6/6 (100%, 95% CI 61-100%) |
| PCB-KEEPOUT | 1/1 (100%, 95% CI 21-100%) |
| PCB-PARITY | 31/31 (100%, 95% CI 89-100%) |
| PCB-PINMAP | 2/2 (100%, 95% CI 34-100%) |
| PCB-PINS | 0/1 (0%, 95% CI 0-79%) |
| PCB-SILK | 24/24 (100%, 95% CI 86-100%) |
| PCB-USB | 2/2 (100%, 95% CI 34-100%) |
<!-- bench:end -->

<!-- seeded:start -->
Seeded-defect run: 2026-12-30, kicad-verify commit `0fb3eb5`, 13 negative-control boards, 14 operators (174 defects planted where they apply).
(The copper-at-edge defect was planted again on commit `87ac5e6`, after its operator was fixed to follow a real piece of the outline; the first run put the track outside openfc-lite's notched board.)

`kicadverify ship` stopped 174 of 174 (100%, 95% CI 98-100%).

| Defect planted | Stopped |
|---|---|
| track too thin | 13/13 |
| via drill tiny | 13/13 |
| pth drill huge | 11/11 |
| annular thin | 11/11 |
| outline gap | 11/11 |
| footprint off board | 13/13 |
| parts stacked | 13/13 |
| silk over pad | 13/13 |
| short across part | 13/13 |
| pad nets swapped | 13/13 |
| value changed | 13/13 |
| footprint removed | 13/13 |
| dnp on pcb only | 13/13 |
| copper at edge | 11/11 |
<!-- seeded:end -->

## Errata bench

<!-- errata:start -->

Errata bench (`bench/errata.yaml`), 57 public errata from 52 KiCad repositories, each board shipped at the last commit before its report, kicad-verify a80e28f, 2026-12-31.

| Set | Caught (95% CI) |
|---|---|
| All errata | 18/57 (21-44%) |
| In kicad-verify's stated coverage (pre-registered) | 13/19 (46-85%) |
| Outside it | 5/38 (6-27%) |
| Found on a fabricated board | 5/27 (8-37%) |

0 more were named only in a warning, which does not stop the order. 57 of 57 boards came out NOT READY for some reason; only a FAIL that names the reported defect counts as caught.

| Family | Caught |
|---|---|
| connector-pinout | 0/11 (0-26%) |
| footprint-mirrored | 0/2 (0-66%) |
| footprint-package | 0/7 (0-35%) |
| footprint-pinout | 0/1 (0-79%) |
| missing-pullup | 0/2 (0-66%) |
| npth-clearance | 0/1 (0-79%) |
| orientation | 0/1 (0-79%) |
| pcb-sch-mismatch | 1/1 (21-100%) |
| pin-swap | 3/8 (14-69%) |
| polarity | 6/8 (41-93%) |
| silk-label | 0/2 (0-66%) |
| symbol-pinout | 2/2 (34-100%) |
| unconnected | 4/6 (30-90%) |
| usb-cc | 2/2 (34-100%) |
| value | 0/1 (0-79%) |
| wrong-io | 0/2 (0-66%) |

<!-- errata:end -->

### Held-out errata

Each time checks are written from errata, the next figure that counts comes from errata the code has not seen: a set chosen from public issues before kicad-verify ran on any of its boards, labelled by a reviewer that did not read kicad-verify's code, with its scope rule fixed beforehand, and run once with the checks frozen. After that run the set's misses become in-sample, and the next set takes its place.

| Set | First run (independent) | Code | Re-run after its misses were worked on (not independent) |
|---|---|---|---|
| `errata-heldout.yaml`, 35 errata | 3/34 (3 of 16 in coverage) | 0f43384 | 14/34 (12 of 16 in coverage) at a80e28f |
| `errata-heldout3.yaml`, 36 errata | 1/36 (1 of 16 in coverage) | a80e28f | 8/36 (7 of 16 in coverage) at the next commit |
| `errata-heldout4.yaml`, 41 errata | 11/41 (11 of 33 in coverage, 5 of 22 found on a fabricated board) | fabbf63 | 17/41 (17 of 33 in coverage) at the next commit |

The first-run column is the honest one: 3 of 34, then 1 of 36, then 11 of 41. The fourth set's families overlapped more with the checks already written (crossed I2C lines, USB-C receptacles without CC pull-downs, symbol pin orders against KiCad's library), so its figure says as much about the set as about the code; the 95% interval is 16 to 42%. Each new set brings families the checks before it did not cover. The second set's misses were pin orders (SPICE BJT symbols on SOT-23, a 7805 symbol on SOT-89, op-amp inputs) and crossed bus lines (QSPI, SDRAM, an SPI peripheral, an FTDI header); the third set's were pins left open (a regulator enable, a CH340T's crystal), a 510 ohm USB-C CC pull-down, a D-sub of the wrong gender, ICs on the back copper not mirrored, an ADC on a pin without one, and 20 of 36 out of coverage (hole sizes, silkscreen, values). On the 57 errata of the first bench the newer code still catches 18, none lost. The fourth set's misses that checks could reach were MOSFETs their body diode defeats, gates only a header drives with no pull-down, a module's second GND pin left open, a custom AC-DC module symbol with its outputs swapped and an interrupt line on a radio's chip select; after checks were written for them it gives 17 of 41, and on 125 boards of the earlier errata those checks add two FAILs, both real defects (one a shield board with 22 output MOSFETs fitted backwards, which its owner later fixed). The sets and their rules are in `bench/errata-heldout.md`, `bench/errata-heldout3.md` and `bench/errata-heldout4.md`.
