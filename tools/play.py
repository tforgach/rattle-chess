"""Play against the engine in a browser, on this computer only.

    cargo build --release && python3 tools/play.py

This needs nothing but Python. To play the proved build instead, start Docker and:

    ENGINE=docker/run.sh python3 tools/play.py

The engine decides which moves are legal. This only shows them, and works out
what the engine doesn't say: check, how the game ended, and how to write a move.

A review asks the engine about every position of the game, so it is only as good
a judge as the engine is. It counts accuracy for each move as Lichess does:
https://lichess.org/page/accuracy

To practise an opening, both sides play its moves from tools/openings.json. Any other
move of yours is put back, so you can try again. After the line ends, the game goes on
as usual. tools/coach.py adds a coach, if you turn it on.
"""

import json
import math
import os
import pathlib
import random
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from coach import Coach, CoachError

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENGINE = os.environ.get("ENGINE", "target/release/engine")
OPENINGS = json.loads(pathlib.Path(__file__).with_name("openings.json").read_text("utf-8"))
WEB = pathlib.Path(__file__).with_name("web")
PAGES = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/pieces.js": ("pieces.js", "text/javascript"),
}
PORT = int(os.environ.get("PORT", "8064"))
# How to play at about each Elo rating. The weaker levels look one move ahead and
# misjudge each move by a random amount, this many hundredths of a pawn on average
# (as a standard deviation). The others search this many positions. The ratings from
# 1000 up were measured in games against Stockfish 19 at its UCI_Elo levels, and
# are good to about 100 points. Those below are extrapolated.
NOISE = {"400": 700, "600": 340, "800": 200, "1000": 120, "1200": 48, "1400": 10}
LIMITS = {
    "1600": "nodes 5500",
    "1800": "nodes 17000",
    "2000": "nodes 55000",
    "2200": "nodes 130000",
    "2400": "nodes 350000",
    "full": "movetime 5000",
}
REVIEW = "movetime 500"  # For each position
MOST = 1000  # Scores in a review stop at ten pawns, and a mate counts as that.
# How many percentage points of winning chances a move has to lose to be called this
LABELS = [(15, "blunder"), (10, "mistake"), (5, "inaccuracy")]

KNIGHT = [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)]
STRAIGHT = [(0, 1), (1, 0), (0, -1), (-1, 0)]
DIAGONAL = [(1, 1), (1, -1), (-1, -1), (-1, 1)]


def read_board(fen):
    """The pieces by square, such as {"e1": "K"}."""
    board = {}
    for row, text in enumerate(fen.split()[0].split("/")):
        file = 0
        for char in text:
            if char.isdigit():
                file += int(char)
            else:
                board["abcdefgh"[file] + str(8 - row)] = char
                file += 1
    return board


def in_check(fen):
    board, white = read_board(fen), fen.split()[1] == "w"
    king = next(at for at, piece in board.items() if piece == ("K" if white else "k"))
    file, rank = ord(king[0]), int(king[1])

    def hits(steps, kinds, far):
        for right, up in steps:
            for distance in range(1, 8 if far else 2):
                piece = board.get(chr(file + right * distance) + str(rank + up * distance))
                if piece:
                    if piece.islower() == white and piece.lower() in kinds:
                        return True
                    break
        return False

    ahead = 1 if white else -1
    return (
        hits(KNIGHT, "n", False)
        or hits(STRAIGHT, "rq", True)
        or hits(DIAGONAL, "bq", True)
        or hits(STRAIGHT + DIAGONAL, "k", False)
        or hits([(-1, ahead), (1, ahead)], "p", False)
    )


def name_move(fen, legal, move):
    """The move as people write it, such as Nbd7 or exd8=Q, but without + or #."""
    board = read_board(fen)
    start, end, promotion = move[:2], move[2:4], move[4:]
    kind = board[start].upper()
    if kind == "K" and abs(ord(start[0]) - ord(end[0])) == 2:
        text = "O-O" if end[0] == "g" else "O-O-O"
    elif kind == "P":
        text = (start[0] + "x" if start[0] != end[0] else "") + end
        text += "=" + promotion.upper() if promotion else ""
    else:
        others = [m[:2] for m in legal if m[2:4] == end and m[:2] != start and board[m[:2]] == board[start]]
        which = ""
        if others:
            if all(other[0] != start[0] for other in others):
                which = start[0]
            elif all(other[1] != start[1] for other in others):
                which = start[1]
            else:
                which = start
        text = kind + which + ("x" if end in board else "") + end
    return text


