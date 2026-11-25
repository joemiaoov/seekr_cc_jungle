//! Referee for `desktop-jungle-v2`: game state, move commitment and
//! adjudication.
//!
//! Adjudication order (profile `terminalOrder`):
//!   1. den            — the mover entered the enemy den; mover wins.
//!   2. elimination    — the opponent has no pieces left; mover wins.
//!   3. immobilization — the opponent has no legal move; mover wins.
//!   4. repetition     — the position (incl. side to move) has now occurred
//!                       three times; drawn.
//!   5. no-capture     — 100 consecutive plies without a capture; drawn.
//!
//! Forfeits (timeout / trap / invalid move) are recorded externally by the
//! referee that observed the fault via [`Game::forfeit`]; they bump `rev` but
//! add no history entry.
//!
//! After any committed move — including one that ends the game — `to_play`
//! is the opponent of the mover. The board is otherwise left untouched at
//! terminal time.

use std::collections::HashMap;

use crate::board::enemy_den;
use crate::moves::Move;
use crate::piece::{initial_board, Piece, Side};
use crate::rules::{self, PositionKey};

pub const NO_CAPTURE_LIMIT: u32 = 100;
pub const REPETITION_LIMIT: u32 = 3;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Status {
    Playing,
    Won,
    Drawn,
    Forfeited,
}

