//! WASM bindings for the Jungle (Dou Shou Qi) engine.
//!
//! The JS side talks to a single `JungleEngine` class. All complex data
//! crosses the boundary as JSON strings; moves in/out use `{from:{col,row},
//! to:{col,row}}` objects.

#![cfg_attr(not(target_arch = "wasm32"), allow(dead_code))]

#[cfg(target_arch = "wasm32")]
use wasm_bindgen::prelude::*;

pub mod board;
pub mod engine;
pub mod eval;
pub mod game;
pub mod moves;
pub mod piece;
pub mod rules;

use crate::game::{Game, GameOutcome};
use crate::moves::Move;
use crate::piece::unsq;
#[cfg(target_arch = "wasm32")]
use crate::engine::AiEngine;

fn piece_json(p: &piece::Piece) -> serde_json::Value {
    serde_json::json!({
        "type": p.piece_type.symbol().to_ascii_lowercase(),
        "rank": p.piece_type.rank(),
        "player": p.player.as_str(),
        "symbol": p.symbol(),
    })
}

fn move_json(m: &Move) -> serde_json::Value {
    serde_json::json!({
        "from": { "col": m.from_col, "row": m.from_row },
        "to": { "col": m.to_col, "row": m.to_row },
        "isJump": m.is_jump,
        "isCapture": m.is_capture,
    })
}

fn parse_move(from_col: u8, from_row: u8, to_col: u8, to_row: u8) -> Move {
    // is_jump / is_capture are annotations; identity is the four coordinates.
    Move::with_kind(from_col, from_row, to_col, to_row, false, false)
}

fn state_json(game: &Game) -> serde_json::Value {
    let mut pieces: Vec<serde_json::Value> = game
        .pieces()
        .iter()
        .map(|(&key, p)| {
            let (col, row) = unsq(key);
            let mut v = piece_json(p);
            v["col"] = serde_json::json!(col);
            v["row"] = serde_json::json!(row);
            v
        })
        .collect();
    pieces.sort_by_key(|v| (v["row"].as_u64().unwrap_or(0), v["col"].as_u64().unwrap_or(0)));

    let legal: Vec<serde_json::Value> = game.legal_moves().iter().map(move_json).collect();
    let history: Vec<serde_json::Value> = game.history().iter().map(move_json).collect();

    let (winner, draw_reason) = match game.outcome() {
        GameOutcome::Win(p) => (Some(p.as_str()), None),
        GameOutcome::Draw { reason } => (None, Some(reason)),
        GameOutcome::Ongoing => (None, None),
    };

    serde_json::json!({
        "pieces": pieces,
        "currentSide": game.current_side().as_str(),
        "humanPlayer": game.human_player.as_str(),
        "aiPlayer": game.ai_player.as_str(),
        "humanFirst": game.human_first,
        "isGameOver": game.is_game_over,
        "winner": winner,
        "drawReason": draw_reason,
        "plyCount": game.ply_count(),
        "history": history,
        "legalMoves": legal,
    })
}

#[cfg(target_arch = "wasm32")]
#[wasm_bindgen]
pub struct JungleEngine {
    game: Game,
}

#[cfg(target_arch = "wasm32")]
#[wasm_bindgen]
impl JungleEngine {
    #[wasm_bindgen(constructor)]
    pub fn new(human_first: bool) -> JungleEngine {
        JungleEngine {
            game: Game::new(human_first),
        }
    }

    /// Full state as a JSON string.
    #[wasm_bindgen(js_name = state)]
    pub fn state(&self) -> String {
        state_json(&self.game).to_string()
    }

    /// Legal moves for the side to move as a JSON array.
    #[wasm_bindgen(js_name = legalMoves)]
    pub fn legal_moves(&self) -> String {
        let moves: Vec<serde_json::Value> =
            self.game.legal_moves().iter().map(move_json).collect();
        serde_json::Value::Array(moves).to_string()
    }

    /// Attempt to make a move for the side to move.
    /// Returns the new state JSON, or `null` if the move was illegal.
    #[wasm_bindgen(js_name = makeMove)]
    pub fn make_move(&mut self, from_col: u8, from_row: u8, to_col: u8, to_row: u8) -> Option<String> {
        let m = parse_move(from_col, from_row, to_col, to_row);
        if self.game.make_move(&m) {
            Some(state_json(&self.game).to_string())
        } else {
            None
        }
    }

    /// Compute and apply the AI move. Returns JSON:
    /// `{"move": {...} | null, "state": {...}}`.
    /// `move` is null when the game is over or the AI has no legal move.
    #[wasm_bindgen(js_name = aiMove)]
    pub fn ai_move(&mut self, difficulty: &str) -> String {
        if self.game.is_game_over {
            return serde_json::json!({ "move": serde_json::Value::Null, "state": state_json(&self.game) })
                .to_string();
        }
        // The side to move may be either player (AI vs AI), so build the
        // engine for the current side rather than a fixed `ai_player`.
        let side = self.game.current_side();
        let mut ai = AiEngine::new(side, 4, 1000.0);
        if let Err(_) = ai.set_difficulty(difficulty) {
            // Unknown difficulty: fall back to medium.
            let _ = ai.set_difficulty("medium");
        }
        let pieces = self.game.pieces().clone();
        let chosen = ai.get_best_move(&pieces, None);
        let applied = match chosen {
            Some(m) => {
                // get_best_move was handed a clone; apply through the public
                // path so legality/draw bookkeeping stay consistent.
                self.game.make_move(&m)
            }
            None => false,
        };
        let applied_move = if applied { chosen } else { None };
        if applied_move.is_none() && !self.game.is_game_over {
            // Side to move has no legal move but the rules engine hasn't
            // flagged it (shouldn't happen) — force the loss.
            self.game.force_no_moves_loss();
        }
        serde_json::json!({
            "move": applied_move.map(|m| move_json(&m)).unwrap_or(serde_json::Value::Null),
            "state": state_json(&self.game),
        })
        .to_string()
    }

    /// Start a new game. `human_first` controls who moves first.
    #[wasm_bindgen(js_name = reset)]
    pub fn reset(&mut self, human_first: bool) {
        self.game = Game::new(human_first);
    }
}

#[cfg(not(target_arch = "wasm32"))]
#[allow(dead_code)]
pub use game::Game as NativeGame;
