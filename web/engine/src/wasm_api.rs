//! Standalone (in-browser) binding for the engine.
//!
//! This module is only compiled with the `standalone` feature — the Arena
//! component never sees it, so the shipped component stays free of
//! wasm-bindgen and of any clock. It re-exposes the engine to JavaScript as
//! the `JungleEngine` class the standalone web UI talks to.
//!
//! The JSON protocol matches the legacy web build so the front end keeps a
//! stable contract:
//!
//!   * coordinates are 1-based `{col, row}` with row 1 at the bottom of the
//!     screen (red's home edge); the engine stores 0-based `row*7+col` with
//!     row 0 at the top (blue's home edge). `ROW_UI = 9 - row_engine`.
//!   * sides are `'bottom'` (red, moves first by default) and `'top'` (blue).
//!   * piece types are single lowercase letters: r c d w p t l e.
//!   * `state` carries `{pieces, currentSide, legalMoves, history, isGameOver,
//!     winner, drawReason, plyCount}` (plus `humanFirst`/`isHumanFirst` is not
//!     repeated — the UI tracks that itself).
//!
//! All JSON is built by hand; the shipped artifact must not pull in serde.

use std::fmt::Write as _;

use wasm_bindgen::prelude::*;

use crate::engine;
use crate::game::{Game, Reason, Status};
use crate::moves::Move;
use crate::piece::{Animal, Side};

/// Hard wall-clock budget for a single AI move, measured with
/// `js_sys::Date::now()` at the moment the search starts. The binding asks
/// for at most this many milliseconds; the JS side is expected to enforce the
/// same 1-second cap and remains the final authority.
const AI_DEADLINE_MS: f64 = 900.0;

/// Node budgets per difficulty tier (backstops to the wall clock).
fn difficulty_budget(difficulty: &str) -> u64 {
    match difficulty {
        "easy" => engine::EASY_NODE_BUDGET,
        "hard" => engine::HARD_NODE_BUDGET,
        // Unknown difficulties fall back to medium, matching the legacy UI.
        _ => engine::MEDIUM_NODE_BUDGET,
    }
}

fn ui_col(engine_col: u8) -> u8 {
    engine_col + 1
}

fn ui_row(engine_row: u8) -> u8 {
    9 - engine_row
}

fn side_to_ui(side: Side) -> &'static str {
    match side {
        Side::Red => "bottom",
        Side::Blue => "top",
    }
}

fn type_char(kind: Animal) -> char {
    // rank order: rat cat dog wolf leopard tiger lion elephant
    match kind {
        Animal::Rat => 'r',
        Animal::Cat => 'c',
        Animal::Dog => 'd',
        Animal::Wolf => 'w',
        Animal::Leopard => 'p',
        Animal::Tiger => 't',
        Animal::Lion => 'l',
        Animal::Elephant => 'e',
    }
}

fn move_json(m: &Move) -> String {
    let (er, ec) = (m.from / 7, m.from % 7);
    let (tr, tc) = (m.to / 7, m.to % 7);
    format!(
        "{{\"from\":{{\"col\":{},\"row\":{}}},\"to\":{{\"col\":{},\"row\":{}}},\"isCapture\":{},\"isJump\":{}}}",
        ui_col(ec),
        ui_row(er),
        ui_col(tc),
        ui_row(tr),
        m.is_capture,
        m.is_jump
    )
}

