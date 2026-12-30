# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 rtzor (Palimbit)
"""Cycle-level reference model of the 8049, written from the MCS-48 manual.

It is the reference the RTL bench is compared against. Each instruction is
executed one machine cycle at a time, with the events of each cycle in the
state order given by the instruction timing chart (manual, 2-10 and 2-11)
and the choices recorded in docs/spec.md. External inputs change only at
cycle boundaries and come from ext(), which the bench computes the same way.
"""
from mcs48_table import info, cycles

M32 = 0xFFFFFFFF


def ext(n, mode):
    """Pin levels outside the chip during machine cycle n."""
    h = (n * 0x9E3779B1) & M32
    h ^= h >> 15
    h = (h * 0x85EBCA6B) & M32
    h ^= h >> 13
    v = {
        "p1": ((h & 0xFF) | ((h >> 8) & 0xFF)),
        "p2": (((h >> 16) & 0xFF) | ((h >> 24) & 0xFF)),
        "bus": (h >> 4) & 0xFF,
        "t0": (h >> 3) & 1,
        "t1": (h >> 11) & 1,
        "int_n": 1,
    }
    if mode & 4:
        v["int_n"] = 1 if (n < 200 or n >= 400) else 0
    elif mode & 1:
        v["int_n"] = 0 if ((h >> 20) & 0x1F) == 0 else 1
    if mode & 2:
        v["t1"] = (n >> 2) & 1
    return v


def two_byte(op):
    text, size, _ = info(op)
    return size == 2


