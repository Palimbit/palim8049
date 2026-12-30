# palim8049

An Intel 8049 single-chip microcomputer (MCS-48 family) for FPGA
recreations of old computers, written in SystemVerilog. It was made to run
the original program of the Amstrad PC2086 keyboard.

**License: [GPL-3.0-or-later](LICENSE).** It is free software, and any core
that includes it has to be distributed with its source under the same terms.

The design was written from Intel's MCS-48 user's manual and the 8049 data
sheet only. No other MCS-48 core or emulator was used as a source.

## Version

0.1.0

The tag `v0.1.0` of this repository marks the commit of this version. Its RTL is
the one of commit `35fe8c5` of `palim8049-dev`, the development repository.

## Status

This is a first, experimental release. It passes its own simulation tests
and runs the PC2086 keyboard program in simulation. It has not been tested
on a board yet, and it has only been built with Quartus for Cyclone IV.

On its own in a Cyclone IV E (EP4CE22, Quartus 21.1, balanced) it takes
about 770 logic elements and 109 registers. The 2 KB program memory and the
128-byte data memory are outside the module, in block RAM of your core.

## How it was made

This component was made with generative AI through agentic development: AI coding
agents did the work under the author's direction.

The tests in this repository are the evidence that it works.

## Experimental, no warranty

Treat this as an experimental project for retrocomputing and learning. It is
not ready for production use and is not meant for commercial, industrial or
safety-related designs.

As the GPL says, it comes with no warranty of any kind. If you use it, you do
so at your own risk, and the author accepts no responsibility for the results.

## What it does

The module `palim8049` in `rtl/palim8049.sv` executes the whole 8048/8049
instruction set with the cycle counts of the manual: fifteen oscillator
periods per machine cycle, one or two cycles per instruction. It has the
accumulator, the PSW, two register banks, the eight-level stack, the
timer/event counter with its interrupt, the external interrupt, the test
inputs T0 and T1, ports 1 and 2, and the BUS with INS, OUTL and MOVX.

Left out: external program memory (EA, PSEN), single step, EPROM
programming and verify, power-down, and the other family members. Of the
8243 expander only the port 2 side is there, because the PC2086 keyboard
program uses `MOVD`. [docs/spec.md](docs/spec.md) gives every rule with its
page in the manual, and lists the points where the manual is silent.

## Using it in a core

| Signal | Meaning |
| --- | --- |
| `clk`, `ce` | System clock and one enable per oscillator period |
| `reset` | RESET pin, active high, synchronous |
| `pmem_addr`, `pmem_data` | Program memory, one clock of read latency is fine |
| `dmem_addr`, `dmem_rdata`, `dmem_we`, `dmem_wdata` | Data memory, same |
| `p1_o`, `p2_o`, `p1_i`, `p2_i` | Port latches and pin levels; feed back `latch & outside` |
| `db_o`, `db_oe`, `db_i` | BUS |
| `t0_i`, `t1_i`, `int_n` | Test and interrupt inputs |
| `ale`, `rd_n`, `wr_n`, `prog_n`, `psen_n`, `t0_o`, `t0_oe` | Strobes and T0 clock |

`ce` can be high on every clock or come once every few clocks. Every input
is sampled on `clk`: pins that come from another clock domain or from
outside the FPGA have to be synchronised by the core.

## Testing

You need Python 3.10 or later and Icarus Verilog (`iverilog` and `vvp` on
the PATH). Nothing is downloaded and no hardware is touched.

```sh
python tools/run_bench.py
```

The bench runs the RTL and a cycle-level reference model written from the
same manual (`tools/mcs48_model.py`) and compares their state after every
instruction: directed programs with the manual's examples (decimal adjust,
rotates, stack and PSW, register banks, timer, interrupt priority, ports,
BUS and expander), and random programs, with the oscillator enable on every
clock and every second clock. It checks that every listed code ran with
the cycle count of the manual. [docs/verification.md](docs/verification.md)
has the results.

`tools/mcs48_disasm.py` lists what a program image uses. Program images are
not part of this repository.

## License

Copyright (c) 2026 rtzor (Palimbit).

palim8049 is released under the
[GNU General Public License, version 3 or later](LICENSE)
(GPL-3.0-or-later). That is the only license it is offered under.

"Intel", "MCS-48" and "8049" are used only to say what this design is
compatible with. This project is not affiliated with or endorsed by Intel.
The repository contains no Intel documents and no program images.

Development happens in a private repository, `palim8049-dev`. The
repository `palim8049` receives the versions that are released.
