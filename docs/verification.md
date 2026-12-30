# palim8049 verification

Functional simulation, area and board tests are kept apart here. Program
images and Intel documents are not in this repository.

## Functional simulation

`python tools/run_bench.py --seeds 30 --count 5000` (Icarus Verilog 13):

| Item | Result |
| --- | --- |
| Runs (6 directed programs, 30 random images) | 36, no failures |
| Instructions compared with the reference model | 151,404 |
| Listed codes executed | 230 of 230 |
| Cycle counts against the table of 4-5 | No exceptions |
| Strobe checks (RD, WR, PSEN, ALE, BUS direction) | No errors |
| Verilator 5.050 `--lint-only -Wall` | Clean |

The random runs use the oscillator enable on every clock and on every
second clock, and drive INT, T0, T1, the port pins and BUS from a hash of
the cycle number. The directed programs cover the manual's examples for
DA A, RL, RR, RLC, RRC, CPL and BCD addition, AC, RET against RETR, SEL MB
and bit 11, the stack wrapping after eight calls, both register banks and
the unused address bit 7, the timer overflow interrupt and its delay after
STRT T, external against timer priority and a pending timer request, port
read-modify-write, BUS OUTL/ANL/ORL/INS, MOVX floating the BUS, the 8243
sequence on P20-P23 and ENT0 CLK.

The reference model and the RTL were written from the same manual, so the
comparison finds implementation slips, not misreadings of the manual. The
readings where the manual is silent are listed in `spec.md`.

### Original program

The Amstrad PC2086 keyboard program (user's file, not distributed) was run
in the PC2086 core's keyboard bench with this module. After reset it sends
AA, and it sends the PC/XT make and break codes for Esc, 1, Q, A, left
Shift, Enter, Space and F1 (01/81, 02/82, 10/90, 1E/9E, 2A/AA, 1C/9C,
39/B9, 3B/BB). That bench lives in the PC2086 core.

## Area and timing (Quartus, not a board test)

`tools/fit/palim8049.qpf`: the module alone, every port on a pin,
EP4CE22F17C8, Quartus Prime Lite 21.1, balanced, 48 MHz constraint.

| Item | Result |
| --- | --- |
| Logic elements | 771 (758 combinational, 109 registers) |
| Memory bits | 0 (program and data memory outside) |
| Fmax, slow 85 °C | 78.9 MHz |

## Board tests

None yet.
