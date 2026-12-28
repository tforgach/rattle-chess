//! Times `generate::legal_moves` and `moves::after`, the code that Rattle proves.
//! `blood/src/lister.blood` is its twin. Each line of input is a depth and a FEN.
//! Both Rattle and rustc compile this, the latter with `bench/erase.py`.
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
fn count(p: &moves::Position, depth: u32) -> u64 {
    let all = generate::legal_moves(p);
    if depth == 1 {
        return all.len() as u64;
    }
    let mut total = 0;
    for m in all {
        total += count(&moves::after(p, m), depth - 1);
    }
    total
}
fn main() {
    for line in std::io::stdin().lock().lines() {
        let Ok(line) = line else { return };
        let Some((depth, fen)) = line.split_once(' ') else { return };
        let Some(p) = rules::fen::parse(fen) else { println!("bad position"); continue };
        let p = position(&p);
        let depth = depth.parse::<u32>().unwrap();
        let start = std::time::Instant::now();
        let nodes = count(&p, depth);
        println!("nodes {} ns {}", nodes, start.elapsed().as_nanos() as u64);
    }
}
