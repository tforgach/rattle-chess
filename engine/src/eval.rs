//! A static score in centipawns: material plus piece-square tables. The
//! tables are Tomasz Michniewski's Simplified Evaluation Function, from
//! https://www.chessprogramming.org/Simplified_Evaluation_Function

use rules::{Color, Kind, Position};

pub fn value(kind: Kind) -> i32 {
    match kind {
        Kind::Pawn => 100,
        Kind::Knight => 320,
        Kind::Bishop => 330,
        Kind::Rook => 500,
        Kind::Queen => 900,
        Kind::King => 0,
    }
}

// Each table is seen from White's side, with a8 first and h1 last.
#[rustfmt::skip]
const PAWN: [i32; 64] = [
      0,   0,   0,   0,   0,   0,   0,   0,
     50,  50,  50,  50,  50,  50,  50,  50,
     10,  10,  20,  30,  30,  20,  10,  10,
      5,   5,  10,  25,  25,  10,   5,   5,
      0,   0,   0,  20,  20,   0,   0,   0,
      5,  -5, -10,   0,   0, -10,  -5,   5,
      5,  10,  10, -20, -20,  10,  10,   5,
      0,   0,   0,   0,   0,   0,   0,   0,
];
#[rustfmt::skip]
const KNIGHT: [i32; 64] = [
    -50, -40, -30, -30, -30, -30, -40, -50,
    -40, -20,   0,   0,   0,   0, -20, -40,
    -30,   0,  10,  15,  15,  10,   0, -30,
    -30,   5,  15,  20,  20,  15,   5, -30,
    -30,   0,  15,  20,  20,  15,   0, -30,
    -30,   5,  10,  15,  15,  10,   5, -30,
    -40, -20,   0,   5,   5,   0, -20, -40,
    -50, -40, -30, -30, -30, -30, -40, -50,
];
#[rustfmt::skip]
const BISHOP: [i32; 64] = [
    -20, -10, -10, -10, -10, -10, -10, -20,
    -10,   0,   0,   0,   0,   0,   0, -10,
    -10,   0,   5,  10,  10,   5,   0, -10,
    -10,   5,   5,  10,  10,   5,   5, -10,
    -10,   0,  10,  10,  10,  10,   0, -10,
    -10,  10,  10,  10,  10,  10,  10, -10,
    -10,   5,   0,   0,   0,   0,   5, -10,
    -20, -10, -10, -10, -10, -10, -10, -20,
];
#[rustfmt::skip]
const ROOK: [i32; 64] = [
      0,   0,   0,   0,   0,   0,   0,   0,
      5,  10,  10,  10,  10,  10,  10,   5,
     -5,   0,   0,   0,   0,   0,   0,  -5,
     -5,   0,   0,   0,   0,   0,   0,  -5,
     -5,   0,   0,   0,   0,   0,   0,  -5,
     -5,   0,   0,   0,   0,   0,   0,  -5,
     -5,   0,   0,   0,   0,   0,   0,  -5,
      0,   0,   0,   5,   5,   0,   0,   0,
];
#[rustfmt::skip]
const QUEEN: [i32; 64] = [
    -20, -10, -10,  -5,  -5, -10, -10, -20,
    -10,   0,   0,   0,   0,   0,   0, -10,
    -10,   0,   5,   5,   5,   5,   0, -10,
     -5,   0,   5,   5,   5,   5,   0,  -5,
      0,   0,   5,   5,   5,   5,   0,  -5,
    -10,   5,   5,   5,   5,   5,   0, -10,
    -10,   0,   5,   0,   0,   0,   0, -10,
    -20, -10, -10,  -5,  -5, -10, -10, -20,
];
#[rustfmt::skip]
const KING_MIDDLE: [i32; 64] = [
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -20, -30, -30, -40, -40, -30, -30, -20,
    -10, -20, -20, -20, -20, -20, -20, -10,
     20,  20,   0,   0,   0,   0,  20,  20,
     20,  30,  10,   0,   0,  10,  30,  20,
];
#[rustfmt::skip]
const KING_END: [i32; 64] = [
    -50, -40, -30, -20, -20, -30, -40, -50,
    -30, -20, -10,   0,   0, -10, -20, -30,
    -30, -10,  20,  30,  30,  20, -10, -30,
    -30, -10,  30,  40,  40,  30, -10, -30,
    -30, -10,  30,  40,  40,  30, -10, -30,
    -30, -10,  20,  30,  30,  20, -10, -30,
    -30, -30,   0,   0,   0,   0, -30, -30,
    -50, -30, -30, -30, -30, -30, -30, -50,
];

/// The middlegame share of the score: 24 with all pieces on, 0 with none.
fn phase_of(kind: Kind) -> i32 {
    match kind {
        Kind::Knight | Kind::Bishop => 1,
        Kind::Rook => 2,
        Kind::Queen => 4,
        Kind::Pawn | Kind::King => 0,
    }
}

/// The score for the side to move.
pub fn evaluate(position: &Position) -> i32 {
    let mut score = 0;
    let mut king_middle = 0;
    let mut king_end = 0;
    let mut phase = 0;
    for square in 0..64u8 {
        if let Some(piece) = position.at(square) {
            let (sign, index) = match piece.color {
                Color::White => (1, (square ^ 56) as usize),
                Color::Black => (-1, square as usize),
            };
            phase += phase_of(piece.kind);
            score += sign * value(piece.kind);
            match piece.kind {
                Kind::Pawn => score += sign * PAWN[index],
                Kind::Knight => score += sign * KNIGHT[index],
                Kind::Bishop => score += sign * BISHOP[index],
                Kind::Rook => score += sign * ROOK[index],
                Kind::Queen => score += sign * QUEEN[index],
                Kind::King => {
                    king_middle += sign * KING_MIDDLE[index];
                    king_end += sign * KING_END[index];
                }
            }
        }
    }
    let phase = phase.min(24);
    score += (king_middle * phase + king_end * (24 - phase)) / 24;
    match position.turn() {
        Color::White => score,
        Color::Black => -score,
    }
}

/// Whether neither side has enough left to give mate: a lone minor piece at most.
pub fn is_dead_draw(position: &Position) -> bool {
    let mut minors = 0;
    for square in 0..64u8 {
        if let Some(piece) = position.at(square) {
            match piece.kind {
                Kind::King => {}
                Kind::Knight | Kind::Bishop => minors += 1,
                Kind::Pawn | Kind::Rook | Kind::Queen => return false,
            }
        }
    }
    minors <= 1
}

/// Whether the side to move has more than pawns, so that passing is
/// unlikely to be better than any move.
pub fn has_pieces(position: &Position) -> bool {
    for square in 0..64u8 {
        if let Some(piece) = position.at(square) {
            if piece.color == position.turn() && piece.kind != Kind::Pawn && piece.kind != Kind::King {
                return true;
            }
        }
    }
    false
}
