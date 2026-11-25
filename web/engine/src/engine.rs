//! Search engine for `desktop-jungle-v2`.
//!
//! Design constraints:
//!   * **Node-budget driven.** The component exports no clock, so search is
//!     bounded by a node budget chosen by the caller (the standalone UI
//!     additionally enforces a wall-clock cap in JS; the Arena passes the
//!     node budget for each call to `choose-move`).
//!   * **Deterministic.** Same board, side to move, budget and seed => same
//!     answer. No wall clock, no address hashing, single-threaded. Ties at
//!     the root are broken by a seeded PRNG over the equally-best moves.
//!   * **Bounded memory.** Fixed-capacity direct-mapped transposition table,
//!     per-ply killer slots, flat (side, from, to) history table.
//!
//! The same code searches for both sides; the side to move is a parameter.

use std::collections::HashMap;

use crate::board;
use crate::eval;
use crate::moves::Move;
use crate::piece::{Piece, Side};
use crate::rules::{self, PositionKey};

pub const MAX_PLY: usize = 48;
const WIN_SCORE: f64 = 100_000.0;
const MAX_DEPTH: i32 = 24;
const ASP_DELTA: f64 = 50.0;
const NULL_MOVE_R: i32 = 2;
const LMR_FULL_MOVES: usize = 4;
const LMR_MIN_DEPTH: i32 = 3;
const TT_SIZE: usize = 1 << 16; // 65,536 entries (~2.6 MiB)
const KILLER_SLOTS: usize = 2;

// Node budgets for the standalone web game. The Arena calls `choose-move`
// with its own budget; these exist so the standalone UI can offer named
// difficulty tiers. Hard is also wall-clock-capped at 1 second in JS.
pub const EASY_NODE_BUDGET: u64 = 2_000;
pub const MEDIUM_NODE_BUDGET: u64 = 40_000;
pub const HARD_NODE_BUDGET: u64 = 600_000;

const REPETITION_LIMIT: usize = 3;
const TT_EXACT: u8 = 0;
const TT_LOWER: u8 = 1;
const TT_UPPER: u8 = 2;

#[derive(Clone, Copy)]
struct TtEntry {
    key: u64,
    depth: i32,
    value: f64,
    flag: u8,
    best: Option<Move>,
}

#[derive(Clone, Copy)]
struct NodeBudget {
    limit: u64,
    used: u64,
    /// Absolute `js_sys::Date::now()` milliseconds at which the search must
    /// stop, or `None` for the clock-free Arena path. Only the standalone
    /// (in-browser) build ever arms this; it is what makes the Hard
    /// difficulty honour a 1-second wall-clock cap.
    deadline_ms: Option<f64>,
    /// Latched when the deadline is observed; `exhausted()` then reports true
    /// forever so every loop that polls `exhausted()`/`tick()` bails out.
    deadline_hit: bool,
    /// Ticks since the last wall-clock read (reading the clock every node
    /// would be needlessly expensive).
    since_clock: u32,
}

/// Wall-clock now in milliseconds. Only the standalone build links a clock
/// (via `js_sys::Date::now`); every other build is clock-free and therefore
/// fully deterministic, returning 0.0.
#[cfg(feature = "standalone")]
#[inline]
fn now_ms() -> f64 {
    js_sys::Date::now()
}

#[cfg(not(feature = "standalone"))]
#[inline]
fn now_ms() -> f64 {
    0.0
}

const CLOCK_CHECK_INTERVAL: u32 = 512;

impl NodeBudget {
    #[inline]
    fn new(limit: u64, deadline_ms: Option<f64>) -> Self {
        NodeBudget {
            limit: limit.max(1),
            used: 0,
            deadline_ms,
            deadline_hit: false,
            since_clock: 0,
        }
    }
    /// Count one node. Returns true when the budget is now exhausted.
    #[inline]
    fn tick(&mut self) -> bool {
        self.used += 1;
        if let Some(deadline) = self.deadline_ms {
            self.since_clock += 1;
            if self.since_clock >= CLOCK_CHECK_INTERVAL {
                self.since_clock = 0;
                if now_ms() >= deadline {
                    self.deadline_hit = true;
                }
            }
        }
        self.used >= self.limit || self.deadline_hit
    }
    #[inline]
    fn exhausted(&self) -> bool {
        self.used >= self.limit || self.deadline_hit
    }
}

