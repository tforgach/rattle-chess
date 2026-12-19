//! Move generation: first the moves each piece can make, then only those that
//! don't leave the mover's own king in check.

use crate::attacks::{ALL_STEPS, BISHOP_STEPS, KNIGHT_STEPS, ROOK_STEPS};
use crate::board::{Kind, Move, Position, Square, rank_of, step};

const PROMOTIONS: [Kind; 4] = [Kind::Queen, Kind::Knight, Kind::Rook, Kind::Bishop];

impl Position {
    fn push_steps(&self, from: Square, steps: &[(i8, i8)], out: &mut Vec<Move>) {
        for &(files, ranks) in steps {
            if let Some(to) = step(from, files, ranks) {
                let blocked = match self.at(to) {
                    Some(piece) => piece.color == self.turn,
                    None => false,
                };
                if !blocked {
                    out.push(Move { from, to, promotion: None });
                }
            }
        }
    }

    fn push_slides(&self, from: Square, steps: &[(i8, i8)], out: &mut Vec<Move>) {
        for &(files, ranks) in steps {
            let mut here = from;
            while let Some(to) = step(here, files, ranks) {
                if let Some(piece) = self.at(to) {
                    if piece.color != self.turn {
                        out.push(Move { from, to, promotion: None });
                    }
                    break;
                }
                out.push(Move { from, to, promotion: None });
                here = to;
            }
        }
    }

    fn push_pawn_move(&self, from: Square, to: Square, out: &mut Vec<Move>) {
        if rank_of(to) == self.turn.other().home_rank() {
            for &kind in &PROMOTIONS {
                out.push(Move { from, to, promotion: Some(kind) });
            }
        } else {
            out.push(Move { from, to, promotion: None });
        }
    }

    fn push_pawn(&self, from: Square, out: &mut Vec<Move>) {
        let forward = self.turn.forward();
        if let Some(one) = step(from, 0, forward) {
            if self.at(one).is_none() {
                self.push_pawn_move(from, one, out);
                let start_rank = match self.turn.home_rank() {
                    0 => 1,
                    _ => 6,
                };
                if rank_of(from) == start_rank {
                    if let Some(two) = step(one, 0, forward) {
                        if self.at(two).is_none() {
                            out.push(Move { from, to: two, promotion: None });
                        }
                    }
                }
            }
        }
        for files in [-1, 1] {
            if let Some(to) = step(from, files, forward) {
                let takes = match self.at(to) {
                    Some(piece) => piece.color != self.turn,
                    None => self.en_passant == Some(to),
                };
                if takes {
                    self.push_pawn_move(from, to, out);
                }
            }
        }
    }

    /// Castling. The king may not be in check or pass through an attacked
    /// square. Landing on one is ruled out with the other illegal moves.
    fn push_castling(&self, out: &mut Vec<Move>) {
        let king = self.turn.home_rank() * 8 + 4;
        let enemy = self.turn.other();
        let king_side = self.castling.king_side(self.turn)
            && self.at(king + 1).is_none()
            && self.at(king + 2).is_none();
        let queen_side = self.castling.queen_side(self.turn)
            && self.at(king - 1).is_none()
            && self.at(king - 2).is_none()
            && self.at(king - 3).is_none();
        if !(king_side || queen_side) || self.is_attacked(king, enemy) {
            return;
        }
        if king_side && !self.is_attacked(king + 1, enemy) {
            out.push(Move { from: king, to: king + 2, promotion: None });
        }
        if queen_side && !self.is_attacked(king - 1, enemy) {
            out.push(Move { from: king, to: king - 2, promotion: None });
        }
    }

    /// The moves that pieces can make, ignoring the safety of the king.
    pub fn candidate_moves(&self) -> Vec<Move> {
        let mut out = Vec::with_capacity(48);
        let mut from = 0;
        while from < 64 {
            if let Some(piece) = self.at(from) {
                if piece.color == self.turn {
                    match piece.kind {
                        Kind::Pawn => self.push_pawn(from, &mut out),
                        Kind::Knight => self.push_steps(from, &KNIGHT_STEPS, &mut out),
                        Kind::Bishop => self.push_slides(from, &BISHOP_STEPS, &mut out),
                        Kind::Rook => self.push_slides(from, &ROOK_STEPS, &mut out),
                        Kind::Queen => self.push_slides(from, &ALL_STEPS, &mut out),
                        Kind::King => self.push_steps(from, &ALL_STEPS, &mut out),
                    }
                }
            }
            from += 1;
        }
        self.push_castling(&mut out);
        out
    }

    /// Exactly the legal moves.
    pub fn legal_moves(&self) -> Vec<Move> {
        let mut out = Vec::with_capacity(48);
        for mv in self.candidate_moves() {
            if !self.apply(mv).in_check(self.turn) {
                out.push(mv);
            }
        }
        out
    }

    pub fn is_legal(&self, mv: Move) -> bool {
        for legal in self.legal_moves() {
            if legal == mv {
                return true;
            }
        }
        false
    }

    /// The position after a move, or `None` if the move is illegal.
    pub fn play(&self, mv: Move) -> Option<Position> {
        if self.is_legal(mv) { Some(self.apply(mv)) } else { None }
    }
}

/// The number of move sequences of this length.
pub fn perft(position: &Position, depth: u32) -> u64 {
    if depth == 0 {
        return 1;
    }
    let moves = position.legal_moves();
    if depth == 1 {
        return moves.len() as u64;
    }
    let mut total = 0;
    for mv in moves {
        total += perft(&position.apply(mv), depth - 1);
    }
    total
}
