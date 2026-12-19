# Sources: public boards for `examples/` (KV-C1)

Selection of ten public KiCad boards to exercise the parser and the rules on
real-world files. Chosen on 2026-12-19.

Criteria:

- License that permits redistribution, verified by reading the license file in
  each repository (not the repo metadata), with the project active or
  well-known in open hardware.
- Version spread: at least three boards saved with KiCad 8 (file version
  20240108), three with KiCad 9 (20241229) and two with KiCad 10 (20260206),
  plus older formats for parser coverage (KiCad 6/7).
- Technology variety: 2/4/6 layers, mains power, RF, USB, FPGA/BGA.

Every license below permits redistribution of the files, so no `fetch.sh`
fallback is needed; the license text ships next to each example when the
boards are wired up in KV-C2.

| # | Project | File | KiCad | Layers | License | HEAD | Why included |
|---|---------|------|-------|--------|---------|------|--------------|
| 1 | ohdsp/DSP-ADAU1452 | KiCad/DSP-ADAU1452.kicad_pcb | 9 (20241229) | 2 | TAPR OHL 1.0 | f9dd8f79 | DSP audio processor; project already reviewed in the findings drafts |
| 2 | apfaudio/eurorack-pmod | hardware/eurorack-pmod-r3.5/eurorack-pmod-pcb.kicad_pcb | 9 (20241229) | 6 | CERN-OHL-S-2.0 | ddb9aa92 | Eurorack audio front-end, 6-layer; reviewed in the findings drafts |
| 3 | acidvegas/OhMyOmi | pcb/omi.kicad_pcb | 9 (20241229) | 2 | ISC | 8fc85d51 | Wearable pendant with BLE radio (RF variety), active in 2026 |
| 4 | machdyne/blaustahl | pcb/blaustahl_v0/blaustahl.kicad_pcb | 8 (20240108) | 2 | Lone Dynamics permissive (BSD-2-style, source/binary/physical) | f5e7435a | USB mass-storage device, KiCad 8 |
| 5 | machdyne/sergei | pcb/v0/ld5.kicad_pcb | 8 (20240108) | 4 | Lone Dynamics permissive | f07cbad3 | FPGA-computer motherboard, 4 layers |
| 6 | machdyne/werkzeug | pcb/werkzeug_v3/werkzeug.kicad_pcb | 8 (20240108) | 2 | Lone Dynamics permissive | af6bd818 | USB multi-tool, KiCad 8 |
| 7 | lynchaj/floptini | Hardware/floptini.kicad_pcb | 10 (20260206) | 2 | BSD-3-Clause | 786fed4a | USB floppy-drive controller, very active (2026-12) |
| 8 | machdyne/einszeit | pcb/einszeit_v1/einszeit.kicad_pcb | 10 (20260206) | 4 | CERN-OHL-P-2.0 | 4e97ab68 | Security device, KiCad 10, 4 layers |
| 9 | emard/ulx3s | ulx3s.kicad_pcb | 7 (20221018) | 4 | MIT-style text + silkscreen clause | 6a92cec6 | Well-known ECP5 board, BGA-381 footprint, older format coverage |
| 10 | OpenEVSE/OpenEVSE_PLUS | OpenEVSE_PLUS_v6.5.1_6Layer/v6_6layer.kicad_pcb | 8 (20240108) | 6 | CC BY-SA 3.0 (README) | 36abfe2c | Mains EV charging controller (240/277 VAC), 6 layers |

Notes:

- Layer counts, file versions and licenses were read from the repositories
  themselves (license files and `.kicad_pcb` headers at the pinned HEADs).
- Two licenses fall outside the common SPDX set: TAPR OHL 1.0 (ohdsp) and the
  Lone Dynamics permissive text (machdyne). Both permit redistribution of the
  files, so the examples can ship the board plus the license text. ulx3s is
  MIT-style but adds a clause that the EMARD/RADIONA/FER logotypes must stay
  on the top silkscreen, worth mentioning in the example README.
- The OpenEVSE KiCad file is a conversion of the Eagle v6.5.1 6-layer design,
  added by the maintainer (Chris Howell, 2026-10-25) together with its Gerbers;
  the README states CC BY-SA 3.0 for the hardware files. Noted as provenance.
- Four of the ten boards come from the same vendor (machdyne/Lone Dynamics):
  their licenses are uniform and the boards cover 2/4 layers and USB. If a
  fifth machdyne board ever replaces one of the others, prefer a different
  vendor instead.