/// SplitMix64 mix: deterministic, used both as PRNG step and for key hashing.
#[inline]
fn splitmix64(mut z: u64) -> u64 {
    z = z.wrapping_add(0x9E37_79B9_7F4A_7C15);
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

#[inline]
fn key_of(board: &[Option<Piece>; 63], side: Side) -> PositionKey {
    rules::position_key(board, side)
}

/// FNV-1a over the 64-byte position key.
#[inline]
fn tt_key(key: &PositionKey) -> u64 {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    for &b in key.iter() {
        h ^= b as u64;
        h = h.wrapping_mul(0x0000_0100_0000_01B3);
    }
    h
}

#[inline]
fn material_value(piece: &Piece) -> i32 {
    eval::material_value(piece)
}

struct Searcher {
    seed: u64,
    rep_counts: HashMap<PositionKey, u32>,
    tt: Vec<Option<TtEntry>>,
    killers: [[Option<Move>; KILLER_SLOTS]; MAX_PLY],
    history: Box<[[[i32; 63]; 63]; 2]>,
    budget: NodeBudget,
}

impl Searcher {
    pub fn new(seed: u32) -> Self {
        Searcher {
            seed: seed as u64,
            rep_counts: HashMap::new(),
            tt: vec![None; TT_SIZE],
            killers: [[None; KILLER_SLOTS]; MAX_PLY],
            history: Box::new([[[0; 63]; 63]; 2]),
            budget: NodeBudget::new(1, None),
        }
    }

    /// Choose a move for `side` within `node_budget` nodes.
    /// `rep_counts` is the full-game repetition table (seeds the search so it
    /// sees game-history repetitions, not just in-search ones).
    /// `deadline_ms` arms a wall-clock cutoff (standalone build only); pass
    /// `None` for the deterministic, clock-free Arena path.
    pub fn choose_move(
        &mut self,
        board: &[Option<Piece>; 63],
        side: Side,
        legal: &[Move],
        rep_counts: &HashMap<PositionKey, u32>,
        node_budget: u32,
        deadline_ms: Option<f64>,
    ) -> Move {
        if legal.is_empty() {
            // Caller should never call with no legal moves; return a sentinel.
            return Move::new(0, 0);
        }
        if legal.len() == 1 {
            return legal[0];
        }

        // Immediate win is always taken (unambiguous and cheap).
        for &m in legal {
            let target = board[m.to as usize];
            let enemy_den = board::enemy_den(side);
            if m.to == enemy_den {
                return m;
            }
            if target.is_some() {
                let after = rules::apply_move(board, &m);
                if !after.iter().flatten().any(|p| p.owner == side.opponent()) {
                    return m;
                }
            }
        }

        self.budget = NodeBudget::new(node_budget as u64, deadline_ms);
        self.killers = [[None; KILLER_SLOTS]; MAX_PLY];
        self.history = Box::new([[[0; 63]; 63]; 2]);
        self.tt.fill(None);

        // Keep the game's repetition table so in-search nodes can be scored
        // as draws when a position would occur for the third time.
        self.rep_counts = rep_counts.clone();
        if let Some(d) = deadline_ms {
            // Make sure a deadline in the past aborts on the first tick.
            if now_ms() >= d {
                self.budget.deadline_hit = true;
            }
        }

        let mut path: Vec<PositionKey> = Vec::with_capacity(MAX_PLY + 8);
        path.push(key_of(board, side));

        let mut best = legal[0];
        let mut prev_score: Option<f64> = None;
        let mut depth = 1i32;
        loop {
            if self.budget.exhausted() {
                break;
            }
            let completed = match prev_score {
                Some(ps) if depth > 1 => {
                    self.aspiration_search(board, side, depth, ps, &mut path, &mut best)
                }
                _ => self.search_root(
                    board,
                    side,
                    depth,
                    f64::NEG_INFINITY,
                    f64::INFINITY,
                    &mut path,
                    &mut best,
                ),
            };
            if self.budget.exhausted() && depth > 1 {
                // Keep the last fully completed depth's `best`.
                break;
            }
            prev_score = Some(completed);
            if depth >= MAX_DEPTH {
                break;
            }
            depth += 1;
        }
        best
    }

    fn aspiration_search(
        &mut self,
        board: &[Option<Piece>; 63],
        side: Side,
        depth: i32,
        prev_score: f64,
        path: &mut Vec<PositionKey>,
        best: &mut Move,
    ) -> f64 {
        let mut delta = ASP_DELTA;
        loop {
            let alpha = prev_score - delta;
            let beta = prev_score + delta;
            let score = self.search_root(board, side, depth, alpha, beta, path, best);
            if self.budget.exhausted() {
                return score;
            }
            if score <= alpha {
                delta *= 4.0;
                if delta > 2000.0 {
                    return self.search_root(
                        board,
                        side,
                        depth,
                        f64::NEG_INFINITY,
                        beta,
                        path,
                        best,
                    );
                }
                continue;
            }
            if score >= beta {
                delta *= 4.0;
                if delta > 2000.0 {
                    return self.search_root(board, side, depth, alpha, f64::INFINITY, path, best);
                }
                continue;
            }
            return score;
        }
    }

    #[allow(clippy::too_many_arguments)]
    fn search_root(
        &mut self,
        board: &[Option<Piece>; 63],
        side: Side,
        depth: i32,
        alpha: f64,
        beta: f64,
        path: &mut Vec<PositionKey>,
        best: &mut Move,
    ) -> f64 {
        let legal = rules::legal_moves(board, side);
        if legal.is_empty() {
            return -WIN_SCORE;
        }
        let tt_move = self.tt_best(board, side);
        let ordered = self.order_moves(board, side, legal, tt_move, 0);

        let start_len = path.len();
        let mut alpha = alpha;
        let mut best_score = f64::NEG_INFINITY;
        let mut best_candidates: Vec<Move> = Vec::with_capacity(4);
        let mut any_completed = false;

        for m in ordered {
            if self.budget.exhausted() {
                break;
            }
            let ext = den_extension(&m, side);
            let child = rules::apply_move(board, &m);
            path.push(key_of(&child, side.opponent()));
            let val = -self.alpha_beta(
                &child,
                depth - 1 + ext,
                -beta,
                -alpha,
                side.opponent(),
                1,
                path,
            );
            path.truncate(start_len);
            any_completed = true;

            if val > best_score {
                best_score = val;
                best_candidates.clear();
                best_candidates.push(m);
            } else if val == best_score {
                best_candidates.push(m);
            }
            if val > alpha {
                alpha = val;
            }
        }

        if !any_completed {
            // Budget blew out before any root move finished; keep previous best.
            return best_score;
        }
        if best_candidates.len() == 1 {
            *best = best_candidates[0];
        } else if !best_candidates.is_empty() {
            // Deterministic tie-break seeded by position + depth.
            let mix = splitmix64(
                self.seed
                    ^ ((depth as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15))
                    ^ (tt_key(&key_of(board, side)) & 0xFFFF),
            );
            // Modulo in u64, not usize: `as usize` truncates to 32 bits on
            // wasm32 and would pick a different candidate than the 64-bit
            // native build for the same seed.
            let idx = (mix % best_candidates.len() as u64) as usize;
            *best = best_candidates[idx];
        }
        best_score
    }

    #[allow(clippy::too_many_arguments)]
    fn alpha_beta(
        &mut self,
        board: &[Option<Piece>; 63],
        depth: i32,
        alpha: f64,
        mut beta: f64,
        side: Side,
        ply: i32,
        path: &mut Vec<PositionKey>,
    ) -> f64 {
        if self.budget.tick() {
            return self.static_eval(board, side);
        }
        if ply as usize >= MAX_PLY {
            return self.static_eval(board, side);
        }

        let key = key_of(board, side);
        if self.is_repetition(&key, path) {
            return 0.0;
        }

        if depth <= 0 {
            return self.quiescence(board, alpha, beta, side, ply, path);
        }

        let tkey = tt_key(&key);
        let mut alpha = alpha;
        let mut tt_move = None;
        if let Some(e) = self.tt_probe(tkey, depth) {
            tt_move = e.best;
            match e.flag {
                TT_EXACT => return e.value,
                TT_LOWER => {
                    if e.value >= beta {
                        return e.value;
                    }
                    if e.value > alpha {
                        alpha = e.value;
                    }
                }
                TT_UPPER => {
                    if e.value <= alpha {
                        return e.value;
                    }
                    if e.value < beta {
                        beta = e.value;
                    }
                }
                _ => {}
            }
        }

        let legal = rules::legal_moves(board, side);
        if legal.is_empty() {
            return -WIN_SCORE + ply as f64;
        }

        // Null-move pruning: if passing still fails high, prune.
        let own_den = board::own_den(side);
        let den_threatened = board::adjacent(own_den)
            .into_iter()
            .flatten()
            .any(|n| matches!(board[n as usize], Some(p) if p.owner == side.opponent()));
        let piece_count = board.iter().flatten().filter(|p| p.owner == side).count();
        if depth >= 3 && !den_threatened && piece_count > 1 && beta < WIN_SCORE - 100.0 {
            let null_score = self.null_probe(
                board,
                depth - 1 - NULL_MOVE_R,
                alpha,
                beta,
                side,
                ply + 1,
                path,
            );
            if null_score >= beta {
                return beta;
            }
        }

        let ordered = self.order_moves(board, side, legal, tt_move, ply as usize);
        let start_len = path.len();
        let orig_alpha = alpha;
        let mut best_score = f64::NEG_INFINITY;
        let mut best_move: Option<Move> = None;
        let mut aborted = false;

        for (index, m) in ordered.iter().enumerate() {
            if self.budget.exhausted() {
                aborted = true;
                break;
            }
            let ext = den_extension(m, side);
            let child = rules::apply_move(board, m);
            path.push(key_of(&child, side.opponent()));

            let can_reduce = depth >= LMR_MIN_DEPTH
                && index >= LMR_FULL_MOVES
                && !m.is_capture
                && Some(*m) != tt_move
                && !self.is_killer(ply as usize, m)
                && ext == 0;

            let val = if can_reduce {
                let reduced = -self.alpha_beta(
                    &child,
                    depth - 2 + ext,
                    -(alpha + 1.0),
                    -alpha,
                    side.opponent(),
                    ply + 1,
                    path,
                );
                if reduced > alpha {
                    -self.alpha_beta(
                        &child,
                        depth - 1 + ext,
                        -beta,
                        -alpha,
                        side.opponent(),
                        ply + 1,
                        path,
                    )
                } else {
                    reduced
                }
            } else {
                -self.alpha_beta(
                    &child,
                    depth - 1 + ext,
                    -beta,
                    -alpha,
                    side.opponent(),
                    ply + 1,
                    path,
                )
            };
            path.truncate(start_len);

            if val > best_score {
                best_score = val;
                best_move = Some(*m);
            }
            if val > alpha {
                alpha = val;
            }
            if alpha >= beta {
                if !m.is_capture {
                    self.add_killer(ply as usize, m);
                }
                self.add_history(side, m, depth);
                break;
            }
        }

        if !aborted {
            let flag = if best_score <= orig_alpha {
                TT_UPPER
            } else if best_score >= beta {
                TT_LOWER
            } else {
                TT_EXACT
            };
            self.tt_store(tkey, depth, best_score, flag, best_move);
        }

        best_score
    }

    /// Null-move probe: the side to move "passes", so the opponent moves with
    /// the initiative. Returned value is from the perspective of `side`.
    #[allow(clippy::too_many_arguments)]
    fn null_probe(
        &mut self,
        board: &[Option<Piece>; 63],
        depth: i32,
        alpha: f64,
        beta: f64,
        side: Side,
        ply: i32,
        path: &mut Vec<PositionKey>,
    ) -> f64 {
        if depth <= 0 {
            return -self.quiescence(board, -beta, -alpha, side.opponent(), ply, path);
        }
        -self.alpha_beta(board, depth, -beta, -alpha, side.opponent(), ply + 1, path)
    }

    fn quiescence(
        &mut self,
        board: &[Option<Piece>; 63],
        alpha: f64,
        beta: f64,
        side: Side,
        ply: i32,
        path: &mut Vec<PositionKey>,
    ) -> f64 {
        if self.budget.tick() {
            return self.static_eval(board, side);
        }
        if ply as usize >= MAX_PLY + 16 {
            return self.static_eval(board, side);
        }

        let key = key_of(board, side);
        if self.is_repetition(&key, path) {
            return 0.0;
        }

        let stand_pat = self.static_eval(board, side);
        let mut alpha = alpha;
        if stand_pat >= beta {
            return beta;
        }
        if stand_pat > alpha {
            alpha = stand_pat;
        }

        let mut captures: Vec<Move> = rules::legal_moves(board, side)
            .into_iter()
            .filter(|m| m.is_capture)
            .collect();
        if captures.is_empty() {
            return stand_pat;
        }
        captures.sort_by_key(|m| -self.capture_score(board, m));

        let start_len = path.len();
        let mut best = stand_pat;
        for m in captures {
            if self.budget.exhausted() {
                break;
            }
            if ply > 2 && self.see(board, &m) < 0 {
                continue;
            }
            let child = rules::apply_move(board, &m);
            path.push(key_of(&child, side.opponent()));
            let val = -self.quiescence(&child, -beta, -alpha, side.opponent(), ply + 1, path);
            path.truncate(start_len);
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
    }

    /// Static evaluation from `side`'s perspective (the evaluator is written
    /// side-relative, so this is a direct call).
    fn static_eval(&self, board: &[Option<Piece>; 63], side: Side) -> f64 {
        eval::evaluate(board, side)
    }

    fn order_moves(
        &self,
        board: &[Option<Piece>; 63],
        side: Side,
        moves: Vec<Move>,
        tt_move: Option<Move>,
        ply: usize,
    ) -> Vec<Move> {
        let enemy_den = board::enemy_den(side);
        let den_row = board::row_of(enemy_den) as i32;
        let den_col = board::col_of(enemy_den) as i32;
        let mut scored: Vec<(i64, Move)> = moves
            .into_iter()
            .map(|m| {
                let mut score: i64 = 0;
                if tt_move == Some(m) {
                    score += 10_000_000;
                }
                if m.is_capture {
                    score += 1_000_000 + self.see(board, &m) as i64 * 100;
                }
                if ply < MAX_PLY {
                    for (i, k) in self.killers[ply].iter().enumerate() {
                        if *k == Some(m) {
                            score += 500_000 - i as i64 * 10_000;
                        }
                    }
                }
                score += self.history[side as usize][m.from as usize][m.to as usize] as i64;
                let dist = (board::row_of(m.to) as i32 - den_row).abs()
                    + (board::col_of(m.to) as i32 - den_col).abs();
                score += (20 - dist) as i64;
                (score, m)
            })
            .collect();
        scored.sort_by(|a, b| b.0.cmp(&a.0));
        scored.into_iter().map(|(_, m)| m).collect()
    }

    fn capture_score(&self, board: &[Option<Piece>; 63], m: &Move) -> i64 {
        let victim = board[m.to as usize]
            .map(|p| material_value(&p))
            .unwrap_or(0) as i64;
        let attacker = board[m.from as usize]
            .map(|p| material_value(&p))
            .unwrap_or(0) as i64;
        victim * 16 - attacker + self.see(board, m) as i64
    }

    fn add_killer(&mut self, ply: usize, m: &Move) {
        if ply >= MAX_PLY {
            return;
        }
        let slots = &mut self.killers[ply];
        if slots[0] == Some(*m) {
            return;
        }
        slots[1] = slots[0];
        slots[0] = Some(*m);
    }

    fn is_killer(&self, ply: usize, m: &Move) -> bool {
        ply < MAX_PLY && self.killers[ply].iter().flatten().any(|k| k == m)
    }

    fn add_history(&mut self, side: Side, m: &Move, depth: i32) {
        let entry = &mut self.history[side as usize][m.from as usize][m.to as usize];
        *entry = (*entry + depth * depth).min(1 << 20);
    }

    /// A position is a draw when it has already occurred (in the real game or
    /// earlier on this search path) at least twice before this occurrence.
    fn is_repetition(&self, key: &PositionKey, path: &[PositionKey]) -> bool {
        let prior = self.rep_counts.get(key).copied().unwrap_or(0) as usize;
        let in_path = path.iter().filter(|&&k| k == *key).count();
        prior + in_path >= REPETITION_LIMIT
    }

    fn tt_probe(&self, key: u64, depth: i32) -> Option<TtEntry> {
        let idx = (key as usize) & (TT_SIZE - 1);
        let e = self.tt[idx]?;
        if e.key == key && e.depth >= depth {
            Some(e)
        } else {
            None
        }
    }

    fn tt_store(&mut self, key: u64, depth: i32, value: f64, flag: u8, best: Option<Move>) {
        let idx = (key as usize) & (TT_SIZE - 1);
        let replace = match self.tt[idx] {
            Some(e) => e.key != key || e.depth <= depth,
            None => true,
        };
        if replace {
            self.tt[idx] = Some(TtEntry {
                key,
                depth,
                value,
                flag,
                best,
            });
        }
    }

    fn tt_best(&self, board: &[Option<Piece>; 63], side: Side) -> Option<Move> {
        let key = tt_key(&key_of(board, side));
        let idx = (key as usize) & (TT_SIZE - 1);
        self.tt[idx].filter(|e| e.key == key).and_then(|e| e.best)
    }

    /// Static exchange evaluation on the target square of `m`.
    /// Positive means the capture wins material.
    fn see(&self, board: &[Option<Piece>; 63], m: &Move) -> i32 {
        let target = match board[m.to as usize] {
            Some(t) => t,
            None => return 0,
        };
        let mut occ = *board;
        let attacker = match occ[m.from as usize].take() {
            Some(a) => a,
            None => return 0,
        };
        occ[m.to as usize] = Some(attacker);

        let mut gain = [0i32; 32];
        gain[0] = material_value(&target);
        let mut side = attacker.owner.opponent();
        let mut piece_on_sq = attacker;
        let mut depth = 1usize;

        while depth < gain.len() {
            let Some((from, captured)) = least_valuable_attacker(&occ, m.to, side) else {
                break;
            };
            gain[depth] = material_value(&piece_on_sq);
            occ[from as usize] = None;
            occ[m.to as usize] = Some(captured);
            piece_on_sq = captured;
            side = side.opponent();
            depth += 1;
        }

        for i in (1..depth).rev() {
            gain[i - 1] = gain[i - 1] - gain[i].max(0);
        }
        gain[0]
    }
}

/// The least valuable attacker of `square` belonging to `side`, with its rank
/// as effective value (trap-aware), plus the piece.
fn least_valuable_attacker(
    board: &[Option<Piece>; 63],
    square: u8,
    side: Side,
) -> Option<(u8, Piece)> {
    let mut best: Option<(u8, Piece)> = None;
    let mut best_val = i32::MAX;
    for idx in 0..63usize {
        let Some(p) = board[idx] else { continue };
        if p.owner != side {
            continue;
        }
        let from = idx as u8;
        let from_water = board::is_water_idx(from);
        let to_water = board::is_water_idx(square);
        // Mirror the movement legality: attacker must be able to legally
        // capture on `square`. Cheap test via can_capture against the piece
        // standing there (a synthetic enemy piece is not needed; use a dummy
        // of the lowest possible rank to allow any capture the rules allow).
        if from_water != to_water {
            continue;
        }
        if to_water && p.kind != crate::piece::Animal::Rat {
            continue;
        }
        if !from_water && to_water {
            continue; // land -> water captures are impossible
        }
        // Check adjacency or jump legality.
        let adjacent = board::adjacent(from).contains(&Some(square));
        let jump = if p.kind == crate::piece::Animal::Lion {
            board::jump_landings(from, board::JumpKind::Lion).contains(&square)
        } else if p.kind == crate::piece::Animal::Tiger {
            board::jump_landings(from, board::JumpKind::Tiger).contains(&square)
        } else {
            false
        };
        if !adjacent && !jump {
            continue;
        }
        let val = rules::effective_rank(p, from) as i32;
        if val < best_val {
            best_val = val;
            best = Some((from, p));
        }
    }
    best
}

/// Extend by 1 ply when the move lands adjacent to the enemy den (den-threat extension).
fn den_extension(m: &Move, side: Side) -> i32 {
    let den = board::enemy_den(side);
    let d = board::adjacent(den)
        .into_iter()
        .flatten()
        .any(|n| n == m.to)
        || m.to == den;
    if d {
        1
    } else {
        0
    }
}

/// Convenience wrapper: run a fresh search and return the chosen move.
/// Clock-free and deterministic: the Arena path and the test-suite use this.
pub fn search_best_move(
    board: &[Option<Piece>; 63],
    side: Side,
    rep_counts: &HashMap<PositionKey, u32>,
    seed: u32,
    node_budget: u32,
) -> Option<Move> {
    search_best_move_with_deadline(board, side, rep_counts, seed, node_budget, None)
}

/// Convenience wrapper with an optional wall-clock deadline (milliseconds,
/// `js_sys::Date::now()` epoch). Only the standalone build ever passes `Some`.
pub fn search_best_move_with_deadline(
    board: &[Option<Piece>; 63],
    side: Side,
    rep_counts: &HashMap<PositionKey, u32>,
    seed: u32,
    node_budget: u32,
    deadline_ms: Option<f64>,
) -> Option<Move> {
    let legal = rules::legal_moves(board, side);
    if legal.is_empty() {
        return None;
    }
    let mut searcher = Searcher::new(seed);
    Some(searcher.choose_move(board, side, &legal, rep_counts, node_budget, deadline_ms))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::piece::{initial_board, Animal, Piece, Side};

    fn game_map() -> HashMap<PositionKey, u32> {
        let mut m = HashMap::new();
        m.insert(crate::rules::position_key(&initial_board(), Side::Red), 1);
        m
    }

    #[test]
    fn search_returns_legal_move() {
        let board = initial_board();
        let counts = game_map();
        let mv = search_best_move(&board, Side::Red, &counts, 42, 10_000).expect("a move");
        let legal = crate::rules::legal_moves(&board, Side::Red);
        assert!(legal.contains(&mv), "searched move must be legal: {mv:?}");
    }

    #[test]
    fn search_is_deterministic_for_same_seed() {
        let board = initial_board();
        let counts = game_map();
        let a = search_best_move(&board, Side::Red, &counts, 7, 20_000);
        let b = search_best_move(&board, Side::Red, &counts, 7, 20_000);
        assert_eq!(a, b);
    }

    #[test]
    fn search_takes_the_winning_move() {
        // Red lion on 10, one step from the blue den at 3; red to move with a
        // forced win available.
        let mut board = [None; 63];
        board[10] = Some(Piece::new(Side::Red, Animal::Lion));
        board[20] = Some(Piece::new(Side::Blue, Animal::Rat));
        let mut counts = HashMap::new();
        counts.insert(crate::rules::position_key(&board, Side::Red), 1);
        let mv = search_best_move(&board, Side::Red, &counts, 1, 50_000).expect("a move");
        assert_eq!(mv.to, 3, "must go straight into the den");
    }

    #[test]
    fn search_captures_hanging_tiger() {
        // Red lion adjacent to a blue tiger, nothing else on the board.
        // (A lion outranks a tiger 7 > 6, so the capture is legal and free.)
        let mut board = [None; 63];
        board[28] = Some(Piece::new(Side::Red, Animal::Lion)); // row 4, col 0
        board[21] = Some(Piece::new(Side::Blue, Animal::Tiger)); // row 3, col 0, adjacent
        let mut counts = HashMap::new();
        counts.insert(crate::rules::position_key(&board, Side::Red), 1);
        let mv = search_best_move(&board, Side::Red, &counts, 3, 50_000).expect("a move");
        assert_eq!(mv.to, 21, "should take the free tiger");
    }

    #[test]
    fn zero_budget_still_returns_a_legal_move() {
        let board = initial_board();
        let counts = game_map();
        let mv = search_best_move(&board, Side::Red, &counts, 99, 1).expect("a move");
        let legal = crate::rules::legal_moves(&board, Side::Red);
        assert!(legal.contains(&mv));
    }
}
