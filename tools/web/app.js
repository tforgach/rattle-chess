import { NAMES, drawPiece, isWhite } from "./pieces.js";

const $ = id => document.getElementById(id);
const LEVELS = ["400", "600", "800", "1000", "1200", "1400", "1600", "1800", "2000", "2200", "2400", "full"];
const MARKS = { blunder: "??", mistake: "?", inaccuracy: "?!" };
const calm = matchMedia("(prefers-reduced-motion: reduce)");

let game = null;       // The server's last answer
let openings = [];
let picked = null;     // The square of the piece about to move
let view = null;       // The position being looked at, or null for the current one
let setup = true;      // Choosing what to play, before Start Game
let busy = false, reviewing = false, problem = "";

const level = () => LEVELS[$("level").value];
const flipped = () => game.side === "b";
const canMove = () => game && !busy && !setup && view === null && !game.result && game.turn === game.side;
const isMine = at => game.boards.at(-1)[at] && isWhite(game.boards.at(-1)[at]) === (game.side === "w");
const number = ply => Math.ceil(ply / 2) + (ply % 2 ? "." : "…"); // Of the move that led to this position

function make(tag, text = "", name = "") {
  return Object.assign(document.createElement(tag), { textContent: text, className: name });
}

/** Rebuilds an element only if what it shows has changed, so that its animations don't restart. */
function refresh(element, key, build) {
  key = JSON.stringify(key);
  if (element.shows === key) return;
  element.shows = key;
  element.replaceChildren();
  build(element);
}

