# openevse

6-layer mains EV charging controller (240/277 VAC), from [OpenEVSE/OpenEVSE_PLUS](https://github.com/OpenEVSE/OpenEVSE_PLUS) at commit `36abfe2c`.

- Saved with KiCad 8 (20240108), converted from Eagle v6.5.1; license: CC BY-SA 3.0 (declared in the upstream README) (no license file upstream, see note).
- Selection criteria and the full provenance table: [`../SOURCES.md`](../SOURCES.md).

## Verifying

```
kicadverify verify --fast examples/openevse
```

The committed `baseline.json` records the verdicts of a `--fast` pass in the
CI-equivalent environment (no `kicad-cli`): checks that drive the KiCad CLI stay
NOT_RUN/NOT_VERIFIABLE, and run locally with KiCad installed. Committed overall
verdict for this board: **FAIL**.

No netlist cache is committed for this board, so the netlist-dependent checks (parity, traceability, circuit rules) stay NOT_RUN in the baseline.

Only the small caches the checks read back (netlist, interface definition) are
committed; the regenerable evidence under `reports/` is not.
