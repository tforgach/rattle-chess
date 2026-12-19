//! Reading and writing positions (FEN) and moves (UCI's `e2e4`, `e7e8q`).

use crate::board::{Castling, Color, Kind, Move, Piece, Position, Square, file_of, rank_of};

fn kind_of(letter: u8) -> Option<Kind> {
    match letter {
        b'p' => Some(Kind::Pawn),
        b'n' => Some(Kind::Knight),
        b'b' => Some(Kind::Bishop),
        b'r' => Some(Kind::Rook),
        b'q' => Some(Kind::Queen),
        b'k' => Some(Kind::King),
        _ => None,
    }
}

fn letter_of(kind: Kind) -> char {
    match kind {
        Kind::Pawn => 'p',
        Kind::Knight => 'n',
        Kind::Bishop => 'b',
        Kind::Rook => 'r',
        Kind::Queen => 'q',
        Kind::King => 'k',
    }
}

fn parse_square(text: &[u8]) -> Option<Square> {
    if text.len() != 2 || text[0] < b'a' || text[0] > b'h' || text[1] < b'1' || text[1] > b'8' {
        return None;
    }
    Some((text[1] - b'1') * 8 + (text[0] - b'a'))
}

fn write_square(square: Square, out: &mut String) {
    out.push((b'a' + file_of(square)) as char);
    out.push((b'1' + rank_of(square)) as char);
}

pub fn parse_move(text: &str) -> Option<Move> {
    let bytes = text.as_bytes();
    if bytes.len() != 4 && bytes.len() != 5 {
        return None;
    }
    let from = parse_square(&bytes[0..2])?;
    let to = parse_square(&bytes[2..4])?;
    let promotion = if bytes.len() == 5 { Some(kind_of(bytes[4])?) } else { None };
    Some(Move { from, to, promotion })
}

pub fn write_move(mv: Move) -> String {
    let mut out = String::new();
    write_square(mv.from, &mut out);
    write_square(mv.to, &mut out);
    if let Some(kind) = mv.promotion {
        out.push(letter_of(kind));
    }
    out
}

fn parse_cells(text: &str) -> Option<[Option<Piece>; 64]> {
    let mut cells = [None; 64];
    let mut rank: usize = 7;
    let mut file: usize = 0;
    for &letter in text.as_bytes() {
        if letter == b'/' {
            if file != 8 || rank == 0 {
                return None;
            }
            rank -= 1;
            file = 0;
        } else if letter >= b'1' && letter <= b'8' {
            file += (letter - b'0') as usize;
            if file > 8 {
                return None;
            }
        } else {
            let kind = kind_of(letter.to_ascii_lowercase())?;
            if file > 7 {
                return None;
            }
            let color = if letter.is_ascii_uppercase() { Color::White } else { Color::Black };
            cells[rank * 8 + file] = Some(Piece { color, kind });
            file += 1;
        }
    }
    if rank == 0 && file == 8 { Some(cells) } else { None }
}

fn count_kings(position: &Position, color: Color) -> u32 {
    let mut count = 0;
    let mut square = 0;
    while square < 64 {
        if position.holds(square, color, Kind::King) {
            count += 1;
        }
        square += 1;
    }
    count
}

fn has_pawn_on_last_ranks(position: &Position) -> bool {
    let mut file = 0;
    while file < 8 {
        for square in [file, 56 + file] {
            if position.holds(square, Color::White, Kind::Pawn)
                || position.holds(square, Color::Black, Kind::Pawn)
            {
                return true;
            }
        }
        file += 1;
    }
    false
}

/// Drops castling rights whose king or rook isn't at home.
fn real_castling(position: &Position, claimed: Castling) -> Castling {
    let white = position.holds(4, Color::White, Kind::King);
    let black = position.holds(60, Color::Black, Kind::King);
    Castling {
        white_king: claimed.white_king && white && position.holds(7, Color::White, Kind::Rook),
        white_queen: claimed.white_queen && white && position.holds(0, Color::White, Kind::Rook),
        black_king: claimed.black_king && black && position.holds(63, Color::Black, Kind::Rook),
        black_queen: claimed.black_queen && black && position.holds(56, Color::Black, Kind::Rook),
    }
}

