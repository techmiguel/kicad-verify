# Fix bench: real defects from public KiCad fix commits

The errata sets in `bench/` are labelled by hand, one issue at a time, and each held-out set has brought defect families the checks had never seen. This bench takes its defects from a larger and cheaper source: commits in public KiCad 6+ projects that fix their own schematic. Each commit gives a before/after pair, and the netlist difference between the two shows what was wrong.

## How a pair gets in

1. `mine.py` clones the history of each repository (without file contents) and lists the commits that touch a `.kicad_sch` or `.kicad_pcb` with a message that reads like a fix (fix, swap, wrong, correct, reversed, missing...). Commits about silkscreen, docs, renders or labels are skipped. Repositories already used in `bench/` or in the errata sets are left out.
2. `diff.py` exports the schematic netlist of the parent and of the commit with kicad-cli and compares them. It records the pins whose connections changed (each with the partner pins it lost and gained, counting only parts present in both), the parts whose value, footprint, symbol or pin names changed, and the parts added or removed. It keeps a pair when the change is small enough to be one fix: 1 to 40 changes, at most 8 parts added or removed, and fewer than 30 % of the values changed.
3. Two labellers, run independently, read each kept pair and decide whether it corrects a defect, its family (crossed signals, wrong MCU pin, open connection, short or wrong net, wrong value, wrong footprint, polarity, missing part, symbol pinout, power rail, other), the parts and pins where the defect sat, and whether a reviewer could see it from the files alone, from the datasheet, or only from the designer's intent. A pair enters the corpus only when both say it is a fix and both give the same family.
4. A hand check of a random sample, before the split: at most 10 % wrong, or the batch is dropped.
5. The split is fixed by repository name (SHA-1 of `owner/repo`, modulo 5), before any result is seen: one repository in five is sealed, the rest is for development.

## How a tool is scored

`measure.py` runs kicad-verify on the design before and after each fix. A finding counts as a match when it names one of the defect's parts and is present before the fix and gone after it. The automatic match overcounts: a DRC or silkscreen finding that names the same part, and that the commit's board changes happen to clear, matches too. So every match is then read against the labelled defect, and only the ones that point at the defect count.

## First run (1 January 2027)

- 1,017 repositories tagged `kicad`, pushed since June 2023, with 5 stars or more. 333 are already in the bench or the errata sets.
- 1,581 candidate commits in 314 repositories. 239 pairs are small enough to be one fix.
- 107 defects in 67 repositories after the two labellers agree. They agree on whether a pair is a fix on 216 of 239. The hand check found 16 of 16 real, one of them mixed with a new feature.
- Sealed: 23 defects from 14 repositories. Development: 84 defects from 53.

kicad-verify at 2c514a8, matches judged by hand:

| Set | Defects | FAIL on the defect | FAIL or a warning on it |
|---|---|---|---|
| Development | 84 | 9 (11 %, 95 % CI 6-19 %) | 15 (18 %) |
| Sealed | 23 | 1 (4 %, 1-21 %) | 4 (17 %) |
| All | 107 | 10 (9 %, 5-16 %) | 19 (18 %) |

By what it takes to see the defect: 7 of the 33 defects visible from the files alone are caught, 3 of 47 that need the datasheet, and 0 of 27 that only the designer's intent reveals.

By family, caught with a FAIL or a warning: open connections 9 of 20, wrong MCU pins 4 of 7, symbol pinouts 2 of 3, crossed signals 2 of 13, polarity 1 of 8, power rails 1 of 4. None of the 18 wrong footprints, 20 wrong values, 9 shorts or wrong nets, or 3 missing parts.

That is lower than the errata sets, and it should be: those sets are issues someone wrote up after a board failed, while these are everyday fixes, many of them made before ordering.

## Running it

```
export FIXBENCH_DIR=/path/to/work KICAD_CLI=... KICAD10_SYMBOL_DIR=...
python bench/fixbench/mine.py                  # reads $FIXBENCH_DIR/repos.txt ("owner/repo stars size" per line)
PYTHONPATH=. python bench/fixbench/diff.py     # writes $FIXBENCH_DIR/pairs.jsonl
# labelling: two independent labellers fill $FIXBENCH_DIR/corpus.json from the kept pairs
python bench/fixbench/measure.py . $FIXBENCH_DIR/measure.jsonl
```

The corpus itself is not in this branch.
