"""Times the same work in each build of the engine and the lister.

    bench/run.sh                # x86-64 Linux: Rattle, Blood and Rust
    bench/native.sh             # this computer: Blood and Rust, as Rattle has no such build
    python3 bench/run.py DIR    # the programs engine-NAME and lister-NAME in a folder

Each program gets a command through a pipe, and the time is until its answer is back. All
of them have to give the same answer: the same count of moves, or the same nodes, score and
line at every depth of a search. Every round starts the programs again, in another order.
"""

import json
import pathlib
import random
import re
import statistics
import subprocess
import sys
import time

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
KIWIPETE = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
MIDDLE = "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10"
ENDING = "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1"

# The name of the work, the program, what to send first, what to time, and how its answer starts
WORK = [
    ("perft: start, depth 5", "engine", f"position fen {START}", "go perft 5", "nodes"),
    ("perft: kiwipete, depth 4", "engine", f"position fen {KIWIPETE}", "go perft 4", "nodes"),
    ("search: start, depth 9", "engine", f"position fen {START}", "go depth 9", "bestmove"),
    ("search: kiwipete, depth 7", "engine", f"position fen {KIWIPETE}", "go depth 7", "bestmove"),
    ("search: middlegame, depth 7", "engine", f"position fen {MIDDLE}", "go depth 7", "bestmove"),
    ("search: ending, depth 11", "engine", f"position fen {ENDING}", "go depth 11", "bestmove"),
    ("proved lister: kiwipete, depth 3", "lister", None, f"3 {KIWIPETE}", "nodes"),
    ("proved lister: middlegame, depth 3", "lister", None, f"3 {MIDDLE}", "nodes"),
]
WARM = {"engine": ["go perft 3", "go depth 5"], "lister": [f"1 {KIWIPETE}", f"2 {START}"]}


class Program:
    def __init__(self, path):
        self.process = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def ask(self, command, last):
        """The seconds until a line starts with `last`, and the answer without any times."""
        lines = []
        start = time.perf_counter()
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()
        for line in self.process.stdout:
            lines.append(re.sub(r" (nps|time|ns) \d+", "", line.strip()))
            if line.startswith(last):
                return time.perf_counter() - start, lines
        sys.exit(f"{self.process.args} ended during {command}")

    def tell(self, command):
        self.process.stdin.write(command + "\n")

    def close(self):
        self.process.stdin.close()
        self.process.wait()


def main():
    folder = pathlib.Path(sys.argv[1])
    rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 7
    names = sorted({path.name.split("-", 1)[1] for path in folder.glob("*-*") if path.name.startswith(("engine-", "lister-"))})
    times, answers = {}, {}
    rng = random.Random(1)
    for _ in range(rounds):
        for name in rng.sample(names, len(names)):
            for kind in ("engine", "lister"):
                path = folder / f"{kind}-{name}"
                if not path.exists():
                    continue
                program = Program(path)
                for command in WARM[kind]:
                    program.ask(command, "nodes" if "depth" not in command else "bestmove")
                for title, needs, setup, command, last in WORK:
                    if needs != kind:
                        continue
                    if kind == "engine":
                        program.tell("ucinewgame")
                        program.tell(setup)
                        program.ask("isready", "readyok")
                    seconds, answer = program.ask(command, last)
                    times.setdefault(title, {}).setdefault(name, []).append(seconds)
                    if answers.setdefault(title, answer) != answer:
                        sys.exit(f"{name} gives another answer for {title}:\n{answer}\n{answers[title]}")
                program.close()

    print(f"Milliseconds, median of {rounds} (fastest to slowest). Every answer was the same.\n")
    for title, by_name in times.items():
        print(title)
        for name, all_times in sorted(by_name.items(), key=lambda it: statistics.median(it[1])):
            ms = [1000 * it for it in all_times]
            print(f"  {name:24} {statistics.median(ms):8.1f}  ({min(ms):.1f} to {max(ms):.1f})")
    (folder / "results.json").write_text(json.dumps(times, indent=1))


if __name__ == "__main__":
    main()