/// Whether an enemy pawn can have just jumped over this square.
fn is_real_en_passant(position: &Position, square: Square) -> bool {
    let (rank, from, to) = match position.turn {
        Color::White => (5, square.saturating_add(8), square.saturating_sub(8)),
        Color::Black => (2, square.saturating_sub(8), square.saturating_add(8)),
    };
    rank_of(square) == rank
        && position.at(square).is_none()
        && position.at(from).is_none()
        && position.holds(to, position.turn.other(), Kind::Pawn)
}

/// Reads a FEN, whose two counters may be missing. It refuses positions that
/// break `Position`'s invariants, but only drops impossible castling rights and
/// en passant squares, since other programs often write those.
pub fn parse(text: &str) -> Option<Position> {
    let mut fields = text.split_whitespace();
    let cells = parse_cells(fields.next()?)?;
    let turn = match fields.next()? {
        "w" => Color::White,
        "b" => Color::Black,
        _ => return None,
    };
    let mut claimed =
        Castling { white_king: false, white_queen: false, black_king: false, black_queen: false };
    for &letter in fields.next().unwrap_or("-").as_bytes() {
        match letter {
            b'K' => claimed.white_king = true,
            b'Q' => claimed.white_queen = true,
            b'k' => claimed.black_king = true,
            b'q' => claimed.black_queen = true,
            b'-' => {}
            _ => return None,
        }
    }
    let en_passant = match fields.next().unwrap_or("-") {
        "-" => None,
        square => Some(parse_square(square.as_bytes())?),
    };
    let halfmoves = fields.next().unwrap_or("0").parse::<u32>().ok()?;
    let fullmoves = fields.next().unwrap_or("1").parse::<u32>().ok()?;

    let none =
        Castling { white_king: false, white_queen: false, black_king: false, black_queen: false };
    let mut position =
        Position { cells, turn, castling: none, en_passant: None, halfmoves, fullmoves };
    if count_kings(&position, Color::White) != 1
        || count_kings(&position, Color::Black) != 1
        || has_pawn_on_last_ranks(&position)
        || position.in_check(turn.other())
    {
        return None;
    }
    position.castling = real_castling(&position, claimed);
    if let Some(square) = en_passant {
        if is_real_en_passant(&position, square) {
            position.en_passant = Some(square);
        }
    }
    Some(position)
}

pub fn write(position: &Position) -> String {
    let mut out = String::new();
    for row in 0..8 {
        let rank = 7 - row;
        let mut empty = 0;
        for file in 0..8 {
            match position.at(rank * 8 + file) {
                None => empty += 1,
                Some(piece) => {
                    if empty > 0 {
                        out.push((b'0' + empty) as char);
                        empty = 0;
                    }
                    let letter = letter_of(piece.kind);
                    out.push(match piece.color {
                        Color::White => letter.to_ascii_uppercase(),
                        Color::Black => letter,
                    });
                }
            }
        }
        if empty > 0 {
            out.push((b'0' + empty) as char);
        }
        if rank > 0 {
            out.push('/');
        }
    }
    out.push_str(if position.turn == Color::White { " w " } else { " b " });
    let rights = [
        (position.castling.white_king, 'K'),
        (position.castling.white_queen, 'Q'),
        (position.castling.black_king, 'k'),
        (position.castling.black_queen, 'q'),
    ];
    let mut any = false;
    for (has, letter) in rights {
        if has {
            out.push(letter);
            any = true;
        }
    }
    if !any {
        out.push('-');
    }
    out.push(' ');
    match position.en_passant {
        Some(square) => write_square(square, &mut out),
        None => out.push('-'),
    }
    out.push_str(&format!(" {} {}", position.halfmoves, position.fullmoves));
    out
}
