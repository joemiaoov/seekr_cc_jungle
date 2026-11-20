//! Move type for Jungle (Dou Shou Qi).
//! Mirrors `src/game/move.py`.
//!
//! Move identity is the four coordinates only (`is_jump`/`is_capture` are
//! annotations), matching the Python dataclass where equality ignores them.

use serde::{Deserialize, Serialize};
use std::fmt;

#[derive(Clone, Copy, Serialize, Deserialize)]
pub struct Move {
    pub from_col: u8,
    pub from_row: u8,
    pub to_col: u8,
    pub to_row: u8,
    pub is_jump: bool,
    pub is_capture: bool,
}

impl Move {
    pub fn new(from_col: u8, from_row: u8, to_col: u8, to_row: u8) -> Self {
        Move { from_col, from_row, to_col, to_row, is_jump: false, is_capture: false }
    }

    pub fn with_kind(
        from_col: u8,
        from_row: u8,
        to_col: u8,
        to_row: u8,
        is_jump: bool,
        is_capture: bool,
    ) -> Self {
        Move { from_col, from_row, to_col, to_row, is_jump, is_capture }
    }

    /// Stable key for repetition / lookup (coordinates only).
    #[inline]
    pub fn coord_key(&self) -> u32 {
        ((self.from_col as u32) << 24)
            | ((self.from_row as u32) << 16)
            | ((self.to_col as u32) << 8)
            | (self.to_row as u32)
    }
}

impl PartialEq for Move {
    fn eq(&self, other: &Self) -> bool {
        self.from_col == other.from_col
            && self.from_row == other.from_row
            && self.to_col == other.to_col
            && self.to_row == other.to_row
    }
}

impl Eq for Move {}

impl std::hash::Hash for Move {
    fn hash<H: std::hash::Hasher>(&self, state: &mut H) {
        self.coord_key().hash(state);
    }
}

impl fmt::Debug for Move {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let jump = if self.is_jump { " (jump)" } else { "" };
        let cap = if self.is_capture { "x" } else { "-" };
        write!(
            f,
            "({},{}) {} ({},{}){}",
            self.from_col, self.from_row, cap, self.to_col, self.to_row, jump
        )
    }
}

impl fmt::Display for Move {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let cap = if self.is_capture { "x" } else { "-" };
        write!(
            f,
            "({},{}) {} ({},{})",
            self.from_col, self.from_row, cap, self.to_col, self.to_row
        )
    }
}
