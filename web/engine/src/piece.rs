//! Piece module for Jungle (Dou Shou Qi).
//! Mirrors `src/game/piece.py`.

use serde::{Deserialize, Serialize};
use std::fmt;

/// Piece types with their ranks (1-8).
#[derive(Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord, Serialize, Deserialize)]
#[repr(u8)]
pub enum PieceType {
    Rat = 1,
    Cat = 2,
    Dog = 3,
    Wolf = 4,
    Leopard = 5,
    Tiger = 6,
    Lion = 7,
    Elephant = 8,
}

impl PieceType {
    pub fn rank(self) -> u8 {
        self as u8
    }

    pub fn from_rank(rank: u8) -> Option<Self> {
        match rank {
            1 => Some(PieceType::Rat),
            2 => Some(PieceType::Cat),
            3 => Some(PieceType::Dog),
            4 => Some(PieceType::Wolf),
            5 => Some(PieceType::Leopard),
            6 => Some(PieceType::Tiger),
            7 => Some(PieceType::Lion),
            8 => Some(PieceType::Elephant),
            _ => None,
        }
    }

    pub fn symbol(self) -> &'static str {
        match self {
            PieceType::Rat => "R",
            PieceType::Cat => "C",
            PieceType::Dog => "D",
            PieceType::Wolf => "W",
            PieceType::Leopard => "P",
            PieceType::Tiger => "T",
            PieceType::Lion => "L",
            PieceType::Elephant => "E",
        }
    }

    pub fn chinese_name(self) -> &'static str {
        match self {
            PieceType::Rat => "鼠",
            PieceType::Cat => "貓",
            PieceType::Dog => "狗",
            PieceType::Wolf => "狼",
            PieceType::Leopard => "豹",
            PieceType::Tiger => "虎",
            PieceType::Lion => "獅",
            PieceType::Elephant => "象",
        }
    }

    pub fn all() -> [PieceType; 8] {
        [
            PieceType::Rat,
            PieceType::Cat,
            PieceType::Dog,
            PieceType::Wolf,
            PieceType::Leopard,
            PieceType::Tiger,
            PieceType::Lion,
            PieceType::Elephant,
        ]
    }
}

/// Player sides.
#[derive(Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, Debug)]
pub enum Player {
    Top,
    Bottom,
}

impl Player {
    pub fn opponent(self) -> Player {
        match self {
            Player::Top => Player::Bottom,
            Player::Bottom => Player::Top,
        }
    }

    /// 1 for TOP, 0 for BOTTOM — used by the position key.
    pub fn flag(self) -> u8 {
        match self {
            Player::Top => 1,
            Player::Bottom => 0,
        }
    }

    pub fn is_top(self) -> bool {
        matches!(self, Player::Top)
    }

    pub fn as_str(self) -> &'static str {
        match self {
            Player::Top => "top",
            Player::Bottom => "bottom",
        }
    }

    pub fn from_str(s: &str) -> Option<Player> {
        match s {
            "top" => Some(Player::Top),
            "bottom" => Some(Player::Bottom),
            _ => None,
        }
    }
}

impl fmt::Debug for PieceType {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{:?}", self.symbol())
    }
}

/// A piece on the board.
#[derive(Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct Piece {
    pub piece_type: PieceType,
    pub player: Player,
}

impl Piece {
    pub fn new(piece_type: PieceType, player: Player) -> Self {
        Piece { piece_type, player }
    }

    pub fn rank(&self) -> u8 {
        self.piece_type.rank()
    }

    pub fn symbol(&self) -> String {
        let s = self.piece_type.symbol();
        if self.player == Player::Top {
            s.to_uppercase()
        } else {
            s.to_lowercase()
        }
    }

    /// Determine if this piece can capture another piece.
    ///
    /// Standard rule set (mirrors the Python implementation):
    ///   - Higher rank captures lower rank; equal rank -> attacker wins.
    ///   - A piece standing on the opponent's trap square has effective rank 0.
    ///   - Rat captures the elephant, but only from a land square.
    ///   - The elephant can never capture the rat, unless the rat is standing
    ///     on the opponent's trap (handled by `defender_rank == 0`).
    ///   - A rat in the water cannot be captured by anything but another rat
    ///     in the water.
    pub fn can_capture(
        &self,
        other: &Piece,
        attacker_rank: Option<u8>,
        defender_rank: Option<u8>,
        attacker_in_water: bool,
        defender_in_water: bool,
    ) -> bool {
        let atk = attacker_rank.unwrap_or_else(|| self.rank());
        let dfn = defender_rank.unwrap_or_else(|| other.rank());

        // A rat in the water is only vulnerable to another rat in the water.
        if defender_in_water {
            return attacker_in_water && self.piece_type == PieceType::Rat;
        }

        // Defender is on the attacker's side's trap square -> effective rank 0.
        if dfn == 0 {
            return true;
        }

        // Rat takes the elephant, but not from the water.
        if self.piece_type == PieceType::Rat && other.piece_type == PieceType::Elephant {
            return !attacker_in_water;
        }

        // Elephant never takes a rat.
        if self.piece_type == PieceType::Elephant && other.piece_type == PieceType::Rat {
            return false;
        }

        atk >= dfn
    }
}

