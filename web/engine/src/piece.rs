//! Piece and side types for the `desktop-jungle-v2` rules profile.
//!
//! Board coordinates are squares `0..63`, where `index = row * 7 + col`,
//! `row` 0 is the top edge (blue's home) and `row` 8 the bottom (red's home).
//! Red moves first by default.

/// Sides. Red occupies the bottom three rows at the start, blue the top three.
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub enum Side {
    Red,
    Blue,
}

impl Side {
    #[inline]
    pub fn opponent(self) -> Side {
        match self {
            Side::Red => Side::Blue,
            Side::Blue => Side::Red,
        }
    }

    #[inline]
    pub fn as_str(self) -> &'static str {
        match self {
            Side::Red => "red",
            Side::Blue => "blue",
        }
    }
}

/// Animal kinds, ordered by ascending rank (rat weakest … elephant strongest).
#[derive(Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord, Debug)]
#[repr(u8)]
pub enum Animal {
    Rat = 1,
    Cat = 2,
    Dog = 3,
    Wolf = 4,
    Leopard = 5,
    Tiger = 6,
    Lion = 7,
    Elephant = 8,
}

impl Animal {
    pub const ALL: [Animal; 8] = [
        Animal::Rat,
        Animal::Cat,
        Animal::Dog,
        Animal::Wolf,
        Animal::Leopard,
        Animal::Tiger,
        Animal::Lion,
        Animal::Elephant,
    ];

    /// Rank 1 (rat) … 8 (elephant).
    #[inline]
    pub fn rank(self) -> u8 {
        self as u8
    }

    #[inline]
    pub fn from_rank(rank: u8) -> Option<Animal> {
        match rank {
            1 => Some(Animal::Rat),
            2 => Some(Animal::Cat),
            3 => Some(Animal::Dog),
            4 => Some(Animal::Wolf),
            5 => Some(Animal::Leopard),
            6 => Some(Animal::Tiger),
            7 => Some(Animal::Lion),
            8 => Some(Animal::Elephant),
            _ => None,
        }
    }
}

/// A piece on the board.
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct Piece {
    pub owner: Side,
    pub kind: Animal,
}

impl Piece {
    #[inline]
    pub fn new(owner: Side, kind: Animal) -> Self {
        Piece { owner, kind }
    }

    #[inline]
    pub fn rank(self) -> u8 {
        self.kind.rank()
    }
}

/// The opening setup, given verbatim by the `desktop-jungle-v2` profile
/// (`openingByAscendingRank`): squares listed in ascending rank order
/// rat, cat, dog, wolf, leopard, tiger, lion, elephant.
pub const RED_OPENING: [u8; 8] = [48, 50, 54, 44, 46, 56, 62, 42];
pub const BLUE_OPENING: [u8; 8] = [14, 12, 8, 18, 16, 6, 0, 20];

/// Initial board: `None` = empty square.
pub fn initial_board() -> [Option<Piece>; 63] {
    let mut board = [None; 63];
    for (i, &sq) in RED_OPENING.iter().enumerate() {
        board[sq as usize] = Some(Piece::new(Side::Red, Animal::ALL[i]));
    }
    for (i, &sq) in BLUE_OPENING.iter().enumerate() {
        board[sq as usize] = Some(Piece::new(Side::Blue, Animal::ALL[i]));
    }
    board
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn initial_board_matches_profile() {
        let board = initial_board();
        assert_eq!(board[48], Some(Piece::new(Side::Red, Animal::Rat)));
        assert_eq!(board[50], Some(Piece::new(Side::Red, Animal::Cat)));
        assert_eq!(board[54], Some(Piece::new(Side::Red, Animal::Dog)));
        assert_eq!(board[44], Some(Piece::new(Side::Red, Animal::Wolf)));
        assert_eq!(board[46], Some(Piece::new(Side::Red, Animal::Leopard)));
        assert_eq!(board[56], Some(Piece::new(Side::Red, Animal::Tiger)));
        assert_eq!(board[62], Some(Piece::new(Side::Red, Animal::Lion)));
        assert_eq!(board[42], Some(Piece::new(Side::Red, Animal::Elephant)));
        assert_eq!(board[14], Some(Piece::new(Side::Blue, Animal::Rat)));
        assert_eq!(board[12], Some(Piece::new(Side::Blue, Animal::Cat)));
        assert_eq!(board[8], Some(Piece::new(Side::Blue, Animal::Dog)));
        assert_eq!(board[18], Some(Piece::new(Side::Blue, Animal::Wolf)));
        assert_eq!(board[16], Some(Piece::new(Side::Blue, Animal::Leopard)));
        assert_eq!(board[6], Some(Piece::new(Side::Blue, Animal::Tiger)));
        assert_eq!(board[0], Some(Piece::new(Side::Blue, Animal::Lion)));
        assert_eq!(board[20], Some(Piece::new(Side::Blue, Animal::Elephant)));
        assert_eq!(board.iter().flatten().count(), 16);
    }
}
