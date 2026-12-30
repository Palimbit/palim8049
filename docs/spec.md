# palim8049 specification

This is what `rtl/palim8049.sv` implements and where each rule comes from.
It was written from Intel documentation only.

## Sources

| Ref. | Document |
| --- | --- |
| UM | *MCS-48 Family of Single Chip Microcomputers User's Manual*, Intel, 1980 (478 pages). Chapter 2 (single-component system), chapter 3 (expanded system), chapter 4 (instruction set), and the 8049/8039 data sheet in chapter 6 (pages 6-36 to 6-40). |
| UM78 | *MCS-48 Family User's Manual*, Intel order 9800270D, July 1978. Used to cross-check UM. |

Page numbers below are UM pages ("2-6" is chapter 2, page 6). Both
documents are Intel's; they are not distributed here.

No other MCS-48 implementation, emulator or HDL core was consulted.

## Scope

The 8049 as a keyboard controller uses it: internal program memory, the
internal data memory, ports 1 and 2, BUS, T0, T1, INT and the timer.

| Feature | Status |
| --- | --- |
| 2 KB program memory (6-36) | Outside the module, read through `pmem_addr`/`pmem_data`. |
| 128-byte data memory (6-36) | Outside the module, `dmem_*`. Bit 7 of an indirect address is not used (4-17, footnote "0-6 for 8039/8049"). |
| All 230 instruction codes of the 8048/8049 set (4-5, 4-12 to 4-36) | Implemented, with the cycle counts of 4-5. |
| PSW, two register banks, 8-level stack (2-3, 2-5, 2-6) | Implemented. |
| Timer/event counter with overflow interrupt (2-8, 2-9) | Implemented. |
| External interrupt INT, priority, RETR (2-7, 2-8) | Implemented. |
| Ports 1 and 2, quasi-bidirectional (2-4) | Implemented as output latch plus pin input; the pull-ups and the outside level are the board's. |
| BUS: OUTL, INS, ANL/ORL BUS, MOVX (2-5, 3-4, 3-11) | Implemented, with RD and WR. |
| ALE (2-10, 2-15) | Implemented, once per cycle. |
| 8243 expander instructions MOVD, ANLD, ORLD (3-5, 3-6, 3-11) | Port 2 side implemented: the nibble sequence on P20-P23 and PROG. The keyboard program executes `MOVD P4,A`, so its effect on P20-P23 matters. |
| ENT0 CLK (4-16) | Sets `t0_oe`; `t0_o` is a state-rate clock (oscillator / 3). |
| External program memory, EA, PSEN (3-1, 2-14) | **Omitted.** `pmem_addr` carries all 12 PC bits and the board decides what an address of 2048 or more means. `psen_n` is always high. |
| Single step, SS (2-12) | **Omitted.** |
| EPROM programming and verify, PROG as programming input (2-16) | **Omitted.** |
| Power-down mode (2-13) | **Omitted**: the data memory is the board's. |
| Other family members (8021, 8022, 8041/UPI) | **Omitted.** |

## Interface

| Signal | Meaning |
| --- | --- |
| `clk`, `ce` | System clock and one enable pulse per oscillator period (XTAL). `ce` may be high on every clock. |
| `reset` | RESET pin, active high here, synchronous. |
| `pmem_addr[11:0]`, `pmem_data` | Program memory. The data for an address is taken at least one enabled period after the address appears; a synchronous memory with one clock of latency works. |
| `dmem_addr[6:0]`, `dmem_rdata`, `dmem_we`, `dmem_wdata` | Data memory, same latency rule; a write is held for one oscillator period. |
| `p1_o`, `p2_o` | Port output latches. A one means the line is released (pulled up). |
| `p1_i`, `p2_i` | Pin levels: normally `latch AND outside level`. |
| `db_o`, `db_oe`, `db_i` | BUS output, its enable, and the pin level. |
| `t0_i`, `t1_i`, `int_n` | Test inputs and interrupt input. |
| `ale`, `rd_n`, `wr_n`, `prog_n`, `psen_n` | Strobes. |
| `t0_o`, `t0_oe` | Clock output on T0 after ENT0 CLK. |

## Timing

