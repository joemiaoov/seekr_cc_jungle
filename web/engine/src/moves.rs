//! Move type for `desktop-jungle-v2`.
//!
//! A move is `src → dst` square indices (0..62, `index = row * 7 + col`).
//! `is_capture` and `is_jump` are annotations for ordering/ordering only;
//! equality and hashing use the coordinates alone, matching the Arena
//! wire format (`ply-move { src, dst }`).

use std::fmt;

#[derive(Clone, Copy)]
pub struct Move {
    pub from: u8,
    pub to: u8,
    pub is_capture: bool,
    pub is_jump: bool,
}

impl Move {
    #[inline]
    pub fn new(from: u8, to: u8) -> Self {
        Move {
            from,
            to,
            is_capture: false,
            is_jump: false,
        }
    }

    #[inline]
    pub fn with_kind(from: u8, to: u8, is_capture: bool, is_jump: bool) -> Self {
        Move {
            from,
            to,
            is_capture,
            is_jump,
        }
    }

    /// Canonical wire form: the `(src, dst)` pair used by the Arena.
    #[inline]
    pub fn wire(&self) -> (u8, u8) {
        (self.from, self.to)
    }
}

impl PartialEq for Move {
    fn eq(&self, other: &Self) -> bool {
        self.from == other.from && self.to == other.to
    }
}

impl Eq for Move {}

impl std::hash::Hash for Move {
    fn hash<H: std::hash::Hasher>(&self, state: &mut H) {
        self.from.hash(state);
        self.to.hash(state);
    }
}

/// Total order required by the Arena: sorted by `(src, dst)`.
impl PartialOrd for Move {
    fn partial_cmp(&self, other: &Self) -> Option<std::cmp::Ordering> {
        Some(self.cmp(other))
    }
}

impl Ord for Move {
    fn cmp(&self, other: &Self) -> std::cmp::Ordering {
        self.from.cmp(&other.from).then(self.to.cmp(&other.to))
    }
}

impl fmt::Debug for Move {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let cap = if self.is_capture { 'x' } else { '-' };
        write!(
            f,
            "{}{}{}{}",
            self.from,
            cap,
            self.to,
            if self.is_jump { "j" } else { "" }
        )
    }
}

impl fmt::Display for Move {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}->{}", self.from, self.to)
    }
}
