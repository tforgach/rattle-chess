//! Who has the last word on each move. Rattle's build sets the feature `proved`,
//! and then it is the proved crate `referee`. It follows the game by itself, from
//! the moves as they were received. Cargo can't compile that crate, so its build
//! asks the plain rules.

use rules::{Move, Position};

#[cfg(feature = "proved")]
pub const NAME: &str = "Rattle Chess (proved referee)";
#[cfg(not(feature = "proved"))]
pub const NAME: &str = "Rattle Chess";

#[cfg(not(feature = "proved"))]
#[derive(Clone, Copy)]
pub struct Judge {
    position: Position,
}

#[cfg(not(feature = "proved"))]
impl Judge {
    pub fn start() -> Judge {
        Judge { position: Position::start() }
    }

    pub fn set_up(position: &Position) -> Judge {
        Judge { position: *position }
    }

    pub fn play(&self, mv: Move) -> Option<Judge> {
        match self.position.play(mv) {
            Some(position) => Some(Judge { position }),
            None => None,
        }
    }

    /// The suggestion if it is legal, or else a legal move, or `None` if there is none
    pub fn approve(&self, suggestion: Option<Move>) -> Option<Move> {
        if let Some(mv) = suggestion {
            if self.position.is_legal(mv) {
                return Some(mv);
            }
        }
        let all = self.position.legal_moves();
        if all.is_empty() { None } else { Some(all[0]) }
    }
}

#[cfg(feature = "proved")]
#[derive(Clone, Copy)]
pub struct Judge {
    position: moves::Position,
}

#[cfg(feature = "proved")]
impl Judge {
    /// Proved to be the start of the rules
    pub fn start() -> Judge {
        Judge { position: referee::start() }
    }

    /// A position from a FEN. This conversion is tested, not proved.
    pub fn set_up(position: &Position) -> Judge {
        Judge { position: convert::position(position) }
    }

    pub fn play(&self, mv: Move) -> Option<Judge> {
        match referee::play(&self.position, convert::to_proved(mv)) {
            Some(position) => Some(Judge { position }),
            None => None,
        }
    }

    /// The suggestion if it is legal, or else a legal move, or `None` if there is none
    pub fn approve(&self, suggestion: Option<Move>) -> Option<Move> {
        let suggestion = match suggestion {
            Some(mv) => Some(convert::to_proved(mv)),
            None => None,
        };
        match referee::approve(&self.position, suggestion) {
            Some(mv) => Some(convert::from_proved(mv)),
            None => None,
        }
    }
}

/// Between the plain engine's types and the proved crates'
#[cfg(feature = "proved")]
mod convert {
    use rules::{Color, Kind, Move, Position};

    fn color(it: Color) -> shapes::Color {
        match it {
            Color::White => shapes::Color::White,
            Color::Black => shapes::Color::Black,
        }
    }

    fn kind(it: Kind) -> shapes::Kind {
        match it {
            Kind::Pawn => shapes::Kind::Pawn,
            Kind::Knight => shapes::Kind::Knight,
            Kind::Bishop => shapes::Kind::Bishop,
            Kind::Rook => shapes::Kind::Rook,
            Kind::Queen => shapes::Kind::Queen,
            Kind::King => shapes::Kind::King,
        }
    }

    fn plain_kind(it: shapes::Kind) -> Kind {
        match it {
            shapes::Kind::Pawn => Kind::Pawn,
            shapes::Kind::Knight => Kind::Knight,
            shapes::Kind::Bishop => Kind::Bishop,
            shapes::Kind::Rook => Kind::Rook,
            shapes::Kind::Queen => Kind::Queen,
            shapes::Kind::King => Kind::King,
        }
    }

    /// The plain engine's squares are below 64. The `% 8` on ranks keeps any other
    /// number on the board too, which `Square` has to be proved to be.
    fn square(it: u8) -> shapes::Square {
        shapes::Square { file: it % 8 + 1, rank: it / 8 % 8 + 1 }
    }

    fn plain_square(it: shapes::Square) -> u8 {
        (it.rank - 1) * 8 + (it.file - 1)
    }

    pub fn to_proved(mv: Move) -> moves::Move {
        let promotion = match mv.promotion {
            Some(it) => Some(kind(it)),
            None => None,
        };
        moves::Move { from_square: square(mv.from), to_square: square(mv.to), promotion }
    }

    pub fn from_proved(mv: moves::Move) -> Move {
        let promotion = match mv.promotion {
            Some(it) => Some(plain_kind(it)),
            None => None,
        };
        Move { from: plain_square(mv.from_square), to: plain_square(mv.to_square), promotion }
    }

    pub fn position(it: &Position) -> moves::Position {
        let mut cells = [None; 64];
        for at in 0..64u8 {
            if let Some(piece) = it.at(at) {
                cells[at as usize] =
                    Some(shapes::Piece { color: color(piece.color), kind: kind(piece.kind) });
            }
        }
        let rights = it.castling();
        let jumped = match it.en_passant() {
            Some(at) => Some(square(at)),
            None => None,
        };
        moves::Position {
            board: board::Board { cells },
            turn: color(it.turn()),
            rights: moves::Rights {
                white_king_side: rights.white_king,
                white_queen_side: rights.white_queen,
                black_king_side: rights.black_king,
                black_queen_side: rights.black_queen,
            },
            jumped,
        }
    }
}
