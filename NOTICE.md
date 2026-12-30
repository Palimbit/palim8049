# Authorship, licenses and references

Copyright (c) 2026 rtzor (Palimbit). Every file in this repository is
licensed under GPL-3.0-or-later; the full text is in LICENSE.

| Files | License | Origin |
| --- | --- | --- |
| `rtl/palim8049.sv` | GPL-3.0-or-later | Original implementation |
| `sim/*.sv`, `tools/*.py`, `tools/fit/*` | GPL-3.0-or-later | Original tests and tools |
| `docs/*.md`, `README.md`, `NOTICE.md` | GPL-3.0-or-later | Original documentation |

## Clean-room record

The design, the reference model and the tests were written from these
Intel publications only, kept as local references and not distributed:

- *MCS-48 Family of Single Chip Microcomputers User's Manual*, Intel, 1980,
  including the 8049/8039 data sheet. SHA-256
  `9acabeee08ff2a6f4c642f2cc01a53e64b11049295ad968d4877186556043cf6`.
- *MCS-48 Family User's Manual*, Intel order 9800270D, July 1978. SHA-256
  `d2d79d20e0cec4eafd7beeaad22d6c07a7ad14e28e1b1c499421cc354d8d83f7`.

No other MCS-48 core, emulator or simulator source was opened while writing
it. The Amstrad PC2086 keyboard program was used only as a test input; it
is the user's file and is not distributed.

"Intel", "MCS-48", "8048" and "8049" are used only to name what this design
is compatible with. Python, Icarus Verilog, Verilator and Quartus are
external tools, not bundled here.
