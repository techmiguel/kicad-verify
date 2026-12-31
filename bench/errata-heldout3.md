# Third held-out errata set

This set was chosen on 2026-12-31 (finished 13:19 UTC), before the checker ran on any of its boards, by a reviewer that did not read, run or look at the checker's code. Candidates came from a pool of 371 public GitHub issues on KiCad hardware repositories (issue titles and bodies only, read through the GitHub search API) and from the boards' own repositories, cloned under .bench-pool/errata. An issue was kept only if it describes one concrete, verifiable electrical or footprint design error in a KiCad 6+ board, at most three per repository; questions, feature requests, firmware, enclosure-only, BOM-availability and vague issues were skipped, as were KiCad 5 projects. For each kept erratum the commit is the last one on the default branch before the issue's creation time, and the error was confirmed in that commit's .kicad_sch/.kicad_pcb text; issues whose error could not be confirmed there (already fixed before the issue, board files absent, board on another branch, or root cause not visible in the files) were dropped. The scope rule, fixed before the run and applied by family alone, is: in = unconnected, usb-cc, polarity, pcb-sch-mismatch, npth-clearance, symbol-pinout, footprint-pinout, pin-swap, footprint-package, missing-pullup, wrong-io; connector-pinout is in ONLY if the connector follows a published standard (USB, Raspberry Pi 40-pin header, FTDI/UART 6-pin header, AVR ISP 6/10, ARM SWD/JTAG 10/20, PICkit/ICSP, Qwiic/STEMMA QT, PC fan 3/4-pin, Arduino shield), otherwise out; everything else out. A catch counts only if a FAIL finding names the erratum's part or net (match regexes) and a person confirms it is the erratum.

| Family | Scope | Count |
|---|---|---|
| unconnected | in | 3 |
| wrong-io | in | 3 |
| missing-pullup | in | 3 |
| pin-swap | in | 2 |
| footprint-pinout | in | 2 |
| footprint-package | in | 2 |
| usb-cc | in | 1 |
| footprint-geometry | out | 7 |
| silk-label | out | 6 |
| other | out | 4 |
| footprint-mirrored | out | 1 |
| orientation | out | 1 |
| value | out | 1 |
| **Total** | in 16, out 20 | **36** |

## Runs

First run, once, with the checks frozen at kicad-verify a80e28f (2026-12-31): **1 of 36 caught (1 of 16 in the stated coverage, 0 of 20 outside it), 1 more named only in a warning.** The one catch was a CAN transceiver's TXD/RXD on the MCU's RX/TX. This is the independent figure for that code. Rows: `errata-heldout3-firstrun.json`; its hits were confirmed by hand before any check was written from this set (only hybrid25-ecu-1 was the erratum; the other automatic hits were missing LCSC numbers, DFM and ERC findings on the same parts).

After that run, checks were written from this set's misses (regulator enable, crystal pins, USB-C CC values, D-sub gender, unmirrored back-side ICs, unnumbered pads inside an exposed pad, ADC inputs). Re-run at the next commit: 8 of 36 (7 of 16 in coverage, 1 of 20 outside), 2 warnings. That figure is not independent: those checks were written from these errata. Rows: `errata-heldout3-results.json`; the `confirmed` notes in `errata-heldout3.yaml` describe this re-run, so scoring the first run's rows with them overstates it.
