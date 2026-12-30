# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 rtzor (Palimbit)
"""Directed test programs for the bench, with the results the manual gives.

Each program is assembled with the small assembler below and run in both the
RTL and the reference model (tools/run_bench.py compares them line by line).
The check functions then test the model's final state against values taken
from the manual's examples and rules; page numbers refer to the 1980 MCS-48
User's Manual.
"""
from mcs48_table import TABLE

_BY_TEXT = {}
for _code, (_text, _size, _cyc) in TABLE.items():
    _BY_TEXT.setdefault(_text, _code)


def asm(source):
    """Two-pass assembler. Numbers are hexadecimal. 'org X', 'db X', labels."""
    lines = [l.split(";")[0].strip() for l in source.strip().splitlines()]
    labels = {}
    for pass_ in (0, 1):
        rom = bytearray(2048)
        pc = 0
        for line in lines:
            if not line:
                continue
            if line.endswith(":"):
                labels[line[:-1]] = pc
                continue
            if line.startswith("org "):
                pc = int(line[4:], 16)
                continue
            if line.startswith("db "):
                for v in line[3:].split(","):
                    rom[pc] = int(v, 16)
                    pc += 1
                continue

            def val(x):
                return labels.get(x, 0) if (x in labels or pass_ == 0 and not _ishex(x)) else int(x, 16)

            mnem, _, ops = line.partition(" ")
            ops = ops.replace(" ", "")
            if mnem in ("JMP", "CALL"):
                target = val(ops)
                code = _BY_TEXT[f"{mnem} {(target >> 8) & 7}xx"]
                rom[pc], rom[pc + 1] = code, target & 0xFF
                pc += 2
                continue
            if "," in ops and ops.split(",")[-1] not in ("A", "BUS", "PSW", "T") and not ops.split(",")[-1].startswith(("R", "@", "P")) \
                    and not ops.startswith("#"):
                # last operand is an immediate (#) or a jump address
                head, last = ops.rsplit(",", 1)
                if last.startswith("#"):
                    text = f"{mnem} {head},#d"
                    data = val(last[1:])
                else:
                    text = f"{mnem} {head},a"
                    data = val(last) & 0xFF
                code = _BY_TEXT[text]
                rom[pc], rom[pc + 1] = code, data & 0xFF
                pc += 2
                continue
            if mnem.startswith("J") and ops and mnem != "JMPP":
                rom[pc], rom[pc + 1] = _BY_TEXT[f"{mnem} a"], val(ops) & 0xFF
                pc += 2
                continue
            text = f"{mnem} {ops}" if ops else mnem
            rom[pc] = _BY_TEXT[text]
            pc += 1
    return bytes(rom)


def _ishex(x):
    try:
        int(x, 16)
        return True
    except ValueError:
        return False


def field(line, i):
    return line.split()[i]


# ---------------------------------------------------------------------------
ARITH = """
    MOV A,#9B          ; DA A example, 4-14: 9B -> 01 with C set
    DA A
    MOV R0,A
    MOV A,PSW
    MOV R1,A
    CLR C
    MOV A,#B1          ; RL A example, 4-30: 10110001 -> 01100011
    RL A
    MOV R2,A
    MOV A,#B1          ; RR A example, 4-31: -> 11011000
    RR A
    MOV R3,A
    CLR C
    MOV A,#B1          ; RRC A example, 4-31: C=0 -> C=1, 01011000
    RRC A
    MOV R4,A
    MOV A,PSW
    MOV R5,A
    MOV A,#6A          ; CPL A example, 4-13: 01101010 -> 10010101
    CPL A
    MOV R6,A
    MOV A,#38          ; BCD 38 + 45 = 83
    ADD A,#45
    DA A
    MOV R7,A
    MOV A,#99          ; BCD 99 + 99 = 198: A=98, C=1
    ADD A,#99
    DA A
    SEL RB1
    MOV R0,A
    MOV A,PSW
    MOV R1,A
    MOV A,#0F          ; AC from bit 3: 0F + 01 sets AC, not C
    ADD A,#01
    MOV A,PSW
    MOV R2,A
    SEL RB0
done:
    JMP done
"""


