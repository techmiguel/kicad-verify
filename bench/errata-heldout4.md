# Fourth held-out errata set

This set was chosen on 2026-12-31 (finished 22:39 UTC), before the checker ran on any of its boards, by a reviewer that did not read, run or look at the checker's code, tests, docs or the earlier errata files. Candidates came from about 90 searches of public GitHub issues on KiCad hardware repositories (issue titles and bodies, read through the GitHub search API; about 2,300 titles screened, about 190 read in full), after leaving out the 128 issues of the earlier sets. An issue was kept only if it describes one concrete, verifiable electrical or footprint design error in a KiCad 6+ board, at most three per repository; questions, feature requests, firmware, documentation, BOM, mechanical-only and vague issues were skipped, as were KiCad 5 projects and designs not in KiCad. For each kept erratum the commit is the last one on the default branch before the issue's creation time, and the error was confirmed in that commit's `.kicad_pcb` (and in one case `.kicad_sch`) text. Issues whose error could not be confirmed there were dropped (about 150 in all: legacy format, files absent or on another branch, already fixed, root cause not visible). Several 2026 issues came from automated design-review tools; they were kept only on the same terms.

The scope rule is the one of the earlier sets, fixed before the run and applied by family alone: in = unconnected, usb-cc, polarity, pcb-sch-mismatch, npth-clearance, symbol-pinout, footprint-pinout, pin-swap, footprint-package, missing-pullup, wrong-io; connector-pinout is in ONLY if the connector follows a published standard (USB, Raspberry Pi 40-pin header, FTDI/UART 6-pin header, AVR ISP 6/10, ARM SWD/JTAG 10/20, PICkit/ICSP, Qwiic/STEMMA QT, PC fan 3/4-pin, Arduino shield), otherwise out; everything else out. A catch counts only if a FAIL finding names the erratum's part or net (match regexes) and a person confirms it is the erratum.

| Family | Scope | Count |
|---|---|---|
| pin-swap | in | 7 |
| missing-pullup | in | 6 |
| unconnected | in | 4 |
| usb-cc | in | 4 |
| polarity | in | 3 |
| symbol-pinout | in | 3 |
| footprint-package | in | 2 |
| wrong-io | in | 2 |
| footprint-pinout | in | 1 |
| pcb-sch-mismatch | in | 1 |
| other | out | 3 |
| connector-pinout | out | 2 |
| silk-label | out | 2 |
| footprint-mirrored | out | 1 |
| **Total** | in 33, out 8 | **41** |

22 were found on a fabricated board, 19 unknown. 40 repositories; one contributes two errata, and one already had an erratum in an earlier set.

## Runs

First run, once, with the checks frozen at kicad-verify fabbf63 (main, 2026-12-31): **11 of 41 caught (11 of 33 in the stated coverage, 0 of 8 outside it, 5 of 22 found on a fabricated board), 4 more named only in a warning.** This is the independent figure for that code. The catches were I2C SDA and SCL crossed at a part (three boards), USB-C receptacles without CC pull-downs (four), a symbol whose pin order disagrees with KiCad's library for the part's package (two), a schematic/PCB difference at the erratum's gates, and a chip whose power unit was never placed. Rows: `errata-heldout4-firstrun.json`; every automatic hit was read by hand before any check was written from this set, and the `confirmed` notes in `errata-heldout4.yaml` describe this run.

The misses that the checks could reach were: MOSFETs fitted so their body diode defeats them (a low-side switch with drain and source swapped, a reverse-polarity P-MOSFET backwards), MOSFET gates that only a header drives with no pull-down (two boards), a module's second GND pin left open, a custom HLK-PM01 symbol with its outputs swapped (the names differ from KiCad's: Vo+ against +Vout), and an interrupt net wired to a radio's chip select. Checks were written for each after the first run. Not reachable without more data: a TO-92 BJT whose symbol is marked do-not-populate, a project whose schematic is saved under another name than its board, pin orders that only a datasheet the network here cannot download would settle, values and silkscreen.

Re-run at the next commit, with those checks: 17 of 41 (17 of 33 in coverage, 0 of 8 outside it, 7 of 22 found on a fabricated board), 4 more named only in a warning; none of the first run's catches lost. That figure is not independent: those checks were written from these errata. Rows: `errata-heldout4-results.json`; the `confirmed` notes in `errata-heldout4.yaml` describe this re-run, so scoring the first run's rows with them overstates it.
