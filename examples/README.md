# Examples

Ten public KiCad boards that exercise the parser and the rules on real-world
files: format spread (KiCad 7, 8, 9 and 10), 2/4/6-layer stacks, mains power,
RF, USB and FPGA/BGA designs. Licenses permit redistribution; the license text
ships next to each board. Selection criteria and the provenance table live in
[`SOURCES.md`](SOURCES.md).

## Layout

```
examples/<name>/
  README.md            provenance, verdict notes, how to run
  LICENSE*             upstream license text, at the pinned commit
  baseline.json        committed verdicts of a `--fast` pass (CI baseline)
  verification/pcb/    project configuration (project.yaml, pins, waivers, ...)
  verification/pcb/reports/netlist_*.xml   netlist cache, where committed
  <board files>        the KiCad sources themselves
```

## Verifying

```
kicadverify verify --fast examples/<name>
```

`baseline.json` was produced in the CI-equivalent environment, with no
`kicad-cli` on the machine: everything that drives the KiCad CLI (ERC, DRC,
Gerbers, hygiene) stays NOT_RUN/NOT_VERIFIABLE there, and those checks run in
a full pass with KiCad installed locally. Committed netlist caches let the
netlist-dependent checks (parity, traceability, circuit rules) run without
KiCad; two boards saved with KiCad 10 and ulx3s run without a committed
netlist, and their netlist-dependent checks stay NOT_RUN.

## Regenerating a baseline

```
kicadverify verify --fast --json examples/<name> > examples/<name>/baseline.json
```

The verdicts must be reproducible bit for bit on a clean checkout; CI enforces
this. If a verdict changes on unchanged board files, that is a parser or rule
regression, not an example drift.
