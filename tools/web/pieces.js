/** The pieces, drawn on a 48 by 48 grid. "cut" parts take the colour of the outline. */
const BASE = '<path d="M12 37h24v5H12z"/>';

const SHAPES = {
  p: '<path d="M20.5 23h7l4.5 14H16z"/><circle cx="24" cy="17" r="7"/>',
  r: '<path d="M12 8h6v4h3V8h6v4h3V8h6v10l-4 4v10l2 5H14l2-5V22l-4-4z"/><path class="cut" d="M16 22h16"/>',
  n: '<path d="M15 37c0-9 9-10 9-17l-7 4-4 1.5L10 21l7-10 1-5 5 3.500c9 .5 13.500 7.500 13.500 16.500 0 4-1.500 7-1.500 11z"/><path class="cut" d="M20 14.500h.01"/>',
  b: '<path d="M24 11c6.500 5 10 10 10 15.500 0 4.500-3 7-4 10.500H18c-1-3.500-4-6-4-10.500C14 21 17.500 16 24 11z"/><circle cx="24" cy="8" r="3"/><path class="cut" d="M25 17l4.500 6"/>',
  q: '<path d="M9 14l7 10 2-14 6 12 6-12 2 14 7-10-5 23H14z"/><circle cx="9" cy="12" r="2.500"/><circle cx="18" cy="8" r="2.500"/><circle cx="30" cy="8" r="2.500"/><circle cx="39" cy="12" r="2.500"/><path class="cut" d="M14.500 31h19"/>',
  k: '<path d="M24 20c3-6 14-5.500 14 3 0 6-5 8-6 14H16c-1-6-6-8-6-14 0-8.500 11-9 14-3z"/><path d="M22 4h4v4h4v4h-4v7h-4v-7h-4V8h4z"/><path class="cut" d="M15.500 32h17"/>',
};

export const NAMES = { k: "king", q: "queen", r: "rook", b: "bishop", n: "knight", p: "pawn" };
export const isWhite = piece => piece === piece.toUpperCase();

export function drawPiece(piece) {
  const kind = piece.toLowerCase(), box = document.createElement("div");
  box.className = `piece ${isWhite(piece) ? "white" : "black"} ${NAMES[kind]}`;
  box.innerHTML = `<svg viewBox="0 0 48 48">${SHAPES[kind]}${BASE}</svg>`;
  return box;
}
