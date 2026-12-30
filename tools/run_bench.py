# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 rtzor (Palimbit)
"""Compare the RTL with the reference model, instruction by instruction.

Usage: python tools/run_bench.py [--seeds N] [--count N] [--out DIR]

Builds sim/palim8049_tb.sv with Icarus Verilog, then for each test program
runs the bench and tools/mcs48_model.py and compares the traces. The
programs are the directed ones in tools/bench_programs.py and random
images made only of the codes the manual defines. Nothing is downloaded and
no hardware is touched. iverilog and vvp must be on PATH.
"""
import argparse
import collections
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from mcs48_table import TABLE, info  # noqa: E402
import mcs48_model  # noqa: E402
import bench_programs  # noqa: E402


def random_image(seed):
    rnd = random.Random(seed)
    codes = sorted(TABLE)
    rom = bytearray(rnd.choice(codes) for _ in range(2048))
    # a short preamble so that the run starts with some state set up
    pre = bytes([0x23, rnd.randrange(256), 0xD7,      # MOV A,#; MOV PSW,A
                 0x23, rnd.randrange(256), 0x62,      # MOV A,#; MOV T,A
                 0x55 if rnd.random() < 0.5 else 0x45])  # STRT T / STRT CNT
    rom[0:len(pre)] = pre
    return bytes(rom)


def run_rtl(sim, rom, count, mode, ce, work, name):
    hexf = work / f"{name}.hex"
    hexf.write_text("\n".join(f"{b:02x}" for b in rom) + "\n")
    out = work / f"{name}.rtl.txt"
    r = subprocess.run(["vvp", "-n", str(sim), f"+rom={hexf.as_posix()}", f"+out={out.as_posix()}",
                        f"+count={count}", f"+mode={mode}", f"+ce={ce}"],
                       capture_output=True, text=True, cwd=work)
    strobe = [l for l in r.stdout.splitlines() if "ERROR" in l or "STROBE" in l]
    return out.read_text().splitlines(), strobe


def compare(name, rom, count, mode, ce, sim, work, stats):
    model, chip = mcs48_model.run(rom, count, mode)
    rtl, strobe = run_rtl(sim, rom, count, mode, ce, work, name)
    bad = [l for l in strobe if not l.endswith(" 0")]
    for i, (m, r) in enumerate(zip(model, rtl)):
        if m != r:
            prev = model[i - 1] if i else ""
            return f"{name}: line {i} differs\n  prev  {prev}\n  model {m}\n  rtl   {r}"
    if len(rtl) != len(model):
        return f"{name}: rtl trace has {len(rtl)} lines, model {len(model)}"
    if bad:
        return f"{name}: " + "; ".join(bad)
    # opcode coverage and cycle counts from the model trace
    for a, b in zip(model, model[1:]):
        f = a.split()
        n0, pc0 = int(f[0]), int(f[1], 16)
        n1 = int(b.split()[0])
        op = 0x100 if f[8][-1] == "1" else rom[pc0 & 0x7FF]   # interrupt call
        stats["ops"][op] += 1
        stats["cycles"][(op, n1 - n0)] += 1
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=24)
    ap.add_argument("--count", type=int, default=4000)
    ap.add_argument("--out", default="build/bench")
    a = ap.parse_args()
    work = (ROOT / a.out)
    work.mkdir(parents=True, exist_ok=True)
    sim = work / "tb.vvp"
    subprocess.run(["iverilog", "-g2012", "-o", str(sim), str(ROOT / "rtl/palim8049.sv"),
                    str(ROOT / "sim/palim8049_tb.sv")], check=True)
    stats = {"ops": collections.Counter(), "cycles": collections.Counter()}
    failures = []
    runs = 0
    for name, rom, count, mode, check in bench_programs.programs():
        err = compare(name, rom, count, mode, 2, sim, work, stats)
        if not err:
            model, chip = mcs48_model.run(rom, count, mode)
            err = check(model, chip)
            err = f"{name}: {err}" if err else None
        runs += 1
        print(("FAIL " + err) if err else f"ok   {name}")
        if err:
            failures.append(err)
    for seed in range(a.seeds):
        mode = seed % 4
        ce = 1 if seed % 5 == 4 else 2
        err = compare(f"random{seed}", random_image(seed), a.count, mode, ce, sim, work, stats)
        runs += 1
        print(("FAIL " + err) if err else f"ok   random{seed} mode {mode} ce {ce}")
        if err:
            failures.append(err)
    # every code reached, with the cycle count the manual gives
    missing = [f"{c:02X}" for c in sorted(TABLE) if stats["ops"][c] == 0]
    wrong = sorted({f"{op:02X}:{cy}" for (op, cy), k in stats["cycles"].items()
                    if op in TABLE and cy != info(op)[2]})
    summary = {"runs": runs, "failures": len(failures), "codes_defined": len(TABLE),
               "codes_executed": len(TABLE) - len(missing), "codes_missing": missing,
               "cycle_count_exceptions": wrong,
               "instructions_compared": sum(stats["ops"].values())}
    (work / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    sys.exit(1 if failures or missing or wrong else 0)


if __name__ == "__main__":
    main()