/// Escape-free JSON string for a side-derived token (all our tokens are
/// plain ASCII words, but keep the writer honest).
fn push_escaped(out: &mut String, s: &str) {
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            c if (c as u32) < 0x20 => {
                let _ = write!(out, "\\u{:04x}", c as u32);
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

fn draw_reason_json(reason: Reason) -> &'static str {
    match reason {
        Reason::NoCapture => "\"ply_limit\"",
        Reason::Repetition => "\"repetition\"",
        _ => "null",
    }
}

fn status_fields(game: &Game) -> (bool, String, String) {
    let is_over = game.is_terminal();
    let winner = match game.winner() {
        Some(Side::Red) => "\"bottom\"".to_string(),
        Some(Side::Blue) => "\"top\"".to_string(),
        None => "null".to_string(),
    };
    let draw = if game.status() == Status::Drawn {
        draw_reason_json(game.reason()).to_string()
    } else {
        "null".to_string()
    };
    (is_over, winner, draw)
}

/// Serialise the full state. Legal moves are annotated (`isCapture`,
/// `isJump`) by probing the rules module for this exact position.
fn state_json(game: &Game) -> String {
    let mut out = String::with_capacity(2048);
    out.push_str("{\"pieces\":[");
    let mut first = true;
    for idx in 0..63usize {
        let Some(piece) = game.board()[idx] else {
            continue;
        };
        if !first {
            out.push(',');
        }
        first = false;
        let (er, ec) = ((idx / 7) as u8, (idx % 7) as u8);
        let _ = write!(
            out,
            "{{\"col\":{},\"row\":{},\"player\":\"{}\",\"type\":\"{}\"}}",
            ui_col(ec),
            ui_row(er),
            side_to_ui(piece.owner),
            type_char(piece.kind)
        );
    }
    out.push_str("],\"currentSide\":");
    push_escaped(&mut out, side_to_ui(game.to_play()));
    out.push_str(",\"legalMoves\":[");
    let legal = game.legal_moves();
    for (i, mv) in legal.iter().enumerate() {
        if i > 0 {
            out.push(',');
        }
        out.push_str(&move_json(mv));
    }
    out.push_str("],\"history\":[");
    // Annotate history (isCapture / isJump) by replaying from the opening.
    let mut replay = Game::new(game.first_side());
    let mut annotated = Vec::with_capacity(game.history().len());
    for &(src, dst) in game.history() {
        let annotated_move = replay
            .legal_moves()
            .into_iter()
            .find(|m| m.from == src && m.to == dst);
        match annotated_move {
            Some(mv) => {
                annotated.push(move_json(&mv));
                replay.make_move(&mv);
            }
            None => {
                // History inconsistent with replay (should not happen); emit a
                // bare coordinate pair so the UI can still render it.
                annotated.push(format!(
                    "{{\"from\":{{\"col\":{},\"row\":{}}},\"to\":{{\"col\":{},\"row\":{}}},\"isCapture\":false,\"isJump\":false}}",
                    ui_col(src % 7),
                    ui_row(src / 7),
                    ui_col(dst % 7),
                    ui_row(dst / 7)
                ));
                break;
            }
        }
    }
    for (i, m) in annotated.iter().enumerate() {
        if i > 0 {
            out.push(',');
        }
        out.push_str(m);
    }
    let (is_over, winner, draw) = status_fields(game);
    out.push_str("],\"isGameOver\":");
    out.push_str(if is_over { "true" } else { "false" });
    out.push_str(",\"winner\":");
    out.push_str(&winner);
    out.push_str(",\"drawReason\":");
    out.push_str(&draw);
    let _ = write!(out, ",\"plyCount\":{}}}", game.rev());
    out
}

fn legal_move_at(game: &Game, engine_from: u8, engine_to: u8) -> Option<Move> {
    game.legal_moves()
        .into_iter()
        .find(|m| m.from == engine_from && m.to == engine_to)
}

#[wasm_bindgen]
pub struct JungleEngine {
    game: Game,
    /// Snapshots taken before every applied move, used by `undo`.
    undo_stack: Vec<Game>,
}

#[wasm_bindgen]
impl JungleEngine {
    #[wasm_bindgen(constructor)]
    pub fn new(human_first: bool) -> JungleEngine {
        JungleEngine {
            game: Game::new(if human_first { Side::Red } else { Side::Blue }),
            undo_stack: Vec::new(),
        }
    }

    /// Start a fresh game. `human_first` = red (bottom) moves first.
    #[wasm_bindgen(js_name = reset)]
    pub fn reset(&mut self, human_first: bool) {
        self.game = Game::new(if human_first { Side::Red } else { Side::Blue });
        self.undo_stack.clear();
    }

    /// Full state as a JSON string.
    #[wasm_bindgen(js_name = state)]
    pub fn state(&self) -> String {
        state_json(&self.game)
    }

    /// Legal moves for the side to move as a JSON array.
    #[wasm_bindgen(js_name = legalMoves)]
    pub fn legal_moves(&self) -> String {
        let legal = self.game.legal_moves();
        let mut out = String::with_capacity(32 + legal.len() * 96);
        out.push('[');
        for (i, m) in legal.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push_str(&move_json(m));
        }
        out.push(']');
        out
    }

    /// Attempt to apply a human move. Returns the new state JSON, or `null`
    /// (JS `undefined` via `Option`) when the move is illegal.
    #[wasm_bindgen(js_name = makeMove)]
    pub fn make_move(
        &mut self,
        from_col: i32,
        from_row: i32,
        to_col: i32,
        to_row: i32,
    ) -> Option<String> {
        let (fx, tx) = ui_to_engine(from_col, from_row, to_col, to_row)?;
        let mv = legal_move_at(&self.game, fx, tx)?;
        self.undo_stack.push(self.game.clone());
        match self.game.make_move(&mv) {
            Some(_) => Some(state_json(&self.game)),
            None => {
                self.undo_stack.pop();
                None
            }
        }
    }

    /// Compute and apply the AI move. Returns JSON:
    /// `{"move": {…} | null, "state": {…}}`. `move` is null when the game is
    /// over or no legal move exists.
    #[wasm_bindgen(js_name = aiMove)]
    pub fn ai_move(&mut self, difficulty: &str) -> String {
        if self.game.is_terminal() {
            return format!("{{\"move\":null,\"state\":{}}}", state_json(&self.game));
        }
        let side = self.game.to_play();
        let legal = self.game.legal_moves();
        if legal.is_empty() {
            return format!("{{\"move\":null,\"state\":{}}}", state_json(&self.game));
        }
        let budget = (difficulty_budget(difficulty) as u32).max(1);
        let seed = 0x5EED_CAFE_u32 ^ ((self.game.rev() as u32).wrapping_mul(0x9E37_79B1));
        let counts = self.game.position_counts();
        let deadline = Some(js_sys::Date::now() + AI_DEADLINE_MS);
        let chosen = engine::search_best_move_with_deadline(
            self.game.board(),
            side,
            &counts,
            seed,
            budget,
            deadline,
        )
        .unwrap_or_else(|| legal[0]);

        self.undo_stack.push(self.game.clone());
        let applied = self.game.make_move(&chosen).is_some();
        if !applied {
            self.undo_stack.pop();
        }
        let mv = if applied { Some(&chosen) } else { None };
        format!(
            "{{\"move\":{},\"state\":{}}}",
            mv.map(move_json).unwrap_or_else(|| "null".to_string()),
            state_json(&self.game)
        )
    }

    /// Undo. `mode` is either `"ai"` (pop exactly one ply — the AI's reply)
    /// or `"human"` (pop plies until it is red's — the human's — turn again,
    /// or the stack is empty). Returns the restored state JSON, or `null`
    /// when there was nothing to undo.
    #[wasm_bindgen(js_name = undo)]
    pub fn undo(&mut self, mode: &str) -> Option<String> {
        if mode == "ai" {
            match self.undo_stack.pop() {
                Some(prev) => {
                    self.game = prev;
                    Some(state_json(&self.game))
                }
                None => None,
            }
        } else {
            let mut popped = 0usize;
            loop {
                if self.undo_stack.is_empty() || popped >= 2 {
                    break;
                }
                let prev = self.undo_stack.pop().expect("stack non-empty");
                self.game = prev;
                popped += 1;
                if self.game.to_play() == Side::Red {
                    break;
                }
            }
            if popped == 0 {
                None
            } else {
                Some(state_json(&self.game))
            }
        }
    }
}

