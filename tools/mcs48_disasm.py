# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 rtzor (Palimbit)
"""Disassemble an 8049 program image and list the instructions it uses.

Usage: python tools/mcs48_disasm.py PROGRAM.BIN [--listing]

The program is followed from the reset and interrupt vectors (0, 3, 7).
JMPP @A targets are taken from the table the program reads in the current
page when the accumulator is loaded with an immediate value just before;
other indirect targets are reported. The image is only read.
"""
import argparse
import collections
import sys

from mcs48_table import info


def successors(rom, pc):
    code = rom[pc & 0x7FF]
    text, size, _ = info(code)
    nxt = (pc & 0x800) | ((pc + size) & 0x7FF)
    arg = rom[(pc + 1) & 0x7FF]
    page = (pc + 1) & 0xF00 if size == 2 else pc & 0xF00
    if text.startswith("JMP "):
        return [((code & 0xE0) << 3) | arg]
    if text.startswith("CALL "):
        return [((code & 0xE0) << 3) | arg, nxt]
    if text in ("RET", "RETR"):
        return []
    if text.endswith(" a"):
        return [page | arg, nxt]
    if text == "JMPP @A":
        return None
    return [nxt]


def walk(rom):
    seen = {}
    work = [0, 3, 7]
    indirect = []
    while work:
        pc = work.pop()
        while pc not in seen:
            v = info(rom[pc & 0x7FF])
            if v is None:
                seen[pc] = ("??", 1, 1)
                break
            seen[pc] = v
            s = successors(rom, pc)
            if s is None:
                indirect.append(pc)
                break
            if not s:
                break
            work.extend(s[1:])
            pc = s[0]
    return seen, indirect


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--listing", action="store_true")
    ap.add_argument("--jmpp", action="append", default=[],
                    help="PC:FIRST:COUNT, a JMPP table to follow")
    a = ap.parse_args()
    rom = open(a.image, "rb").read()
    if len(rom) != 2048:
        sys.exit("expected a 2048-byte image")
    seen, indirect = walk(rom)
    for spec in a.jmpp:
        pc, first, count = (int(x, 16) for x in spec.split(":"))
        for i in range(count):
            tgt = (pc & 0xF00) | rom[(pc & 0xF00) | ((first + i) & 0xFF)]
            sub, more = walk_from(rom, seen, tgt)
            indirect.extend(more)
    used = collections.Counter(seen[p][0] for p in seen)
    if a.listing:
        for pc in sorted(seen):
            text, size, cyc = seen[pc]
            raw = " ".join(f"{rom[(pc + i) & 0x7FF]:02X}" for i in range(size))
            print(f"{pc:03X}  {raw:6}  {text}")
    print(f"; {len(seen)} instructions reached; indirect jumps at:",
          " ".join(f"{p:03X}" for p in sorted(set(indirect))))
    for text, n in sorted(used.items()):
        print(f";   {n:4}  {text}")


def walk_from(rom, seen, start):
    work = [start]
    indirect = []
    while work:
        pc = work.pop()
        while pc not in seen:
            v = info(rom[pc & 0x7FF])
            if v is None:
                seen[pc] = ("??", 1, 1)
                break
            seen[pc] = v
            s = successors(rom, pc)
            if s is None:
                indirect.append(pc)
                break
            if not s:
                break
            work.extend(s[1:])
            pc = s[0]
    return seen, indirect


if __name__ == "__main__":
    main()
