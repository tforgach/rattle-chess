"""Counts the x86-64 instructions that each build executes for the work of bench/run.py.

    bench/count.sh

The count leaves out starting up, by subtracting a run that gets the same input without the
work. Unlike times, counts are the same on any computer, but instructions differ in cost.
"""

import concurrent.futures
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, "/bench")
from run import WORK

FOLDER = pathlib.Path("/programs")
NAMES = ["rattle-verified", "rattle", "blood", "rust", "blood-tuned", "rust-tuned"]


def executed(path, lines):
    command = ["qemu-x86_64", "-L", "/x86", "-cpu", "max", "-plugin", "/insns.so", "-d", "plugin", path]
    done = subprocess.run(command, input="".join(line + "\n" for line in lines), capture_output=True, text=True, check=True)
    return int(re.search(r"instructions (\d+)", done.stderr)[1])


def measure(job):
    (title, kind, setup, command, _), name = job
    path = FOLDER / f"{kind}-{name}"
    if not path.exists():
        return title, name, None
    before = [setup] if setup else []
    return title, name, executed(path, before + [command]) - executed(path, before)


jobs = [(work, name) for work in WORK for name in NAMES]
with concurrent.futures.ThreadPoolExecutor(6) as pool:
    results = list(pool.map(measure, jobs))
print(f"{'Millions of instructions':36}" + "".join(f"{name:>17}" for name in NAMES))
for work in WORK:
    row = [count for title, _, count in results if title == work[0]]
    print(f"{work[0]:36}" + "".join(f"{'-' if it is None else round(it / 1e6):>17}" for it in row))
