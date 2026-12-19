//! The rules of chess. This is the crate whose correctness we intend to prove,
//! so it favours small, plain functions over speed.

pub mod attacks;
pub mod board;
pub mod fen;
pub mod moves;

pub use board::{Castling, Color, Kind, Move, Piece, Position, Square};