The oscillator is divided by three into states and by five states into a
machine cycle (2-9, 2-10): fifteen oscillator periods per cycle, 2.5 µs at
6 MHz. Instructions take one or two cycles (4-1, 4-5).

The instruction timing chart (2-11) places each action in a state. The
core follows it as follows (ph counts oscillator periods 0-14; S1 = 0-2,
S2 = 3-5, S3 = 6-8, S4 = 9-11, S5 = 12-14):

| When | Action | Chart |
| --- | --- | --- |
| C1 S1 | Fetch the instruction. | "fetch instruction" |
| C1 S2 | Increment PC; read the register operand (and the indirect operand). | "increment program counter" |
| C1 S3 | Sample a jump condition; output the MOVX address on BUS; output the 8243 code and port on P20-P23, PROG low. | "sample condition", "output RAM address", "output opcode/address" |
| C1 S4 | Timer/prescaler step; execute one-cycle instructions; 8243 write data on P20-P23. | "increment timer" |
| C1 S5 | OUTL to a port or BUS; STRT/STOP; 8243 write: PROG high; 8243 read: P20-P23 released. | "output to port", "start/stop counter" |
| C2 S1 | Fetch the second byte; RD or WR low for BUS transfers (S1-S2). | "fetch immediate data" |
| C2 S2 | Increment PC past a second byte; read IN, INS, MOVX, MOVD, MOVP, MOVP3, JMPP. | "read port", "read data" |
| C2 S4 | Execute two-cycle instructions: ANL/ORL to ports, jumps update PC. | "output to port", "update program counter" |

CALL and the interrupt call store the return address and PSW bits 4-7 in
C2 S2-S3; RET and RETR restore them in C1 S3-S4.

