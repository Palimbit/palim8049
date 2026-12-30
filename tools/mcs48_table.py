# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 rtzor (Palimbit)
"""8049 instruction table: mnemonic, length in bytes and machine cycles.

Written from the MCS-48 Family User's Manual (Intel, 1980), chapter 4:
the instruction set summary on page 4-5 and the descriptions on pages
4-8 to 4-36. Codes the manual does not list are returned as None.
"""

REG = [f"R{i}" for i in range(8)]


def _build():
    t = {}

    def put(code, text, size=1, cycles=1):
        assert code not in t, hex(code)
        t[code] = (text, size, cycles)

    for r in range(8):
        put(0x68 + r, f"ADD A,{REG[r]}")
        put(0x78 + r, f"ADDC A,{REG[r]}")
        put(0x58 + r, f"ANL A,{REG[r]}")
        put(0x48 + r, f"ORL A,{REG[r]}")
        put(0xD8 + r, f"XRL A,{REG[r]}")
        put(0x18 + r, f"INC {REG[r]}")
        put(0xC8 + r, f"DEC {REG[r]}")
        put(0xF8 + r, f"MOV A,{REG[r]}")
        put(0xA8 + r, f"MOV {REG[r]},A")
        put(0xB8 + r, f"MOV {REG[r]},#d", 2, 2)
        put(0x28 + r, f"XCH A,{REG[r]}")
        put(0xE8 + r, f"DJNZ {REG[r]},a", 2, 2)
    for r in range(2):
        put(0x60 + r, f"ADD A,@R{r}")
        put(0x70 + r, f"ADDC A,@R{r}")
        put(0x50 + r, f"ANL A,@R{r}")
        put(0x40 + r, f"ORL A,@R{r}")
        put(0xD0 + r, f"XRL A,@R{r}")
        put(0x10 + r, f"INC @R{r}")
        put(0xF0 + r, f"MOV A,@R{r}")
        put(0xA0 + r, f"MOV @R{r},A")
        put(0xB0 + r, f"MOV @R{r},#d", 2, 2)
        put(0x20 + r, f"XCH A,@R{r}")
        put(0x30 + r, f"XCHD A,@R{r}")
        put(0x80 + r, f"MOVX A,@R{r}", 1, 2)
        put(0x90 + r, f"MOVX @R{r},A", 1, 2)
    for p in range(1, 3):
        put(0x08 + p, f"IN A,P{p}", 1, 2)
        put(0x38 + p, f"OUTL P{p},A", 1, 2)
        put(0x98 + p, f"ANL P{p},#d", 2, 2)
        put(0x88 + p, f"ORL P{p},#d", 2, 2)
    for p in range(4):
        put(0x0C + p, f"MOVD A,P{p + 4}", 1, 2)
        put(0x3C + p, f"MOVD P{p + 4},A", 1, 2)
        put(0x9C + p, f"ANLD P{p + 4},A", 1, 2)
        put(0x8C + p, f"ORLD P{p + 4},A", 1, 2)
    for b in range(8):
        put(0x12 + 32 * b, f"JB{b} a", 2, 2)
        put(0x04 + 32 * b, f"JMP {b}xx", 2, 2)
        put(0x14 + 32 * b, f"CALL {b}xx", 2, 2)
    one = {
        0x03: ("ADD A,#d", 2, 2), 0x13: ("ADDC A,#d", 2, 2),
        0x53: ("ANL A,#d", 2, 2), 0x43: ("ORL A,#d", 2, 2),
        0xD3: ("XRL A,#d", 2, 2), 0x23: ("MOV A,#d", 2, 2),
        0x17: ("INC A", 1, 1), 0x07: ("DEC A", 1, 1), 0x27: ("CLR A", 1, 1),
        0x37: ("CPL A", 1, 1), 0x57: ("DA A", 1, 1), 0x47: ("SWAP A", 1, 1),
        0xE7: ("RL A", 1, 1), 0xF7: ("RLC A", 1, 1), 0x77: ("RR A", 1, 1),
        0x67: ("RRC A", 1, 1),
        0x08: ("INS A,BUS", 1, 2), 0x02: ("OUTL BUS,A", 1, 2),
        0x98: ("ANL BUS,#d", 2, 2), 0x88: ("ORL BUS,#d", 2, 2),
        0xB3: ("JMPP @A", 1, 2),
        0xF6: ("JC a", 2, 2), 0xE6: ("JNC a", 2, 2), 0xC6: ("JZ a", 2, 2),
        0x96: ("JNZ a", 2, 2), 0x36: ("JT0 a", 2, 2), 0x26: ("JNT0 a", 2, 2),
        0x56: ("JT1 a", 2, 2), 0x46: ("JNT1 a", 2, 2), 0xB6: ("JF0 a", 2, 2),
        0x76: ("JF1 a", 2, 2), 0x16: ("JTF a", 2, 2), 0x86: ("JNI a", 2, 2),
        0x83: ("RET", 1, 2), 0x93: ("RETR", 1, 2),
        0x97: ("CLR C", 1, 1), 0xA7: ("CPL C", 1, 1), 0x85: ("CLR F0", 1, 1),
        0x95: ("CPL F0", 1, 1), 0xA5: ("CLR F1", 1, 1), 0xB5: ("CPL F1", 1, 1),
        0xC7: ("MOV A,PSW", 1, 1), 0xD7: ("MOV PSW,A", 1, 1),
        0xA3: ("MOVP A,@A", 1, 2), 0xE3: ("MOVP3 A,@A", 1, 2),
        0x42: ("MOV A,T", 1, 1), 0x62: ("MOV T,A", 1, 1),
        0x55: ("STRT T", 1, 1), 0x45: ("STRT CNT", 1, 1),
        0x65: ("STOP TCNT", 1, 1), 0x25: ("EN TCNTI", 1, 1),
        0x35: ("DIS TCNTI", 1, 1), 0x05: ("EN I", 1, 1), 0x15: ("DIS I", 1, 1),
        0xC5: ("SEL RB0", 1, 1), 0xD5: ("SEL RB1", 1, 1),
        0xE5: ("SEL MB0", 1, 1), 0xF5: ("SEL MB1", 1, 1),
        0x75: ("ENT0 CLK", 1, 1), 0x00: ("NOP", 1, 1),
    }
    for code, v in one.items():
        put(code, *v)
    return t


TABLE = _build()


def info(code):
    """(text, bytes, cycles) or None for a code the manual does not list."""
    return TABLE.get(code)


def cycles(code):
    """Machine cycles; codes the manual does not list take one."""
    v = TABLE.get(code)
    return v[2] if v else 1


if __name__ == "__main__":
    undefined = [c for c in range(256) if c not in TABLE]
    print(len(TABLE), "defined;", "undefined:", " ".join(f"{c:02X}" for c in undefined))
