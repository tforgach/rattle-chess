//! Pieces, squares, positions, and the effect of a move.

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Color {
    White,
    Black,
}

impl Color {
    pub fn other(self) -> Color {
        match self {
            Color::White => Color::Black,
            Color::Black => Color::White,
        }
    }

    /// The rank this side's king and rooks start on.
    pub fn home_rank(self) -> u8 {
        match self {
            Color::White => 0,
            Color::Black => 7,
        }
    }

    /// The direction this side's pawns move in.
    pub fn forward(self) -> i8 {
        match self {
            Color::White => 1,
            Color::Black => -1,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Kind {
    Pawn,
    Knight,
    Bishop,
    Rook,
    Queen,
    King,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Piece {
    pub color: Color,
    pub kind: Kind,
}

/// `rank * 8 + file`, so a1 is 0, h1 is 7 and h8 is 63.
pub type Square = u8;

pub fn file_of(square: Square) -> u8 {
    square % 8
}

pub fn rank_of(square: Square) -> u8 {
    square / 8
}

/// The square some files and ranks away, or `None` if that is off the board.
/// All board geometry goes through here.
pub fn step(square: Square, files: i8, ranks: i8) -> Option<Square> {
    let file = file_of(square) as i8 + files;
    let rank = rank_of(square) as i8 + ranks;
    if file < 0 || file > 7 || rank < 0 || rank > 7 {
        return None;
    }
    Some((rank * 8 + file) as u8)
}

/// A move. Castling is the king's two-square move, and an en passant capture is
/// the pawn's diagonal move, so the position says what else has to happen.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Move {
    pub from: Square,
    pub to: Square,
    pub promotion: Option<Kind>,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Castling {
    pub white_king: bool,
    pub white_queen: bool,
    pub black_king: bool,
    pub black_queen: bool,
}

impl Castling {
    pub fn king_side(&self, color: Color) -> bool {
        match color {
            Color::White => self.white_king,
            Color::Black => self.black_king,
        }
    }

    pub fn queen_side(&self, color: Color) -> bool {
        match color {
            Color::White => self.white_queen,
            Color::Black => self.black_queen,
        }
    }

    /// The rights left once a piece has left or reached `square`.
    fn after_touching(self, square: Square) -> Castling {
        let mut left = self;
        if square == 4 || square == 7 {
            left.white_king = false;
        }
        if square == 4 || square == 0 {
            left.white_queen = false;
        }
        if square == 60 || square == 63 {
            left.black_king = false;
        }
        if square == 60 || square == 56 {
            left.black_queen = false;
        }
        left
    }
}

/// A position. `fen::parse` and `apply` are the only ways to get one, and they
/// keep these invariants:
/// - each side has exactly one king, and no pawn is on the first or last rank;
/// - the side that just moved isn't in check;
/// - a castling right implies that its king and rook are at home;
/// - `en_passant` is the empty square that an enemy pawn just jumped over.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Position {
    pub(crate) cells: [Option<Piece>; 64],
    pub(crate) turn: Color,
    pub(crate) castling: Castling,
    pub(crate) en_passant: Option<Square>,
    pub(crate) halfmoves: u32,
    pub(crate) fullmoves: u32,
}

impl Position {
    pub fn start() -> Position {
        let back = [
            Kind::Rook,
            Kind::Knight,
            Kind::Bishop,
            Kind::Queen,
            Kind::King,
            Kind::Bishop,
            Kind::Knight,
            Kind::Rook,
        ];
        let mut cells = [None; 64];
        for file in 0..8 {
            cells[file] = Some(Piece { color: Color::White, kind: back[file] });
            cells[8 + file] = Some(Piece { color: Color::White, kind: Kind::Pawn });
            cells[48 + file] = Some(Piece { color: Color::Black, kind: Kind::Pawn });
            cells[56 + file] = Some(Piece { color: Color::Black, kind: back[file] });
        }
        Position {
            cells,
            turn: Color::White,
            castling: Castling {
                white_king: true,
                white_queen: true,
                black_king: true,
                black_queen: true,
            },
            en_passant: None,
            halfmoves: 0,
            fullmoves: 1,
        }
    }

    pub fn at(&self, square: Square) -> Option<Piece> {
        self.cells[square as usize]
    }

    pub fn turn(&self) -> Color {
        self.turn
    }

    pub fn castling(&self) -> Castling {
        self.castling
    }

    pub fn en_passant(&self) -> Option<Square> {
        self.en_passant
    }

    /// Half-moves since the last capture or pawn move.
    pub fn halfmoves(&self) -> u32 {
        self.halfmoves
    }

    pub fn fullmoves(&self) -> u32 {
        self.fullmoves
    }

    pub fn holds(&self, square: Square, color: Color, kind: Kind) -> bool {
        match self.at(square) {
            Some(piece) => piece.color == color && piece.kind == kind,
            None => false,
        }
    }

    /// The position after a move. The move has to be legal: this doesn't check
    /// (`moves::play` does), and it will become a `requires` in Rattle.
    pub fn apply(&self, mv: Move) -> Position {
        let mut next = *self;
        let mover = self.at(mv.from);
        let is_pawn = self.holds(mv.from, self.turn, Kind::Pawn);
        let is_king = self.holds(mv.from, self.turn, Kind::King);
        let is_capture = self.at(mv.to).is_some();

        next.cells[mv.from as usize] = None;
        next.cells[mv.to as usize] = match mv.promotion {
            Some(kind) => Some(Piece { color: self.turn, kind }),
            None => mover,
        };

        // En passant takes the pawn beside the one that moved.
        if is_pawn && self.en_passant == Some(mv.to) {
            let taken = rank_of(mv.from) * 8 + file_of(mv.to);
            next.cells[taken as usize] = None;
        }

        // Castling also moves the rook.
        if is_king && mv.to == mv.from + 2 {
            next.cells[mv.from as usize + 1] = next.cells[mv.from as usize + 3];
            next.cells[mv.from as usize + 3] = None;
        }
        if is_king && mv.to + 2 == mv.from {
            next.cells[mv.from as usize - 1] = next.cells[mv.from as usize - 4];
            next.cells[mv.from as usize - 4] = None;
        }

        next.castling = self.castling.after_touching(mv.from).after_touching(mv.to);
        next.en_passant = None;
        if is_pawn && (mv.to == mv.from + 16 || mv.to + 16 == mv.from) {
            next.en_passant = Some((mv.from + mv.to) / 2);
        }
        next.halfmoves = if is_pawn || is_capture { 0 } else { self.halfmoves.saturating_add(1) };
        if self.turn == Color::Black {
            next.fullmoves = self.fullmoves.saturating_add(1);
        }
        next.turn = self.turn.other();
        next
    }

    /// The same position with the other side to move, or `None` in check. It
    /// isn't a move in chess: the engine's null-move pruning uses it.
    pub fn pass(&self) -> Option<Position> {
        if self.in_check(self.turn) {
            return None;
        }
        let mut next = *self;
        next.turn = self.turn.other();
        next.en_passant = None;
        next.halfmoves = self.halfmoves.saturating_add(1);
        Some(next)
    }
}
