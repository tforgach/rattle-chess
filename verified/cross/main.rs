//! Walks all positions to a depth, and checks at each that the proved move
//! list and the plain engine's agree, and so do the positions after each move.
//! Arguments: a depth, and a position in FEN on standard input.
use std::io::BufRead;

fn color(c: rules::Color) -> shapes::Color {
    match c { rules::Color::White => shapes::Color::White, rules::Color::Black => shapes::Color::Black }
}
fn kind(k: rules::Kind) -> shapes::Kind {
    match k {
        rules::Kind::Pawn => shapes::Kind::Pawn,
        rules::Kind::Knight => shapes::Kind::Knight,
        rules::Kind::Bishop => shapes::Kind::Bishop,
        rules::Kind::Rook => shapes::Kind::Rook,
        rules::Kind::Queen => shapes::Kind::Queen,
        rules::Kind::King => shapes::Kind::King,
    }
}
fn square(s: u8) -> shapes::Square { shapes::Square { file: s % 8 + 1, rank: s / 8 + 1 } }
fn position(p: &rules::Position) -> moves::Position {
    let mut cells = [None; 64];
    for s in 0..64u8 {
        if let Some(it) = p.at(s) {
            cells[s as usize] = Some(shapes::Piece { color: color(it.color), kind: kind(it.kind) });
        }
    }
    let r = p.castling();
    let jumped = match p.en_passant() { Some(s) => Some(square(s)), None => None };
    moves::Position {
        board: board::Board { cells },
        turn: color(p.turn()),
        rights: moves::Rights {
            white_king_side: r.white_king, white_queen_side: r.white_queen,
            black_king_side: r.black_king, black_queen_side: r.black_queen,
        },
        jumped,
    }
}
fn kind_number(k: shapes::Kind) -> u64 {
    match k {
        shapes::Kind::Pawn => 1, shapes::Kind::Knight => 2, shapes::Kind::Bishop => 3,
        shapes::Kind::Rook => 4, shapes::Kind::Queen => 5, shapes::Kind::King => 6,
    }
}
fn square_number(s: shapes::Square) -> u64 { (s.rank as u64 - 1) * 8 + s.file as u64 - 1 }
fn move_number(a: shapes::Square, b: shapes::Square, promotion: Option<shapes::Kind>) -> u64 {
    let last = match promotion { Some(k) => kind_number(k), None => 0 };
    (square_number(a) * 64 + square_number(b)) * 8 + last
}
fn text(p: &moves::Position) -> Vec<u64> {
    let mut out = Vec::new();
    for s in 0..64 {
        out.push(match p.board.cells[s] {
            None => 0,
            Some(it) => kind_number(it.kind) + (match it.color { shapes::Color::White => 0, shapes::Color::Black => 6 }),
        });
    }
    out.push(match p.turn { shapes::Color::White => 0, shapes::Color::Black => 1 });
    for right in [p.rights.white_king_side, p.rights.white_queen_side, p.rights.black_king_side, p.rights.black_queen_side] {
        out.push(if right { 1 } else { 0 });
    }
    out.push(match p.jumped { None => 99, Some(s) => square_number(s) });
    out
}
fn walk(p: &rules::Position, depth: u32, seen: &mut u64) -> bool {
    *seen += 1;
    let proved = position(p);
    let mut ours = Vec::new();
    for m in generate::legal_moves(&proved) { ours.push(move_number(m.from_square, m.to_square, m.promotion)); }
    ours.sort();
    let mut theirs = Vec::new();
    for m in p.legal_moves() {
        let promotion = match m.promotion { Some(k) => Some(kind(k)), None => None };
        theirs.push(move_number(square(m.from), square(m.to), promotion));
        let next = p.apply(m);
        let after = moves::after(&proved, moves::Move { from_square: square(m.from), to_square: square(m.to), promotion });
        if text(&after) != text(&position(&next)) { return false; }
        if depth > 0 && !walk(&next, depth - 1, seen) { return false; }
    }
    theirs.sort();
    ours == theirs
}
fn main() {
    for line in std::io::stdin().lock().lines() {
        let Ok(line) = line else { return };
        let Some((depth, fen)) = line.split_once(' ') else { return };
        let Some(p) = rules::fen::parse(fen) else { println!("bad position"); continue };
        let start = std::time::Instant::now();
        let mut seen = 0;
        let same = walk(&p, depth.parse::<u32>().unwrap(), &mut seen);
        println!("{} {} positions, {} ms each: {}", if same { "agree" } else { "DIFFER" }, seen, start.elapsed().as_millis() as u64 / seen, fen);
    }
}