**ALE** is high in S5 of every cycle (2-10: "a clock which defines a
machine cycle", 2-15: "occurs once during each cycle"). **INT** is sampled
in S5 of every cycle except the first cycle of a two-cycle instruction
(2-7, note 1), and the interrupt decision is taken at the end of the last
cycle of each instruction (2-7, 2-8).

## Instructions

Lengths and cycle counts are those of the summary on 4-5; the bench checks
every code against `tools/mcs48_table.py`, which is that table.

- **Jumps within a page** (JC, JNC, JZ, JNZ, JT0, JNT0, JT1, JNT1, JF0, JF1,
  JTF, JNI, JBb, DJNZ): the new low byte replaces PC bits 0-7 of the PC
  after it has advanced past the address byte (4-15 note: an instruction
  starting at location 255 jumps into the next page). JTF clears the timer
  flag when it tests it (4-21). The conditions are the instantaneous values
  (4-3); JNI tests the INT pin (4-20).
- **JMP, CALL**: bits 0-10 from the instruction, bit 11 from the memory bank
  flip-flop set by SEL MB0/MB1 (3-2, 4-12, 4-19, 4-32). In an interrupt
  service routine bit 11 is forced to 0 (3-2).
- **MOVP A,@A** reads the current page of the advanced PC (4-25); **MOVP3**
  reads page 3, address 300h + A (4-26); **JMPP @A** loads PC bits 0-7 from
  the current page (4-19).
- **Stack** (2-5, 2-6): pairs at RAM 8 + 2·SP, low byte PC 0-7, high byte
  PSW 4-7 and PC 8-11. SP wraps from 7 to 0 and from 0 to 7. RET restores
  the PC only; RETR also restores PSW 4-7 and ends interrupt service at the
  start of its second cycle (2-8, 4-29, 4-30).
- **PSW** (2-6): CY, AC, F0, BS, bit 3 reads as one, SP. F1 is not in the
  PSW. MOV PSW,A writes every bit but bit 3 (4-24).
- **AC** is the carry out of bit 3 of ADD and ADDC (2-6, 4-2).
- **DA A** (4-14): adds 06h if bits 0-3 exceed nine or AC is set, then 60h
  if bits 4-7 exceed nine or C is set; a carry sets C, which DA A never
  clears.
- **Register banks** (2-3, 4-32): bank 0 is RAM 0-7, bank 1 RAM 24-31.
- **Port instructions** (2-4, 4-16, 4-27, 4-28): OUTL writes the latch; IN
  reads the pins; ANL/ORL Pp,#data change the latch. In the quasi-
  bidirectional port figure (2-4) ANL and ORL take the flip-flop output,
  and IN the pin.
- **BUS** (2-5, 3-11, 4-28): OUTL BUS latches and drives; ANL/ORL BUS work
  on that latch; INS reads the pins and does not release BUS; MOVX outputs
  the address, then transfers with RD or WR and leaves BUS floating.
- **8243 instructions** (3-6, 3-11): P20-P23 carry first the code (00 read,
  01 write, 10 OR, 11 AND) and port number with PROG falling, then the data
  with PROG rising. After a write P20-P23 hold the data; after a read they
  are released (latch ones) and A gets the nibble with bits 4-7 cleared
  (4-25).

## Timer and counter (2-8, 2-9, 4-34)

- STRT T: count every 32 cycles; the prescaler is cleared by STRT T. The
  prescaler counts in S4 of every cycle.
- STRT CNT: count high-to-low transitions of T1, seen by comparing the
  levels sampled in S4 of successive cycles.
- STOP TCNT stops both. Reset stops the counter and does not change its
  value (2-8).
- Overflow FFh to 00h sets the timer flag, and, if the timer interrupt is
  enabled, the pending timer request. DIS TCNTI clears the request; the
  call to location 7 clears it.

## Interrupts (2-7, 2-8, 4-15, 4-16)

A request is taken at the end of an instruction when no interrupt is in
progress and either INT was sampled low with EN I in effect, or a timer
request is pending with EN TCNTI in effect. External goes first. The call
takes two cycles and goes to 3 (external) or 7 (timer) with bit 11 cleared;
no further request is taken until RETR. A request still present after
RETR is taken again at once.

## Reset (2-12)

PC 0, SP 0, register bank 0, memory bank 0, BUS floating, P1 and P2 high,
interrupts disabled, timer stopped, timer flag, F0, F1 cleared, T0 clock
off. The accumulator, timer, C and AC keep their values; they start at zero
at power-up.

## Readings where the manuals are silent

These are minimal choices, recorded so that they can be checked against a
real chip.

| Point | Choice |
| --- | --- |
| Codes the manual does not list | See the table below. Their behaviour on the chip is unknown. |
| State of ALE within the cycle | S5. |
| State in which INT is sampled | S5 (ALE). |
| State of RD/WR | S1-S2 of the second cycle; INS and MOVX read at the end of S2. |
| MOV A,T in the same state as a count | Reads the value before the count. |
| MOV T,A in the same state as a count | The written value wins. |
| DA A when the first addition carries out of bit 7 | Sets C and adds 60h. Only possible with A ≥ FAh, which no BCD sum gives. |
| Event counter rate | One transition per sample; the manual's limit is one per three cycles (2-9). |
| Two-byte jump starting at location 254 | Jumps into the next page, like one at 255, since PC has advanced past both bytes. |
| Pin level read by ANL/ORL Pp | The latch (port figure, 2-4). |

### Codes the manual does not list

| Codes | Behaviour in palim8049 |
| --- | --- |
| 01 22 82 87 A2 B7 C0 C1 C2 E0 E1 E2 | One cycle, one byte, no effect. |
| 38 3B 63 73 C3 F3 | Two cycles, one byte, no effect. |
| 33 | Two cycles, two bytes, no effect. |
| 06 66 A6 D6 | Two cycles, two bytes, a jump that is never taken. |
| 0B | As IN A,P2. |
| 8B, 9B | As ORL P2,#data and ANL P2,#data. |

The keyboard program reaches none of them.

## Use by the Amstrad PC2086 keyboard program

`tools/mcs48_disasm.py` follows the program from the vectors. It uses 115
instruction forms, among them `MOVD P4,A` (8243 write, at 1E0h), the
timer interrupt (EN TCNTI, STRT T, the vector at 7, RETR), JNI to test INT
without enabling it, MOVP and MOVP3 tables and INS A,BUS for the key
matrix. It never executes EN I, MOVX, JMPP, SEL MB, DA A, ENT0 CLK or an
unlisted code.