/** A move with its parts coloured like code */
function writeSan(san) {
  const span = make("span", "", "san");
  for (const [part] of san.matchAll(/[KQRBN]|O-O(-O)?|[x+#=]|[a-h1-8]+/g)) {
    span.append(make(/^[KQRBNO]/.test(part) ? "b" : /[x+#=]/.test(part) ? "em" : "u", part));
  }
  return span;
}

/* ---------- The board ---------- */

const cells = {};  // By square
let pieces = {};   // By square: { kind, element }
let held = null;   // The piece in your hand: { from, element }
let dropped = false;

for (let n = 0; n < 64; n++) {
  const at = "abcdefgh"[n % 8] + (8 - Math.floor(n / 8)), cell = cells[at] = make("button", "", "cell");
  cell.type = "button";
  cell.classList.toggle("light", (n + Math.floor(n / 8)) % 2 === 0);
  cell.onclick = () => { if (dropped) dropped = false; else choose(at); };
  cell.onpointerdown = event => grab(event, at);
}

/** Where a square is on the screen, in squares from the top left */
function spot(at) {
  const x = at.charCodeAt(0) - 97, y = 8 - at[1];
  return flipped() ? [7 - x, 7 - y] : [x, y];
}

const place = (element, [x, y]) => element.style.transform = `translate(${x * 100}%, ${y * 100}%)`;
const distance = (a, b) => Math.hypot(a.charCodeAt(0) - b.charCodeAt(0), a[1] - b[1]);

function drawBoard(shown) {
  const last = game.moves[shown - 1], board = game.boards[shown], king = shown % 2 ? "k" : "K";
  refresh($("cells"), flipped(), box => {
    const order = Object.keys(cells);
    for (const [n, at] of (flipped() ? order.reverse() : order).entries()) {
      cells[at].replaceChildren(...(n > 55 ? [make("i", at[0], "file")] : []), ...(n % 8 ? [] : [make("i", at[1], "rank")]));
      box.append(cells[at]);
    }
  });
  for (const [at, cell] of Object.entries(cells)) {
    const piece = board[at], target = picked && canMove() && Object.keys(game.legal).some(m => m.startsWith(picked + at));
    const set = (name, on) => cell.classList.toggle(name, Boolean(on));
    set("last", last && (last.startsWith(at) || last.slice(2, 4) === at));
    set("check", game.checks[shown] && piece === king);
    set("picked", picked === at);
    set("mine", piece && canMove() && isMine(at));
    set("target", target);
    if (target || !picked) set("taken", target && piece);
    cell.style.setProperty("--wait", target ? `${distance(picked, at) * 22}ms` : "0s");
    cell.ariaLabel = at + (piece ? ` ${isWhite(piece) ? "white" : "black"} ${NAMES[piece.toLowerCase()]}` : "");
  }
  movePieces(board, last);
  const mated = shown === game.moves.length && Boolean(game.result?.startsWith("Checkmate"));
  for (const { kind, element } of Object.values(pieces)) element.classList.toggle("fell", mated && kind === king);
}

/** Moves the pieces on the screen to where they are on this board. */
function movePieces(board, last) {
  const next = {}, spare = [], missing = [], first = !Object.keys(pieces).length;
  for (const [at, piece] of Object.entries(pieces)) {
    if (board[at] === piece.kind) next[at] = piece; else spare.push({ at, ...piece });
  }
  for (const [at, kind] of Object.entries(board)) if (!next[at]) missing.push({ at, kind });
  // The piece of the last move goes first, so that it isn't mistaken for another like it.
  missing.sort((a, b) => (b.at === last?.slice(2, 4)) - (a.at === last?.slice(2, 4)));
  for (const { at, kind } of missing) {
    const same = spare.filter(one => one.kind === kind);
    const from = same.find(one => last?.startsWith(one.at)) ?? same.sort((a, b) => distance(a.at, at) - distance(b.at, at))[0];
    if (from) {
      spare.splice(spare.indexOf(from), 1);
      from.element.classList.add("moving");
      setTimeout(() => from.element.classList.remove("moving"), 350);
      next[at] = { kind, element: from.element };
    } else {
      const element = drawPiece(kind), [x, y] = spot(at);
      $("pieces").append(element);
      place(element, [x, y]);
      if (!calm.matches) {
        element.firstChild.animate([{ opacity: 0, transform: first ? "translateY(-60%)" : "scale(.3)" }, { opacity: 1, transform: "none" }],
          { duration: first ? 420 : 220, delay: first ? (x + (y > 3 ? 7 - y : y) * 2) * 28 : 0, easing: "cubic-bezier(.2, .9, .25, 1)", fill: "backwards" });
      }
      next[at] = { kind, element };
    }
  }
  for (const { at, kind, element } of spare) {
    element.classList.add("gone");
    setTimeout(() => element.remove(), 220);
    if (next[at] && spare.length === 1) shatter(at, kind);
  }
  pieces = next;
  for (const [at, { element }] of Object.entries(pieces)) if (element !== held?.element) place(element, spot(at));
}

/** A captured piece breaks into pixels. */
function shatter(at, kind) {
  if (calm.matches) return;
  const [x, y] = spot(at);
  for (let n = 0; n < 14; n++) {
    const bit = make("div", "", "bit"), angle = Math.random() * 2 * Math.PI, far = 250 + Math.random() * 450;
    bit.style.cssText = `left:${(x + .45) * 12.5}%;top:${(y + .45) * 12.5}%;background:${isWhite(kind) ? "#f6f8fa" : "#161b23"}`;
    $("pieces").append(bit);
    bit.animate([{ transform: "none" }, { transform: `translate(${Math.cos(angle) * far}%, ${Math.sin(angle) * far}%) rotate(${far}deg) scale(0)` }],
      { duration: 380 + Math.random() * 260, delay: 90, easing: "cubic-bezier(.1, .7, .4, 1)", fill: "both" }).onfinish = () => bit.remove();
  }
}

function drawArrows(moves) {
  refresh($("arrows"), [moves, flipped()], box => {
    box.innerHTML = moves.map(move => {
      const [x1, y1] = spot(move.slice(0, 2)), [x2, y2] = spot(move.slice(2, 4));
      const length = Math.hypot(x2 - x1, y2 - y1) - .12, angle = Math.atan2(y2 - y1, x2 - x1) * 180 / Math.PI;
      return `<g transform="translate(${x1 + .5} ${y1 + .5}) rotate(${angle})"><path class="shaft" pathLength="1" d="M.3 0H${length}"/>
        <path class="tip" d="M${length - .24} -.24L${length} 0L${length - .24} .24"/></g>`;
    }).join("");
  });
}

/** Starts dragging a piece, once the pointer has moved a little. Until then it may be a click. */
function grab(event, from) {
  dropped = false;
  if (event.button || !canMove() || !isMine(from)) return;
  const { element } = pieces[from], start = [event.clientX, event.clientY];
  let over = null;
  const under = at => {
    if (over === at) return;
    cells[over]?.classList.remove("over");
    cells[over = at]?.classList.toggle("over", cells[at].classList.contains("target"));
  };
  const move = event => {
    if (!held) {
      if (Math.hypot(event.clientX - start[0], event.clientY - start[1]) < 5) return;
      held = { from, element };
      picked = from;
      element.classList.add("held");
      draw();
    }
    const box = $("frame").getBoundingClientRect(), size = box.width / 8;
    const x = (event.clientX - box.left) / size, y = (event.clientY - box.top) / size;
    place(element, [x - .5, y - .5]);
    under(Object.keys(cells).find(at => { const [a, b] = spot(at); return a === Math.floor(x) && b === Math.floor(y); }));
  };
  const drop = async event => {
    for (const [name, action] of [["pointermove", move], ["pointerup", drop], ["pointercancel", drop]]) removeEventListener(name, action);
    if (!held) return;
    const at = event.type === "pointerup" ? over : null;
    dropped = true;
    setTimeout(() => dropped = false); // The click that follows, if any, is part of this.
    under(null);
    element.classList.remove("held");
    if (at && Object.keys(game.legal).some(m => m.startsWith(from + at))) {
      place(element, spot(at));
      await choose(at);
    } else {
      picked = null;
    }
    held = null;
    draw();
  };
  addEventListener("pointermove", move);
  addEventListener("pointerup", drop);
  addEventListener("pointercancel", drop);
}

async function choose(at) {
  if (!canMove()) return;
  const moves = picked ? Object.keys(game.legal).filter(m => m.startsWith(picked + at)) : [];
  if (!moves.length) {
    picked = isMine(at) && picked !== at ? at : null;
    return draw();
  }
  const move = moves.length === 1 ? moves[0] : await promote(moves);
  picked = null;
  if (move) await playMove(move); else draw();
}

async function playMove(move) {
  const tries = game.lesson?.misses;
  await send("/move", { move }, () => {
    held = null;
    if (game.lesson && game.lesson.misses > tries && !calm.matches) {
      pieces[move.slice(0, 2)]?.element.firstChild.animate(
        [0, -9, 9, -6, 6, 0].map(x => ({ transform: `translateX(${x}%)` })), { duration: 380, delay: 120 });
    }
  });
}

function promote(moves) {
  return new Promise(done => {
    const box = $("promote"), finish = move => { box.hidden = true; box.onkeydown = null; done(move); };
    box.replaceChildren(...["q", "r", "b", "n"].map((kind, n) => {
      const button = make("button");
      button.ariaLabel = NAMES[kind];
      button.style.animationDelay = `${n * 40}ms`;
      button.append(drawPiece(game.side === "w" ? kind.toUpperCase() : kind));
      button.onclick = event => { event.stopPropagation(); finish(moves.find(m => m.endsWith(kind))); };
      return button;
    }));
    box.onclick = () => finish(null);
    box.onkeydown = event => { if (event.key === "Escape") finish(null); };
    box.hidden = false;
    box.firstChild.focus();
  });
}

/* ---------- Everything around it ---------- */

function draw() {
  if (!game) return;
  const shown = view ?? game.moves.length;
  drawBoard(shown);
  drawStatus();
  drawMoves(shown);
  drawReview(shown);
  const arrows = drawLesson();
  const review = game.review.finished && shown ? game.review.moves[shown - 1] : null;
  drawArrows(review && review.label !== "best" ? [review.best] : view === null ? arrows : []);
  drawSearch();
  drawGauge(shown);
  drawConfig();

  const proved = game.engine.includes("proved");
  $("build").textContent = proved ? "referee: proved" : "referee: cargo build, no proofs";
  $("build").classList.toggle("proved", proved);
  $("ply").textContent = `ply ${shown}/${game.moves.length}`;
  $("fen").textContent = game.fens[shown];
}

let spinning = null;

function drawStatus() {
  const thinking = !setup && !problem && !game.result && (reviewing || game.turn !== game.side);
  const text = problem || (reviewing && `reviewing ${game.review.done}/${game.review.total}`)
    || (setup && "set up your game")
    || (view !== null && "looking back, press → to return") || game.result
    || (thinking ? "engine is thinking" : game.checks.at(-1) ? "check, your move" : "your move");
  $("status").className = problem ? "failed" : game.result && !setup ? "over" : "";
  if ($("said").textContent !== text) {
    const said = make("span", text);
    said.id = "said";
    // Counting up isn't news, so it doesn't animate.
    if (text.startsWith("reviewing") && $("said").textContent.startsWith("reviewing")) said.style.animation = "none";
    $("said").replaceWith(said);
  }
  if (thinking && !spinning) {
    let frame = 0;
    const turn = () => $("spinner").textContent = calm.matches ? "…" : "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"[frame++ % 10];
    turn();
    spinning = setInterval(turn, 80);
  } else if (!thinking && spinning) {
    clearInterval(spinning);
    spinning = null;
    $("spinner").textContent = "";
  }
}

let written = 0; // How many moves the list already shows

function drawMoves(shown) {
  const box = $("moves"), labels = game.review.finished ? game.review.moves.map(move => move.label) : [];
  refresh(box, [game.sans, labels], () => {
    game.sans.forEach((san, n) => {
      if (n % 2 === 0) {
        const row = make("li");
        row.append(make("span", n / 2 + 1));
        box.append(row);
      }
      const button = make("button", "", n >= written ? "fresh" : "");
      button.append(writeSan(san));
      if (MARKS[labels[n]]) button.append(make("span", MARKS[labels[n]], "mark " + labels[n]));
      button.onclick = () => look(n + 1);
      box.lastChild.append(button);
    });
    written = game.sans.length;
  });
  box.querySelectorAll("button").forEach((button, n) => {
    if (button.classList.toggle("shown", n + 1 === shown)) {
      const row = button.parentElement;
      box.scrollTop = row.offsetTop - box.offsetTop - box.clientHeight / 2;
    }
  });
  $("count").textContent = game.sans.length || "";
}

/** Shows the position after this many moves. */
function look(n) {
  picked = null;
  view = n >= game.moves.length ? null : Math.max(0, n);
  draw();
}

/** The practice of an opening. Returns the arrows to draw. */
function drawLesson() {
  const lesson = game.lesson, box = $("lesson"), hint = game.hint ? [game.hint] : [];
  box.hidden = !lesson;
  if (!lesson) return hint;
  const clued = lesson.next.every(one => one.why), yours = game.turn === game.side;
  const show = $("mode").value === "show" || game.hint || lesson.tries > (clued ? 1 : 0);
  const asking = !setup && lesson.state === "book" && yours;
  refresh(box, [lesson, setup, yours, show, busy && lesson.state === "finished", $("line").value, game.moves.length > 1], () => {
    const add = (text, name = "") => { const p = make("p", text, name); box.append(p); return p; };
    const title = make("h2", lesson.name);
    title.append(make("span", `${lesson.practised}/${lesson.total} lines`));
    box.append(title);
    const buttons = make("div", "", "buttons");
    const offer = (text, action) => buttons.append(Object.assign(make("button", text), { type: "button", disabled: busy && lesson.state === "finished", onclick: action }));

    if (setup) {
      add(lesson.idea, "prose");
    } else if (lesson.state === "finished") {
      add("line complete", "move best");
      add(`${lesson.finished}, with ${lesson.misses || "no"} wrong ${lesson.misses === 1 ? "try" : "tries"}. Play on, or practise more.`, "prose");
      offer("Go again", () => send("/again"));
      if (lesson.total > 1 && !$("line").value) offer("Next line", start);
    } else if (!yours) {
      add("…", "move");
    } else {
      if (lesson.wrong) add(`${lesson.wrong} isn't the book move`, "miss");
      if (show) {
        for (const one of lesson.next) {
          add("", "move").append(writeSan(one.san));
          if (lesson.next.length > 1) add(one.lines.join(", "));
          if (one.why) add(one.why, "prose");
        }
      } else {
        add("your book move?", "move");
        if (lesson.tries) add("Clue: " + lesson.next.map(one => one.why).join(" Or: "), "prose");
      }
      if (game.moves.length > 1) offer("Start over", () => send("/again"));
    }
    const steps = make("div", "", "steps");
    for (let n = 0; n < lesson.total; n++) steps.append(make("i", "", n < lesson.practised ? "done" : ""));
    box.append(steps);
    if (buttons.childElementCount) box.append(buttons);
  });
  return asking && show ? lesson.next.map(one => one.move) : hint;
}

function drawReview(shown) {
  const review = game.review;
  $("review").hidden = !review.finished;
  if (!review.finished) return;
  const found = review.moves.map((move, n) => ({ ...move, n })).filter(move => MARKS[move.label]);
  $("problems").textContent = found.length ? `${found.length} problem${found.length === 1 ? "" : "s"}` : "no problems";
  refresh($("scores"), review.accuracy, box => {
    for (const turn of [game.side, game.side === "w" ? "b" : "w"]) {
      const cell = make("div"), value = review.accuracy[turn], strong = make("strong", value === null ? "–" : value.toFixed(1) + "%");
      cell.append(strong, make("span", turn === game.side ? "you" : "engine"));
      box.append(cell);
      if (value !== null) countUp(strong, value);
    }
  });
  const end = review.chances.length - 1;
  $("graph").setAttribute("viewBox", `0 0 ${end} 100`);
  $("graph").innerHTML = `<path class="area" d="M0 100 ${review.chances.map((c, n) => `L${n} ${100 - c}`).join(" ")} L${end} 100Z"/>
    <path class="half" d="M0 50H${end}"/><path class="now" d="M${shown} 0V100"/>`;
  refresh($("findings"), [review.moves, game.side], box => {
    for (const { n, label, san } of found) {
      const row = make("li"), button = make("button"), ours = (n % 2 === 0) === (game.side === "w");
      button.append(make("span", label, label), ` ${number(n + 1)} `, writeSan(game.sans[n]), make("small", `${ours ? "you" : "engine"}, ${review.texts[n + 1]}, prefer ${san}`));
      button.onclick = () => look(n + 1);
      button.ply = n + 1;
      row.append(button);
      box.append(row);
    }
  });
  for (const button of $("findings").querySelectorAll("button")) button.classList.toggle("shown", button.ply === shown);
}

function countUp(element, value) {
  if (calm.matches) return;
  const start = performance.now();
  const step = now => {
    const part = Math.min(1, (now - start) / 700);
    element.textContent = (value * (1 - (1 - part) ** 3)).toFixed(1) + "%";
    if (part < 1) requestAnimationFrame(step);
  };
  step(start);
}

/** One line of the engine's search. Its scores are from the side that searched, so this turns them to White's. */
function readInfo(info, white) {
  const [, depth, kind, score, nodes, time] = info.match(/depth (\d+) score (cp|mate) (-?\d+) nodes (\d+) .*?time (\d+)/);
  const value = white ? +score : -score;
  return { depth, value, kind, nodes: +nodes, time: +time, text: kind === "mate" ? `#${value}` : (value > 0 ? "+" : "") + (value / 100).toFixed(2) };
}

function drawSearch() {
  $("engine").hidden = !game.how || game.review.finished;
  $("how").textContent = game.how;
  refresh($("trace"), game.trace, box => {
    if (!game.trace.length) return;
    const row = (tag, ...parts) => { const line = make("tr"); line.append(...parts.map(part => make(tag, part))); box.append(line); return line; };
    row("th", "depth", "eval", "nodes", "ms");
    game.trace.map(info => readInfo(info, game.side === "b")).slice(-9).forEach(({ depth, text, nodes, time }, n) => {
      row("td", depth, text, nodes.toLocaleString("en"), time).style.animationDelay = `${n * 45}ms`;
    });
  });
}

/** White's winning chances, if anybody has worked them out for this position */
function drawGauge(shown) {
  let chances = null;
  if (game.review.finished) chances = game.review.chances[shown];
  else if (game.trace.length && view === null) {
    const { value, kind } = readInfo(game.trace.at(-1), game.side === "b");
    chances = kind === "mate" ? (value > 0 ? 100 : 0) : 100 / (1 + Math.exp(-0.00368208 * value));
  }
  $("gauge").classList.toggle("known", chances !== null);
  $("gauge").classList.toggle("flip", flipped());
  $("gauge").firstElementChild.style.transform = `scaleY(${(chances ?? 50) / 100})`;
}

function drawConfig() {
  $("elo").textContent = level();
  $("level").style.setProperty("--full", `${$("level").value / (LEVELS.length - 1) * 100}%`);
  $("level").ariaValueText = level();
  $("new").textContent = setup ? "Start Game" : "New Game";
  $("new").classList.toggle("go", setup);
  for (const id of ["new", "opening", "line", "side"]) $(id).disabled = busy;
  $("undo").disabled = busy || !game.moves.length;
  $("hint").disabled = !canMove();
  $("start").textContent = reviewing ? "Stop" : "Review";
  $("start").disabled = !reviewing && (busy || !game.moves.length || game.review.finished);
  const waiting = !setup && !game.lesson && $("side").value !== "random" && $("side").value[0] !== game.side;
  $("unsaved").textContent = waiting || (!setup && ($("opening").value || "") !== (game.lesson?.name ?? "")) ? "applies next game" : "";
}

/* ---------- Talking to the server ---------- */

const explain = error => error instanceof TypeError ? "can't reach tools/play.py, is it still running?" : error.message;

async function ask(path, body = {}) {
  const start = performance.now();
  const reply = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const answer = await reply.json();
  $("trip").textContent = `${path} ${Math.round(performance.now() - start)} ms`;
  if (!reply.ok) throw new Error(answer.error);
  return answer;
}

/** Does something to the game, and then lets the engine move if it is its turn. */
async function send(path, body = {}, then = () => {}) {
  if (busy) return;
  busy = true;
  picked = view = null;
  problem = "";
  draw();
  try {
    game = await ask(path, body);
    then();
    if (!setup && game.turn !== game.side && !game.result) {
      draw();
      // An instant answer is unnerving, so it takes up to 3 seconds, with its thinking.
      // In an opening's practice, waiting only gets in the way.
      const pause = new Promise(done => setTimeout(done, game.lesson?.state === "book" ? 500 : 400 + Math.random() * 2600));
      const answer = await ask("/go", { level: level() });
      await pause;
      game = answer;
    }
  } catch (error) {
    problem = explain(error);
  }
  busy = false;
  if (!problem && ["/new", "/again"].includes(path)) clearTalk();
  if (!problem && path === "/move") tell("mistake");
  draw();
}

async function runReview() {
  if (reviewing) return void (reviewing = false); // The loop below then stops.
  if (busy || !game.moves.length) return;
  busy = reviewing = true;
  picked = null;
  problem = "";
  draw();
  try {
    while (reviewing && !game.review.finished) {
      game = await ask("/review");
      draw();
    }
    if (game.review.finished) tell("review");
  } catch (error) {
    problem = explain(error);
  }
  busy = reviewing = false;
  draw();
}

/** Starts a game with what is chosen. */
function start() {
  setup = false;
  send("/new", { side: $("side").value, opening: $("opening").value, line: $("line").value });
}

/** Sets the board up for what is chosen, but waits for Start Game. A random side is drawn only then. */
function prepare() {
  setup = true;
  const side = $("side").value === "random" ? "white" : $("side").value;
  return send("/new", { side, opening: $("opening").value, line: $("line").value });
}

/** Shows what is chosen, unless that would throw a game away. */
function prepareIfFree() {
  const untouched = game.moves.length <= (game.side === "b" ? 1 : 0); // You haven't moved yet.
  if (setup || untouched || game.result || game.lesson) prepare(); else draw();
}

/* ---------- The coach ---------- */

const coaching = () => $("coaching").ariaChecked === "true";
let listening = null; // Stops the answer that is coming in
let round = 0;        // Counts games, so that a late answer isn't shown in the next one

/** Asks the coach about the position on the board. It has nothing to say to "mistake" if there was none. */
async function tell(kind, question = "") {
  if (!coaching()) return;
  const mine = new AbortController(), talk = $("talk"), at = view ?? game.moves.length, now = round;
  const entry = make("p"), text = make("span", "", "writing");
  const last = kind === "mistake" && at % 2 === (game.side === "w" ? 0 : 1) ? at - 1 : at; // Your move, not the reply
  if (last > 0 && kind !== "review") entry.append(make("span", `${number(last)} ${game.sans[last - 1]}`, "where"));
  entry.append(text);
  const show = () => { talk.append(entry); talk.scrollTop = talk.scrollHeight; };
  if (question) talk.append(make("p", question, "asked"));
  if (kind !== "mistake") show();
  try {
    const reply = await fetch("/coach", { method: "POST", signal: mine.signal,
      headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kind, question, at }) });
    if (reply.status === 204) return;
    if (now !== round || !coaching()) return mine.abort();
    if (!reply.ok) throw new Error((await reply.json()).error);
    listening?.abort();
    listening = mine;
    if (kind === "mistake") show();
    const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
    let said = "";
    for (let part; !(part = await reader.read()).done;) {
      const low = talk.scrollHeight - talk.scrollTop - talk.clientHeight < 40; // Not if they scrolled up
      text.textContent = said += part.value;
      if (low) talk.scrollTop = talk.scrollHeight;
    }
    if (!said) entry.remove(); // A newer question came first.
  } catch (error) {
    if (mine.signal.aborted) {
      if (!text.textContent) entry.remove();
    } else {
      if (kind === "mistake") show();
      text.textContent = explain(error);
      entry.classList.add("failed");
    }
  } finally {
    text.classList.remove("writing");
  }
}

function clearTalk() {
  round++;
  listening?.abort();
  $("talk").replaceChildren(make("p", "I'll speak up if you make a mistake. You can ask me anything.", "asked"));
}

function setCoach(on) {
  $("coaching").ariaChecked = String(on);
  $("coaching").textContent = String(on);
  $("coach").hidden = !on;
  if (!on) listening?.abort(); else if (!$("talk").childElementCount) clearTalk();
}

function question(text) {
  if (!text) return;
  setCoach(true);
  tell("question", text);
}

/* ---------- The command line ---------- */

let options = [], chosen = 0;

function change(id, value) {
  $(id).value = value;
  $(id).dispatchEvent(new Event("change"));
}

function commands() {
  const list = [];
  const add = (name, about, run, when = true) => when && list.push({ name, about, run });
  const group = (name, about) => list.push({ name, about, more: true });
  add("start", "start the game", start, setup && !busy);
  add("hint", "show a good move", () => send("/hint"), canMove());
  add("undo", "take back your move", () => send("/undo"), !busy && game.moves.length);
  add("review", "score every move", runReview, !$("start").disabled);
  add("again", "restart this line", () => send("/again"), !setup && !busy && game.lesson);
  add("new", "set up a new game", prepare, !setup && !busy);
  for (const side of ["white", "black", "random"]) add(`side ${side}`, "side to play", () => change("side", side), !busy);
  group("elo", "400 to 2400, or full");
  LEVELS.forEach((name, n) => add(`elo ${name}`, "engine strength", () => { $("level").value = n; $("level").oninput(); }));
  group("opening", "choose one to practise");
  for (const one of openings) add(`opening ${one.name}`, `for ${one.side}`, () => change("opening", one.name), !busy);
  add("opening none", "play freely", () => change("opening", ""), !busy);
  add("practice show", "show the book moves", () => change("mode", "show"), $("opening").value);
  add("practice test", "find the book moves", () => change("mode", "test"), $("opening").value);
  add(`coach ${coaching() ? "off" : "on"}`, "Claude, on your plan", () => setCoach(!coaching()));
  add("copy fen", "copy the position", copyFen);
  return list;
}

/** What the text could mean: moves first, then commands that have all its words */
function interpret(text) {
  text = text.trim().replace(/^\/\s*/, "");
  if (text.startsWith("?")) return [{ name: text, about: "ask the coach", run: () => question(text.slice(1).trim()) }];
  const plain = san => san.replace(/[x+#=]/g, ""), typed = plain(text);
  const moves = !text || !canMove() ? [] : Object.entries(game.legal)
    .map(([move, san]) => ({ name: san, about: `${move.slice(0, 2)} → ${move.slice(2, 4)}`, run: () => playMove(move), move, key: plain(san) }))
    .filter(one => one.key.toLowerCase().startsWith(typed.toLowerCase()) || one.move.startsWith(text.toLowerCase()))
    // "bc4" may be a pawn's move or a bishop's, so what was typed exactly goes first.
    .sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name));
  function rank({ key, move }) {
    return key === typed || move === text ? 0 : key.toLowerCase() === typed.toLowerCase() ? 1 : key.startsWith(typed) ? 2 : 3;
  }
  const words = text.toLowerCase().split(/\s+/);
  const opened = /^(elo|opening)\s/.exec(text.toLowerCase() + " ")?.[1]; // Its choices only show once it is typed.
  const matching = commands().filter(({ name, more }) => {
    const [, head, rest] = name.toLowerCase().match(/^(elo|opening) (.*)/) ?? [];
    if (more && opened === name) return false;
    const where = head && head !== opened ? rest : name.toLowerCase();
    return (text || !head) && words.every(word => ` ${where}`.includes(` ${word}`));
  })
    .sort((a, b) => b.name.toLowerCase().startsWith(words[0]) - a.name.toLowerCase().startsWith(words[0]));
  return [...moves.slice(0, 6), ...matching];
}

function suggest() {
  const box = $("options"), open = document.activeElement === $("line-in");
  options = open && game ? interpret($("line-in").value) : [];
  chosen = 0;
  box.replaceChildren(...options.map((option, n) => {
    const row = make("li"), name = make("span");
    name.append(option.move ? writeSan(option.name) : option.name);
    row.append(name, make("span", option.about));
    row.id = `option-${n}`;
    row.role = "option";
    row.onpointerdown = event => event.preventDefault(); // Keeps the focus
    row.onclick = () => { chosen = n; run(); };
    return row;
  }));
  box.hidden = !options.length;
  $("line-in").ariaExpanded = String(!box.hidden);
  mark();
}

function mark() {
  [...$("options").children].forEach((row, n) => {
    row.ariaSelected = String(n === chosen);
    if (n === chosen) row.scrollIntoView({ block: "nearest" });
  });
  $("line-in").setAttribute("aria-activedescendant", options.length ? `option-${chosen}` : "");
}

function run() {
  const option = options[chosen], box = $("command");
  if (!option) {
    box.classList.remove("wrong");
    void box.offsetWidth; // Restarts the animation
    box.classList.add("wrong");
    return;
  }
  $("line-in").value = option.more ? option.name + " " : "";
  if (option.more) return suggest();
  $("line-in").blur();
  option.run();
}

$("line-in").oninput = () => { $("command").classList.remove("wrong"); suggest(); };
$("line-in").onfocus = suggest;
$("line-in").onblur = suggest;
$("line-in").onkeydown = event => {
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (step && options.length) {
    event.preventDefault();
    chosen = (chosen + step + options.length) % options.length;
    mark();
  } else if (event.key === "Enter") {
    event.preventDefault();
    run();
  } else if (event.key === "Escape") {
    $("line-in").value = "";
    $("line-in").blur();
  }
};

document.addEventListener("keydown", event => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    return $("line-in").focus();
  }
  const { target } = event;
  if (!game || event.metaKey || event.ctrlKey || event.altKey || !$("promote").hidden || ["SELECT", "INPUT"].includes(target.tagName)) return;
  const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
  if (step) {
    event.preventDefault();
    look((view ?? game.moves.length) + step);
  } else if (event.key === "Escape" && picked) {
    picked = null;
    draw();
  } else if (event.key === "Enter" && setup && !busy && target === document.body) {
    start();
  } else if (/^[a-zA-Z0-9/?]$/.test(event.key)) {
    $("line-in").focus(); // The key itself then lands in it.
  }
});

/* ---------- Controls ---------- */

async function copyFen() {
  const fen = game.fens[view ?? game.moves.length];
  await navigator.clipboard.writeText(fen);
  $("fen").textContent = "copied";
  setTimeout(() => $("fen").textContent = game.fens[view ?? game.moves.length], 900);
}

$("config").onsubmit = event => {
  event.preventDefault();
  if (!busy) setup ? start() : prepare();
};
$("level").oninput = () => { localStorage.level = level(); drawConfig(); };
$("side").onchange = $("line").onchange = prepareIfFree;
$("mode").onchange = () => { localStorage.mode = $("mode").value; draw(); };
$("opening").onchange = () => {
  const opening = openings.find(one => one.name === $("opening").value);
  for (const field of document.querySelectorAll(".nested")) field.hidden = !opening;
  $("line").replaceChildren(Object.assign(make("option", "all, in turn"), { value: "" }),
    ...Object.keys(opening?.lines ?? {}).map(name => Object.assign(make("option", `"${name}"`), { value: name })));
  if (opening) $("side").value = opening.side;
  prepareIfFree();
};
$("coaching").onclick = () => setCoach(!coaching());
$("undo").onclick = () => send("/undo");
$("hint").onclick = () => send("/hint");
$("start").onclick = runReview;
$("fen").onclick = copyFen;
$("graph").onclick = event => {
  const box = $("graph").getBoundingClientRect();
  look(Math.round((event.clientX - box.left) / box.width * game.moves.length));
};
$("ask").onsubmit = event => {
  event.preventDefault();
  question($("question").value.trim());
  $("question").value = "";
};

try {
  $("level").value = Math.max(0, LEVELS.indexOf(localStorage.level ?? "1200"));
  $("mode").value = localStorage.mode ?? "show";
  $("side").value = "white";
  openings = await (await fetch("/openings")).json();
  for (const side of ["white", "black"]) {
    const group = Object.assign(make("optgroup"), { label: `for ${side}` });
    group.append(...openings.filter(one => one.side === side).map(one => Object.assign(make("option", `"${one.name}"`), { value: one.name })));
    $("opening").append(group);
  }
  // After a reload, a game that has begun goes on.
  game = await ask("/state");
  setup = !game.moves.length;
  written = game.moves.length;
  if (setup) {
    prepare();
  } else {
    if (game.lesson) {
      $("opening").value = game.lesson.name;
      const { lines } = openings.find(one => one.name === game.lesson.name);
      for (const field of document.querySelectorAll(".nested")) field.hidden = false;
      $("line").replaceChildren(Object.assign(make("option", "all, in turn"), { value: "" }),
        ...Object.keys(lines).map(name => Object.assign(make("option", `"${name}"`), { value: name })));
    }
    $("side").value = game.side === "w" ? "white" : "black";
    send("/state");
  }
} catch (error) {
  $("said").textContent = explain(error);
  $("status").className = "failed";
}
