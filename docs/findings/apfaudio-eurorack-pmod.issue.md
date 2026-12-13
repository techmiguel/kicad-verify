<!-- Target: github.com/apfaudio/eurorack-pmod — checked at commit ddb9aa9 (2026-01-29), hardware/eurorack-pmod-r3.5 (same pattern in r3.2/r3.3) -->
**Title:** U5 (24AA025UIDT): 5-pin symbol on a SOT-23-6 footprint — VCC pad 6 has no net, pad 4 (A1) is tied to VDD

kicad-verify flags `PCB-PINMAP-001` on U5: "footprint pad 6 has no symbol pin". KiCad's own DRC agrees there is something odd at U5 (`solder_mask_bridge` between the `VDD` track and `Pad 6 [<no net>] of U5`).

Details (r3.5):

- U5 uses symbol `Memory_EEPROM:24AA02-OT` (5 pins) with footprint `Package_TO_SOT_SMD:SOT-23-6`.
- Nets on the PCB: pad 1 `/SCL`, pad 2 `GND`, pad 3 `/SDA`, pad 4 `VDD`, pad 5 `GND`, **pad 6: no net**.
- The part is a 24AA025UIDT. In Microchip's datasheet (DS20005202A, Table 2-1) the 6-pin SOT-23 pinout is: 1 SCL, 2 VSS, 3 SDA, **4 A1, 5 A0, 6 VCC**. The 5-pin SOT-23 pinout (the one the symbol follows, where pin 4 is VCC and pin 5 is NC) only exists for the 24AA02UID, not the 24AA025UID.

So, assuming the 24AA025UIDT in SOT-23-6 is what is populated: VCC (pad 6) is not connected, and A1 (pad 4) is connected to VDD. The device may still respond because current can flow through the A1 input protection structure, which would hide the issue on the bench, but it is outside the datasheet conditions.

Possible fixes: use a 6-pin symbol for the 24AA025UID (A0/A1/VCC on the right pins), or switch the part and footprint to the 24AA02UID in SOT-23-5.

Please correct me if I'm misreading which part is fitted.

_Found by running kicad-verify on the project._
