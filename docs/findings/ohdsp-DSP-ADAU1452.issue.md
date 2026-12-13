<!-- Target: github.com/ohdsp/DSP-ADAU1452 — checked at commit f9dd8f7 (2025-09-12) -->
**Title:** Top-level sheet pin `SPI_M_RST` is not connected to anything (SPI master reset never reaches the Connectors sheet)

While reviewing the KiCad project with kicad-verify (KiCad 10.0.9 `kicad-cli`), ERC reports two errors that look like one real wiring gap. I re-ran ERC directly with `kicad-cli sch erc` to confirm:

```
kicad-cli sch erc --severity-error DSP-ADAU1452.kicad_sch
  label_dangling       Label 'SPI_M_RST'
  hier_label_mismatch  Sheet pin SPI_M_RST has no matching hierarchical label inside the sheet
```

What I found in the files:

- `DSP-ADAU1452.kicad_sch` (root): label `SPI_M_RST` at (26.67, 106.68) is wired to the `SPI_M_RST` output pin of the **ADAU1452** sheet. Nothing else uses that label.
- `ADAU1452.kicad_sch` has no hierarchical label `SPI_M_RST`, so that sheet pin is not connected to anything inside the sheet.
- The **Connectors** sheet has an input `M_RST` (`Connectors.kicad_sch` hierarchical label, sheet pin `M_RST` in the root), but the root has no label or wire joining it to `SPI_M_RST`. The other SPI lines (`SPI_M_MISO`, `M_SPI_MISO`, …) do get joined.
- As a result, the PCB has no net for this signal at all (`grep M_RST DSP-ADAU1452.kicad_pcb` finds nothing).

If the intent is for the DSP's SPI-master reset output to drive the connector's reset line, it currently floats on both ends. If the signal is intentionally unused, removing the dangling label and sheet pins would make ERC clean.

Happy to be corrected if this is a deliberate omission.

_Found by running kicad-verify on the project._
