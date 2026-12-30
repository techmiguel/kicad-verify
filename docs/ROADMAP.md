# Roadmap

The goal: kicad-verify is the open standard an agent, a team or a fab uses to answer "is this board ready?"
with evidence, the way tests and CI answer it for software. This file turns that goal into milestones with
acceptance criteria that can be measured from the repository, PyPI or GitHub. A milestone is done when every
criterion is met, not when its code is merged.

Items marked **(owner)** need the maintainer: a tag, a publication, a post or a message to another project.

## Where it stands (2026-12-30)

| Measure | Value | Source |
|---|---|---|
| Released version | 0.9.0 on PyPI since 2026-12-22 | PyPI, CHANGELOG |
| Tests | 250 unit + 9 integration (kicad-cli 10.0.9) passing | `pytest` |
| Labelled bench | 53 public boards, 92 defect labels, 68 noise or intended labels, 13 negative controls | `bench/boards.yaml` |
| False FAILs on working boards | 0 of 13 negative controls, full mode | `docs/RESULTS.md` |
| Defects planted in working boards | 174 of 174 stop `ship` (95% interval 98 to 100%) | `docs/RESULTS.md` |
| Seeded defects on the author's board | 21 of 23 block the fab gate | `docs/RESULTS.md` |
| External users | none visible: 0 stars, 0 forks, 0 issues or pull requests from anyone else | GitHub |
| Repository traffic, 14 days | 140 views from 2 unique visitors | GitHub traffic API |
| PyPI downloads | not yet measured | to fill in from pypistats.org |

