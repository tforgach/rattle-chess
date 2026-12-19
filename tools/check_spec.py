"""Tests the rules in spec/src/Rules.antt against python-chess.

    pip install chess
    python tools/check_spec.py            # the rules as they are
    python tools/check_spec.py --mutants  # with mistakes planted: each has to be caught

AnTT evaluates `legal` on all conceivable moves of each position, and the position
after each legal one. Both have to be what python-chess says. The positions come
from random games, and favour those with castling, en passant, promotions and checks.
"""

import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import chess

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = os.path.join(HERE, "..", "spec")
ANTT = "/rattle/rattle/build/cargo/release/antt"
STARTS = [
    chess.STARTING_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
    "4k3/pppppppp/8/8/8/8/PPPPPPPP/4K3 w - - 0 1",
    "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
    "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1",
    "1n6/PPPP1k2/8/8/8/8/2K1pppp/6N1 w - - 0 1",
]
# Positions for single rules, which random games rarely reach.
SPECIAL = [
    "8/8/8/K2pP2r/8/8/8/4k3 w - d6 0 1",  # En passant would uncover a check along the rank.
    "4k3/8/8/1r1PpK2/8/8/8/8 w - e6 0 1",
    "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
    "4k3/8/8/8/3pP3/8/8/4K3 b - e3 0 1",
    "4k2r/8/8/8/8/8/4r3/R3K2R w KQ - 0 1",  # In check, so no castling.
    "4k3/8/8/8/8/8/8/Rr2K2R w KQ - 0 1",
    "1r2k3/8/8/8/8/8/8/R3K2R w KQ - 0 1",  # b1 is attacked, but the king doesn't cross it.
    "3rk3/8/8/8/8/8/8/R3K2R w KQ - 0 1",
    "2r1kr2/8/8/8/8/8/8/R3K2R w KQ - 0 1",
    "4k1r1/8/8/8/8/8/8/R3K2R w KQ - 0 1",
    "r3k2r/8/8/8/8/8/8/R3K1NR w KQkq - 0 1",
    "rn2k2r/8/8/8/8/8/8/RN2K2R b KQkq - 0 1",
    "r3k2r/8/8/8/8/8/8/R3K2R w Kq - 0 1",
    "6k1/5ppp/8/8/8/8/8/R3K2R w KQ - 0 1",
    "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",  # Stalemate
    "R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1",  # Checkmate
]
# Each is a rule written wrong.
MUTANTS = [
    ("pawns capture straight ahead", "eqb (apart a.file b.file) 1 && ahead color 1 a b", "ahead color 1 a b"),
    ("pieces jump over others", "not (between a b s) || is_empty board s", "true"),
    ("a double step jumps", "(is_double_step p.turn a b && clear_path p.board a b)", "is_double_step p.turn a b"),
    ("no en passant", "(has_color p.board b (other p.turn) || is_jumped p b)", "has_color p.board b (other p.turn)"),
    ("castling out of check", "(safe 5 && safe crosses", "(safe crosses"),
    ("castling through check", "safe 5 && safe crosses && safe goes_to", "safe 5 && safe goes_to"),
    ("castling over the b-file piece", "clear_path p.board (home 5) (home rook_file)", "clear_path p.board (home 5) (home goes_to)"),
    ("castling after the rook moved", "      && may_castle p.rights p.turn king_side\n", ""),
    ("moving into check", "      && not (in_check (board_after p m) p.turn)\n", ""),
    ("a taken rook keeps its right", "not (same_square s m.from_square) && not (same_square s m.to_square)", "not (same_square s m.from_square)"),
    ("the en passant pawn stays", "(is_en_passant && same_square s (at b.file a.rank))", "false"),
    ("the castled rook stays", "cond (king_castles && same_square s (at rook_from a.rank)) none (", "cond false none ("),
    ("pawns needn't promote", "fits none = not promotes", "fits none = true"),
    ("promotion to a king", "allowed king = false", "allowed king = true"),
    ("a knight moves like a camel", "eqb (apart a.rank b.rank) 2)\n      ||", "eqb (apart a.rank b.rank) 3)\n      ||"),
]


def piece_number(piece):
    return 0 if piece is None else piece.piece_type + (0 if piece.color else 6)


def rights(board):
    return [f(color) for color in (chess.WHITE, chess.BLACK)
            for f in (board.has_kingside_castling_rights, board.has_queenside_castling_rights)]


def number(board):
    digits = [piece_number(board.piece_at(square)) for square in chess.SQUARES]
    digits += [0 if board.turn else 1] + [int(right) for right in rights(board)]
    jumped = board.ep_square
    digits += [0, 0] if jumped is None else [chess.square_file(jumped) + 1, chess.square_rank(jumped) + 1]
    total = 0
    for digit in digits:
        total = total * 100 + digit
    return total


def expected(board):
    moves = {}
    for move in board.legal_moves:
        a, b = move.from_square, move.to_square
        key = 0
        for digit in (chess.square_file(a) + 1, chess.square_rank(a) + 1, chess.square_file(b) + 1,
                      chess.square_rank(b) + 1, move.promotion or 0):
            key = key * 10 + digit
        board.push(move)
        moves[key] = number(board)
        board.pop()
    return moves


