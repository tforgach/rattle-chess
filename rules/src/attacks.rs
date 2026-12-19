//! Which squares are attacked.

use crate::board::{Color, Kind, Position, Square, step};

pub const KNIGHT_STEPS: [(i8, i8); 8] =
    [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)];
pub const ROOK_STEPS: [(i8, i8); 4] = [(0, 1), (1, 0), (0, -1), (-1, 0)];
pub const BISHOP_STEPS: [(i8, i8); 4] = [(1, 1), (1, -1), (-1, -1), (-1, 1)];
pub const ALL_STEPS: [(i8, i8); 8] =
    [(0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, -1), (-1, 1)];

impl Position {
    /// Whether a `color` piece of this kind is one of these steps away.
    fn steps_to(&self, square: Square, steps: &[(i8, i8)], color: Color, kind: Kind) -> bool {
        for &(files, ranks) in steps {
            if let Some(from) = step(square, files, ranks) {
                if self.holds(from, color, kind) {
                    return true;
                }
            }
        }
        false
    }

    /// Whether the first piece along one of these lines is a `color` queen or
    /// a `color` piece of this kind.
    fn slides_to(&self, square: Square, steps: &[(i8, i8)], color: Color, kind: Kind) -> bool {
        for &(files, ranks) in steps {
            let mut here = square;
            while let Some(next) = step(here, files, ranks) {
                if let Some(piece) = self.at(next) {
                    if piece.color == color && (piece.kind == kind || piece.kind == Kind::Queen) {
                        return true;
                    }
                    break;
                }
                here = next;
            }
        }
        false
    }

    /// Whether any `by` piece attacks the square.
    pub fn is_attacked(&self, square: Square, by: Color) -> bool {
        let back = -by.forward();
        self.steps_to(square, &[(-1, back), (1, back)], by, Kind::Pawn)
            || self.steps_to(square, &KNIGHT_STEPS, by, Kind::Knight)
            || self.steps_to(square, &ALL_STEPS, by, Kind::King)
            || self.slides_to(square, &ROOK_STEPS, by, Kind::Rook)
            || self.slides_to(square, &BISHOP_STEPS, by, Kind::Bishop)
    }

    pub fn king_square(&self, color: Color) -> Option<Square> {
        let mut square = 0;
        while square < 64 {
            if self.holds(square, color, Kind::King) {
                return Some(square);
            }
            square += 1;
        }
        None
    }

    pub fn in_check(&self, color: Color) -> bool {
        match self.king_square(color) {
            Some(square) => self.is_attacked(square, color.other()),
            None => false,
        }
    }
}
