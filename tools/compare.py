"""Compares the engine with python-chess, an independent implementation.

    pip install chess
    cargo build --release && python tools/compare.py

First it walks random games, comparing legal moves and positions after each
move. Then the engine plays whole games against random moves and itself, where
python-chess rejects any illegal move.
"""

import os
import random
import subprocess
import sys

import chess
import chess.engine

# To test the build by Rattle: ENGINE="docker/run.sh" python tools/compare.py
ENGINE = os.environ.get("ENGINE", "target/release/engine")
STARTS = [
    chess.STARTING_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
    "4k3/pppppppp/8/8/8/8/PPPPPPPP/4K3 w - - 0 1",
]


def compare(games, rng):
    process = subprocess.Popen([ENGINE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    positions = 0
    for game in range(games):
        board = chess.Board(STARTS[game % len(STARTS)])
        while True:
            fen = board.fen(en_passant="fen")
            moves = " ".join(move.uci() for move in board.move_stack)
            start = STARTS[game % len(STARTS)]
            process.stdin.write(f"position fen {start}{' moves ' + moves if moves else ''}\nd\n")
            process.stdin.flush()
            ours = process.stdout.readline().strip().removeprefix("fen ")
            legal = process.stdout.readline().split()[1:]
            expected = sorted(move.uci() for move in board.legal_moves)
            if ours != fen or sorted(legal) != expected:
                sys.exit(f"MISMATCH at {fen}\n ours {ours}\n {sorted(legal)}\n {expected}")
            positions += 1
            if not expected or len(board.move_stack) >= 200:
                break
            board.push(rng.choice(list(board.legal_moves)))
    process.stdin.close()
    process.wait()
    print(f"{positions} positions from {games} random games agree")


def play(games, rng, against_itself):
    tally = {}
    with chess.engine.SimpleEngine.popen_uci(ENGINE) as engine:
        for game in range(games):
            board = chess.Board()
            for _ in range(4):
                board.push(rng.choice(list(board.legal_moves)))
            side = game % 2 == 0
            while not board.is_game_over(claim_draw=True):
                if against_itself or board.turn == side:
                    board.push(engine.play(board, chess.engine.Limit(time=0.03)).move)
                else:
                    board.push(rng.choice(list(board.legal_moves)))
            winner = board.outcome(claim_draw=True).winner
            if against_itself:
                key = "draw" if winner is None else "decisive"
            else:
                key = "draw" if winner is None else "win" if winner == side else "loss"
            tally[key] = tally.get(key, 0) + 1
    print(f"{games} games against {'itself' if against_itself else 'random moves'}: {tally}")


PARTS = {
    # Each walk part has its own seed, so together they cover 500 different games.
    "walk1": lambda: compare(125, random.Random(1)),
    "walk2": lambda: compare(125, random.Random(2)),
    "walk3": lambda: compare(125, random.Random(3)),
    "walk4": lambda: compare(125, random.Random(4)),
    "random": lambda: play(20, random.Random(5), against_itself=False),
    "itself": lambda: play(10, random.Random(6), against_itself=True),
}

if __name__ == "__main__":
    if len(sys.argv) == 2:
        PARTS[sys.argv[1]]()
    else:
        # The parts are independent, so run them side by side.
        running = [subprocess.Popen([sys.executable, __file__, part]) for part in PARTS]
        codes = [process.wait() for process in running]
        sys.exit(1 if any(codes) else 0)
