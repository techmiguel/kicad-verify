# eurorack-pmod

6-layer Eurorack audio front-end (PMOD form factor), from [apfaudio/eurorack-pmod](https://github.com/apfaudio/eurorack-pmod) at commit `ddb9aa92`.

- Saved with KiCad 9 (20241229); license: CERN-OHL-S-2.0 (LICENSE).
- Selection criteria and the full provenance table: [`../SOURCES.md`](../SOURCES.md).

## Verifying

```
kicadverify verify --fast examples/eurorack-pmod
```

The committed `baseline.json` records the verdicts of a `--fast` pass in the
CI-equivalent environment (no `kicad-cli`): checks that drive the KiCad CLI stay
NOT_RUN/NOT_VERIFIABLE, and run locally with KiCad installed. Committed overall
verdict for this board: **WARN**.

A netlist cache (`verification/pcb/reports/netlist_*.xml`) is committed, so the netlist-dependent checks (parity, traceability, circuit rules) run without KiCad.

Only the small caches the checks read back (netlist, interface definition) are
committed; the regenerable evidence under `reports/` is not.
