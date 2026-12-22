"""Play against the engine in a browser, on this computer only.

    cargo build --release && python3 tools/play.py

This needs nothing but Python. To play the proved build instead, start Docker and:

    ENGINE=docker/run.sh python3 tools/play.py

The engine decides which moves are legal. This only shows them, and works out
what the engine doesn't say: check, how the game ended, and how to write a move.
"""

import json
import os
import pathlib
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENGINE = os.environ.get("ENGINE", "target/release/engine")
PORT = int(os.environ.get("PORT", "8064"))
LEVELS = {"easy": "depth 1", "medium": "depth 4", "hard": "movetime 1000", "hardest": "movetime 5000"}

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


def write_san(fen, legal, move, after, legal_after):
    """The move as people write it, such as Nbd7 or exd8=Q#."""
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


class Engine:
    def __init__(self):
        self.process = subprocess.Popen(
            ENGINE.split(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, cwd=ROOT
        )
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
        info = [line for line in lines if line.startswith("info depth")]
        return lines[-1].split()[1], info[-1] if info else ""

    @staticmethod
    def position(moves):
        return "position startpos" + (" moves " + " ".join(moves) if moves else "")


class Game:
    def __init__(self, engine):
        self.engine = engine
        self.new("white")

    def new(self, side):
        self.engine.ask("ucinewgame\nisready", "readyok")
        self.side = "b" if side == "black" else "w"
        self.moves, self.sans, self.info = [], [], ""
        self.seen = [self.engine.look([])]  # Each position so far, and its legal moves.

    def turn(self):
        return self.seen[-1][0].split()[1]

    def play(self, move):
        fen, legal = self.seen[-1]
        if move not in legal or self.result():
            raise ValueError(f"{move} can't be played")
        after, legal_after = self.engine.look(self.moves + [move])
        self.moves.append(move)
        self.seen.append((after, legal_after))
        self.sans.append(write_san(fen, legal, move, after, legal_after))

    def person_moves(self, move):
        if self.turn() != self.side:
            raise ValueError("it isn't your turn")
        self.play(move)

    def engine_moves(self, level):
        if self.turn() == self.side or self.result():
            raise ValueError("it isn't the engine's turn")
        move, info = self.engine.choose(self.moves, LEVELS[level])
        self.play(move)
        self.info = info

    def undo(self):
        """Takes back your last move, and the engine's answer to it."""
        mine = [n for n in range(len(self.moves)) if self.seen[n][0].split()[1] == self.side]
        if mine:
            del self.moves[mine[-1] :], self.sans[mine[-1] :], self.seen[mine[-1] + 1 :]
            self.info = ""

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
        fen, legal = self.seen[-1]
        result = self.result()
        return {
            "engine": self.engine.name,
            "side": self.side,
            "turn": self.turn(),
            "board": read_board(fen),
            "legal": [] if result else legal,
            "check": in_check(fen),
            "result": result,
            "last": self.moves[-1] if self.moves else None,
            "sans": self.sans,
            "info": self.info,
        }


def make_handler(game):
    lock = threading.Lock()
    actions = {
        "/state": lambda body: None,
        "/new": lambda body: game.new(body["side"]),
        "/move": lambda body: game.person_moves(body["move"]),
        "/go": lambda body: game.engine_moves(body["level"]),
        "/undo": lambda body: game.undo(),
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
            if self.path != "/":
                return self.reply(404, "text/plain", b"Not found")
            page = pathlib.Path(__file__).with_name("play.html").read_bytes()
            self.reply(200, "text/html; charset=utf-8", page)

        def do_POST(self):
            code = 200
            try:
                # Another site can't send this type without asking, so it can't play.
                if self.headers.get("Content-Type") != "application/json":
                    raise ValueError("expected JSON")
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                with lock:
                    actions[self.path](body)
                    answer = game.state()
            except (ValueError, KeyError, TypeError) as error:
                code, answer = 400, {"error": str(error)}
            except OSError as error:
                code, answer = 500, {"error": f"{error}. Start tools/play.py again."}
            self.reply(code, "application/json", json.dumps(answer).encode())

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
