# Defending kicad-verify in an interview

A script to rehearse. Speak it, do not read it: every section below is short
on purpose, and the answers to expected questions are two or three sentences.
Rehearse out loud, then run the live demo once on a real board before the
interview. The numbers in the last section come from this repository; re-check
them after every release, they move.

## The 30-second answer

"I built kicad-verify because the last metre before a PCB goes to the fab is
where the silent mistakes live: a footprint nobody approved, a reversed LED
that passes ERC, a drill file that no longer matches the design. It checks a
KiCad board against an explicit list of requirements, and every requirement
ends in one of four states: VERIFIED, FAILED, NOT_VERIFIABLE or NOT_RUN.
Gates decide from those states, so 'ready to fabricate' is a defined thing,
not a feeling."

## The two-minute design story

Start with the problem: a green ERC/DRC checkbox is not readiness. ERC and DRC
answer "does the board follow KiCad's rules", not "is this the board I meant
to build and can this fab build it".

Then the three sources of truth:

1. **Deterministic checks** (33 of them) do the repeatable work: parity
   between schematic and PCB, polarity and regulator topology from the
   schematic, pad connectivity, widths, mounting holes, fab rules, Gerber and
   drill consistency. Each states what it covers and, as important, what it
   does not.
2. **An independent reviewer** for what a rule cannot reach: design intent,
   pin mapping against the datasheet, protection circuits. It is only trusted
   when it can be checked: every finding must quote the project files, and
   every quote is re-checked by code before the finding counts.
3. **Human sign-offs** for what only a person with the parts in hand can
   check: mechanical fit, a sample on the bench, the CPL conventions.

Then the property the whole design protects: **nothing is VERIFIED by
default**. A check that cannot decide reports NOT_VERIFIABLE and names the
missing input, so "I do not know yet" is a first-class answer instead of a
silent pass. That single decision is why the tool can gate a fab submission.

Close with the evidence discipline: the tool ran on public KiCad 8, 9 and 10
boards, and every false alarm it produced was either fixed or turned into a
regression test; the changelog documents each one. The check set is anchored
to a seeded bank so a bug fix cannot quietly change verdicts.

## Decisions to defend before they are challenged

| If they ask... | The answer in one breath |
|---|---|
| Why not just run ERC/DRC in CI? | ERC/DRC catch a slice of the failure space and say nothing about intent, datasheets or the fab's limits. The requirements layer is what turns "the tool ran" into "the board is ready". |
| Why four states, not pass/fail? | Because "not checked" and "checked and good" are different claims. Collapsing them is how silent passes happen. |
| Why an LLM reviewer at all? | For coverage a rule cannot have, and only under evidence: quotes re-checked by code, findings that cannot be backed are discarded. The reviewer never decides alone. |
| Why local-only, no cloud? | Boards are NDAs. Everything runs offline; the fab gate needs no account or key. |
| Why gates? | Dev, fab and release answer different questions at different moments of a project; the exit code is the interface for humans, CI and agents alike. |
| Why is the first run all NOT_VERIFIABLE? | That is the feature. The report is a checklist of what you owe the tool: fab profile, critical pins, mounting holes, approved footprints. Fill it or exclude it with a reason. |

## Questions you should expect

**"How do you avoid false positives?"**
Every false alarm found while running the tool on public boards became a fix
with a regression test. The changelog lists them one by one; that is the
credibility answer, not a promise.

**"What can it not catch?"**
What no tool can: whether the design is right. VERIFIED means "no defect of
this kind within this coverage", and the reports say which coverage was not
reached. Bench checks stay with the person holding the board.

**"Why did you build this instead of using X?"**
Because the gap was between the checker and the decision: existing tools
report findings, not readiness against an explicit, traceable requirement
list with human sign-offs in the loop.

**"What was the hardest bug?"**
Have one true story ready: a finding that looked like a board defect and
turned out to be a convention difference, and what the fix taught the check
set. Pick it from the changelog's fixed-findings list and rehearse it once.

**"Who uses the output?"**
Three audiences, one report: a person reads the Markdown, CI reads the exit
code and the JUnit file, and an AI agent reads `verify_report.json` and acts
on the failing requirements. The fast mode exists so an agent can afford to
run it after every edit.

## The five-minute live demo

Rehearse it once with the board you will show; the commands are the script.

```bash
kicadverify init path/to/project --board X.kicad_pro   # say: "the tool creates the requirement set"
$EDITOR verification/pcb/requirements.yaml              # say: "each requirement names its source"
kicadverify verify path/to/project --gate fab           # say: "first run: the report names what it needs"
kicadverify verify path/to/project --fast               # say: "about 4 seconds, this is the agent inner loop"
kicadverify explain CIR-POL-001 --path path/to/project  # say: "traceability: source, evidence, coverage"
kicadverify release path/to/project                     # say: "fab gate, review, sign-offs, manifest"
```

Keep the reversed-LED finding from the README on screen; it is the clearest
"this is why" moment in the whole demo.

## Numbers to have at hand

Re-check these after every release; they are the honest ones, not the flattered ones.

| Number | Where it comes from |
|---|---|
| 33 checks | `kicadverify checks \| wc -l` (the registry in `kicadverify/requirements.py`) |
| 89 tests | `pytest --collect-only -q \| tail -1` |
| 3 gates, 4 states | `dev`, `fab`, `release`; VERIFIED / FAILED / NOT_VERIFIABLE / NOT_RUN |
| ~6.2k lines of Python | `wc -l kicadverify/*.py kicadverify/checks/*.py` |
| v0.6.0 | the last tagged release; 0.7.0 opens with examples/, CI guard and token accounting |
| 21 of 23 seeded bank | CHANGELOG 0.6.0: the fixed board bank the checks are anchored to |