/// UI (1-based, col 1..7, row 1..9 with row 1 at the bottom = red's home)
/// -> engine (0-based, row 0 at the top = blue's home).
/// Returns `(from_idx, to_idx)` or `None` when any coordinate is out of range.
fn ui_to_engine(from_col: i32, from_row: i32, to_col: i32, to_row: i32) -> Option<(u8, u8)> {
    fn conv(col: i32, row: i32) -> Option<u8> {
        if !(1..=7).contains(&col) || !(1..=9).contains(&row) {
            return None;
        }
        let c = (col - 1) as u8;
        let r = (9 - row) as u8;
        Some(r * 7 + c)
    }
    let f = conv(from_col, from_row)?;
    let t = conv(to_col, to_row)?;
    Some((f, t))
}

#[cfg(test)]
mod tests {
    use super::*;

    // NOTE: native tests cannot exercise wasm-bindgen imports, but every
    // method body below only calls into engine code plus `js_sys::Date::now`
    // (via the deadline). `js_sys::Date::now` on non-wasm targets panics, so
    // tests steer around `ai_move` / `now_ms` and cover the JSON surface.

    #[test]
    fn state_json_opening_is_valid_json_with_expected_fields() {
        let engine = JungleEngine::new(true);
        let s = engine.state();
        let v: serde_json::Value = serde_json::from_str(&s).expect("state is valid JSON");
        assert_eq!(v["currentSide"], "bottom");
        assert_eq!(v["isGameOver"], false);
        assert_eq!(v["plyCount"], 0);
        assert_eq!(v["winner"], serde_json::Value::Null);
        assert_eq!(v["drawReason"], serde_json::Value::Null);
        assert_eq!(v["pieces"].as_array().unwrap().len(), 16);
        assert_eq!(v["legalMoves"].as_array().unwrap().len(), 24);
        assert_eq!(v["history"].as_array().unwrap().len(), 0);
        // Red elephant starts at engine square 42 -> UI col 1, row 3... verify mapping.
        let red_elephant = v["pieces"]
            .as_array()
            .unwrap()
            .iter()
            .find(|p| p["player"] == "bottom" && p["type"] == "e")
            .expect("red elephant present")
            .clone();
        assert_eq!(red_elephant["col"], 1);
        assert_eq!(red_elephant["row"], 3);
    }

