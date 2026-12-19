# werkzeug

2-layer USB multi-tool, from [machdyne/werkzeug](https://github.com/machdyne/werkzeug) at commit `af6bd818`.

- Saved with KiCad 8 (20240108); license: Lone Dynamics permissive (LICENSE.md).
- Selection criteria and the full provenance table: [`../SOURCES.md`](../SOURCES.md).

## Verifying

```
kicadverify verify --fast examples/werkzeug
```

The committed `baseline.json` records the verdicts of a `--fast` pass in the
CI-equivalent environment (no `kicad-cli`): checks that drive the KiCad CLI stay
NOT_RUN/NOT_VERIFIABLE, and run locally with KiCad installed. Committed overall
verdict for this board: **FAIL**.

A netlist cache (`verification/pcb/reports/netlist_*.xml`) is committed, so the netlist-dependent checks (parity, traceability, circuit rules) run without KiCad.

Only the small caches the checks read back (netlist, interface definition) are
committed; the regenerable evidence under `reports/` is not.
