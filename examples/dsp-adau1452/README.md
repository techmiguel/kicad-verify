# dsp-adau1452

2-layer DSP audio processor, from [ohdsp/DSP-ADAU1452](https://github.com/ohdsp/DSP-ADAU1452) at commit `f9dd8f79`.

- Saved with KiCad 9 (20241229); license: TAPR OHL 1.0 (LICENSE.TXT).
- Selection criteria and the full provenance table: [`../SOURCES.md`](../SOURCES.md).

## Verifying

```
kicadverify verify --fast examples/dsp-adau1452
```

The committed `baseline.json` records the verdicts of a `--fast` pass in the
CI-equivalent environment (no `kicad-cli`): checks that drive the KiCad CLI stay
NOT_RUN/NOT_VERIFIABLE, and run locally with KiCad installed. Committed overall
verdict for this board: **FAIL**.

A netlist cache (`verification/pcb/reports/netlist_*.xml`) is committed, so the netlist-dependent checks (parity, traceability, circuit rules) run without KiCad.

Only the small caches the checks read back (netlist, interface definition) are
committed; the regenerable evidence under `reports/` is not.