What the numbers do not support yet: a recall rate (9 labels, 4 of the 7 defects are USB pairs) and a noise
rate on boards the author did not design. An audit of the ten `examples/` boards on 2026-12-22 found three
false-alarm classes in one pass (a ferrite bead read as a crystal, renamed nets reported per pin, a sibling
board's BOM pinned in five configs), all fixed in 0.9.0. A first user who hits one of those on their own board
does not come back, which is why the noise milestone comes before the outreach one.

## M1: a noise floor you can show

Every FAIL kicad-verify prints on a public board is either a real defect or a fixed bug.

- Every FAIL and WARN in the `examples/` baselines is labelled by hand as defect, noise or intended design,
  and the labels live in `bench/boards.yaml` with the evidence (file, coordinates or datasheet page).
- No FAIL in any example baseline is labelled noise.
- Each bench board is pinned to a commit SHA, and `bench/fetch.py` clones the pinned sources, so
  `kicadverify bench bench/boards.yaml` runs from a fresh clone with no hand-made folders (today `root:` is a
  fixed `/tmp` path and the boards track their default branch).
- Known open item: ulx3s's FAB-BOM-001 compares against a BOM under `old/plot/`, an old export.

Progress, 2026-12-22: done. Every FAIL on the ten `examples/` boards is labelled in
`bench/examples.yaml`, in fast mode (CI runs it strict) and in full mode with KiCad 10.0.9's ERC and
DRC (35 defects, intended findings marked, no unlabelled FAIL). Labelling them found and fixed
nine classes of false alarm in fast mode and ten in full mode, the ulx3s item among them. Every
board of `bench/boards.yaml` is pinned to a commit and `kicadverify bench bench/boards.yaml --fetch`
rebuilds it from a fresh clone: 6/6 defects caught, 0/2 noise labels failing, no FAIL on the
negative control. Pinning removed one wrong label (smartRele's U2 silkscreen, a loader bug).
Left for M2: the full-mode bench runs by hand, not in CI, and the DRC findings of the
`bench/boards.yaml` boards are not labelled yet (PCB-DRC-001 is left out of that count).

## M2: a public bench with published rates

- At least 50 third-party boards, from at least 30 repositories, KiCad 8, 9 and 10 files.
- At least 60 defect labels spread over at least 10 requirement families, and at least 60 noise or
  intended-design labels; each label carries its evidence and the date it was checked.
- At least 10 boards are negative controls: fabricated and reported working by their owners.
- Every release publishes, in `docs/RESULTS.md`, recall over defect labels, FAIL rate on noise labels and
  false FAILs per negative-control board, each with a 95% interval (Wilson), and the bench commit it ran on.
- CI runs the bench in fast mode on every pull request that touches `kicadverify/checks/` and fails on a lost
  defect label or a new noise FAIL.
- No rate goes in the README before this milestone is met.

Progress, 2026-12-22: met. `bench/boards.yaml` holds 53 boards from 53 repositories (KiCad 7 to 10),
91 defect labels over 12 families, 42 noise and 26 intended-design labels, each with its evidence and
date, and 13 negative controls quoted from their owners' READMEs (none confirmed with an owner in
person yet: smartRele is the maintainer's own). `docs/RESULTS.md` carries the rates with Wilson
intervals and the commit; the bench workflow runs fast mode in CI. Recall is 90/91, but 90 of those
labels began as the tool's own findings: the one defect found without it is missed. M3's upstream
reports are the way to defects found another way.

## M2.5: "check my board; if it says OK, send it to the fab"

The user's question before an order is one question, so the tool answers it with one command:
`kicadverify ship PATH --fab jlcpcb|pcbway` says READY or NOT READY and leaves the files to upload. The
milestone is met when all six hold, each measured from the repository:

1. **One verdict.** READY only when the fab gate passes (no FAILED requirement; every fab-gate
   requirement VERIFIED, waived with a reason or excluded with a reason), the fab profile is confirmed
   and the full mode ran. Every NOT READY names each blocker and what to do.
2. **The package is built and read back.** Gerbers, drill files, BOM and CPL are made from the board
   for the chosen fab, verified against the board, read back from the zip (FAB-PKG-001) and recorded
   with their sha256 in `ship.json`.
3. **No false alarm on working boards.** No unlabelled FAIL on the 13 negative controls in full mode,
   and no noise label failing.
4. **Defects the tool never saw are stopped.** Defects planted by `bench/seed.py` in the negative
   controls, every kind of operator: at least 95% stop the order, with the Wilson interval published
   in `docs/RESULTS.md`; the labelled recall does not drop.
5. **Fab profiles from the fab's page.** JLCPCB and PCBWay, 1-2 layers and multilayer, confirmed with
   the page and the date; older than six months reads as unconfirmed again.
6. **Honest docs.** CI green, and the README says what READY does not cover.

Progress, 2026-12-30: met. `ship` builds and reads back the package for JLCPCB and PCBWay and says READY on
smartRele's reference configuration, NOT READY with a reversed LED (integration test). Full-mode bench:
0 of 13 negative controls with a false FAIL (0 to 23%), noise 0/42, labelled recall 91/92. Planted
defects: 174 of 174 stopped (98 to 100%). Four fab profiles read from the fabs' pages on 2026-12-30.
Checked against a real order: smartRele v3.1's JLCPCB BOM and CPL match `ship`'s for all 32 parts'
part numbers and positions (one rotation differs, from JLCPCB's library).

What it leaves open: a negative control is NOT READY under `ship` until its owner's choices are written
down (the approved footprints, the isolation barriers of a mains board, waivers for DFM rules the
designer broke on purpose, such as copper closer to the edge than JLCPCB asks). That is the design: READY
means nothing was left to chance, so a board the tool knows nothing about cannot be READY on its first
run. And the planted defects say which classes of error stop an order, not how often a real
designer's mistake is caught; M3's errata are the way to that number.

## M3: external users

- 10 repositories owned by someone else run the gate in their CI, counted by a GitHub code search for
  `kicadverify` in workflow files.
- 5 defects found by kicad-verify reported upstream and confirmed or fixed by the board's maintainers
  **(owner: opening the issues)**. Each confirmed report becomes a bench label.
- 3 issues or pull requests on this repository from people other than the maintainer.
- PyPI downloads, excluding mirrors, measured monthly and recorded in this file.
- A short guide for adding the gate to an existing KiCad repository in under 10 minutes, tested on a board
  the maintainer did not design.

## M4: a shared requirements library per component

- A documented format for one component's requirements: pin map, absolute limits, required external parts
  (load capacitors, pull-ups, decoupling), each with the datasheet, revision and page it came from.
- The 100 most used parts in JLCPCB's basic library covered, each entry checked by a second reader.
- `verify` picks up a library entry by MPN or LCSC part number without project configuration, and the report
  says which entries it used.
- On the M2 bench, the share of critical pins checked automatically is measured and reported per release.

## M5: compliance packs

- One pack per standard (first: IEC 62368-1 clearance and creepage, CE technical-file checklist), each rule
  citing its clause. Normative values the standard's licence does not allow to ship are entered by the
  project and cited, never invented.
- Each pack has seeded-defect tests and at least one public board that passes and one that fails.

## M6: fabs and design agents

- The built-in JLCPCB and OSH Park profiles confirmed against each fab's published capabilities, with the
  page and the date; a profile older than 6 months is reported as unconfirmed again.
- One fab upload flow documented end to end: the gate passes, then the exact files the fab takes
  **(owner: any contact with a fab)**.
- An agent-facing interface (CLI JSON today; an MCP server next) with an end-to-end test where an agent edits
  a board, reads the blocked gate and fixes the finding.

## M7: engine and KiCad versions

- CI runs the integration tests on every supported `kicad-cli` minor version and on KiCad 8, 9 and 10 board
  files.
- Every check that depends on kicad-happy has a test that fails if the pinned version's output changes, and
  the pin is bumped only through a pull request that runs the bench.

## M8: team service

Started only after M3 is met and teams ask for it: hosted requirement library and verification history per
team, with the open core unchanged. **(owner)**
