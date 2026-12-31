Held-out errata set, chosen 2026-12-31T03:14:43Z from public issue titles only, before kicad-verify ran on any of them.
Scope is decided by family alone, fixed now:
in  = unconnected, usb-cc, polarity, pcb-sch-mismatch, npth-clearance, symbol-pinout, pin-swap,
      footprint-package (passive size in the part number only), missing-pullup (I2C only), wrong-io (ESP32 input-only)
out = everything else (connector pinouts against a mate, footprint geometry, silk labels, values, mirrored, orientation...)
A catch counts only if a FAIL finding names the erratum's part or net (match regexes) and a person confirms it is the erratum.
