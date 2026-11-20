//! AI engine for Jungle (Dou Shou Qi).
//! Mirrors `src/ai/engine.py`.
//!
//! Minimax with alpha-beta pruning, iterative deepening with aspiration
//! windows, late-move reductions, null-move pruning, a transposition table,
//! killer/history move ordering, static exchange evaluation (SEE), a
//! den-threat extension, and a capture-only quiescence search.

use crate::board::{BOTTOM_DEN, TOP_DEN};
use crate::eval::{self, MATERIAL_VALUES};
use crate::moves::Move;
use crate::piece::{sq, unsq, Piece, PieceType, Player};
use crate::rules;
use std::collections::HashMap;

pub const TT_EXACT: u8 = 0;
pub const TT_LOWER: u8 = 1;
pub const TT_UPPER: u8 = 2;
const MAX_KILLERS: usize = 2;
const WIN_SCORE: f64 = 100_000.0;
const ASP_DELTA: f64 = 50.0;
const NULL_MOVE_R: i32 = 2;
const LMR_FULL_MOVES: usize = 4;
const LMR_MIN_DEPTH: i32 = 3;

/// Wall-clock time source. On wasm32 `std::time::Instant::now()` panics, so
/// timing goes through a module-level `now_ms()` that uses `js_sys::Date::now()`
/// there and `std::time::Instant` on native builds.
#[derive(Clone, Copy)]
struct TtEntry {
    depth: i32,
    value: f64,
    flag: u8,
    best_move: Option<Move>,
}

pub struct AiEngine {
    pub ai_player: Player,
    pub human_player: Player,
    pub max_depth: i32,
    /// Time limit in milliseconds.
    pub time_limit_ms: f64,
    pub use_null_move: bool,
    pub use_lmr: bool,
    pub use_aspiration: bool,

    nodes_searched: u64,
    time_up: bool,
    best_move: Option<Move>,
    start_ms: f64,

    rep_counter: u64,
    transposition: HashMap<rules::PositionKey, TtEntry>,
    killers: HashMap<i32, Vec<Move>>,
    history: HashMap<Move, i64>,
}

impl AiEngine {
    pub fn new(ai_player: Player, max_depth: i32, time_limit_ms: f64) -> Self {
        AiEngine {
            ai_player,
            human_player: ai_player.opponent(),
            max_depth,
            time_limit_ms,
            use_null_move: true,
            use_lmr: true,
            use_aspiration: true,
            nodes_searched: 0,
            time_up: false,
            best_move: None,
            start_ms: 0.0,
            rep_counter: 0,
            transposition: HashMap::new(),
            killers: HashMap::new(),
            history: HashMap::new(),
        }
    }

    pub fn get_nodes_searched(&self) -> u64 {
        self.nodes_searched
    }

    pub fn set_difficulty(&mut self, difficulty: &str) -> Result<(), String> {
        match difficulty.to_ascii_lowercase().as_str() {
            "easy" => {
                self.max_depth = 2;
                self.time_limit_ms = 600.0;
            }
            "medium" => {
                self.max_depth = 4;
                self.time_limit_ms = 1000.0;
            }
            "hard" => {
                self.max_depth = 7;
                self.time_limit_ms = 3000.0;
            }
            other => return Err(format!("Unknown difficulty: {other}")),
        }
        Ok(())
    }

    fn check_time(&mut self) -> bool {
        if now_ms() - self.start_ms > self.time_limit_ms {
            self.time_up = true;
            return true;
        }
        false
    }

    fn terminal_value(
        &self,
        pieces: &HashMap<usize, Piece>,
        side_to_move: Player,
    ) -> Option<f64> {
        let winner = rules::result(pieces, side_to_move)?;
        if winner == self.ai_player {
            Some(WIN_SCORE)
        } else if winner == self.human_player {
            Some(-WIN_SCORE)
        } else {
            Some(0.0)
        }
    }

