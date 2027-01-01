# kicad-verify

[![tests](https://github.com/techmiguel/kicad-verify/actions/workflows/tests.yml/badge.svg)](https://github.com/techmiguel/kicad-verify/actions/workflows/tests.yml)
[![release](https://img.shields.io/github/v/tag/techmiguel/kicad-verify?label=release)](CHANGELOG.md)
[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![PyPI](https://img.shields.io/pypi/v/kicad-verify)](https://pypi.org/project/kicad-verify/)

**kicad-verify checks a KiCad board before you send it to the fab, and tells you what is wrong, what it could not check, and why. `kicadverify ship` gives the one answer an order needs, READY or NOT READY, and builds the exact files to upload. It is built to be driven by AI agents as well as by people and CI.**

Run it on your project. It reports which requirements pass, which fail, and which need information from you (a datasheet pin, the fab's limits). Everything runs locally, and the fab gate needs no account or API key. It works from the command line, in CI, or driven by an AI agent such as Claude Code. Boards saved by KiCad 8, 9 and 10 are supported; checking them requires KiCad 10's `kicad-cli`.

Every requirement has a source (datasheet, fab capability, standard, design intent), a way to verify it (a deterministic check, an independent reviewer whose quotes are re-checked by code, or a human sign-off) and ends in one of four states:

| VERIFIED | FAILED | NOT_VERIFIABLE | NOT_RUN |
|---|---|---|---|
| checked over its whole scope, no defect | a defect that is not waived | could not decide: missing input or partial coverage | nothing has checked it for this design |

Gates (`dev`, `fab`, `release`) decide from those states. Nothing is VERIFIED by default, and every report says what each check does not cover.

## Built for AI agents

An agent that edits a board needs a verdict it can act on, not a log to interpret. kicad-verify is designed around that:

- **Machine-readable results.** The exit code says whether the gate passes; `verification/pcb/reports/verify_report.json` lists every requirement with its state, findings and the input it still needs.
- **No silent passes.** A check that cannot decide reports NOT_VERIFIABLE with the missing input (a datasheet pin, a fab limit), so the agent knows what to look up or ask instead of assuming the board is fine.
- **Evidence the agent cannot invent.** The independent reviewer must back each finding with quotes from the project files, and every quote is re-checked by code against those files before the finding counts.
- **A fast inner loop.** `verify --fast` runs in about 4 s, so it can run after every edit.

Any agent that can run commands can use it. **In Claude Code**, `kicadverify install-claude` adds, for the current user, hooks and `/pcb-verify`, `/pcb-review` and `/pcb-release` skills: the fast checks run after every KiCad edit, a blocked `dev` gate goes back to the agent with the failing requirements, and the full gate runs when the agent finishes if the design changed. Existing hooks are kept, and `uninstall-claude` removes only what was added.

**In KiCad**, a "Check before ordering" button in the PCB editor (KiCad 9 or later, IPC plugin) runs `ship` on the saved board and opens the answer in the browser: READY, or NOT READY with each blocker and what to do. Install `dist/kicad-verify-pcm-*.zip` (built by `python plugin/build_pcm.py`) with the Plugin and Content Manager's *Install from File*; KiCad then installs kicad-verify into the plugin's own Python environment. The fab (jlcpcb or pcbway) is set in `settings.json` in the plugin's settings folder.

**Over MCP**, for any agent client (Claude Code, Claude Desktop, Cursor, the KiCad MCP servers' hosts), `kicadverify mcp` serves four tools on stdio: `verify` (gate, blockers with what to do, FAIL findings), `ship` (READY or NOT READY to order, with the package), `explain` (the chain of proof behind one verdict) and `checks` (what each verifier covers and does not). An agent that designs the board with one MCP server can then check it with another before it says the board is done:

```bash
claude mcp add kicad-verify -- kicadverify mcp
```

## Quick start

Requires Python 3.10+ and KiCad 10 (`kicad-cli`, tested with 10.0.5 and 10.0.6).

```bash
pip install kicad-verify
kicadverify setup                               # downloads the pinned kicad-happy engine
kicadverify init path/to/project --ci github    # verification/pcb/ + a GitHub Actions workflow
kicadverify verify path/to/project --gate fab   # ready to fabricate? (10-20 s on a two-layer board)
kicadverify ship path/to/project --fab jlcpcb   # READY or NOT READY, and the package to upload
```

On a real board with a reversed LED (output abridged):

```
kicad-verify [full] rele-esp12f  design b48682a0dbc1
Requirements: 41 applicable  VERIFIED 26  FAILED 5  NOT_VERIFIABLE 0  NOT_RUN 10
  FAILED         PCB-PARITY-001   rele-esp12f: 2 schematic/PCB differences [32/32 schematic components]
  FAILED         CIR-POL-001      rele-esp12f: 1 polarity error [4/4 polarized parts]
  ...
  FAIL CIR-POL-001: rele-esp12f: 1 polarity error
       - D2 (LED relay (red)): LED anode on Net-(D2-A) resolves to GND - reversed, it will never light
Gate fab: BLOCKED by 4
```

<p align="center">
  <img src="https://raw.githubusercontent.com/techmiguel/kicad-verify/main/docs/media/verify.gif" alt="kicadverify verify catching two real CPL placement errors (J1, U1) on LoadPilot" width="856">
</p>

The first run on a new project usually ends NOT READY, and `ship` says why in three groups, each finding with a key in brackets:

```
NOT READY: jlcpcb (jlcpcb-1-2-layer-standard), design f46549467252
1 requirement with warnings to review (fix them, or accept the ones that are fine: ...):
  CIR-ROLE-001: encoder_board: 2 bus signals to confirm
      - I2C line Net-(J3-Pin_1) (U1.SDA) has no pull-up resistor on this board; it also goes to J3, so it is fine only if the other side pulls it up  [5a5454ee6a]
      - I2C line Net-(J4-Pin_1) (U1.SCL) has no pull-up resistor on this board; it also goes to J4, so it is fine only if the other side pulls it up  [da30e32fa2]
Not checked on this board: PCB-PINS-001 (no critical pins listed in verification/pcb/pins.yaml; ...); PCB-HOLE-001 (no enclosure drawing given ...)
```

1. **Failed requirements to fix:** defects. Fix them, or accept one you have judged with `kicadverify accept KEY --reason ... --by NAME`.
2. **Requirements with warnings to review:** findings below a FAIL that the requirement still wants a person to see (KiCad ERC warnings, a bus signal that leaves the board). `kicadverify accept --warnings --reason ... --by NAME` accepts every one listed, never a FAIL.
3. **Checks waiting on an input or a decision:** a footprint from a project library to approve, an item a check could not decide (a capacitor on a rail of unknown voltage). Supply the input, accept the item after checking it by hand, or `kicadverify exclude ID --reason ... --by NAME` when the requirement does not apply.

Each acceptance is a line in `verification/pcb/waivers.yaml` with its reason, who and when, and every report lists it, so READY still means every finding was fixed or consciously accepted. Requirements that only compare what you declare (critical pins, enclosure holes, isolation barriers on a board that carries mains) are listed as not checked until you declare it. On the 12 public boards their owners report working, a first run gives about 5 blockers, most of them errors KiCad's own DRC reports and footprints from project libraries; one board reaches READY after accepting two warnings. [`tests/reference/rele`](tests/reference/rele) is a complete configuration for a real board.

If `kicad-cli` is not on `PATH` or in the default install folder, set `KICAD_CLI`. It can point to a wrapper around the official `kicad/kicad:10.0` image, which is what the CI workflow does.

## What it catches

Every false alarm found while running it on public KiCad 8, 9 and 10 boards is fixed and covered by a regression test ([CHANGELOG.md](CHANGELOG.md)).

Defects seeded into a board that was fabricated and assembled ([smartRele](https://github.com/techmiguel/smartRele)), configured with the reference set. **21 of 23 block the fab gate**; the unmodified board passes it. Method and full table: [docs/RESULTS.md](docs/RESULTS.md).

| Seeded defect | Requirement FAILED |
|---|---|
| LED or relay flyback diode reversed | CIR-POL-001 |
| 3.3 V rail fed by a 1.8 V regulator | CIR-REG-001 |
| LED resistor 220 Ω → 10 Ω, transistor base resistor 1 kΩ → 10 Ω | CIR-LED-001, CIR-BJT-001 |
| Electrolytic rated 4 V on a 5 V rail | KH-* (kicad-happy VD-001) |
| Footprint pad renumbered | PCB-PINMAP-001, PCB-PINS-001 |
| Resistor value changed in the schematic only | PCB-PARITY-001 |
| Clearance rules relaxed below the fab's minimum (DRC stays clean) | FAB-RULES-001 |
| 0.08 mm track | FAB-DFM-001, PCB-DRC-001 |
| Ground copper 2.8 mm from mains, barrier declared at 4 mm | ISO-SEP-001 |
| Gerbers exported before a track moved; drill changed after export | FAB-STALE-001, FAB-DRILL-001 |
| CPL at the body centre; part missing from the CPL or BOM | FAB-CPL-001, FAB-BOM-001 |
| Track inside a mounting-hole washer area | PCB-KEEPOUT-001 |
| Silkscreen ink over an exposed pad | PCB-SILK-001 |
| USB D+ routed longer than D-, a via on one line only | PCB-USB-001 |
| EN pull-up 10 kΩ → 10 MΩ, fuse 500 mA → 50 A | no rule: caught by the reviewer at the release gate |
| Board-to-board header reversed (ground on the I2C lines of the mating board) | BRD-LINK-001 (declared connections) |

## Ready to order: `kicadverify ship`

`ship` answers "can I order this board now?" for one fab (`--fab jlcpcb` or `--fab pcbway`) and leaves the
files to upload in `verification/pcb/ship/FAB/`:

1. It builds the package from the board itself, never from exports lying in the folder: Gerbers with the
   zones refilled, Excellon drill files, a BOM of the fitted parts with the fab's part number (from the
   footprint, its symbol, or the designer's own BOM line), and a CPL with every ordered part at the middle
   of its pads.
2. It runs the full verification against that package (ERC, DRC, parity, circuit checks, the fab's
   capability profile, BOM and CPL against the board).
3. It reads the zip back on its own (FAB-PKG-001): every layer the fab needs, every file complete, the
   outline in the Gerbers the size of the board, a part number on every line the fab has to source.

READY needs all three, a fab profile confirmed against the fab's page in the last six months, and
kicad-cli. Anything else is NOT READY, with each blocker and what to do about it; a finding you accept
goes in `waivers.yaml` with a reason, so READY always means every finding was fixed or consciously
accepted. `ship.json` records the verdict, the sha256 of every file and what READY does not cover.

On smartRele with the configuration in [`tests/reference/rele`](tests/reference/rele):

```
$ kicadverify ship smartRele --fab jlcpcb
READY: jlcpcb (jlcpcb-1-2-layer-standard), design ab8d9076dbad
Upload rele-esp12f-jlcpcb-gerbers.zip under 'Add gerber file'. For assembly, add rele-esp12f-jlcpcb-bom.csv
as the BOM and rele-esp12f-jlcpcb-cpl.csv as the CPL, then check every part's orientation in JLCPCB's
placement preview.
```

The package was checked against a real order: for smartRele v3.1, whose JLCPCB boards work, `ship`'s BOM
orders the same 32 parts with the same LCSC numbers, and its CPL puts all 32 at the same positions as the
CPL that was ordered with. One rotation differs (the relay, which JLCPCB's library orients its own way),
which is why READY tells you to check the placement preview.

READY never means the board works. It does not cover the circuit's behaviour (no simulation, no firmware,
no bring-up), thermal, EMC or RF performance, part orientation in the fab's library, stock and price, or
mechanical fit beyond the checks you configure. Ordering and paying stay with you.

## Does it work? The public bench

[`bench/boards.yaml`](bench/boards.yaml) is a bench of 53 public KiCad boards from 53 repositories
(KiCad 7, 8, 9 and 10 files), each pinned to the commit its labels were checked on. It holds 92 defect
labels over 12 requirement families and 68 noise or intended-design labels, every one with what was
checked in the files and the date. 13 boards are negative controls: their owners report them
fabricated and working, and the manifest quotes where they say so. It rebuilds from a fresh clone:

```bash
kicadverify bench bench/boards.yaml --fetch --init --results docs/RESULTS.md   # full mode needs KiCad 10
```

Full run, KiCad 10.0.9, 2026-12-30 ([docs/RESULTS.md](docs/RESULTS.md), with the commit and the rates
per family):

- **Noise labels still failing:** 0/42 (95% interval 0 to 8%).
- **Negative controls with a false FAIL:** 0/13 (0 to 23%). On 2026-12-22 it was 4 of 13, with 15 false
  FAILs; the four classes behind them (a CPL split into top and bottom files, CPL lines the BOM does not
  order, courtyards that overlap while the parts do not, a mounting hole in an antenna keep-out) are fixed.
- **Recall over labelled defects:** 91/92 (94 to 100%).

That recall flatters the tool: all but one of those defects began as a finding kicad-verify printed
that a person confirmed, so it measures whether the tool keeps catching what it caught. The one
defect found without the tool, a SIM card-detect switch wired backwards that the board's owner
documented, is still missed.

**Defects the tool never saw.** [`bench/seed.py`](bench/seed.py) plants one defect at a time in each of
the 13 negative controls (14 kinds: a thin track, a tiny via, a huge or thin-ringed plated hole, copper
at the edge, a gap in the outline, a part off the board or on top of another, silkscreen across pads, a
short across a part, swapped pad nets, a changed value, a deleted part, a part DNP on the PCB only) and
ships each copy. On 2026-12-30 `ship` stopped 174 of the 174 defects planted (95% interval 98 to 100%; the rates per kind and the commit are in [docs/RESULTS.md](docs/RESULTS.md)). Getting there fixed two gaps in the tool (a part marked DNP on the PCB only went unseen, and the CPL put through-hole parts at pin 1) and three bugs in the operators themselves. These are defects planted by rule, not designers' mistakes: they show that
whole classes of error stop the order, not how often a real designer's error is caught.

**Real errata.** That number comes from defects that owners reported in the issues of 58 public KiCad projects (53 repositories), each board shipped at the last commit before its report, with no configuration, the way an outsider would ship it (`bench/errata.yaml`, `python bench/errata.py`). Each erratum's family, and whether that family is in this tool's stated coverage, was written down before the run. On 2026-12-30 `ship` caught 5 of the 58 (95% interval 4 to 19%): 5 of the 20 in its stated coverage, mostly unconnected pins and pads, and none of the 38 outside it, which are connector and chip pinouts that disagree with a datasheet, TX/RX and SDA/SCL swaps, footprints whose package is not the ordered part, wrong values and silkscreen labels. So a READY is far from "the board works": it says the defects this tool looks for were not found, and most real errata are of kinds it does not look for yet. Every board came out NOT READY, also for reasons unrelated to the erratum (inputs the project has not declared); only a FAIL that names the reported defect, read by hand, counts as caught. Each verdict is in [docs/RESULTS.md](docs/RESULTS.md) and `bench/errata-results.json`. With the part checks (pinouts against KiCad's library and the datasheet, crossed bus signals, MCU pin functions, size coded in part numbers) the same 57 errata give 18. Errata the code had not seen give less: 3 of 34 on a first held-out set, 1 of 36 on a second one after checks were written from the first set's misses, and 11 of 41 on a third one chosen the same way (11 of its 33 in coverage). Each new set brings defect families the checks before it did not cover; see [docs/RESULTS.md](docs/RESULTS.md#held-out-errata).

CI runs the bench in fast mode on every change to the checks and fails on a lost defect label or a new
noise FAIL.

Labelling the 37 boards added for this bench turned up more than twenty classes of false alarm, all
fixed (see the CHANGELOG): full-speed USB pairs judged at high-speed limits, KiCad's thermal-relief
and courtyard errors the designer had accepted, stale zone outlines in Gerber comparisons, I2C
pull-ups to a rail name kicad-happy does not read, and more.

A second, strict bench guards the noise floor: [`bench/examples.yaml`](bench/examples.yaml) labels
by hand every FAIL kicad-verify prints on the ten public boards in [`examples/`](examples), in
fast mode (run in CI) and in full mode with KiCad's ERC and DRC (35 labelled defects, run by hand:
`kicadverify bench bench/examples.yaml --mode full`). A FAIL that no label accounts for fails the
bench. Labelling them on 2026-12-22 turned up nine classes of false alarm in fast mode and ten more
in full mode, all fixed since (see the CHANGELOG). It measures false alarms, not recall: its
labels started from the tool's own output.

## How it works

```
 requirements (base + project)      verifiers                        verdicts          gates
 ─ source                       ┌─ kicad-cli ERC / DRC            ┐
 ─ verification method          ├─ parity, pin map, board checks  │  VERIFIED
 ─ acceptance criterion  ─────► ├─ circuit checks, kicad-happy    ├─► FAILED        ─► dev / fab / release
 ─ gate                         ├─ fab profile: rules + DFM       │  NOT_VERIFIABLE      │
                                ├─ Gerber / drill / BOM / CPL     │  NOT_RUN             ▼
                                ├─ declarative assertions         │  + evidence     release manifest
                                ├─ independent reviewer           │  + coverage     (SHA-256 of every file)
                                └─ human sign-offs                ┘
```

- **Requirements** come from [the base set](kicadverify/data/requirements_base.yaml) plus the project's own. A project requirement can be checked declaratively (`pin_net`, `value`, `footprint`, `field`, `net_exists`, `board_size`, `layer_count`, `track_width`), by the reviewer or by a sign-off.
- **Coverage is explicit.** Each verifier reports what it checked out of how many items and lists what it could not check. Partial coverage stays NOT_VERIFIABLE until a person waives each gap with a reason. What each verifier never covers is in [docs/COVERAGE.md](docs/COVERAGE.md).
- **Evidence** is kept: hashed inputs, raw ERC/DRC output, the reviewer's verbatim quotes (a PASS without a quote found in the cited file is rejected) and sign-offs bound to the design and policy hashes.
- **Second-source pass.** Findings the engine also reports are tagged ("confirmed by kicad-cli DRC"), so the report shows where the two independent readers agree. ERC's `hier_label_mismatch` is judged by consequence: a sheet pin nobody wires is drawing hygiene (PCB-HYGIENE-001); a wired pin whose label vanished stays a connection error. Committed copper pours count as routing copper, so a power net carried only by a pour is examined with a coverage note, not reported unrouted.
- **Gates.** `dev` blocks on confirmed defects and runs after every edit in Claude Code. `fab` answers "ready to fabricate" and runs in CI without API keys. `release` adds the reviewer and the sign-offs.
- **Release record.** `release` writes a manifest with the SHA-256 of every design file, fabrication output and report; `audit` fails if anything changed before upload. Reports also record the policy, tools and design intent, and can be signed as in-toto attestations.

The full model: [docs/VERIFICATION.md](docs/VERIFICATION.md).

## Project configuration

`kicadverify init` creates `verification/pcb/`:

| File | Purpose |
|---|---|
| `requirements.yaml` | Parameters (fab profile, net voltages, mounting holes, isolation barriers), project requirements, overrides and exclusions with reasons |
| `pins.yaml` | Critical pins copied from the datasheets, compared with the PCB |
| `approved_footprints.txt` | Footprints checked against their datasheets |
| `waivers.yaml` | Accepted findings and coverage gaps: reason, date, author, optional expiry |
| `design_intent.md` | Supply, loads, environment and intentional decisions, read by the reviewer |
| `signoff.yaml` | Human sign-offs, written by `kicadverify signoff` |
| `release/`, `attestations/` | Release manifests and attestations; keep them in version control |

A project requirement with its source and a declarative check:

```yaml
requirements:
  - id: PRJ-PWR-001
    text: "The ESP-12F module is supplied from +3V3 on its VCC pin"
    source: {kind: datasheet, ref: "ESP-12F pin definitions, pin 8 VCC", file: docs/datasheets/esp8266ex.pdf}
    check: {type: pin_net, ref: U2, pin: 8, net: "+3V3"}
```

## Commands

```bash
kicadverify init PATH [--board X.kicad_pro] [--ci github|github-pr]  # verification/pcb/ for one board
                                                    # (and a CI workflow, or the PR bot)
kicadverify verify PATH [--gate fab] [--fast] # deterministic checks; --fast skips ERC/DRC/re-plot (~4 s)
kicadverify review PATH                      # + independent reviewer (Claude Code CLI, 2-5 min)
kicadverify agent-review PATH [--fix]        # + an agent classifies every finding with checked citations;
                                             # --fix repairs a copy and re-verifies it as the gate
kicadverify diff REV_A REV_B [--fast]        # what a change introduced, resolved or moved
kicadverify signoff HUM-FIT-001 --by "Name" --path PATH [--fail --note "..."]
kicadverify exclude ISO-SEP-001 --reason "No hazardous voltage" --by "Name" --path PATH  # does not apply here
kicadverify ship PATH [--fab jlcpcb|pcbway] [--no-assembly]  # READY or NOT READY to order, and the package
kicadverify release PATH                     # fab gate + review + sign-offs, then the release manifest
kicadverify audit PATH                       # do the files still match the release manifest?
kicadverify explain CIR-POL-001 --path PATH  # source, evidence and coverage behind one verdict
kicadverify requirements PATH [--lint]       # traceability table, or validate the requirement set
kicadverify checks                           # what each verifier covers and does not
kicadverify mcp                              # the same over MCP (stdio) for AI agents
kicadverify tokens PATH                      # token usage of the AI sessions driving this project
kicadverify profiles [--from FAB.kicad_dru]  # built-in fab profiles, or one made from a fab's KiCad rules
kicadverify bench bench/boards.yaml --fetch  # the labelled bench: recall and noise over hand-verified boards
```

`kicadverify --help` lists every command. `verify` writes `verification/pcb/reports/verification_report.md` and `verify_report.json`; `--junit FILE` and `--markdown FILE` write copies for CI. Exit codes: 0 the gate passes, 1 blocked, 2 the requirement set has errors, 3 no KiCad project.

**As a GitHub Action.** Without running `init`, a workflow step can verify a board or ask whether it is ready to order. The action runs kicad-cli from the official KiCad image, writes the verdict to the job summary, uploads the reports and the fab package, and fails the job when the gate is blocked or the board is NOT READY:

```yaml
- uses: actions/checkout@v4
- uses: techmiguel/kicad-verify@v0.11.0
  with:
    command: ship        # or verify (default), or pr-comment
    path: hardware/main  # the folder with the .kicad_pro
    fab: jlcpcb
```

Inputs: `command`, `path`, `gate` (dev, fab, release), `fab` (jlcpcb, pcbway), `assembly`, `fast`, `fail-on-blocked`, `kicad-image`. Outputs: `verdict` (PASS, BLOCKED, READY, NOT READY) and `exit-code`. The action installs the kicad-verify of the tag you pin, so verdicts change only when you bump it.

**In CI.** The workflow written by `init --ci github` runs the fab gate on every push with kicad-cli from the official KiCad image. It publishes the report in the job summary, a JUnit file and the evidence, and pins the kicad-verify version that wrote it.

**On pull requests.** `init --ci github-pr` also writes a PR bot: on a pull request that touches a `.kicad_pcb`, kicad-verify verifies each changed board and posts the findings (gate verdict, blockers, what it could not check) as one comment that updates itself on every new push instead of piling up comments. The bot only reports; add `--fail-on-blocked` to your copy to also make the job red when the gate does not pass. It runs with the default `GITHUB_TOKEN` (`pull-requests: write`); on a fork's pull request that token cannot comment, and the bot stays quiet.

Install a tagged release rather than `main`: a new version can change verdicts and invalidate sign-offs ([CHANGELOG.md](CHANGELOG.md)).

## Limits

No tool can prove a board works. VERIFIED means "no defect of this kind within this coverage". The deterministic checks remove classes of mistakes; the reviewer finds some design-intent problems and can miss others; sign-offs cover what only a person with the parts in hand can check.

One run verifies one board. Connections to other boards are checked only where they are declared (`params.interconnects`, BRD-LINK-001).

Fab profiles: the built-in JLCPCB and PCBWay profiles (1-2 layers and multilayer, at the base price) were read from each fab's capability page on 2026-12-30, with the page and the date in the profile; a profile older than six months is reported unconfirmed again and blocks `ship` until someone reads the page and updates it. The OSH Park 4-layer profile is still unconfirmed. For any other fab or process, build one from the fab's own KiCad rules with `kicadverify profiles --from`.

## Development

```bash
pip install -e ".[dev]"
ruff check .
pytest                                  # unit tests; integration tests run when kicad-cli is available
python tests/seeded/run_seeded.py       # seeded-defect bank (~10 min), then tests/seeded/make_results.py
```

Circuit and DFM detectors come from [kicad-happy](https://github.com/aklofas/kicad-happy) by aklofas (MIT), run as an external engine at a pinned version.

## License

MIT
