//! Evaluation module for Jungle (Dou Shou Qi).
//! Mirrors `src/ai/evaluation.py`.

use crate::board::{
    adjacent_positions, is_river, jump_positions, BOTTOM_DEN, BOARD_HEIGHT, BOARD_WIDTH, TOP_DEN,
};
use crate::moves::Move;
use crate::piece::{sq, unsq, Piece, PieceType, Player};
use crate::rules;
use std::collections::HashMap;

pub const MATERIAL_VALUES: [i32; 9] = [0, 6, 20, 30, 40, 50, 60, 70, 90];

const HANGING_FACTOR: f64 = 1.0;
const DEN_DEFENSE_PENALTY: f64 = 120.0;
const TRAP_DISCOUNT: f64 = 0.8;

#[inline]
pub fn material_value(piece: &Piece) -> i32 {
    MATERIAL_VALUES[piece.piece_type.rank() as usize]
}

/// Full evaluation: material + positional + mobility + tactics.
pub fn evaluate(pieces: &HashMap<usize, Piece>, player: Player) -> f64 {
    let material = evaluate_material(pieces, player);
    let position = evaluate_position(pieces, player);
    let mobility = evaluate_mobility(pieces, player);
    let tactics = evaluate_tactics(pieces, player);

    material * 1.0 + position * 0.4 + mobility * 0.3 + tactics
}

/// Static eval without mobility (used by quiescence / interior nodes).
pub fn evaluate_static(pieces: &HashMap<usize, Piece>, player: Player, with_tactics: bool) -> f64 {
    let mut score = evaluate_material(pieces, player) + evaluate_position(pieces, player) * 0.4;
    if with_tactics {
        score += evaluate_tactics(pieces, player);
    }
    score
}

/// Immediate win: a piece of `player` is sitting on the enemy den.
pub fn is_winning_position(pieces: &HashMap<usize, Piece>, player: Player) -> bool {
    let enemy_den = match player {
        Player::Top => BOTTOM_DEN,
        Player::Bottom => TOP_DEN,
    };
    matches!(pieces.get(&sq(enemy_den.0, enemy_den.1)), Some(p) if p.player == player)
}

fn evaluate_material(pieces: &HashMap<usize, Piece>, player: Player) -> f64 {
    let mut score = 0.0;
    for piece in pieces.values() {
        let value = material_value(piece) as f64;
        if piece.player == player {
            score += value;
        } else {
            score -= value;
        }
    }
    score
}

fn evaluate_position(pieces: &HashMap<usize, Piece>, player: Player) -> f64 {
    let mut score = 0.0;
    let (enemy_den, _own_den) = match player {
        Player::Bottom => (TOP_DEN, BOTTOM_DEN),
        Player::Top => (BOTTOM_DEN, TOP_DEN),
    };
    let (enemy_c, enemy_r) = enemy_den;

    for (&key, piece) in pieces.iter() {
        let (col, row) = unsq(key);
        let is_own = piece.player == player;
        let sign: f64 = if is_own { 1.0 } else { -1.0 };

        let dist_to_enemy = (col as i32 - enemy_c as i32).abs() + (row as i32 - enemy_r as i32).abs();

        let top_pieces = [
            PieceType::Lion,
            PieceType::Tiger,
            PieceType::Wolf,
            PieceType::Leopard,
        ];
        if dist_to_enemy <= 3 && top_pieces.contains(&piece.piece_type) {
            score += sign * (30.0 - dist_to_enemy as f64 * 8.0);
        }

        if piece.piece_type == PieceType::Rat {
            if (col, row) == enemy_den {
                score += sign * 50.0;
            }
            score += sign * (18.0 - dist_to_enemy as f64 * 2.0).max(0.0);
        }

        if is_on_enemy_trap(piece, col, row) {
            score -= sign * material_value(piece) as f64 * TRAP_DISCOUNT;
        }
    }

    score
}