/// Create the initial piece layout. Coordinates are (col, row), col 1-7, row 1-9.
/// Keys are encoded as `col * 16 + row` for a compact integer key.
pub fn create_initial_pieces() -> Vec<(u8, u8, Piece)> {
    let top = Player::Top;
    let bottom = Player::Bottom;
    let mut pieces: Vec<(u8, u8, Piece)> = vec![
        // TOP PLAYER (rows 7-9)
        (1, 9, Piece::new(PieceType::Lion, top)),
        (7, 9, Piece::new(PieceType::Tiger, top)),
        (2, 8, Piece::new(PieceType::Dog, top)),
        (6, 8, Piece::new(PieceType::Cat, top)),
        (1, 7, Piece::new(PieceType::Rat, top)),
        (3, 7, Piece::new(PieceType::Leopard, top)),
        (5, 7, Piece::new(PieceType::Wolf, top)),
        (7, 7, Piece::new(PieceType::Elephant, top)),
        // BOTTOM PLAYER (rows 1-3)
        (1, 3, Piece::new(PieceType::Elephant, bottom)),
        (3, 3, Piece::new(PieceType::Wolf, bottom)),
        (5, 3, Piece::new(PieceType::Leopard, bottom)),
        (7, 3, Piece::new(PieceType::Rat, bottom)),
        (2, 2, Piece::new(PieceType::Cat, bottom)),
        (6, 2, Piece::new(PieceType::Dog, bottom)),
        (1, 1, Piece::new(PieceType::Tiger, bottom)),
        (7, 1, Piece::new(PieceType::Lion, bottom)),
    ];
    pieces.sort_by_key(|&(c, r, _)| (c, r));
    pieces
}

/// Compact square index: `col * 16 + row` (col 1-7, row 1-9).
#[inline]
pub fn sq(col: u8, row: u8) -> usize {
    (col as usize) * 16 + row as usize
}

/// Decode a compact square index back into (col, row).
#[inline]
pub fn unsq(index: usize) -> (u8, u8) {
    ((index / 16) as u8, (index % 16) as u8)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn initial_layout_has_16_pieces() {
        let pieces = create_initial_pieces();
        assert_eq!(pieces.len(), 16);
        let tops = pieces.iter().filter(|(_, _, p)| p.player == Player::Top).count();
        let bottoms = pieces.iter().filter(|(_, _, p)| p.player == Player::Bottom).count();
        assert_eq!(tops, 8);
        assert_eq!(bottoms, 8);
    }

    #[test]
    fn rat_beats_elephant_on_land() {
        let rat = Piece::new(PieceType::Rat, Player::Top);
        let elephant = Piece::new(PieceType::Elephant, Player::Bottom);
        assert!(rat.can_capture(&elephant, None, None, false, false));
        assert!(!rat.can_capture(&elephant, None, None, true, false));
        assert!(!elephant.can_capture(&rat, None, None, false, false));
    }

    #[test]
    fn trap_rank_zero_allows_capture() {
        let rat = Piece::new(PieceType::Rat, Player::Top);
        let elephant = Piece::new(PieceType::Elephant, Player::Bottom);
        assert!(elephant.can_capture(&rat, None, Some(0), false, false));
    }

    #[test]
    fn water_rat_only_capturable_by_water_rat() {
        let rat = Piece::new(PieceType::Rat, Player::Top);
        let land_rat = Piece::new(PieceType::Rat, Player::Bottom);
        let tiger = Piece::new(PieceType::Tiger, Player::Bottom);
        assert!(rat.can_capture(&rat, None, None, true, true));
        assert!(!tiger.can_capture(&rat, None, None, false, true));
        assert!(!land_rat.can_capture(&rat, None, None, false, true));
    }

    #[test]
    fn equal_rank_attacker_wins() {
        let cat_a = Piece::new(PieceType::Cat, Player::Top);
        let cat_b = Piece::new(PieceType::Cat, Player::Bottom);
        assert!(cat_a.can_capture(&cat_b, None, None, false, false));
    }
}
