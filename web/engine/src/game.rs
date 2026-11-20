//! Game state management for Jungle (Dou Shou Qi).
//! Mirrors `src/game/game_state.py`.
//!
//! Owns the board state, move history, repetition detection and ply limit,
//! and selects the side to move. The human is always BOTTOM and the AI is
//! always TOP (matching the Python application); `human_first` controls who
//! moves first.

use crate::moves::Move;
use crate::piece::{sq, Piece, Player};
use crate::rules::{self, DEFAULT_PLY_LIMIT};
use std::collections::HashMap;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]

pub enum GameOutcome {
    Ongoing,
    Win(Player),
    Draw { reason: &'static str },
}

pub struct Game {
    pieces: HashMap<usize, Piece>,
    pub human_player: Player,
    pub ai_player: Player,
    pub human_first: bool,
    pub max_plies: u32,
    current_side: Player,
    history: Vec<Move>,
    position_counts: HashMap<rules::PositionKey, u32>,
    pub is_game_over: bool,
    pub winner: Option<Player>,
    pub draw_reason: Option<&'static str>,
}

impl Game {
    pub fn new(human_first: bool) -> Self {
        Self::with_limit(human_first, DEFAULT_PLY_LIMIT)
    }

    pub fn with_limit(human_first: bool, max_plies: u32) -> Self {
        let pieces: HashMap<usize, Piece> = crate::piece::create_initial_pieces()
            .into_iter()
            .map(|(c, r, p)| (sq(c, r), p))
            .collect();
        let mut game = Game {
            pieces,
            human_player: Player::Bottom,
            ai_player: Player::Top,
            human_first,
            max_plies,
            current_side: if human_first {
                Player::Bottom
            } else {
                Player::Top
            },
            history: Vec::new(),
            position_counts: HashMap::new(),
            is_game_over: false,
            winner: None,
            draw_reason: None,
        };
        let key = rules::position_key(&game.pieces, game.current_side);
        game.position_counts.insert(key, 1);
        game
    }

    pub fn reset(&mut self) {
        let fresh = Game::with_limit(self.human_first, self.max_plies);
        self.pieces = fresh.pieces;
        self.current_side = fresh.current_side;
        self.history = fresh.history;
        self.position_counts = fresh.position_counts;
        self.is_game_over = false;
        self.winner = None;
        self.draw_reason = None;
    }

    /// Read-only view of the board.
    pub fn pieces(&self) -> &HashMap<usize, Piece> {
        &self.pieces
    }

    pub fn current_side(&self) -> Player {
        self.current_side
    }

    pub fn history(&self) -> &[Move] {
        &self.history
    }

    pub fn ply_count(&self) -> usize {
        self.history.len()
    }

    /// Legal moves for the side to move. Empty when the game is over.
    pub fn legal_moves(&self) -> Vec<Move> {
        if self.is_game_over {
            return Vec::new();
        }
        rules::get_legal_moves(&self.pieces, self.current_side)
    }

    /// Attempt to make `m` for the side to move. Returns true on success.
    pub fn make_move(&mut self, m: &Move) -> bool {
        if self.is_game_over {
            return false;
        }
        let legal = rules::get_legal_moves(&self.pieces, self.current_side);
        if !legal.iter().any(|lm| lm == m) {
            return false;
        }
        self.apply_move_unchecked(m);
        true
    }

    /// Apply a move without legality checking. Caller must ensure legality.
    fn apply_move_unchecked(&mut self, m: &Move) {
        self.pieces = rules::apply_move(&self.pieces, m);
        self.history.push(*m);
        self.current_side = self.current_side.opponent();
        let key = rules::position_key(&self.pieces, self.current_side);
        *self.position_counts.entry(key).or_insert(0) += 1;
        self.check_winner();
        if !self.is_game_over {
            self.check_draw();
        }
    }

    fn check_winner(&mut self) {
        if let Some(winner) = rules::result(&self.pieces, self.current_side) {
            self.is_game_over = true;
            self.winner = Some(winner);
        }
    }

    fn check_draw(&mut self) {
        let key = rules::position_key(&self.pieces, self.current_side);
        if self.position_counts.get(&key).copied().unwrap_or(0) >= 3 {
            self.is_game_over = true;
            self.draw_reason = Some("repetition");
            return;
        }
        if self.history.len() as u32 >= self.max_plies {
            self.is_game_over = true;
            self.draw_reason = Some("ply_limit");
        }
    }

    /// Called when the side to move has no piece that can move — used by the
    /// UI when the rules engine reports no legal moves but no den/material
    /// winner was declared.
    pub fn force_no_moves_loss(&mut self) {
        if self.is_game_over {
            return;
        }
        self.is_game_over = true;
        self.winner = Some(self.current_side.opponent());
    }

    /// Outcome as a tagged enum for the UI layer.
    pub fn outcome(&self) -> GameOutcome {
        if let Some(w) = self.winner {
            return GameOutcome::Win(w);
        }
        if let Some(reason) = self.draw_reason {
            return GameOutcome::Draw { reason };
        }
        GameOutcome::Ongoing
    }
}