fn is_on_enemy_trap(piece: &Piece, col: u8, row: u8) -> bool {
    if let Some(owner) = crate::board::trap_owner(col, row) {
        return owner != piece.player.as_str();
    }
    false
}

fn evaluate_mobility(pieces: &HashMap<usize, Piece>, player: Player) -> f64 {
    let mut score = 0.0;
    for (&key, piece) in pieces.iter() {
        let (col, row) = unsq(key);
        let mut mob: i32 = 0;
        for (dc, dr) in [(0i32, 1i32), (0, -1), (1, 0), (-1, 0)] {
            let nc = col as i32 + dc;
            let nr = row as i32 + dr;
            if nc < 1 || nc > BOARD_WIDTH as i32 || nr < 1 || nr > BOARD_HEIGHT as i32 {
                continue;
            }
            if is_river(nc as u8, nr as u8) {
                if piece.piece_type == PieceType::Rat {
                    mob += 1;
                }
            } else {
                mob += 1;
            }
        }
        if piece.piece_type == PieceType::Lion {
            mob += jump_positions(PieceType::Lion, col, row).len() as i32 * 3;
        } else if piece.piece_type == PieceType::Tiger {
            mob += jump_positions(PieceType::Tiger, col, row).len() as i32 * 3;
        }
        let sign: f64 = if piece.player == player { 1.0 } else { -1.0 };
        score += mob as f64 * sign;
    }
    score
}

fn evaluate_tactics(pieces: &HashMap<usize, Piece>, player: Player) -> f64 {
    let mut score = 0.0;
    let own = player;
    let enemy = player.opponent();

    let own_den = match own {
        Player::Bottom => BOTTOM_DEN,
        Player::Top => TOP_DEN,
    };

    let enemy_captures = capture_moves(pieces, enemy);
    let own_captures = capture_moves(pieces, own);

    // 1) Hanging pieces
    for (&key, piece) in pieces.iter() {
        let (col, row) = unsq(key);
        if piece.player == own {
            if is_hanging((col, row), piece, pieces, &enemy_captures) {
                score -= material_value(piece) as f64 * HANGING_FACTOR;
            }
        } else if is_hanging((col, row), piece, pieces, &own_captures) {
            score += material_value(piece) as f64 * HANGING_FACTOR;
        }
    }

    // 2) Den defence
    if enemy_can_enter_den(pieces, own_den, enemy) && !den_is_defended(pieces, own, own_den) {
        score -= DEN_DEFENSE_PENALTY;
    }

    score
}

/// Only the capture moves for `side` — avoids generating quiet moves.
pub fn capture_moves(pieces: &HashMap<usize, Piece>, side: Player) -> Vec<Move> {
    let mut moves = Vec::new();
    for (&key, piece) in pieces.iter() {
        if piece.player != side {
            continue;
        }
        let (col, row) = unsq(key);
        for (c, r) in adjacent_positions(col, row) {
            if let Some(target) = pieces.get(&sq(c, r)) {
                if target.player != side {
                    // Reuse rules' move generator by testing the move.
                    let cand = Move::with_kind(col, row, c, r, false, true);
                    if is_legal_capture(pieces, piece, &cand) {
                        moves.push(cand);
                    }
                }
            }
        }
        for (c, r) in jump_positions(piece.piece_type, col, row) {
            if let Some(target) = pieces.get(&sq(c, r)) {
                if target.player != side {
                    let cand = Move::with_kind(col, row, c, r, true, true);
                    if is_legal_capture(pieces, piece, &cand) {
                        moves.push(cand);
                    }
                }
            }
        }
    }
    moves
}