def as_term(board):
    ranks = ", ".join("[ " + ", ".join(str(piece_number(board.piece_at(rank * 8 + file))) for file in range(8)) + " ]"
                      for rank in range(8))
    flags = " ".join("true" if right else "false" for right in rights(board))
    square = board.ep_square
    jumped = "none" if square is None else f"(some (at {chess.square_file(square) + 1} {chess.square_rank(square) + 1}))"
    return f"legal_moves (read [ {ranks} ] {'white' if board.turn else 'black'} {flags} {jumped})"


def evaluate(boards, rules):
    """What the rules say: for each board, a dictionary from moves to the positions after them."""
    with tempfile.TemporaryDirectory(dir=os.path.join(HERE, "..", "target")) as folder:
        shutil.copytree(SPEC, folder, dirs_exist_ok=True)
        with open(os.path.join(folder, "src/Rules.antt"), "w") as file:
            file.write(rules)
        with open(os.path.join(folder, "src/Lib.antt"), "a") as file:
            file.write("pub mod Cases\n")
        with open(os.path.join(folder, "src/Cases.antt"), "w") as file:
            file.write("from Chess.Listing use legal_moves, read\nfrom Chess.Rules use at, black, white\n"
                       "from Prim.Native.Nat use ℕ\nfrom std.Bool use false, true\n"
                       "from std.List use List, [], ◌∷◌\nfrom std.Option use none, some\n\n"
                       "cases : List (List ℕ)\ncases = [\n  "
                       + ",\n  ".join(map(as_term, boards)) + "\n]\n")
        run = subprocess.run(
            ["docker", "run", "--rm", "--network", "none", "--platform", "linux/amd64", "-v", "rattle-src:/rattle:ro",
             "-v", f"{folder}:/rattle/rattle/chess/spec", "-w", "/rattle/rattle/chess/spec", "rattle-build", ANTT, "nf", "--whole", "--step-limit", "400000000000",
             "src/Cases.antt", "cases"], capture_output=True, text=True)
    if run.returncode != 0:
        sys.exit(f"antt failed:\n{run.stdout[-2000:]}{run.stderr[-2000:]}")
    answers = []
    # Each list ends in [], and so does the list of them.
    for part in run.stdout.split("[]")[:len(boards)]:
        numbers = [int(it) for it in re.findall(r"\d+", part)]
        answers.append(dict(zip(numbers[::2], numbers[1::2])))
    assert len(answers) == len(boards)
    return answers


def features(board):
    moves = list(board.legal_moves)
    return {
        "castling": any(map(board.is_castling, moves)),
        "en passant": any(map(board.is_en_passant, moves)),
        "promotion": any(move.promotion for move in moves),
        "check": board.is_check(),
        "pin": any(board.is_pinned(board.turn, square) for square in chess.SQUARES if board.color_at(square) == board.turn),
        "game over": not moves,
    }


def choose(count, rng):
    pool = []
    for game in range(400):
        board = chess.Board(STARTS[game % len(STARTS)])
        while len(board.move_stack) < 120:
            pool.append(board.copy(stack=False))
            moves = list(board.legal_moves)
            if not moves:
                break
            board.push(rng.choice(moves))
    rng.shuffle(pool)
    chosen = [chess.Board(fen) for fen in SPECIAL]
    for name in ["castling", "en passant", "promotion", "check", "pin", "game over"]:
        chosen += [board for board in pool if features(board)[name]][:count // 8]
    return chosen + pool[:count - len(chosen)]


def mismatches(boards, rules, shards):
    parts = [boards[i::shards] for i in range(shards)]
    with ThreadPoolExecutor(shards) as threads:
        answers = list(threads.map(lambda part: evaluate(part, rules), parts))
    return [(board, answer) for part, found in zip(parts, answers) for board, answer in zip(part, found)
            if answer != expected(board)]


def main():
    rules = open(os.path.join(SPEC, "src/Rules.antt")).read()
    if "--mutants" in sys.argv:
        boards = [chess.Board(fen) for fen in STARTS + SPECIAL]

        def is_caught(mutant):
            name, old, new = mutant
            assert rules.count(old) == 1, name
            return name, len(mismatches(boards, rules.replace(old, new), 1))

        with ThreadPoolExecutor(5) as threads:
            results = list(threads.map(is_caught, MUTANTS))
        for name, count in results:
            print(f"{'caught' if count else 'MISSED'}: {name} ({count} of {len(boards)} positions)")
        sys.exit(0 if all(count for _, count in results) else 1)
    boards = choose(240, random.Random(2026))
    wrong = mismatches(boards, rules, 6)
    for board, answer in wrong[:5]:
        right = expected(board)
        print(f"MISMATCH at {board.fen()}\n  only the rules allow {sorted(answer.keys() - right.keys())}"
              f"\n  only python-chess allows {sorted(right.keys() - answer.keys())}"
              f"\n  the position after differs for {[m for m in answer if m in right and answer[m] != right[m]]}")
    tally = {}
    for board in boards:
        for name, holds in features(board).items():
            tally[name] = tally.get(name, 0) + holds
    print(f"{len(boards)} positions, {sum(len(expected(b)) for b in boards)} legal moves, {len(wrong)} mismatches; "
          f"positions with each: {tally}")
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