def write_san(fen, legal, move, after, legal_after):
    text = name_move(fen, legal, move)
    if in_check(after):
        text += "+" if legal_after else "#"
    return text


def repetition_key(fen, legal):
    """Two positions are the same if this is: en passant counts only if it can be played."""
    pieces, turn, rights, jumped = fen.split()[:4]
    board = read_board(fen)
    if not any(m[2:4] == jumped and board[m[:2]] in "Pp" for m in legal):
        jumped = "-"
    return pieces, turn, rights, jumped


def is_dead(fen):
    """Too few pieces are left for any mate."""
    board = read_board(fen)
    rest = [(at, piece.lower()) for at, piece in board.items() if piece not in "Kk"]
    if len(rest) <= 1:
        return all(kind in "bn" for _, kind in rest)
    shades = {(ord(at[0]) + int(at[1])) % 2 for at, _ in rest}
    return all(kind == "b" for _, kind in rest) and len(shades) == 1


def chances(score):
    """White's winning chances, from 0 to 100, for a score in hundredths of a pawn."""
    return 100 / (1 + math.exp(-0.00368208 * score))


def move_accuracy(lost):
    return min(100, max(0, 103.1668 * math.exp(-0.04354 * lost) - 3.1669))


def game_accuracy(moves):
    """Halfway between the mean and the harmonic mean, which a few bad moves pull down."""
    if not moves:
        return None
    harmonic = len(moves) / sum(1 / max(one, 1) for one in moves)
    return round((sum(moves) / len(moves) + harmonic) / 2, 1)


