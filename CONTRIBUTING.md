# Contributing to palim8049

This design was written from Intel's documentation alone, and a change has to
keep it that way. Please do not open another MCS-48 core or emulator while you
work on it (T48, MAME, MESS or any other HDL core), and do not use one as a
source or a reference. [docs/spec.md](docs/spec.md) gives each rule with its
page in the manual and lists the points where the manual is silent.

After any change to the RTL, run the bench. It has to pass:

```sh
python tools/run_bench.py
```

When you describe a result, say whether it comes from simulation, from a fit
and its timing report, or from a physical board. They are different claims.

Everything in the repository is GPL-3.0-or-later, copyright rtzor (Palimbit).
Intel documents, program images, BIOS files and disk images do not belong in
it.
