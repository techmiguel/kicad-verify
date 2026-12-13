---
title: I ran a checker over six public KiCad projects. It found two real wiring gaps.
date: 2026-12-13 10:00:00 -0400
tags: [KiCad, Verification, OpenHardware, kicad-verify]
description: 14 boards from six open-hardware repositories, hundreds of flags, two defects worth a maintainer's time — and how I told the difference.
---

<!-- DRAFT. Do not publish until both issues are filed: replace ISSUE_URL_1 / ISSUE_URL_2 and, if the maintainers have answered, add what they said. -->

I wanted to know what happens when a verification tool meets other people's boards, not mine. So I took six public KiCad projects, ran [kicad-verify](https://github.com/techmiguel/kicad-verify) on all 14 boards in them, and read what came out.

Most of it was noise, and that is the first thing worth saying.

## What the tool says, and what it means

On a project nobody configured for it, a verifier has no fab profile, no BOM format, no list of critical pins. So it reports `FAILED` on missing Gerbers, on BOM and CPL mismatches, on Gerbers exported from an older revision. Those are true statements about the repository, and useless to the people who maintain it. The same goes for a ferrite bead called `FerriteBead` in the schematic and `Ferrite_Bead` on the PCB, or courtyards that overlap by a hair.

I filed none of that. A bug report that costs the maintainer an evening and fixes nothing is a bad trade.

What was left, after I threw away everything I could not defend, were two findings. For each, before writing a word, I checked it **without** the tool that found it.

## Finding 1: a reset line that goes nowhere (`ohdsp/DSP-ADAU1452`)

The tool reported two ERC errors in the DSP board's schematic: a dangling label `SPI_M_RST`, and a sheet pin with no matching hierarchical label inside its sheet. ERC errors are common and often harmless, so I ran `kicad-cli sch erc` myself and then read the files.

The ADAU1452 sheet exposes an `SPI_M_RST` output. At the top level it goes to a label that nothing else uses. Inside the sheet there is no label to receive it. On the other side, the Connectors sheet has an input called `M_RST`, which nothing drives. The PCB has no net for this signal at all. The other SPI lines are joined correctly; this one has two different names and no wire between them.

Maybe it is deliberate. But as drawn, the DSP's reset output reaches neither the connector nor anything else. Issue: ISSUE_URL_1.

## Finding 2: an EEPROM on the wrong pinout (`apfaudio/eurorack-pmod`)

This one came from a pin-mapping check: footprint pad 6 of U5 has no symbol pin. KiCad's own DRC had been grumbling about the same spot — a solder-mask bridge between the `VDD` track and "pad 6, no net".

U5 is a 24AA025UIDT. The schematic uses a 5-pin EEPROM symbol; the footprint is SOT-23-6. In Microchip's datasheet the 6-pin SOT-23 version has `SCL, VSS, SDA, A1, A0, VCC` on pins 1 to 6. On the board, pad 4 (`A1`) is tied to `VDD` and pad 6 (`VCC`) has no net.

If that reading is right, the chip's supply pin is floating and its address pin is on the rail. Plausibly it still answers on the bench — current can find its way through the input protection — which is exactly why this kind of bug survives for revisions. The issue I filed is written as a question, because I do not know which part is actually assembled: ISSUE_URL_2.

## What I take from it

Two out of fourteen boards is not a damning number; these are good projects, with real users. What I would draw instead:

1. **The valuable result is the one you can check without the tool.** Both findings above reduce to something a person can verify in ten minutes with a datasheet or `kicad-cli`. A flag you cannot reproduce independently is a hypothesis, not a report.
2. **A tool that cannot say "I cannot decide" is dangerous.** Most of what I saw was the checker correctly refusing to claim a board was fine. That is a feature; it also means the output of a first run is a to-do list, not a verdict.
3. **It was wrong once, too.** On the DSP board it flagged 128 "net differences" that were only hierarchical path prefixes: `/ADAU1452/I2C_SDA` against `/I2C_SDA`. Same net, different spelling. That one is on me, and now has a regression test coming.

The drafts of both issues are in [`docs/findings`](https://github.com/techmiguel/kicad-verify/tree/main/docs/findings).
