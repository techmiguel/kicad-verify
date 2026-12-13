# Findings on public KiCad projects

Drafts of issues for upstream projects, each verified independently of kicad-verify before being written (see the file header for repository and commit). Nothing here has been posted: the maintainers' repositories are read-only from this environment.

| Project | Finding | Verified with |
|---|---|---|
| ohdsp/DSP-ADAU1452 | `SPI_M_RST` sheet pin / label not connected | `kicad-cli sch erc`, file inspection |
| apfaudio/eurorack-pmod | 24AA025UIDT on a 5-pin symbol; VCC pad 6 without net | datasheet pinout, PCB nets |

Ran on 6 projects (14 boards). Everything else flagged was either configuration noise (no fab profile, Gerbers from another export) or not worth reporting (cosmetic value mismatches, courtyard overlaps), and it is deliberately not reported.

Possible false positive in kicad-verify itself: `PCB-PARITY-001` on DSP-ADAU1452 reports 128 net-name differences that are only hierarchical-path naming (`/ADAU1452/I2C_SDA` vs `/I2C_SDA`). Worth a regression test.