    /// Return the best move found within the time limit, or None if there is
    /// no legal move. Never returns an illegal move.
    pub fn get_best_move(
        &mut self,
        pieces: &HashMap<usize, Piece>,
        depth: Option<i32>,
    ) -> Option<Move> {
        let depth = depth.unwrap_or(self.max_depth);

        self.start_ms = now_ms();
        self.nodes_searched = 0;
        self.best_move = None;
        self.time_up = false;
        self.rep_counter = 0;
        self.transposition.clear();
        self.killers.clear();
        self.history.clear();

        let legal_moves = rules::get_legal_moves(pieces, self.ai_player);
        if legal_moves.is_empty() {
            return None;
        }
        if legal_moves.len() == 1 {
            return Some(legal_moves[0]);
        }

        // Take an immediate win if one exists.
        for &m in &legal_moves {
            let after = rules::apply_move(pieces, &m);
            if rules::result(&after, self.human_player) == Some(self.ai_player) {
                return Some(m);
            }
        }

        let mut prev_score: Option<f64> = None;
        for cur_depth in 1..=depth.max(1) {
            if self.time_up {
                break;
            }
            match prev_score {
                None => {
                    prev_score = Some(self.search_root(pieces, cur_depth, f64::NEG_INFINITY, f64::INFINITY));
                }
                Some(ps) => {
                    if cur_depth == 1 || !self.use_aspiration {
                        prev_score = Some(self.search_root(pieces, cur_depth, f64::NEG_INFINITY, f64::INFINITY));
                    } else {
                        prev_score = Some(self.aspiration_search(pieces, cur_depth, ps));
                    }
                }
            }
        }

        self.best_move.or_else(|| legal_moves.first().copied())
    }

    fn aspiration_search(&mut self, pieces: &HashMap<usize, Piece>, depth: i32, prev_score: f64) -> f64 {
        let delta = ASP_DELTA;
        let mut alpha = prev_score - delta;
        let mut beta = prev_score + delta;
        let mut score = self.search_root(pieces, depth, alpha, beta);
        if self.time_up {
            return score;
        }
        if score <= alpha {
            alpha = prev_score - 4.0 * delta;
            score = self.search_root(pieces, depth, alpha, beta);
            if !self.time_up && score <= alpha {
                score = self.search_root(pieces, depth, f64::NEG_INFINITY, beta);
            }
        } else if score >= beta {
            beta = prev_score + 4.0 * delta;
            score = self.search_root(pieces, depth, alpha, beta);
            if !self.time_up && score >= beta {
                score = self.search_root(pieces, depth, alpha, f64::INFINITY);
            }
        }
        score
    }

    fn den_extension(move_: &Move, side: Player) -> i32 {
        let den = match side {
            Player::Top => BOTTOM_DEN,
            Player::Bottom => TOP_DEN,
        };
        if (move_.to_col as i32 - den.0 as i32).abs() + (move_.to_row as i32 - den.1 as i32).abs() == 1 {
            1
        } else {
            0
        }
    }

    fn search_root(
        &mut self,
        pieces: &HashMap<usize, Piece>,
        depth: i32,
        alpha: f64,
        beta: f64,
    ) -> f64 {
        let legal_moves = rules::get_legal_moves(pieces, self.ai_player);
        if legal_moves.is_empty() {
            return 0.0;
        }

        let root_key = rules::position_key(pieces, self.ai_player);
        let path = vec![root_key];

        let ordered = self.order_moves(legal_moves, pieces, self.best_move, 0, true);

        let mut alpha = alpha;
        let mut best_score = f64::NEG_INFINITY;
        let mut best_move: Option<Move> = None;

        for m in &ordered {
            if self.time_up {
                break;
            }
            let new_pieces = rules::apply_move(pieces, m);
            let ext = Self::den_extension(m, self.ai_player);
            let val = self.alpha_beta(
                &new_pieces,
                depth - 1 + ext,
                alpha,
                beta,
                false,
                1,
                &path,
            );
            if val > best_score {
                best_score = val;
                best_move = Some(*m);
            }
            if val > alpha {
                alpha = val;
            }
        }

        if best_move.is_some() {
            self.best_move = best_move;
        } else if self.best_move.is_none() && !ordered.is_empty() {
            self.best_move = Some(ordered[0]);
        }

        best_score
    }

