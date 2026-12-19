//! Zobrist hashing, for the transposition table and for repetitions.

use rules::{Color, Kind, Position};

pub struct Keys {
    pieces: Vec<u64>, // By color, kind and square.
    castling: [u64; 4],
    en_passant: [u64; 8],
    black: u64,
}

/// SplitMix64.
fn next(state: &mut u64) -> u64 {
    *state = state.wrapping_add(0x9e37_79b9_7f4a_7c15);
    let mut z = *state;
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    z ^ (z >> 31)
}

impl Keys {
    pub fn new() -> Keys {
        let mut state = 2026;
        let mut pieces = Vec::with_capacity(768);
        for _ in 0..768 {
            pieces.push(next(&mut state));
        }
        let mut castling = [0; 4];
        for key in &mut castling {
            *key = next(&mut state);
        }
        let mut en_passant = [0; 8];
        for key in &mut en_passant {
            *key = next(&mut state);
        }
        Keys { pieces, castling, en_passant, black: next(&mut state) }
    }

    pub fn hash(&self, position: &Position) -> u64 {
        let mut hash = 0;
        for square in 0..64u8 {
            if let Some(piece) = position.at(square) {
                let color = if piece.color == Color::White { 0 } else { 6 };
                hash ^= self.pieces[(color + piece.kind as usize) * 64 + square as usize];
            }
        }
        let rights = position.castling();
        let flags = [rights.white_king, rights.white_queen, rights.black_king, rights.black_queen];
        for index in 0..4 {
            if flags[index] {
                hash ^= self.castling[index];
            }
        }
        // En passant only tells positions apart if a pawn stands ready to take.
        if let Some(square) = position.en_passant() {
            let file = square % 8;
            let beside = if position.turn() == Color::White { square - 8 } else { square + 8 };
            let ready = (file > 0 && position.holds(beside - 1, position.turn(), Kind::Pawn))
                || (file < 7 && position.holds(beside + 1, position.turn(), Kind::Pawn));
            if ready {
                hash ^= self.en_passant[file as usize];
            }
        }
        if position.turn() == Color::Black {
            hash ^= self.black;
        }
        hash
    }
}