class Engine:
    def __init__(self):
        self.process = subprocess.Popen(
            ENGINE.split(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, cwd=ROOT
        )
        self.trace = []  # What it said during its last search, line by line
        self.name = self.ask("uci", "uciok")[0].removeprefix("id name ")

    def ask(self, command, last):
        """Sends a command, and returns the lines up to the one that starts with `last`."""
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()
        lines = []
        while not lines or not lines[-1].startswith(last):
            line = self.process.stdout.readline()
            if not line:
                raise OSError("the engine stopped")
            lines.append(line.strip())
        return lines

    def look(self, moves):
        """The position after these moves, and its legal moves."""
        fen, legal = self.ask(f"{self.position(moves)}\nd", "legal")[-2:]
        return fen.removeprefix("fen "), legal.split()[1:]

    def choose(self, moves, limit):
        """Its move, and the last thing it said about its search."""
        lines = self.ask(f"{self.position(moves)}\ngo {limit}", "bestmove")
        self.trace = info = [line for line in lines if line.startswith("info depth")]
        return lines[-1].split()[1], info[-1] if info else ""

    def choose_at(self, level, moves, legal):
        """Its move at a level, and what it said about its search, if that means anything."""
        if level in LIMITS:
            return self.choose(moves, LIMITS[level])
        return max(legal, key=lambda move: self.judge(moves + [move]) + random.gauss(0, NOISE[level])), ""

    def judge(self, moves):
        """How good the position after these moves is for whoever made the last one."""
        _, info = self.choose(moves, "depth 1")
        if not info:  # The game is over.
            return 3000 if in_check(self.look(moves)[0]) else 0
        words = info.split()
        kind, value = words[words.index("score") + 1 :][:2]
        return -int(value) if kind == "cp" else 2000 if int(value) < 0 else -2000

    @staticmethod
    def position(moves):
        return "position startpos" + (" moves " + " ".join(moves) if moves else "")


class Game:
    def __init__(self, engine):
        self.engine = engine
        self.practised = set()  # The openings' lines played to the end since the start
        self.new("white")

    def new(self, side, opening="", line=""):
        self.engine.ask("ucinewgame\nisready", "readyok")
        if side == "random":
            side = random.choice(["white", "black"])
        self.side = "b" if side == "black" else "w"
        self.moves, self.sans, self.info = [], [], ""
        self.trace, self.how = [], ""  # The engine's last search, and how it chose its move
        self.seen = [self.engine.look([])]  # Each position so far, and its legal moves.
        self.scores = {}  # What the engine thinks of each position that it was asked about
        self.reviewing = False
        self.hint = None
        self.opening = next(one for one in OPENINGS if one["name"] == opening) if opening else None
        self.line = line
        self.read_book(line)
        self.wrong, self.tries, self.misses = None, 0, 0  # Moves that weren't in the book

    def again(self):
        """Starts the same line of the opening over."""
        if not self.opening:
            raise ValueError("no opening is being practised")
        aim = self.lesson()["finished"] or self.aim
        self.new("black" if self.side == "b" else "white", self.opening["name"], self.line)
        self.aim = aim

    def read_book(self, only):
        """For each position in the opening's lines, or in only one of them, the lines that go
        on with each move. It goes by position, so another order of moves is fine too."""
        self.book, self.ends = {}, {}
        lines = {name: line for name, line in (self.opening["lines"] if self.opening else {}).items() if only in ("", name)}
        for name, line in lines.items():
            moves, seen = [], self.seen[0]
            for san in line.split():
                move = next(m for m in seen[1] if name_move(*seen, m) == san.rstrip("+#"))
                self.book.setdefault(repetition_key(*seen), {}).setdefault(move, []).append(name)
                moves.append(move)
                seen = self.engine.look(moves)
            self.book.setdefault(repetition_key(*seen), {})
            self.ends[repetition_key(*seen)] = name
        # The opponent heads for a line that you haven't practised yet, if there is one.
        fresh = [name for name in lines if (self.opening["name"], name) not in self.practised]
        self.aim = random.choice(fresh or list(lines)) if lines else None

    def book_moves(self, at):
        """The book's moves after this many moves: none at the end of a line, and None outside the book."""
        return self.book.get(repetition_key(*self.seen[at]))

    def lesson(self):
        """How the practice of an opening is going, with the moves to play next"""
        if not self.opening:
            return None
        at = max(n for n in range(len(self.seen)) if self.book_moves(n) is not None)
        moves, name = self.book_moves(at), self.opening["name"]
        return {
            "name": name,
            "idea": self.opening["idea"],
            "state": "finished" if not moves else "book" if at == len(self.moves) else "left",
            "next": [{"move": move, "san": self.name_moves(at, [move]), "why": self.explain(at, move), "lines": lines}
                     for move, lines in moves.items()],
            "wrong": self.wrong,
            "tries": self.tries,
            "misses": self.misses,
            "finished": self.ends.get(repetition_key(*self.seen[at])),
            "practised": sum(one == name for one, _ in self.practised),
            "total": len(self.opening["lines"]),
        }

    def explain(self, at, move):
        """Why the opening's own side plays this move. It doesn't name the move, so it can be a clue."""
        notes, san = self.opening["notes"], self.engine_san(at, move)
        number = f"{at // 2 + 1}{'...' if at % 2 else '.'} {san}"
        ours = (at % 2 == 0) == (self.opening["side"] == "white")
        return (notes.get(number) or notes.get(san, "")) if ours else ""

    def engine_san(self, at, move):
        return write_san(*self.seen[at], move, *self.engine.look(self.moves[:at] + [move]))

    def name_moves(self, at, moves):
        return ", ".join(name_move(*self.seen[at], move) for move in moves)

    def board(self, at):
        return read_board(self.seen[at][0])

    def checked(self, at):
        return in_check(self.seen[at][0])

    def turn(self):
        return self.seen[-1][0].split()[1]

    def play(self, move):
        fen, legal = self.seen[-1]
        if move not in legal or self.result():
            raise ValueError(f"{move} can't be played")
        after, legal_after = self.engine.look(self.moves + [move])
        self.reviewing, self.hint = False, None
        self.wrong, self.tries = None, 0
        self.moves.append(move)
        self.seen.append((after, legal_after))
        self.sans.append(write_san(fen, legal, move, after, legal_after))
        end = self.ends.get(repetition_key(after, legal_after))
        if end:
            self.practised.add((self.opening["name"], end))

    def person_moves(self, move):
        if self.turn() != self.side:
            raise ValueError("it isn't your turn")
        fen, legal = self.seen[-1]
        book = self.book_moves(-1)
        if book and move in legal and move not in book:
            self.wrong, self.hint = name_move(fen, legal, move), None
            self.tries += 1
            self.misses += 1
            return
        self.play(move)

    def engine_moves(self, level):
        if self.turn() == self.side or self.result():
            raise ValueError("it isn't the engine's turn")
        book = self.book_moves(-1)
        if book:
            aimed = [move for move, names in book.items() if self.aim in names]
            move, info = random.choice(aimed or list(book)), ""
            self.trace, how = [], "from the opening book"
        else:
            move, info = self.engine.choose_at(level, self.moves, self.seen[-1][1])
            self.trace = self.engine.trace if info else []
            how = f"go {LIMITS[level]}" if level in LIMITS else f"1 ply, noise σ = {NOISE[level]} cp"
        self.play(move)
        self.info, self.how = info, how

    def undo(self):
        """Takes back your last move, and the engine's answer to it."""
        mine = [n for n in range(len(self.moves)) if self.seen[n][0].split()[1] == self.side]
        if mine:
            del self.moves[mine[-1] :], self.sans[mine[-1] :], self.seen[mine[-1] + 1 :]
            self.scores = {at: score for at, score in self.scores.items() if at <= mine[-1]}
            self.info, self.hint = "", None
            self.trace, self.how = [], ""
            self.wrong, self.tries = None, 0

    def find_hint(self):
        """A book move if there is one, or else the engine's choice"""
        if self.turn() != self.side or self.result():
            raise ValueError("it isn't your turn")
        self.hint = next(iter(self.book_moves(-1) or {}), None) or self.score(len(self.moves))["best"]

    def score(self, at):
        """What the engine thinks after this many moves, from White's side"""
        if at not in self.scores:
            self.scores[at] = self.find_score(at)
        return self.scores[at]

    def find_score(self, at):
        fen, legal = self.seen[at]
        sign = 1 if fen.split()[1] == "w" else -1
        if at == len(self.moves) and self.result():
            mated = not legal and in_check(fen)
            return {"score": -sign * MOST if mated else 0, "text": "#" if mated else "0.00", "best": None, "line": []}
        best, info = self.engine.choose(self.moves[:at], REVIEW)
        words = info.split()
        kind, value = words[words.index("score") + 1 :][:2]
        value = int(value) * sign
        if kind == "mate":
            score, text = MOST if value > 0 else -MOST, f"#{value}"
        else:
            score, text = max(-MOST, min(MOST, value)), f"{value / 100:+.2f}"
        line, moves, seen = [], self.moves[:at], self.seen[at]
        expected = words[words.index("pv") + 1 :]
        for move in (expected if expected[:1] == [best] else [best])[:6]:
            moves = moves + [move]
            after = self.engine.look(moves)
            line.append(write_san(*seen, move, *after))
            seen = after
        return {"score": score, "text": text, "best": best, "san": line[0], "line": line}

    def judge(self, at):
        """How many percentage points of winning chances a move lost, and what to call it"""
        before, after = self.score(at), self.score(at + 1)
        if self.moves[at] == before["best"]:
            return 0, "best"  # Any difference is only from looking deeper.
        lost = (chances(before["score"]) - chances(after["score"])) * (1 if at % 2 == 0 else -1)
        return lost, next((name for least, name in LABELS if lost >= least), None)

    def verdict(self, at):
        return self.judge(at)[1]

    def review_next(self):
        """Scores the next position that has no score yet."""
        self.reviewing = True
        at = next((n for n in range(len(self.seen)) if n not in self.scores), None)
        if at is not None:
            self.score(at)

    def review(self):
        """What the scores say about each move, once every position has one."""
        report = {"done": len(self.scores), "total": len(self.seen), "finished": False}
        if not self.reviewing or not self.moves or report["done"] < report["total"]:
            return report
        moves, accuracy = [], {"w": [], "b": []}
        for at in range(len(self.moves)):
            lost, label = self.judge(at)
            accuracy["w" if at % 2 == 0 else "b"].append(move_accuracy(lost))
            moves.append({"label": label, "best": self.scores[at]["best"], "san": self.scores[at]["san"]})
        scores = [self.scores[at] for at in range(len(self.seen))]
        return report | {
            "finished": True,
            "moves": moves,
            "texts": [score["text"] for score in scores],
            "chances": [round(chances(score["score"]), 1) for score in scores],
            "accuracy": {turn: game_accuracy(of) for turn, of in accuracy.items()},
        }

    def result(self):
        fen, legal = self.seen[-1]
        if not legal:
            if not in_check(fen):
                return "Draw by stalemate"
            return "Checkmate: " + ("Black" if self.turn() == "w" else "White") + " wins"
        if is_dead(fen):
            return "Draw: too few pieces to mate"
        if int(fen.split()[4]) >= 100:
            return "Draw by the fifty-move rule"
        keys = [repetition_key(*seen) for seen in self.seen]
        if keys.count(keys[-1]) >= 3:
            return "Draw by repetition"
        return None

    def state(self):
        legal = self.seen[-1][1]
        result = self.result()
        names = {} if result else {move: name_move(*self.seen[-1], move) for move in legal}
        return {
            "engine": self.engine.name,
            "side": self.side,
            "turn": self.turn(),
            "boards": [read_board(seen[0]) for seen in self.seen],
            "checks": [in_check(seen[0]) for seen in self.seen],
            "fens": [seen[0] for seen in self.seen],
            "legal": names,
            "result": result,
            "moves": self.moves,
            "sans": self.sans,
            "info": self.info,
            "trace": self.trace,
            "how": self.how,
            "review": self.review(),
            "lesson": self.lesson(),
            "hint": self.hint,
        }


def make_handler(game):
    lock = threading.Lock()
    coach = Coach()

    def new(body):
        game.new(body["side"], body.get("opening", ""), body.get("line", ""))
        coach.forget()

    def again(body):
        game.again()
        coach.forget()

    actions = {
        "/state": lambda body: None,
        "/new": new,
        "/again": again,
        "/move": lambda body: game.person_moves(body["move"]),
        "/go": lambda body: game.engine_moves(body["level"]),
        "/undo": lambda body: game.undo(),
        "/hint": lambda body: game.find_hint(),
        "/review": lambda body: game.review_next(),
    }

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, kind, data):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/openings":
                return self.reply(200, "application/json", json.dumps(OPENINGS).encode())
            if self.path not in PAGES:
                return self.reply(404, "text/plain", b"Not found")
            name, kind = PAGES[self.path]
            self.reply(200, f"{kind}; charset=utf-8", (WEB / name).read_bytes())

        def do_POST(self):
            code = 200
            try:
                # Another site can't send this type without asking, so it can't play.
                if self.headers.get("Content-Type") != "application/json":
                    raise ValueError("expected JSON")
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                if self.path == "/coach":
                    with lock:
                        prompt = coach.prepare(game, body)
                    if not prompt:
                        return self.reply(204, "text/plain", b"")
                    return self.stream(coach.answer(*prompt))
                with lock:
                    actions[self.path](body)
                    answer = game.state()
            except CoachError as error:
                code, answer = 500, {"error": str(error)}
            except (ValueError, KeyError, TypeError, StopIteration) as error:
                code, answer = 400, {"error": str(error)}
            except OSError as error:
                code, answer = 500, {"error": f"{error}. Start tools/play.py again."}
            self.reply(code, "application/json", json.dumps(answer).encode())

        def stream(self, pieces):
            """Sends an answer as it comes. If it fails at the start, the caller hears of it."""
            first = next(pieces, "")
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(first.encode())
                for piece in pieces:
                    self.wfile.write(piece.encode())
            except CoachError as error:
                self.wfile.write(f"\n\n{error}".encode())
            except OSError:
                pass  # The page stopped listening.
            finally:
                pieces.close()

        def log_message(self, *_):
            pass

    return Handler


def main():
    try:
        engine = Engine()
    except OSError as error:
        sys.exit(f"Can't run {ENGINE}: {error}\nBuild it with `cargo build --release`, or start Docker for docker/run.sh.")
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(Game(engine)))
    except OSError as error:
        engine.process.stdin.close()
        sys.exit(f"Can't use port {PORT}: {error}\nChoose another with PORT=8065.")
    url = f"http://127.0.0.1:{PORT}"
    print(f"Playing {engine.name} at {url}. Press Ctrl-C to stop.", flush=True)
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        engine.process.stdin.close()


if __name__ == "__main__":
    main()
