# floptini

2-layer USB floppy-drive controller, from [lynchaj/floptini](https://github.com/lynchaj/floptini) at commit `786fed4a`.

- Saved with KiCad 10 (20260206); license: BSD-3-Clause (LICENSE).
- Selection criteria and the full provenance table: [`../SOURCES.md`](../SOURCES.md).

## Verifying

```
kicadverify verify --fast examples/floptini
```

The committed `baseline.json` records the verdicts of a `--fast` pass in the
CI-equivalent environment (no `kicad-cli`): checks that drive the KiCad CLI stay
NOT_RUN/NOT_VERIFIABLE, and run locally with KiCad installed. Committed overall
verdict for this board: **FAIL**.

No netlist cache is committed for this board, so the netlist-dependent checks (parity, traceability, circuit rules) stay NOT_RUN in the baseline.

Only the small caches the checks read back (netlist, interface definition) are
committed; the regenerable evidence under `reports/` is not.