impl Status {
    pub fn as_str(self) -> &'static str {
        match self {
            Status::Playing => "playing",
            Status::Won => "won",
            Status::Drawn => "drawn",
            Status::Forfeited => "forfeited",
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Reason {
    None,
    Den,
    Elimination,
    Immobilization,
    Repetition,
    NoCapture,
    Timeout,
    Trap,
    InvalidMove,
}

impl Reason {
    pub fn as_str(self) -> &'static str {
        match self {
            Reason::None => "",
            Reason::Den => "den",
            Reason::Elimination => "elimination",
            Reason::Immobilization => "immobilization",
            Reason::Repetition => "repetition",
            Reason::NoCapture => "no-capture",
            Reason::Timeout => "timeout",
            Reason::Trap => "trap",
            Reason::InvalidMove => "invalid-move",
        }
    }
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Committed {
    pub mv: Move,
    pub rev: u64,
    pub status: Status,
    pub winner: Option<Side>,
    pub reason: Reason,
}

#[derive(Clone)]
pub struct Game {
    board: [Option<Piece>; 63],
    to_play: Side,
    first: Side,
    rev: u64,
    no_capture_plies: u32,
    history: Vec<(u8, u8)>,
    position_counts: HashMap<PositionKey, u32>,
    status: Status,
    winner: Option<Side>,
    reason: Reason,
}

impl Game {
    pub fn new(first: Side) -> Self {
        let board = initial_board();
        let mut position_counts = HashMap::new();
        position_counts.insert(rules::position_key(&board, first), 1);
        Game {
            board,
            to_play: first,
            first,
            rev: 0,
            no_capture_plies: 0,
            history: Vec::new(),
            position_counts,
            status: Status::Playing,
            winner: None,
            reason: Reason::None,
        }
    }

    /// Reconstruct a game from an authoritative snapshot (as supplied by the
    /// Arena). The move history is replayed from the opening so repetition
    /// counts are exact; the snapshot's board is then trusted as the truth.
    pub fn from_snapshot(
        board: [Option<Piece>; 63],
        first: Side,
        to_play: Side,
        rev: u64,
        no_capture_plies: u32,
        history: &[(u8, u8)],
        status: Status,
        winner: Option<Side>,
        reason: Reason,
    ) -> Self {
        // Replay to rebuild repetition counts and validate consistency.
        let mut replay = Self::new(first);
        for &(src, dst) in history {
            let mv = Move::new(src, dst);
            // Illegal history entry: stop replaying; we still adopt the snapshot board.
            if replay.make_move(&mv).is_none() {
                break;
            }
        }
        let counts_match = replay.board == board && replay.to_play == to_play;
        if !counts_match {
            // Snapshot inconsistent with history: reseed counts with just the
            // current position so repetition logic remains sane.
            let mut counts = HashMap::new();
            counts.insert(rules::position_key(&board, to_play), 1);
            replay.position_counts = counts;
        } else {
            // Replay ends with to_play == next mover and matching board.
        }
        Game {
            board,
            to_play,
            first,
            rev,
            no_capture_plies,
            history: history.to_vec(),
            position_counts: replay.position_counts,
            status,
            winner,
            reason,
        }
    }

    pub fn board(&self) -> &[Option<Piece>; 63] {
        &self.board
    }
    pub fn to_play(&self) -> Side {
        self.to_play
    }
    pub fn first_side(&self) -> Side {
        self.first
    }
    pub fn rev(&self) -> u64 {
        self.rev
    }
    pub fn no_capture_plies(&self) -> u32 {
        self.no_capture_plies
    }
    pub fn history(&self) -> &[(u8, u8)] {
        &self.history
    }
    pub fn status(&self) -> Status {
        self.status
    }
    pub fn winner(&self) -> Option<Side> {
        self.winner
    }
    pub fn reason(&self) -> Reason {
        self.reason
    }
    pub fn is_terminal(&self) -> bool {
        self.status != Status::Playing
    }

    /// Legal moves for the side to move (empty when the game is terminal),
    /// sorted by `(src, dst)` as required by the Arena.
    pub fn legal_moves(&self) -> Vec<Move> {
        if self.is_terminal() {
            return Vec::new();
        }
        rules::legal_moves(&self.board, self.to_play)
    }

    /// Commit a move. Returns `None` if the game is over or the move is illegal.
    pub fn make_move(&mut self, mv: &Move) -> Option<Committed> {
        if self.is_terminal() {
            return None;
        }
        let legal = rules::legal_moves(&self.board, self.to_play);
        if !legal.contains(mv) {
            return None;
        }
        let mover = self.to_play;
        let capture = self.board[mv.to as usize].is_some();
        let den_entry = mv.to == enemy_den(mover);

        self.board = rules::apply_move(&self.board, mv);
        self.rev += 1;
        self.history.push(mv.wire());
        self.no_capture_plies = if capture {
            0
        } else {
            self.no_capture_plies + 1
        };
        // Side to move flips to the opponent even when terminal.
        self.to_play = mover.opponent();

        let mut status = Status::Playing;
        let mut winner = None;
        let mut reason = Reason::None;

        // 1. den
        if den_entry {
            status = Status::Won;
            winner = Some(mover);
            reason = Reason::Den;
        }
        // 2. elimination
        else if !self.board.iter().flatten().any(|p| p.owner == self.to_play) {
            status = Status::Won;
            winner = Some(mover);
            reason = Reason::Elimination;
        }
        // 3. immobilization
        else if rules::legal_moves(&self.board, self.to_play).is_empty() {
            status = Status::Won;
            winner = Some(mover);
            reason = Reason::Immobilization;
        }
        // 4. repetition (count includes the position just reached)
        else {
            let key = rules::position_key(&self.board, self.to_play);
            let count = {
                let entry = self.position_counts.entry(key).or_insert(0);
                *entry += 1;
                *entry
            };
            if count >= REPETITION_LIMIT as u32 {
                status = Status::Drawn;
                reason = Reason::Repetition;
            }
            // 5. no-capture
            else if self.no_capture_plies >= NO_CAPTURE_LIMIT {
                status = Status::Drawn;
                reason = Reason::NoCapture;
            }
        }

        self.status = status;
        self.winner = winner;
        self.reason = reason;

        Some(Committed {
            mv: *mv,
            rev: self.rev,
            status,
            winner,
            reason,
        })
    }

    /// Record an externally-observed forfeit. Bumps `rev`, adds no history.
    pub fn forfeit(&mut self, loser: Side, reason: Reason) {
        if self.is_terminal() {
            return;
        }
        self.status = Status::Forfeited;
        self.winner = Some(loser.opponent());
        self.reason = reason;
        self.rev += 1;
    }

    /// Force-set position counts (used by tests).
    pub fn position_occurrences(&self, side_to_move: Side) -> u32 {
        let key = rules::position_key(&self.board, side_to_move);
        self.position_counts.get(&key).copied().unwrap_or(0)
    }

    /// Snapshot of the repetition table (every reached position incl. opening).
    pub fn position_counts(&self) -> std::collections::HashMap<PositionKey, u32> {
        self.position_counts.clone()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::moves::Move;
    use crate::piece::{Animal, Piece, Side};

    fn mv(from: u8, to: u8) -> Move {
        Move::new(from, to)
    }

    #[test]
    fn opening_handshake() {
        let mut game = Game::new(Side::Red);
        assert_eq!(game.rev(), 0);
        assert_eq!(game.status(), Status::Playing);
        let legal = game.legal_moves();
        assert_eq!(legal.len(), 24);
        // Index 0 of the (src,dst)-sorted list.
        assert_eq!(legal[0].wire(), (42, 35));
        assert_eq!(legal[23].wire(), (62, 61));
        let committed = game.make_move(&mv(42, 35)).expect("42->35 is legal");
        assert_eq!(game.rev(), 1);
        assert_eq!(game.board()[42], None);
        assert_eq!(
            game.board()[35],
            Some(Piece::new(Side::Red, Animal::Elephant))
        );
        assert_eq!(game.no_capture_plies(), 1);
        assert_eq!(game.history(), &[(42, 35)]);
        assert_eq!(game.to_play(), Side::Blue);
        assert_eq!(committed.status, Status::Playing);
    }

    #[test]
    fn blue_first_opening_index_zero() {
        let game = Game::new(Side::Blue);
        let legal = game.legal_moves();
        assert_eq!(legal.len(), 24);
        assert_eq!(legal[0].wire(), (0, 1));
    }

    #[test]
    fn den_entry_wins_immediately() {
        // Put a red lion adjacent to the blue den (3): red lion on 10.
        let mut game = Game::new(Side::Red);
        game.board = [None; 63];
        game.board[10] = Some(Piece::new(Side::Red, Animal::Lion));
        game.board[55] = Some(Piece::new(Side::Blue, Animal::Rat));
        game.position_counts.clear();
        game.position_counts
            .insert(rules::position_key(&game.board, Side::Red), 1);
        let committed = game.make_move(&mv(10, 3)).expect("den entry must be legal");
        assert_eq!(committed.status, Status::Won);
        assert_eq!(committed.winner, Some(Side::Red));
        assert_eq!(committed.reason, Reason::Den);
        assert_eq!(game.to_play(), Side::Blue); // flips even when terminal
    }

    #[test]
    fn elimination_wins() {
        let mut game = Game::new(Side::Red);
        game.board = [None; 63];
        game.board[42] = Some(Piece::new(Side::Red, Animal::Lion));
        game.board[35] = Some(Piece::new(Side::Blue, Animal::Rat));
        game.position_counts.clear();
        game.position_counts
            .insert(rules::position_key(&game.board, Side::Red), 1);
        let committed = game.make_move(&mv(42, 35)).expect("capture is legal");
        assert_eq!(committed.status, Status::Won);
        assert_eq!(committed.winner, Some(Side::Red));
        assert_eq!(committed.reason, Reason::Elimination);
    }

    #[test]
    fn no_capture_draw_at_100() {
        let mut game = Game::new(Side::Red);
        game.no_capture_plies = 99;
        // Make a quiet move: 48 (red rat) -> 47? 47 is adjacent, free.
        // Verify 47 is free in the opening: blue pieces are rows 0-2 (0..20), red rows 6-8. OK.
        let committed = game
            .make_move(&mv(48, 47))
            .expect("quiet move must be legal");
        assert_eq!(game.no_capture_plies(), 100);
        assert_eq!(committed.status, Status::Drawn);
        assert_eq!(committed.reason, Reason::NoCapture);
    }

    #[test]
    fn capture_resets_no_capture_counter() {
        let mut game = Game::new(Side::Red);
        game.no_capture_plies = 57;
        game.board = [None; 63];
        game.board[42] = Some(Piece::new(Side::Red, Animal::Lion));
        game.board[35] = Some(Piece::new(Side::Blue, Animal::Rat));
        game.position_counts.clear();
        game.position_counts
            .insert(rules::position_key(&game.board, Side::Red), 1);
        let committed = game.make_move(&mv(42, 35)).expect("capture must be legal");
        assert_eq!(game.no_capture_plies(), 0);
        assert_eq!(committed.status, Status::Won); // elimination (capture of last blue piece)
    }

    #[test]
    fn repetition_draw_on_third_occurrence() {
        // Shuttle two pieces back and forth to force a threefold repetition.
        let mut game = Game::new(Side::Red);
        let seq = [
            (48, 47), // R rat up
            (14, 15), // B rat down
            (47, 48), // R rat back
            (15, 14), // B rat back
        ];
        // After one full cycle the opening position (incl. side to move red)
        // has occurred twice. Cycle again to reach three occurrences.
        for round in 0..2 {
            for &(f, t) in &seq {
                let before = game.status();
                let committed = game.make_move(&mv(f, t));
                assert_eq!(before, Status::Playing);
                if let Some(c) = committed {
                    if c.status == Status::Drawn {
                        assert_eq!(c.reason, Reason::Repetition);
                        return; // repetition reached — success
                    }
                }
            }
            let _ = round;
        }
        // After two cycles (8 plies): opening seen 3 times? Let's check counts.
        assert_eq!(game.status(), Status::Drawn);
        assert_eq!(game.reason(), Reason::Repetition);
    }

    #[test]
    fn immobilization_is_a_win_for_the_mover() {
        // Blue cat (2) at 45 (row 6, col 3; land). Surround it with red wolves
        // (4) on all four land neighbours: 38, 52, 44, 46. Cat cannot capture
        // a wolf and has nowhere else to go. A red rat waits at 49 (row 7, col 0,
        // adjacent to 56) for the quiet move 49 -> 56.
        let mut game = Game::new(Side::Red);
        game.board = [None; 63];
        game.board[45] = Some(Piece::new(Side::Blue, Animal::Cat));
        game.board[38] = Some(Piece::new(Side::Red, Animal::Wolf));
        game.board[52] = Some(Piece::new(Side::Red, Animal::Wolf)); // own trap: no effect for red
        game.board[44] = Some(Piece::new(Side::Red, Animal::Wolf));
        game.board[46] = Some(Piece::new(Side::Red, Animal::Wolf));
        game.board[49] = Some(Piece::new(Side::Red, Animal::Rat));
        game.to_play = Side::Red;
        game.position_counts.clear();
        game.position_counts
            .insert(rules::position_key(&game.board, Side::Red), 1);
        let committed = game.make_move(&mv(49, 56)).expect("quiet move legal");
        assert_eq!(committed.reason, Reason::Immobilization);
        assert_eq!(committed.status, Status::Won);
        assert_eq!(committed.winner, Some(Side::Red));
    }

    #[test]
    fn forfeit_bumps_rev_without_history() {
        let mut game = Game::new(Side::Red);
        game.forfeit(Side::Blue, Reason::Timeout);
        assert_eq!(game.status(), Status::Forfeited);
        assert_eq!(game.winner(), Some(Side::Red));
        assert_eq!(game.reason(), Reason::Timeout);
        assert_eq!(game.rev(), 1);
        assert!(game.history().is_empty());
    }

    #[test]
    fn to_play_flips_even_when_terminal() {
        let mut game = Game::new(Side::Red);
        game.board = [None; 63];
        game.board[10] = Some(Piece::new(Side::Red, Animal::Lion));
        game.board[55] = Some(Piece::new(Side::Blue, Animal::Rat));
        game.position_counts.clear();
        game.position_counts
            .insert(rules::position_key(&game.board, Side::Red), 1);
        let _ = game.make_move(&mv(10, 3));
        assert_eq!(game.to_play(), Side::Blue);
        assert_eq!(game.legal_moves(), Vec::new()); // terminal: no moves
    }
}
