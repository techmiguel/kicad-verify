# einszeit

4-layer hardware security device, from [machdyne/einszeit](https://github.com/machdyne/einszeit) at commit `4e97ab68`.

- Saved with KiCad 10 (20260206); license: CERN-OHL-P-2.0 (LICENSE.txt).
- Selection criteria and the full provenance table: [`../SOURCES.md`](../SOURCES.md).

## Verifying

```
kicadverify verify --fast examples/einszeit
```

The committed `baseline.json` records the verdicts of a `--fast` pass in the
CI-equivalent environment (no `kicad-cli`): checks that drive the KiCad CLI stay
NOT_RUN/NOT_VERIFIABLE, and run locally with KiCad installed. Committed overall
verdict for this board: **FAIL**.

No netlist cache is committed for this board, so the netlist-dependent checks (parity, traceability, circuit rules) stay NOT_RUN in the baseline.

Only the small caches the checks read back (netlist, interface definition) are
committed; the regenerable evidence under `reports/` is not.