class Chip:
    def __init__(self, rom, mode=0):
        self.rom = rom
        self.mode = mode
        self.ram = [0] * 128
        self.a = 0
        self.tmr = 0
        self.pre = 0
        self.tcnt = 0
        self.t1d = 0
        self.intff = 0
        self.ivec = 0
        self.cond = 0
        self.t = 0
        self.db = 0
        self.cy = self.ac = 0
        self.n = 0
        self.reset()

    def reset(self):
        self.pc = 0
        self.sp = 0
        self.bs = self.mb = self.f0 = self.f1 = 0
        self.dboe = 0
        self.p1 = self.p2 = 0xFF
        self.prog = 1
        self.iie = self.tie = self.tpend = self.inprog = self.irq = 0
        self.trun = self.tf = self.t0oe = 0

    # ------------------------------------------------------------------
    def psw(self):
        return (self.cy << 7) | (self.ac << 6) | (self.f0 << 5) | (self.bs << 4) | 8 | self.sp

    def snapshot(self):
        s = sum((i + 1) * v for i, v in enumerate(self.ram)) & M32
        return (f"{self.n} {self.pc:03x} {self.a:02x} {self.psw():02x} {self.f1}{self.mb}"
                f" {self.tmr:02x} {self.pre:02x} {self.tf}{self.trun}{self.tcnt}"
                f" {self.iie}{self.tie}{self.tpend}{self.inprog}{self.irq}"
                f" {self.p1:02x} {self.p2:02x} {self.db:02x}{self.dboe} {self.prog}{self.t0oe}"
                f" {s:08x}")

    def reg(self, r):
        return (self.bs * 24) + r

    def timer_tick(self, e):
        """S4 of every cycle: prescaler, event input, overflow (2-8, 2-9)."""
        t1 = e["t1"]
        self.tmr_s4 = self.tmr          # MOV A,T in the same state reads this
        if self.trun:
            inc = (self.t1d and not t1) if self.tcnt else self.pre == 31
            if not self.tcnt:
                self.pre = (self.pre + 1) & 31
            if inc:
                if self.tmr == 0xFF:
                    self.tf = 1
                    if self.tie:
                        self.tpend = 1
                self.tmr = (self.tmr + 1) & 0xFF
        self.t1d = t1

    def push(self):
        base = 8 + 2 * self.sp
        self.ram[base] = self.pc & 0xFF
        self.ram[base + 1] = (self.psw() & 0xF0) | (self.pc >> 8)
        self.sp = (self.sp + 1) & 7

    # ------------------------------------------------------------------
    def step(self):
        """Run one instruction; return the trace line of the state before it."""
        line = self.snapshot()
        rom = self.rom
        isint = self.irq
        if isint:
            op = 0x14
            self.inprog = 1
            if self.ivec:
                self.tpend = 0
        else:
            op = rom[self.pc & 0x7FF]
            self.pc = (self.pc & 0x800) | ((self.pc + 1) & 0x7FF)
        two = cycles(op) == 2 or isint
        hi, lo = op >> 4, op & 15

        # -------- first cycle --------
        e = ext(self.n, self.mode)
        if lo >= 8:
            addr = self.reg(lo & 7)
        else:
            addr = self.reg(op & 1)
        regop = lo >= 8 or lo in (0, 1)
        indirect = lo in (0, 1) and hi not in (8, 9)
        if indirect:
            addr = self.ram[addr] & 0x7F
        t = self.ram[addr]
        # returns: S2-S3 of the first cycle
        if op in (0x83, 0x93):
            self.sp = (self.sp - 1) & 7
            base = 8 + 2 * self.sp
            hib = self.ram[base + 1]
            self.pc = ((hib & 15) << 8) | self.ram[base]
            if op == 0x93:
                self.cy, self.ac, self.f0, self.bs = (hib >> 7) & 1, (hib >> 6) & 1, (hib >> 5) & 1, (hib >> 4) & 1
        # S3: branch condition, BUS address, expander nibble
        cj = lo == 6 or (lo == 2 and op & 0x10)
        if cj:
            self.cond = self.condition(op, e)
        movx = hi in (8, 9) and lo in (0, 1)
        expand = lo >= 12 and hi in (0, 3, 8, 9)
        if movx:
            self.db, self.dboe = t, 1
        if expand:
            self.p2 = (self.p2 & 0xF0) | (((op >> 7) & 1) << 3) | (((op >> 4) & 1) << 2) | (op & 3)
            self.prog = 0
        # S4
        self.timer_tick(e)
        if op & 0xF8 == 0xE8:
            t = (t - 1) & 0xFF
            self.cond = int(t != 0)
            self.ram[addr] = t
        if expand and hi != 0:
            self.p2 = (self.p2 & 0xF0) | (self.a & 15)
        if not two:
            self.execute(op, t, addr, regop)
        # S5
        if op in (0x39, 0x3A):
            if op & 2:
                self.p2 = self.a
            else:
                self.p1 = self.a
        if op == 0x02:
            self.db, self.dboe = self.a, 1
        if expand:
            if hi == 0:
                self.p2 |= 0x0F
            else:
                self.prog = 1
        if op == 0x55:
            self.trun, self.tcnt, self.pre = 1, 0, 0
        elif op == 0x45:
            self.trun, self.tcnt = 1, 1
        elif op == 0x65:
            self.trun = 0
        if not two:
            self.intff = 1 - e["int_n"]
        self.n += 1
        if not two:
            self.decide()
            return line

        # -------- second cycle --------
        e = ext(self.n, self.mode)
        if isint:
            t = 7 if self.ivec else 3
        else:
            t = rom[self.pc & 0x7FF]
        if op == 0x93:
            self.inprog = 0
        if movx:
            self.db = self.a
            self.dboe = 1 if op & 0x10 else 0
        if op in (0xA3, 0xB3, 0xE3):
            page = 0x300 if op == 0xE3 else (self.pc & 0xF00)
            v = rom[(page | self.a) & 0x7FF]
            if op == 0xB3:
                self.pc = (self.pc & 0xF00) | v
            else:
                self.a = v
        if not isint and two_byte(op):
            self.pc = (self.pc & 0x800) | ((self.pc + 1) & 0x7FF)
        if lo == 4 and op & 0x10:                      # CALL or interrupt
            self.push()
            pc11 = 0 if (self.inprog or isint) else self.mb
            self.pc = (pc11 << 11) | ((op >> 5) << 8) | t
        # S2 inputs
        pins_p1 = self.p1 & e["p1"]
        pins_p2 = self.p2 & e["p2"]
        pins_bus = self.db if self.dboe else e["bus"]
        if op == 0x08 or (movx and not op & 0x10):
            self.a = pins_bus
        if op in (0x09, 0x0A, 0x0B):
            self.a = pins_p2 if op & 2 else pins_p1
        if expand and hi == 0:
            self.a = pins_p2 & 15
            self.prog = 1
        # S4
        self.timer_tick(e)
        if (cj or op & 0xF8 == 0xE8) and self.cond:
            self.pc = (self.pc & 0xF00) | t
        if lo == 4 and not op & 0x10:
            pc11 = 0 if self.inprog else self.mb
            self.pc = (pc11 << 11) | ((op >> 5) << 8) | t
        if movx:
            self.dboe = 0
        if op in (0x88, 0x98):
            self.db = (self.db & t) if op & 0x10 else (self.db | t)
        if op in (0x89, 0x8A, 0x8B, 0x99, 0x9A, 0x9B):
            if op & 2:
                self.p2 = (self.p2 & t) if op & 0x10 else (self.p2 | t)
            else:
                self.p1 = (self.p1 & t) if op & 0x10 else (self.p1 | t)
        self.execute(op, t, addr, regop)
        # S5
        self.intff = 1 - e["int_n"]
        self.n += 1
        self.decide()
        return line

    def decide(self):
        want = (not self.inprog) and ((self.iie and self.intff) or (self.tie and self.tpend))
        self.irq = int(bool(want))
        self.ivec = int(not (self.iie and self.intff))

    def condition(self, op, e):
        if op & 15 == 2:
            return (self.a >> (op >> 5)) & 1
        hi = op >> 4
        if hi == 1:
            c = self.tf
            self.tf = 0
            return c
        table = {2: 1 - e["t0"], 3: e["t0"], 4: 1 - e["t1"], 5: e["t1"], 7: self.f1,
                 8: 1 - e["int_n"], 9: int(self.a != 0), 0xB: self.f0, 0xC: int(self.a == 0),
                 0xE: 1 - self.cy, 0xF: self.cy}
        return table.get(hi, 0)

    def execute(self, op, t, addr, regop):
        """The execute state (S4) of the last cycle."""
        hi, lo = op >> 4, op & 15
        a = self.a
        write = None
        if (hi in (6, 7) and regop) or op in (0x03, 0x13):
            cin = self.cy if (hi == 7 or op == 0x13) else 0
            s = a + t + cin
            self.ac = int((a & 15) + (t & 15) + cin > 15)
            self.cy = s >> 8
            self.a = s & 0xFF
        elif (hi == 5 and regop) or op == 0x53:
            self.a = a & t
        elif (hi == 4 and regop) or op == 0x43:
            self.a = a | t
        elif (hi == 0xD and regop) or op == 0xD3:
            self.a = a ^ t
        elif (hi == 0xF and regop) or op == 0x23:
            self.a = t
        elif hi == 0xA and regop:
            write = a
        elif hi == 0xB and regop:
            write = t
        elif hi == 2 and regop:
            self.a, write = t, a
        elif op in (0x30, 0x31):
            self.a, write = (a & 0xF0) | (t & 15), (t & 0xF0) | (a & 15)
        elif hi == 1 and regop:
            write = (t + 1) & 0xFF
        elif hi == 0xC and lo >= 8:
            write = (t - 1) & 0xFF
        elif op == 0x17:
            self.a = (a + 1) & 0xFF
        elif op == 0x07:
            self.a = (a - 1) & 0xFF
        elif op == 0x27:
            self.a = 0
        elif op == 0x37:
            self.a = a ^ 0xFF
        elif op == 0x47:
            self.a = ((a << 4) | (a >> 4)) & 0xFF
        elif op == 0x57:
            s1 = a + (6 if ((a & 15) > 9 or self.ac) else 0)
            c1 = s1 >> 8
            s1 &= 0xFF
            s2 = s1 + (0x60 if ((s1 >> 4) > 9 or self.cy or c1) else 0)
            self.cy = int(self.cy or c1 or (s2 >> 8))
            self.a = s2 & 0xFF
        elif op == 0xE7:
            self.a = ((a << 1) | (a >> 7)) & 0xFF
        elif op == 0xF7:
            self.a, self.cy = ((a << 1) | self.cy) & 0xFF, a >> 7
        elif op == 0x77:
            self.a = ((a >> 1) | (a << 7)) & 0xFF
        elif op == 0x67:
            self.a, self.cy = (a >> 1) | (self.cy << 7), a & 1
        elif op == 0x97:
            self.cy = 0
        elif op == 0xA7:
            self.cy ^= 1
        elif op == 0x85:
            self.f0 = 0
        elif op == 0x95:
            self.f0 ^= 1
        elif op == 0xA5:
            self.f1 = 0
        elif op == 0xB5:
            self.f1 ^= 1
        elif op == 0xC7:
            self.a = self.psw()
        elif op == 0xD7:
            self.cy, self.ac, self.f0, self.bs = (a >> 7) & 1, (a >> 6) & 1, (a >> 5) & 1, (a >> 4) & 1
            self.sp = a & 7
        elif op == 0x42:
            self.a = self.tmr_s4
        elif op == 0x62:
            self.tmr = a
        elif op == 0x05:
            self.iie = 1
        elif op == 0x15:
            self.iie = 0
        elif op == 0x25:
            self.tie = 1
        elif op == 0x35:
            self.tie = self.tpend = 0
        elif op == 0xC5:
            self.bs = 0
        elif op == 0xD5:
            self.bs = 1
        elif op == 0xE5:
            self.mb = 0
        elif op == 0xF5:
            self.mb = 1
        elif op == 0x75:
            self.t0oe = 1
        if write is not None:
            self.ram[addr] = write


def run(rom, count, mode=0):
    chip = Chip(rom, mode)
    return [chip.step() for _ in range(count)], chip
