"""A chess coach for tools/play.py: Claude, through the `claude` command.

It uses that command's own sign-in, so it counts towards a Claude plan and needs no
API key. Each time, Claude gets the position, the opening's book and what the engine
thinks, since it would otherwise have to work out tactics by itself. What it says is
only advice: it can't play a move. Unless asked, it speaks only after a mistake. The game and your questions are sent to Anthropic.

COACH_MODEL chooses another model, such as COACH_MODEL=sonnet.
"""

import json
import os
import subprocess
import tempfile
import threading

MODEL = os.environ.get("COACH_MODEL", "opus")
PATIENCE = 90  # Seconds

SYSTEM = """You are a friendly chess coach. You sit beside a learner while they play a \
practice game against a computer opponent, and you talk to them, the learner, as "you".

Each message gives you facts about the game, then what to do. The facts come from a chess \
engine and an opening book, and are right. Base every claim about the position on them. \
Never name a move that isn't in the facts, and don't claim that a piece attacks, defends \
or pins something unless the piece list shows it. If the facts don't settle a question, \
say so.

Teach the ideas behind moves: the centre, development, king safety, pawn structure, plans, \
and what the opening is for. Unless they ask for the best move, or it is a book move of the opening they are \
learning, give them a hint about what to look for instead of the move itself.

Be brief, like a coach murmuring beside the board: the learner reads this between moves. \
Make the one point that matters most and stop. Keep to the word limit you are given. Don't \
greet, praise routine moves, repeat what was said before, or recite the evaluation. Write \
plain text with no Markdown, headings or lists, and moves in standard notation, such as Nf3."""

TASKS = {
    "mistake": "The learner's last move was a mistake. Say what is wrong with it, and hint at what they should have "
    "looked for. At most 25 words.",
    "review": "The learner has had the game reviewed. Give the two most useful lessons, one sentence each, with the "
    "moves where they show. At most 50 words.",
    "question": "Answer the learner's question directly. At most 50 words, unless they ask for detail.",
}


class CoachError(Exception):
    pass


def number_moves(sans, start=0):
    """Such as 1. e4 e5 2. Nf3, or 2... Nc6 if it starts with Black."""
    words = []
    for at, san in enumerate(sans, start):
        if at % 2 == 0:
            words.append(f"{at // 2 + 1}.")
        elif at == start:
            words.append(f"{at // 2 + 1}...")
        words.append(san)
    return " ".join(words)


def describe(game, at):
    """The facts about the game after its first `at` moves."""
    fen, legal = game.seen[at]
    turn, names = fen.split()[1], {"w": "White", "b": "Black"}
    facts = [f"The learner plays {names[game.side]}."]

    if game.opening:
        facts.append(f"They are learning the {game.opening['name']}. Its idea: {game.opening['idea']}")
        facts.append("The book's lines:")
        facts += [f"- {name}: {number_moves(line.split())}" for name, line in game.opening["lines"].items()]
    facts.append(f"Moves so far: {number_moves(game.sans[:at]) or 'none'}")

    # The learner's last move, unless the book already vouches for it
    last = last_move(game, at)
    if last >= 0:
        move = number_moves([game.sans[last]], last)
        book = game.book_moves(last)
        if game.moves[last] in (book or {}):
            facts.append(f"The learner's last move, {move}, is a book move.")
        else:
            if book:
                facts.append(f"The learner's last move, {move}, left the book. The book has {game.name_moves(last, book)}.")
            verdict = game.verdict(last)
            said = {"best": "the engine's own choice", None: "a reasonable move"}.get(verdict, f"a move the engine calls: {verdict}")
            facts.append(f"The learner's last move, {move}, was {said}.")
            if verdict != "best":
                facts.append(f"The engine preferred {number_moves(game.score(last)['line'], last)}")

    pieces = {"w": [], "b": []}
    for square, piece in sorted(game.board(at).items(), key=lambda item: "KQRBNP".index(item[1].upper())):
        pieces["w" if piece.isupper() else "b"].append(("" if piece in "Pp" else piece.upper()) + square)
    facts += [f"{names[color]}'s pieces: {', '.join(pieces[color])}" for color in "wb"]

    result = game.result() if at == len(game.moves) else None
    if result:
        facts.append(f"The game is over. {result}.")
    else:
        facts.append(f"{names[turn]} is to move{', and is in check' if game.checked(at) else ''}.")
        facts.append(f"Legal moves: {game.name_moves(at, legal)}")
        if game.book_moves(at):
            facts.append(f"Book moves here: {game.name_moves(at, game.book_moves(at))}")
        score = game.score(at)
        facts.append(f"The engine's evaluation, in pawns from White's side (# is a mate in that many): {score['text']}")
        facts.append(f"The engine expects: {number_moves(score['line'], at)}")

    report = game.review()
    if report["finished"]:
        you, engine = (report["accuracy"][color] for color in (game.side, "b" if game.side == "w" else "w"))
        facts.append(f"The review gave the learner {you}% accuracy, and the opponent {engine}%.")
        for n, judged in enumerate(report["moves"]):
            if judged["label"] not in ("best", None):
                who = "learner" if (n % 2 == 0) == (game.side == "w") else "opponent"
                facts.append(f"- {number_moves([game.sans[n]], n)} by the {who}: {judged['label']}. Better was {judged['san']}.")
    return "\n".join(facts)