    #[allow(clippy::too_many_arguments)]
    fn alpha_beta(
        &mut self,
        pieces: &HashMap<usize, Piece>,
        depth: i32,
        alpha: f64,
        beta: f64,
        is_maximizing: bool,
        ply: i32,
        path: &[rules::PositionKey],
    ) -> f64 {
        self.nodes_searched += 1;

        let current_player = if is_maximizing { self.ai_player } else { self.human_player };
        let key = rules::position_key(pieces, current_player);

        // Repetition along the search path: score as a draw.
        if path.iter().filter(|k| **k == key).count() >= 2 {
            self.rep_counter += 1;
            return 0.0;
        }

        if let Some(term) = self.terminal_value(pieces, current_player) {
            if term > 0.0 {
                return term - ply as f64;
            } else if term < 0.0 {
                return term + ply as f64;
            }
            return 0.0;
        }

        if self.time_up {
            return eval::evaluate_static(pieces, self.ai_player, true);
        }

        if depth <= 0 {
            return self.quiescence(pieces, alpha, beta, is_maximizing, path, 0);
        }

        if self.check_time() {
            return eval::evaluate_static(pieces, self.ai_player, true);
        }

        let mut child_path = path.to_vec();
        child_path.push(key.clone());

        let tt_entry = self.probe_tt(&key, depth);
        let tt_move = tt_entry.map(|e| e.best_move).flatten();
        let mut alpha = alpha;
        let mut beta = beta;
        if let Some(e) = tt_entry {
            if e.flag == TT_EXACT {
                return e.value;
            } else if e.flag == TT_LOWER && e.value > alpha {
                alpha = e.value;
            } else if e.flag == TT_UPPER && e.value < beta {
                beta = e.value;
            }
            if alpha >= beta {
                return e.value;
            }
        }

        let legal_moves = rules::get_legal_moves(pieces, current_player);
        if legal_moves.is_empty() {
            return if is_maximizing { -WIN_SCORE + ply as f64 } else { WIN_SCORE - ply as f64 };
        }

        // Null-move pruning guards: piece count and enemy-near-own-den.
        let own_den = match current_player {
            Player::Top => BOTTOM_DEN,
            Player::Bottom => TOP_DEN,
        };
        let mut own_pieces = 0usize;
        let mut enemy_near_own_den = false;
        for (&key2, p) in pieces.iter() {
            let (c, r) = unsq(key2);
            if p.player == current_player {
                own_pieces += 1;
            } else {
                let dc = (c as i32 - own_den.0 as i32).abs();
                let dr = (r as i32 - own_den.1 as i32).abs();
                if dc + dr == 1 {
                    enemy_near_own_den = true;
                }
            }
        }

        let ordered = self.order_moves(legal_moves, pieces, tt_move, ply, is_maximizing);

        // Null-move pruning.
        if self.use_null_move
            && depth >= 3
            && ply >= 1
            && own_pieces > 1
            && !enemy_near_own_den
            && beta.abs() < WIN_SCORE - 100.0
            && !self.time_up
        {
            if is_maximizing {
                let null_val = self.alpha_beta(
                    pieces,
                    depth - 1 - NULL_MOVE_R,
                    beta - 1.0,
                    beta,
                    false,
                    ply + 1,
                    &child_path,
                );
                if null_val >= beta {
                    return beta;
                }
            } else {
                let null_val = self.alpha_beta(
                    pieces,
                    depth - 1 - NULL_MOVE_R,
                    alpha,
                    alpha + 1.0,
                    true,
                    ply + 1,
                    &child_path,
                );
                if null_val <= alpha {
                    return alpha;
                }
            }
        }

        let killers = self.killers.get(&ply).cloned().unwrap_or_default();
        let rep_before = self.rep_counter;

        let mut best_score = if is_maximizing { f64::NEG_INFINITY } else { f64::INFINITY };
        let mut best_move_local: Option<Move> = None;
        let orig_alpha = alpha;
        let orig_beta = beta;
        let mut child_tainted = false;

        for (move_index, m) in ordered.iter().enumerate() {
            if self.time_up {
                break;
            }

            let ext = Self::den_extension(m, current_player);
            let child_depth = depth - 1 + ext;

            let new_pieces = rules::apply_move(pieces, m);

            let can_reduce = self.use_lmr
                && depth >= LMR_MIN_DEPTH
                && move_index >= LMR_FULL_MOVES
                && !m.is_capture
                && Some(*m) != tt_move
                && !killers.contains(m)
                && ext == 0;

            let val = if can_reduce {
                let reduced = self.alpha_beta(
                    &new_pieces,
                    child_depth - 1,
                    alpha,
                    beta,
                    !is_maximizing,
                    ply + 1,
                    &child_path,
                );
                if reduced > alpha {
                    // Failed high on a reduced search: re-search at full depth.
                    self.alpha_beta(
                        &new_pieces,
                        child_depth,
                        alpha,
                        beta,
                        !is_maximizing,
                        ply + 1,
                        &child_path,
                    )
                } else {
                    reduced
                }
            } else {
                self.alpha_beta(
                    &new_pieces,
                    child_depth,
                    alpha,
                    beta,
                    !is_maximizing,
                    ply + 1,
                    &child_path,
                )
            };

            if self.rep_counter != rep_before {
                child_tainted = true;
            }

            if is_maximizing {
                if val > best_score {
                    best_score = val;
                    best_move_local = Some(*m);
                }
                if val > alpha {
                    alpha = val;
                }
            } else {
                if val < best_score {
                    best_score = val;
                    best_move_local = Some(*m);
                }
                if val < beta {
                    beta = val;
                }
            }

            if alpha >= beta {
                if !child_tainted {
                    if !m.is_capture {
                        self.add_killer(ply, *m);
                    }
                    self.add_history(*m, depth);
                }
                break;
            }
        }

        if self.time_up {
            if best_move_local.is_none() {
                return eval::evaluate_static(pieces, self.ai_player, true);
            }
            return best_score;
        }

        if !child_tainted {
            let mut flag = TT_EXACT;
            if best_score <= orig_alpha {
                flag = TT_UPPER;
            } else if best_score >= orig_beta {
                flag = TT_LOWER;
            }
            self.transposition.insert(
                key,
                TtEntry { depth, value: best_score, flag, best_move: best_move_local },
            );
        }

        best_score
    }

