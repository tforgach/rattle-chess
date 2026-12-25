"""Plays at the lower levels, making the kinds of mistakes that people make.

It looks at each of its moves and every answer to it, then overlooks some of what it
found. How likely it is to overlook a move depends on how hard that move is for a person
to see. These are rules of thumb, not learned from real games:

- Easy to miss: long and backward moves, diagonals, knight moves, quiet threats, lines
  that the last move opened, and pieces that it left without a defender.
- Hard to miss: taking back, taking a queen, and what is right beside the last move.
- Once it has missed something, it usually goes on missing it.
- It misses more when there is a lot going on.
- It knows to develop its pieces, castle and take the centre in the opening.
- It likes checks, captures and moving towards the king a little more than it should.
"""

import random
import statistics

from position import after, king_attacked, read_board

# For each level: how much it overlooks, and how far off it judges the rest, in hundredths
# of a pawn (as a standard deviation).
LEVELS = {
    "400": (1.55, 90),
    "600": (1.15, 60),
    "800": (0.72, 35),
    "1000": (0.58, 28),
    "1200": (0.48, 22),
    "1400": (0.27, 12),
}
MATE = 2000
MATTERS = 80  # Only answers that cost it this much are worth overlooking.
FORGETS = 0.25  # How often it takes a fresh look at something


def hidden(board, move, last):
    """How hard it is for a person to see a move, from 0 to 1. The board is the one it's
    played on, and `last` is the move before it, if any."""
    start, end = move[:2], move[2:4]
    piece, taken = board[start], board.get(end)
    white, kind = piece.isupper(), piece.lower()
    right, up = ord(end[0]) - ord(start[0]), int(end[1]) - int(start[1])
    far = max(abs(right), abs(up))
    check = king_attacked(after(board, move), not white)

    score = 0.3 if check else 0.35 if taken else 0.7
    if kind == "n":
        score += 0.12
    elif kind in "bq" and abs(right) == abs(up) and far >= 3:
        score += 0.12
    if far >= 4 and kind in "brq":
        score += 0.15
    if (up < 0) == white and up:
        score += 0.15
    if taken and taken.lower() == "q":
        score -= 0.15
    if last:
        if between(start, last[:2], end):
            score += 0.25  # The last move opened this line.
        if end == last[2:4]:
            score -= 0.3
        elif taken and max(abs(ord(end[0]) - ord(last[2])), abs(int(end[1]) - int(last[3]))) == 1:
            score -= 0.1
    return min(0.95, max(0.02, score))


def between(start, middle, end):
    """Whether a square is on the straight line between two others."""
    (a, b), (c, d), (e, f) = [(ord(at[0]), int(at[1])) for at in (start, middle, end)]
    on_line = (c - a) * (f - b) == (d - b) * (e - a) and (a == e or b == f or abs(a - e) == abs(b - f))
    return on_line and min(a, e) <= c <= max(a, e) and min(b, f) <= d <= max(b, f) and middle not in (start, end)


class Human:
    def __init__(self, engine):
        self.engine = engine
        self.length = 0
        self.luck, self.left = {}, set()

    def choose(self, level, moves, legal):
        misses, noise = LEVELS[level]
        if len(moves) <= self.length:  # A new game, or a move taken back
            self.luck, self.left = {}, set()
        self.length = len(moves)
        fen, _ = self.engine.look(moves)
        board, white = read_board(fen), fen.split()[1] == "w"
        answers = self.engine.look_all([(fen, move) for move in legal])
        scores = iter(self.engine.score_all([(after_fen, reply) for after_fen, replies in answers for reply in replies]))
        captures = sum(move[2:4] in board for move in legal)
        misses *= min(1.4, 0.7 + 0.08 * captures)

        lucky, seen = self.luck, {}

        def overlooks(where, move, last, share):
            """It has the same luck with the same move each time, so that it goes on missing it."""
            key = where[move[:2]], move
            if key not in seen:
                seen[key] = lucky[key] if key in lucky and random.random() > FORGETS else random.random()
            return seen[key] < min(0.97, hidden(where, move, last) * misses * share)

        values = {}
        for move, (after_fen, replies) in zip(legal, answers):
            there = after(board, move)
            found = {}
            for reply in replies:
                score = next(scores)
                if score is None:  # The game is over.
                    score = -MATE if king_attacked(after(there, reply), white) else 0
                found[reply] = score
            if not found:
                value = MATE if king_attacked(there, not white) else 0
            else:
                usual = statistics.median(found.values())
                value = min(
                    (score for reply, score in found.items()
                     if score > usual - MATTERS or not overlooks(there, reply, move, 1)),
                    default=usual,
                )
            if key_of(after_fen) in self.left:
                value = min(value, 0)  # Going back and forth gets nowhere.
            values[move] = value

        ordinary = statistics.median(values.values())
        best = None
        for move, value in values.items():
            if value > ordinary + MATTERS and overlooks(board, move, moves[-1] if moves else None, 0.6):
                value = ordinary
            value += random.gauss(0, noise) + noise * self.likes(board, move, white)
            if len(moves) < 24:
                value += 25 * develops(board, move)
            if best is None or value > best[0]:
                best = value, move
        self.luck = seen
        self.left.add(key_of(answers[legal.index(best[1])][0]))
        return best[1]

    @staticmethod
    def likes(board, move, white):
        """How tempting a move looks, whatever it is worth"""
        there = after(board, move)
        king = next(at for at, piece in board.items() if piece == ("k" if white else "K"))
        away = [max(abs(ord(at[0]) - ord(king[0])), abs(int(at[1]) - int(king[1]))) for at in (move[:2], move[2:4])]
        return 0.5 * (move[2:4] in board) + 0.5 * king_attacked(there, not white) + 0.1 * (away[0] - away[1])


def develops(board, move):
    """How well a move fits what everyone is taught about the opening"""
    start, end = move[:2], move[2:4]
    piece = board[start]
    kind, home = piece.lower(), start[1] == ("1" if piece.isupper() else "8")
    if kind == "k":
        return 2 if abs(ord(start[0]) - ord(end[0])) == 2 else -2
    if kind == "p":
        return 1 if end in ("d4", "e4", "d5", "e5") else 0 if start[0] in "cde" else -1
    if kind in "nb":
        return (1 if end[0] not in "ah" else 0) if home else -0.5
    return -1


def key_of(fen):
    return " ".join(fen.split()[:4])
