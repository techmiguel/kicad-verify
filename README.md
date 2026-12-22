# kicad-verify

[![tests](https://github.com/techmiguel/kicad-verify/actions/workflows/tests.yml/badge.svg)](https://github.com/techmiguel/kicad-verify/actions/workflows/tests.yml)
[![release](https://img.shields.io/github/v/tag/techmiguel/kicad-verify?label=release)](CHANGELOG.md)
[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![PyPI](https://img.shields.io/pypi/v/kicad-verify)](https://pypi.org/project/kicad-verify/)

**kicad-verify checks a KiCad board before you send it to the fab, and tells you what is wrong, what it could not check, and why. It is built to be driven by AI agents as well as by people and CI.**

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

## Quick start

Requires Python 3.10+ and KiCad 10 (`kicad-cli`, tested with 10.0.5 and 10.0.6).

```bash
pip install kicad-verify
kicadverify setup                               # downloads the pinned kicad-happy engine
kicadverify init path/to/project --ci github    # verification/pcb/ + a GitHub Actions workflow
kicadverify verify path/to/project --gate fab   # ready to fabricate? (10-20 s on a two-layer board)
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

The first run on a new project is expected to block on NOT_VERIFIABLE requirements: they name the input they need, such as the target fab profile, the critical pins from the datasheets, the mounting holes or the approved footprints. Provide it, or exclude the requirement with a reason. [`tests/reference/rele`](tests/reference/rele) is a complete configuration for a real board.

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
| 0.1 mm track | FAB-DFM-001, PCB-DRC-001 |
| Ground copper 2.8 mm from mains, barrier declared at 4 mm | ISO-SEP-001 |
| Gerbers exported before a track moved; drill changed after export | FAB-STALE-001, FAB-DRILL-001 |
| CPL at the body centre; part missing from the CPL or BOM | FAB-CPL-001, FAB-BOM-001 |
| Track inside a mounting-hole washer area | PCB-KEEPOUT-001 |
| Silkscreen ink over an exposed pad | PCB-SILK-001 |
| USB D+ routed longer than D-, a via on one line only | PCB-USB-001 |
| EN pull-up 10 kΩ → 10 MΩ, fuse 500 mA → 50 A | no rule: caught by the reviewer at the release gate |
| Board-to-board header reversed (ground on the I2C lines of the mating board) | BRD-LINK-001 (declared connections) |

## Does it work? The public bench

[`bench/boards.yaml`](bench/boards.yaml) is a bench of 53 public KiCad boards from 53 repositories
(KiCad 7, 8, 9 and 10 files), each pinned to the commit its labels were checked on. It holds 91 defect
labels over 12 requirement families and 68 noise or intended-design labels, every one with what was
checked in the files and the date. 13 boards are negative controls: their owners report them
fabricated and working, and the manifest quotes where they say so. It rebuilds from a fresh clone:

```bash
kicadverify bench bench/boards.yaml --fetch --init --results docs/RESULTS.md   # full mode needs KiCad 10
```

Full run, KiCad 10.0.9, 2026-12-22 ([docs/RESULTS.md](docs/RESULTS.md), with the commit and the rates
per family):

- **Noise labels still failing:** 0/42 (95% interval 0 to 8%).
- **Negative controls with a false FAIL:** 4/13 (13 to 58%), 15 false FAILs in all, 10 of them in
  one board's placement file.
- **Recall over labelled defects:** 90/91 (94 to 100%).

The recall is the weakest of the three. 90 of the 91 defects began as a finding kicad-verify printed
that a person confirmed, so it measures whether the tool keeps catching what it caught. The one
defect found without the tool, a SIM card-detect switch wired backwards that the board's owner
documented, is missed. A recall that says what the tool misses needs defects found another way:
owners' errata and fixes in later revisions, which is milestone M3's work. CI runs the bench in fast
mode on every change to the checks and fails on a lost defect label or a new noise FAIL.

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
kicadverify release PATH                     # fab gate + review + sign-offs, then the release manifest
kicadverify audit PATH                       # do the files still match the release manifest?
kicadverify explain CIR-POL-001 --path PATH  # source, evidence and coverage behind one verdict
kicadverify requirements PATH [--lint]       # traceability table, or validate the requirement set
kicadverify checks                           # what each verifier covers and does not
kicadverify tokens PATH                      # token usage of the AI sessions driving this project
kicadverify profiles [--from FAB.kicad_dru]  # built-in fab profiles, or one made from a fab's KiCad rules
kicadverify bench bench/boards.yaml --fetch  # the labelled bench: recall and noise over hand-verified boards
```

`kicadverify --help` lists every command. `verify` writes `verification/pcb/reports/verification_report.md` and `verify_report.json`; `--junit FILE` and `--markdown FILE` write copies for CI. Exit codes: 0 the gate passes, 1 blocked, 2 the requirement set has errors, 3 no KiCad project.

**In CI.** The workflow written by `init --ci github` runs the fab gate on every push with kicad-cli from the official KiCad image. It publishes the report in the job summary, a JUnit file and the evidence, and pins the kicad-verify version that wrote it.

**On pull requests.** `init --ci github-pr` also writes a PR bot: on a pull request that touches a `.kicad_pcb`, kicad-verify verifies each changed board and posts the findings (gate verdict, blockers, what it could not check) as one comment that updates itself on every new push instead of piling up comments. The bot only reports; add `--fail-on-blocked` to your copy to also make the job red when the gate does not pass. It runs with the default `GITHUB_TOKEN` (`pull-requests: write`); on a fork's pull request that token cannot comment, and the bot stays quiet.

Install a tagged release rather than `main`: a new version can change verdicts and invalidate sign-offs ([CHANGELOG.md](CHANGELOG.md)).

## Limits

No tool can prove a board works. VERIFIED means "no defect of this kind within this coverage". The deterministic checks remove classes of mistakes; the reviewer finds some design-intent problems and can miss others; sign-offs cover what only a person with the parts in hand can check.

One run verifies one board. Connections to other boards are checked only where they are declared (`params.interconnects`, BRD-LINK-001).

Fab profiles: the built-in JLCPCB 2-layer and OSH Park 4-layer profiles are marked unconfirmed until someone checks them against the fab's current capabilities. For any other fab or process, build one from the fab's own KiCad rules with `kicadverify profiles --from`.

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