    #[allow(clippy::too_many_arguments)]
    fn quiescence(
        &mut self,
        pieces: &HashMap<usize, Piece>,
        alpha: f64,
        beta: f64,
        is_maximizing: bool,
        path: &[rules::PositionKey],
        qs_ply: i32,
    ) -> f64 {
        self.nodes_searched += 1;

        let current_player = if is_maximizing { self.ai_player } else { self.human_player };
        let key = rules::position_key(pieces, current_player);
        if path.iter().filter(|k| **k == key).count() >= 2 {
            self.rep_counter += 1;
            return 0.0;
        }

        if let Some(term) = self.terminal_value(pieces, current_player) {
            return term;
        }

        let stand_pat = eval::evaluate_static(pieces, self.ai_player, true);

        let mut alpha = alpha;
        let mut beta = beta;
        if is_maximizing {
            if stand_pat >= beta {
                return beta;
            }
            if stand_pat > alpha {
                alpha = stand_pat;
            }
        } else {
            if stand_pat <= alpha {
                return alpha;
            }
            if stand_pat < beta {
                beta = stand_pat;
            }
        }

        let mut cap_moves: Vec<Move> = rules::get_legal_moves(pieces, current_player)
            .into_iter()
            .filter(|m| m.is_capture)
            .collect();
        if cap_moves.is_empty() {
            return stand_pat;
        }

        if qs_ply >= 1 {
            cap_moves.retain(|m| self.see(pieces, m) >= 0);
            if cap_moves.is_empty() {
                return stand_pat;
            }
        }

        cap_moves = self.order_capture_moves(cap_moves, pieces);

        let mut child_path = path.to_vec();
        child_path.push(key);

        if is_maximizing {
            let mut best = stand_pat;
            for m in &cap_moves {
                if self.time_up {
                    break;
                }
                let new_pieces = rules::apply_move(pieces, m);
                let val = self.quiescence(&new_pieces, alpha, beta, false, &child_path, qs_ply + 1);
                if val > best {
                    best = val;
                }
                if best > alpha {
                    alpha = best;
                }
                if alpha >= beta {
                    break;
                }
            }
            best
        } else {
            let mut best = stand_pat;
            for m in &cap_moves {
                if self.time_up {
                    break;
                }
                let new_pieces = rules::apply_move(pieces, m);
                let val = self.quiescence(&new_pieces, alpha, beta, true, &child_path, qs_ply + 1);
                if val < best {
                    best = val;
                }
                if best < beta {
                    beta = best;
                }
                if alpha >= beta {
                    break;
                }
            }
            best
        }
    }

