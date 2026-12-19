# ulx3s

4-layer ECP5 FPGA board with a BGA-381, from [emard/ulx3s](https://github.com/emard/ulx3s) at commit `6a92cec6`.

- Saved with KiCad 7 (20221018); license: MIT-style + silkscreen clause (LICENSE.md).
- Selection criteria and the full provenance table: [`../SOURCES.md`](../SOURCES.md).

## Verifying

```
kicadverify verify --fast examples/ulx3s
```

The committed `baseline.json` records the verdicts of a `--fast` pass in the
CI-equivalent environment (no `kicad-cli`): checks that drive the KiCad CLI stay
NOT_RUN/NOT_VERIFIABLE, and run locally with KiCad installed. Committed overall
verdict for this board: **FAIL**.

No netlist cache is committed for this board, so the netlist-dependent checks (parity, traceability, circuit rules) stay NOT_RUN in the baseline.

Only the small caches the checks read back (netlist, interface definition) are
committed; the regenerable evidence under `reports/` is not.