    #[test]
    fn blue_first_opening_is_top() {
        let engine = JungleEngine::new(false);
        let v: serde_json::Value = serde_json::from_str(&engine.state()).unwrap();
        assert_eq!(v["currentSide"], "top");
        assert_eq!(v["legalMoves"].as_array().unwrap().len(), 24);
    }

    #[test]
    fn make_move_rejects_illegal_and_applies_legal() {
        let mut engine = JungleEngine::new(true);
        // (1,6) is empty in the opening position; an empty-source move must fail.
        assert!(engine.make_move(1, 6, 1, 5).is_none());
        // (1,1) is red's tiger; jumping three squares forward is illegal.
        assert!(engine.make_move(1, 1, 1, 4).is_none());
        // Red elephant at UI (1,3) -> (1,4) is legal (engine 42->35).
        let s = engine.make_move(1, 3, 1, 4).expect("legal move");
        let v: serde_json::Value = serde_json::from_str(&s).unwrap();
        assert_eq!(v["plyCount"], 1);
        assert_eq!(v["currentSide"], "top");
        assert_eq!(v["history"].as_array().unwrap().len(), 1);
        assert_eq!(v["history"][0]["isCapture"], false);
        assert_eq!(v["history"][0]["isJump"], false);
    }

    #[test]
    fn undo_pops_one_ply_for_ai_and_down_to_red_for_human() {
        let mut engine = JungleEngine::new(true);
        engine.make_move(1, 3, 1, 4); // red
                                      // Simulate the AI reply by applying a legal blue move directly.
        let state: serde_json::Value = serde_json::from_str(&engine.state()).unwrap();
        let reply = state["legalMoves"][0].clone();
        let fc = reply["from"]["col"].as_i64().unwrap() as i32;
        let fr = reply["from"]["row"].as_i64().unwrap() as i32;
        let tc = reply["to"]["col"].as_i64().unwrap() as i32;
        let tr = reply["to"]["row"].as_i64().unwrap() as i32;
        engine.make_move(fc, fr, tc, tr).expect("ai move applies");
        let after = serde_json::from_str::<serde_json::Value>(&engine.state()).unwrap();
        assert_eq!(after["plyCount"], 2);

        // undo("ai") pops exactly the last ply.
        let s = engine.undo("ai").expect("undo something");
        let v: serde_json::Value = serde_json::from_str(&s).unwrap();
        assert_eq!(v["plyCount"], 1);
        assert_eq!(v["currentSide"], "top");

        // undo("human") pops until red is to move (back to the opening).
        let s = engine.undo("human").expect("undo to red");
        let v: serde_json::Value = serde_json::from_str(&s).unwrap();
        assert_eq!(v["plyCount"], 0);
        assert_eq!(v["currentSide"], "bottom");
        assert!(engine.undo("human").is_none());
    }

    #[test]
    fn undo_human_from_mid_game_with_blue_to_move() {
        let mut engine = JungleEngine::new(false); // blue (AI) opens
        let state: serde_json::Value = serde_json::from_str(&engine.state()).unwrap();
        let first = state["legalMoves"][0].clone();
        engine
            .make_move(
                first["from"]["col"].as_i64().unwrap() as i32,
                first["from"]["row"].as_i64().unwrap() as i32,
                first["to"]["col"].as_i64().unwrap() as i32,
                first["to"]["row"].as_i64().unwrap() as i32,
            )
            .unwrap();
        // Now red to move. Human undoes the AI's opening move: only one ply exists.
        let s = engine.undo("human").expect("undo ai opening");
        let v: serde_json::Value = serde_json::from_str(&s).unwrap();
        assert_eq!(v["plyCount"], 0);
    }

    #[test]
    fn history_annotations_match_replay() {
        let mut engine = JungleEngine::new(true);
        engine.make_move(1, 3, 1, 4).unwrap(); // red elephant advances
        let s = engine.state();
        let v: serde_json::Value = serde_json::from_str(&s).unwrap();
        let h = &v["history"][0];
        assert_eq!(h["from"]["col"], 1);
        assert_eq!(h["from"]["row"], 3);
        assert_eq!(h["to"]["col"], 1);
        assert_eq!(h["to"]["row"], 4);
        assert_eq!(h["isCapture"], false);
        assert_eq!(h["isJump"], false);
    }
}