    // ------------------------------------------------------------------
    // Static exchange evaluation
    // ------------------------------------------------------------------
    fn least_valuable_attacker(
        &self,
        occ: &HashMap<usize, Piece>,
        square: (u8, u8),
        side: Player,
        victim: &Piece,
    ) -> Option<(i32, usize, Piece)> {
        let mut best: Option<(i32, usize, Piece)> = None;
        let (sx, sy) = square;
        for (&key, p) in occ.iter() {
            if p.player != side {
                continue;
            }
            let (c, r) = unsq(key);
            let legal = if (c as i32 - sx as i32).abs() + (r as i32 - sy as i32).abs() == 1 {
                rules::can_capture_at(p, (c, r), victim, square)
            } else if p.piece_type == PieceType::Lion {
                crate::board::lion_jump_positions(c, r).contains(&square)
                    && jump_capture_legal(occ, p, (c, r), square)
            } else if p.piece_type == PieceType::Tiger {
                crate::board::tiger_jump_positions(c, r).contains(&square)
                    && jump_capture_legal(occ, p, (c, r), square)
            } else {
                false
            };
            if legal {
                let value = MATERIAL_VALUES[p.piece_type.rank() as usize];
                let cand = (value, key, *p);
                if best.map_or(true, |b| cand.0 < b.0) {
                    best = Some(cand);
                }
            }
        }
        best
    }

    fn see(&self, pieces: &HashMap<usize, Piece>, m: &Move) -> i32 {
        let target = match pieces.get(&sq(m.to_col, m.to_row)) {
            Some(t) => *t,
            None => return 0,
        };

        let to_sq = (m.to_col, m.to_row);
        let from_key = sq(m.from_col, m.from_row);

        let mut occ = pieces.clone();
        let attacker = match occ.remove(&from_key) {
            Some(a) => a,
            None => return 0,
        };
        occ.insert(sq(to_sq.0, to_sq.1), attacker);

        let mut gain = vec![MATERIAL_VALUES[target.piece_type.rank() as usize]];
        let mut side = attacker.player.opponent();
        let mut piece_on_sq = attacker;

        for _ in 0..32 {
            let attacker_info = self.least_valuable_attacker(&occ, to_sq, side, &piece_on_sq);
            let (value, a_key, a_piece) = match attacker_info {
                Some(info) => info,
                None => break,
            };
            gain.push(MATERIAL_VALUES[piece_on_sq.piece_type.rank() as usize]);
            occ.remove(&a_key);
            occ.insert(sq(to_sq.0, to_sq.1), a_piece);
            piece_on_sq = a_piece;
            side = side.opponent();
            let _ = value;
        }

        for i in (1..gain.len()).rev() {
            gain[i - 1] = gain[i - 1] - gain[i].max(0);
        }
        gain[0]
    }