def check_arith(trace, chip):
    r = chip.ram
    want = {0: 0x01, 2: 0x63, 3: 0xD8, 4: 0x58, 6: 0x95, 7: 0x83, 24: 0x98}
    for k, v in want.items():
        if r[k] != v:
            return f"RAM[{k}]={r[k]:02X}, manual gives {v:02X}"
    if not r[1] & 0x80:
        return "DA A of 9B did not set C"
    if not r[5] & 0x80:
        return "RRC A did not move bit 0 into C"
    if not r[25] & 0x80:
        return "DA A of 99+99 did not set C"
    if (r[26] & 0xC0) != 0x40:
        return f"ADD 0F+01 PSW={r[26]:02X}: want AC=1, C=0"
    return None


STACK = """
    MOV A,#F0          ; C, AC, F0, BS set: PSW upper bits 1111
    MOV PSW,A
    CALL sub_ret       ; RET keeps the changed upper bits, 4-29
    MOV A,PSW
    SEL RB0
    MOV R2,A
    MOV A,#F0
    MOV PSW,A
    CALL sub_retr      ; RETR restores them
    MOV A,PSW          ; bank 1 again: this is RAM 27
    MOV R3,A
    SEL RB0
    SEL MB1            ; the bank flip-flop acts at the next JMP, 4-32
    INC R5             ; still in bank 0 of program memory
    JMP far            ; to FF0: bit 11 from the flip-flop
back:
    MOV R7,#09         ; nine nested calls: the ninth overwrites level 0, 2-5
    CALL deep
done:
    JMP done
sub_ret:
    CLR C
    CPL F0
    RET
sub_retr:
    CLR C
    CPL F0
    SEL RB0
    RETR
deep:
    DJNZ R7,more
    RET
more:
    CALL deep
    RET
org 7F0
far:
    SEL MB0
    JMP back
"""


def check_stack(trace, chip):
    r = chip.ram
    if r[2] & 0xF0 != 0x50:
        return f"after RET PSW={r[2]:02X}, want upper bits 0101 (C and F0 changed)"
    if r[27] & 0xF0 != 0xF0:
        return f"after RETR PSW={r[27]:02X}, want upper bits restored to 1111"
    if (r[8], r[9]) != (r[10], r[11]):   # level 0 also holds the return into 'more'
        return f"stack level 0 holds {r[9]:02X}{r[8]:02X}: the ninth call should have overwritten it"
    pcs = [int(field(l, 1), 16) for l in trace]
    if 0xFF0 not in pcs:
        return "JMP after SEL MB1 did not set PC bit 11"
    if any(p >= 0x800 for p in pcs[:pcs.index(0xFF0)]):
        return "SEL MB1 changed PC bit 11 before the jump"
    if pcs[-1] >= 0x800:
        return "SEL MB0 and JMP did not return to the first 2K"
    return None


TIMER = """
    JMP start
org 7
    INC R7
    MOV A,T
    MOV R6,A
    STOP TCNT
    RETR
start:
    MOV A,#FE
    MOV T,A
    EN TCNTI
    STRT T             ; 32 cycles per count (4-34): overflow after 64
loop:
    INC R2
    JMP loop
"""


def check_timer(trace, chip):
    calls = [i for i, l in enumerate(trace) if field(l, 8)[-1] == "1"]
    if not calls:
        return "no timer interrupt"
    strt = next(i for i, l in enumerate(trace) if chip.rom[int(field(l, 1), 16)] == 0x55)
    n_strt = int(field(trace[strt], 0))
    n_call = int(field(trace[calls[0]], 0))
    # STRT T acts in S5 of its cycle; the counter reaches 00 at S4 of the
    # 64th cycle after it, and the call follows the instruction then running.
    delta = n_call - (n_strt + 1)
    if not 64 <= delta <= 66:
        return f"timer call {delta} cycles after STRT T, want 64-66"
    if chip.ram[7] != 1:
        return "the stopped timer interrupted again"
    if not chip.tf:
        return "timer flag not set by the overflow"
    return None


PRIORITY = """
    JMP start
org 80
start:
    MOV A,#FF          ; timer overflows at about cycle 50; INT low 200-399
    MOV T,A
    EN TCNTI
    EN I
    STRT CNT           ; T1 slow square wave in mode 2
wait:
    JMP wait
org 3
    JMP ext
org 7
    MOV R0,#30
    MOV A,@R0
    ADD A,#10          ; timer entries count in the high nibble
    MOV @R0,A
    STOP TCNT
    RETR
ext:
    MOV R0,#30
    MOV A,@R0
    INC A
    MOV @R0,A
    MOV A,#FF          ; force a timer overflow while INT is still low
    MOV T,A
    STRT CNT
    MOV R1,#40
spin:
    DJNZ R1,spin
    RETR
"""


