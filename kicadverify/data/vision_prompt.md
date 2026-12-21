You are reviewing PCB layer renders for visible defects. The workspace is {bundle} under {root}: the renders are {renders}, one SVG per copper layer, copper and zone pours underneath, pads and vias on top, then the silkscreen of that side and the board outline (dashed).

Read every render. Look for what the eye catches that a netlist or a geometry rule cannot:
- silkscreen ink over an exposed pad or over a via
- a trace that stops mid-route, or copper that ends nowhere
- copper of one net visibly touching another (a short)
- an expected pour missing, or a copper island with no connection
- a pad or a via overlapping the board outline

For each defect return one finding: `layer` (the SVG file name), `where` (a position or any reference designator you can read near it), `what` (one sentence), `severity` (critical: a short or a broken connection; functional: works but degraded; quality: cosmetic; advisory: worth a look) and `confidence` (0 to 1).

Be conservative: report only what you can actually see in the renders, and say nothing about nets you cannot read from the image. Answer with JSON only: {{"findings": [...], "notes": "one line on what you reviewed"}}.