def last_move(game, at):
    """The number of the learner's last move before this position. It is below 0 if there is none."""
    return at - 1 if game.seen[at][0].split()[1] != game.side else at - 2


def is_mistake(game, at):
    """Whether the learner's last move is worth interrupting them for"""
    last = last_move(game, at)
    return last >= 0 and game.moves[last] not in (game.book_moves(last) or {}) and game.verdict(last) in ("mistake", "blunder")


class Coach:
    def __init__(self):
        self.talk = []  # What was asked and answered in this game
        self.process = None
        self.lock = threading.Lock()

    def forget(self):
        self.talk = []

    def prepare(self, game, body):
        """The whole message to Claude, which remembers nothing by itself, or None if there is no mistake to tell of."""
        kind = body["kind"]
        task = TASKS[kind]
        if kind == "question":
            question = str(body["question"]).strip()[:2000]
            if not question:
                raise ValueError("ask something first")
            task += f"\n\nThe question: {question}"
        at = max(0, min(len(game.moves), int(body["at"])))
        if kind == "mistake" and not is_mistake(game, at):
            return None
        parts = [f"<facts>\n{describe(game, at)}\n</facts>"]
        if self.talk:
            said = "\n".join(f"{asked}\nYou: {answer}" for asked, answer in self.talk[-8:])
            parts.append(f"<earlier>\nWhat was said before, about earlier positions:\n{said}\n</earlier>")
        parts.append(task)
        asked = f"Learner: {question}" if kind == "question" else f"(After {at} half-moves)"
        return "\n\n".join(parts), asked, self.talk

    def answer(self, prompt, asked, talk):
        """Yields the answer in pieces. A newer question stops an older answer."""
        # Without these, the command uses its own sign-in, which is what a plan needs.
        env = {name: value for name, value in os.environ.items()
               if name not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDECODE")}
        # No tools, settings, plugins, memory or saved session: only this conversation.
        command = ["claude", "-p", "--model", MODEL, "--effort", "low", "--safe-mode", "--tools", "",
                   "--strict-mcp-config", "--no-session-persistence", "--system-prompt", SYSTEM,
                   "--output-format", "stream-json", "--include-partial-messages", "--verbose"]
        with self.lock:
            if self.process:
                self.process.kill()
            try:
                process = self.process = subprocess.Popen(
                    command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    text=True, env=env, cwd=tempfile.gettempdir())
            except FileNotFoundError:
                raise CoachError("The coach needs Claude Code. Install it from claude.com/claude-code, "
                                 "run `claude` once to sign in, and try again.") from None
        late = threading.Event()
        timer = threading.Timer(PATIENCE, lambda: (late.set(), process.kill()))
        timer.start()
        text, result = "", None
        try:
            try:
                process.stdin.write(prompt)
                process.stdin.close()
            except BrokenPipeError:
                pass  # It stopped early, and says why below.
            for line in process.stdout:
                event = json.loads(line)
                if event["type"] == "stream_event":
                    delta = event["event"].get("delta", {})
                    if delta.get("type") == "text_delta":
                        text += delta["text"]
                        yield delta["text"]
                elif event["type"] == "result":
                    result = event
            if late.is_set():
                raise CoachError("The coach took too long to answer. Try again.")
            if result is None:
                if process.wait() < 0:
                    return  # A newer question stopped it.
                raise CoachError("The coach couldn't start. Run `claude` in a terminal to see why.")
            if result.get("is_error"):
                raise CoachError(f"The coach can't answer: {result.get('result') or result.get('subtype')}. "
                                 "If you aren't signed in, run `claude` in a terminal.")
            talk.append((asked, text))
        finally:
            timer.cancel()
            process.kill()
            process.stdout.close()
            process.wait()