    // ------------------------------------------------------------------
    // Move ordering
    // ------------------------------------------------------------------
    fn order_moves(
        &self,
        mut moves: Vec<Move>,
        pieces: &HashMap<usize, Piece>,
        tt_move: Option<Move>,
        ply: i32,
        is_maximizing: bool,
    ) -> Vec<Move> {
        let enemy_den_row: i32 = match self.ai_player {
            Player::Top => 1,
            Player::Bottom => 9,
        };

        let killers = self.killers.get(&ply).cloned().unwrap_or_default();

        let score_of = |m: &Move| -> f64 {
            if let Some(tt) = tt_move {
                if *m == tt {
                    return 1_000_000.0;
                }
            }
            let mut score = 0.0;

            if m.is_capture {
                if let Some(target) = pieces.get(&sq(m.to_col, m.to_row)) {
                    let attacker = pieces.get(&sq(m.from_col, m.from_row));
                    score += 100_000.0;
                    let see = self.see(pieces, m);
                    score += 10.0 * see.clamp(-2000, 2000) as f64;
                    let _ = target;
                    if let Some(atk) = attacker {
                        score -= MATERIAL_VALUES[atk.piece_type.rank() as usize] as f64;
                    }
                }
            }

            if let Some(pos) = killers.iter().position(|k| k == m) {
                score += 9000.0 + (killers.len() - pos) as f64 * 100.0;
            }

            score += *self.history.get(m).unwrap_or(&0) as f64;

            let sign = if is_maximizing { 1.0 } else { -1.0 };
            let row_diff = (m.to_row as i32 - enemy_den_row).abs() - (m.from_row as i32 - enemy_den_row).abs();
            score += sign * row_diff as f64 * 3.0;

            if m.is_jump {
                score += 20.0;
            }
            score
        };

        moves.sort_by(|a, b| {
            score_of(b)
                .partial_cmp(&score_of(a))
                .unwrap_or(std::cmp::Ordering::Equal)
        });
        moves
    }

    fn order_capture_moves(
        &self,
        mut moves: Vec<Move>,
        pieces: &HashMap<usize, Piece>,
    ) -> Vec<Move> {
        let score_of = |m: &Move| -> f64 {
            let target = match pieces.get(&sq(m.to_col, m.to_row)) {
                Some(t) => t,
                None => return 0.0,
            };
            let attacker = match pieces.get(&sq(m.from_col, m.from_row)) {
                Some(a) => a,
                None => return 0.0,
            };
            let see = self.see(pieces, m);
            let victim = MATERIAL_VALUES[target.piece_type.rank() as usize];
            let atk = MATERIAL_VALUES[attacker.piece_type.rank() as usize];
            see as f64 * 10.0 + victim as f64 * 10.0 - atk as f64
        };
        moves.sort_by(|a, b| {
            score_of(b)
                .partial_cmp(&score_of(a))
                .unwrap_or(std::cmp::Ordering::Equal)
        });
        moves
    }

    fn add_killer(&mut self, ply: i32, m: Move) {
        let killers = self.killers.entry(ply).or_default();
        if let Some(pos) = killers.iter().position(|k| *k == m) {
            killers.remove(pos);
        }
        killers.insert(0, m);
        if killers.len() > MAX_KILLERS {
            killers.truncate(MAX_KILLERS);
        }
    }

    fn add_history(&mut self, m: Move, depth: i32) {
        *self.history.entry(m).or_insert(0) += 1i64 << depth;
    }

    fn probe_tt(&self, key: &rules::PositionKey, depth: i32) -> Option<TtEntry> {
        let entry = self.transposition.get(key)?;
        if entry.depth < depth {
            return None;
        }
        Some(*entry)
    }
}

/// True if a jump capture from `from` to `to` by `piece` is legal (no rat in
/// between, destination not the own den, target enemy). Used by SEE.
fn jump_capture_legal(
    occ: &HashMap<usize, Piece>,
    piece: &Piece,
    from: (u8, u8),
    to: (u8, u8),
) -> bool {
    let own_den = match piece.player {
        Player::Top => TOP_DEN,
        Player::Bottom => BOTTOM_DEN,
    };
    if to == own_den {
        return false;
    }
    for (c, r) in crate::board::positions_between(from.0, from.1, to.0, to.1) {
        if let Some(p) = occ.get(&sq(c, r)) {
            if p.piece_type == PieceType::Rat {
                return false;
            }
        }
    }
    match occ.get(&sq(to.0, to.1)) {
        Some(t) => t.player != piece.player,
        None => true,
    }
}

// ----------------------------------------------------------------------
// Time source — overridden on wasm32 via `set_time_source`.
// ----------------------------------------------------------------------

#[cfg(target_arch = "wasm32")]
fn now_ms() -> f64 {
    js_sys::Date::now()
}

#[cfg(not(target_arch = "wasm32"))]
fn now_ms() -> f64 {
    use std::sync::OnceLock;
    static START: OnceLock<std::time::Instant> = OnceLock::new();
    START.get_or_init(std::time::Instant::now).elapsed().as_secs_f64() * 1000.0
}