/// Test whether a candidate capture move is legal.
/// Mirrors the rules module's `_try_normal_move` / `_try_jump_move` checks
/// restricted to captures (the only kind this evaluator generates).
fn is_legal_capture(
    pieces: &HashMap<usize, Piece>,
    piece: &Piece,
    cand: &Move,
) -> bool {
    // Own den is off-limits entirely.
    let own_den = match piece.player {
        Player::Top => TOP_DEN,
        Player::Bottom => BOTTOM_DEN,
    };
    if (cand.to_col, cand.to_row) == own_den {
        return false;
    }

    // Only the rat may enter water.
    if is_river(cand.to_col, cand.to_row) && piece.piece_type != PieceType::Rat {
        return false;
    }

    // Jumps may not cross a rat.
    if cand.is_jump {
        for (c, r) in crate::board::positions_between(cand.from_col, cand.from_row, cand.to_col, cand.to_row) {
            if let Some(blocker) = pieces.get(&sq(c, r)) {
                if blocker.piece_type == PieceType::Rat {
                    return false;
                }
            }
        }
    }

    let defender = match pieces.get(&sq(cand.to_col, cand.to_row)) {
        Some(d) => d,
        None => return false,
    };
    if defender.player == piece.player {
        return false;
    }

    rules::can_capture_at(
        piece,
        (cand.from_col, cand.from_row),
        defender,
        (cand.to_col, cand.to_row),
    )
}

fn enemy_can_enter_den(pieces: &HashMap<usize, Piece>, den: (u8, u8), enemy: Player) -> bool {
    let (c, r) = den;
    for (dc, dr) in [(0i32, 1i32), (0, -1), (1, 0), (-1, 0)] {
        let nc = c as i32 + dc;
        let nr = r as i32 + dr;
        if nc < 1 || nc > BOARD_WIDTH as i32 || nr < 1 || nr > BOARD_HEIGHT as i32 {
            continue;
        }
        if let Some(p) = pieces.get(&sq(nc as u8, nr as u8)) {
            if p.player == enemy {
                return true;
            }
        }
    }
    false
}

fn den_is_defended(pieces: &HashMap<usize, Piece>, player: Player, den: (u8, u8)) -> bool {
    let (c, r) = den;
    if let Some(p) = pieces.get(&sq(c, r)) {
        if p.player == player {
            return true;
        }
    }
    for (dc, dr) in [(0i32, 1i32), (0, -1), (1, 0), (-1, 0)] {
        let nc = c as i32 + dc;
        let nr = r as i32 + dr;
        if nc < 1 || nc > BOARD_WIDTH as i32 || nr < 1 || nr > BOARD_HEIGHT as i32 {
            continue;
        }
        if let Some(p) = pieces.get(&sq(nc as u8, nr as u8)) {
            if p.player == player {
                return true;
            }
        }
    }
    false
}

fn is_hanging(
    pos: (u8, u8),
    piece: &Piece,
    pieces: &HashMap<usize, Piece>,
    attacker_captures: &[Move],
) -> bool {
    let (col, row) = pos;
    let targets: Vec<&Move> = attacker_captures
        .iter()
        .filter(|m| m.to_col == col && m.to_row == row)
        .collect();
    if targets.is_empty() {
        return false;
    }

    // Defended if one of our pieces could recapture on that square.
    let mut cheapest_defender: Option<i32> = None;
    for (dc, dr) in [(0i32, 1i32), (0, -1), (1, 0), (-1, 0)] {
        let nc = col as i32 + dc;
        let nr = row as i32 + dr;
        if nc < 1 || nc > BOARD_WIDTH as i32 || nr < 1 || nr > BOARD_HEIGHT as i32 {
            continue;
        }
        if let Some(p) = pieces.get(&sq(nc as u8, nr as u8)) {
            if p.player == piece.player {
                let v = material_value(p);
                cheapest_defender = Some(cheapest_defender.map_or(v, |m| m.min(v)));
            }
        }
    }
    let cheapest_defender = match cheapest_defender {
        Some(v) => v,
        None => return true,
    };

    let mut cheapest_attacker = i32::MAX;
    for cap in &targets {
        if let Some(atk) = pieces.get(&sq(cap.from_col, cap.from_row)) {
            cheapest_attacker = cheapest_attacker.min(material_value(atk));
        }
    }
    if cheapest_attacker == i32::MAX {
        return true;
    }

    cheapest_attacker <= cheapest_defender
}