def check_priority(trace, chip):
    # Expected order: timer call (before INT goes low), then external calls
    # for as long as INT stays low, the timer request waiting behind them
    # (2-8); after INT returns high the pending timer call runs.
    vec = []
    for i, l in enumerate(trace[:-1]):
        if field(l, 8)[-1] == "1":
            vec.append(int(field(trace[i + 1], 1), 16))
    if not vec or vec[0] != 7:
        return f"vectors {vec}: first call should be the timer"
    if 3 not in vec:
        return f"vectors {vec}: no external call"
    first3 = vec.index(3)
    if 7 not in vec[first3:]:
        return f"vectors {vec}: the pending timer call never ran"
    last3 = len(vec) - 1 - vec[::-1].index(3)
    if vec[first3:last3 + 1].count(7):
        return f"vectors {vec}: timer call while INT was low"
    return None


PORTS = """
    MOV A,#FF
    OUTL P1,A
    ANL P1,#0F         ; works on the latch, not on the pins (2-4)
    ORL P1,#80
    IN A,P1            ; pins: latch AND outside level
    MOV R2,A
    MOV A,#5A
    OUTL BUS,A
    ORL BUS,#81
    ANL BUS,#F3
    INS A,BUS          ; BUS stays driven: reads its own value (3-11)
    MOV R3,A
    MOV R0,#77
    MOVX @R0,A         ; BUS left floating afterwards
    MOVX A,@R0
    MOV R4,A
    MOV A,#06
    MOVD P4,A          ; 8243 write: P20-P23 end with the data (3-11)
    ORLD P5,A
    ANLD P6,A
    MOVD A,P7          ; 8243 read: P20-P23 floating afterwards
    MOV R5,A
    ENT0 CLK
done:
    JMP done
"""


def check_ports(trace, chip):
    if chip.p1 != 0x8F:
        return f"P1 latch {chip.p1:02X}, want 8F"
    if chip.ram[3] != 0xD3:
        return f"INS after OUTL/ORL/ANL BUS read {chip.ram[3]:02X}, want D3"
    if chip.dboe:
        return "BUS still driven after MOVX"
    if chip.p2 & 0x0F != 0x0F:
        return f"P2 low nibble {chip.p2 & 15:X} after the expander read, want F"
    if not chip.t0oe:
        return "ENT0 CLK did not enable the clock output"
    return None


BANKS = """
    MOV R0,#11
    MOV R7,#17
    SEL RB1
    MOV R0,#21         ; bank 1 is RAM 24-31 (2-3)
    MOV R7,#27
    MOV R1,#3F
    MOV @R1,#55        ; indirect through R1' of bank 1
    INC @R1
    MOV A,#7F
    MOV R1,A
    MOV @R1,#AA        ; RAM 127, the last byte of the 8049
    MOV R1,#FF         ; bit 7 of the pointer is not decoded: RAM 127 again
    INC @R1
    XCH A,@R1
    XCHD A,@R1
    SEL RB0
done:
    JMP done
"""


def check_banks(trace, chip):
    r = chip.ram
    if (r[0], r[7], r[24], r[31]) != (0x11, 0x17, 0x21, 0x27):
        return f"bank registers {r[0]:02X} {r[7]:02X} {r[24]:02X} {r[31]:02X}"
    if r[0x3F] != 0x56:
        return f"RAM 3F = {r[0x3F]:02X}, want 56"
    if r[127] != 0x7B:
        return f"RAM 127 = {r[127]:02X}, want 7B"
    return None


def programs():
    yield "arith", asm(ARITH), 60, 0, check_arith
    yield "stack", asm(STACK), 200, 0, check_stack
    yield "timer", asm(TIMER), 200, 0, check_timer
    yield "priority", asm(PRIORITY), 900, 6, check_priority
    yield "ports", asm(PORTS), 40, 0, check_ports
    yield "banks", asm(BANKS), 40, 0, check_banks
