//! Evaluation for `desktop-jungle-v2`.
//!
//! Material + positional + mobility + tactics, from the perspective of
//! `player` (positive = good for `player`). All coordinates are square
//! indices; the enemy den for `Red` is BLUE_DEN and vice versa.

use crate::board::{self, BLUE_DEN, RED_DEN};
use crate::piece::{Animal, Piece, Side};
use crate::rules;

pub const MATERIAL_VALUES: [i32; 9] = [0, 6, 20, 30, 40, 50, 60, 70, 90];

const HANGING_FACTOR: f64 = 1.0;
const DEN_DEFENSE_PENALTY: f64 = 120.0;
const TRAP_DISCOUNT: f64 = 0.8;
const TOP_TIERS: [Animal; 4] = [Animal::Lion, Animal::Tiger, Animal::Wolf, Animal::Leopard];

#[inline]
pub fn material_value(piece: &Piece) -> i32 {
    MATERIAL_VALUES[piece.kind.rank() as usize]
}

/// Full evaluation: material + positional + mobility + tactics.
pub fn evaluate(board: &[Option<Piece>; 63], player: Side) -> f64 {
    let material = evaluate_material(board, player);
    let position = evaluate_position(board, player);
    let mobility = evaluate_mobility(board, player);
    let tactics = evaluate_tactics(board, player);
    material + position * 0.4 + mobility * 0.3 + tactics
}

/// Static eval without mobility (used by quiescence and aborted searches).
pub fn evaluate_static(board: &[Option<Piece>; 63], player: Side, with_tactics: bool) -> f64 {
    let mut score = evaluate_material(board, player) + evaluate_position(board, player) * 0.4;
    if with_tactics {
        score += evaluate_tactics(board, player);
    }
    score
}

fn enemy_den_of(player: Side) -> u8 {
    match player {
        Side::Red => BLUE_DEN,
        Side::Blue => RED_DEN,
    }
}

fn own_den_of(player: Side) -> u8 {
    match player {
        Side::Red => RED_DEN,
        Side::Blue => BLUE_DEN,
    }
}

fn evaluate_material(board: &[Option<Piece>; 63], player: Side) -> f64 {
    let mut score = 0.0f64;
    for piece in board.iter().flatten() {
        let v = material_value(piece) as f64;
        if piece.owner == player {
            score += v;
        } else {
            score -= v;
        }
    }
    score
}

fn evaluate_position(board: &[Option<Piece>; 63], player: Side) -> f64 {
    let mut score = 0.0f64;
    let enemy_den = enemy_den_of(player);
    let own_den = own_den_of(player);

    for (idx, cell) in board.iter().enumerate() {
        let Some(piece) = cell else { continue };
        let (x, y) = (
            board::col_of(idx as u8) as i32,
            board::row_of(idx as u8) as i32,
        );
        let sign = if piece.owner == player { 1.0 } else { -1.0 };
        // Each piece is measured against the den it attacks: the evaluating
        // side's pieces race toward the enemy den, the opponent's pieces
        // race toward the evaluating side's own den.
        let target_den = if piece.owner == player { enemy_den } else { own_den };
        let (edx, edy) = (
            board::col_of(target_den) as i32,
            board::row_of(target_den) as i32,
        );
        let dist = (x - edx).abs() + (y - edy).abs();

        if TOP_TIERS.contains(&piece.kind) && dist <= 3 {
            score += sign * (30.0 - dist as f64 * 8.0);
        }

        if piece.kind == Animal::Rat {
            if idx as u8 == enemy_den && piece.owner == player {
                score += sign * 50.0;
            }
            score += sign * (18.0 - dist as f64 * 2.0).max(0.0);
        }

        // Standing on an enemy trap: the piece is effectively out of the fight.
        if let Some(owner) = board::owner_of_trap(idx as u8) {
            if owner != piece.owner {
                score -= sign * material_value(piece) as f64 * TRAP_DISCOUNT;
            }
        }
    }
    score
}

fn evaluate_mobility(board: &[Option<Piece>; 63], player: Side) -> f64 {
    let mut score = 0.0f64;
    for (idx, cell) in board.iter().enumerate() {
        let Some(piece) = cell else { continue };
        let (x, y) = (
            board::col_of(idx as u8) as i32,
            board::row_of(idx as u8) as i32,
        );
        let mut mobility = 0i32;
        for (dx, dy) in [(0i32, 1i32), (0, -1), (1, 0), (-1, 0)] {
            let (nx, ny) = (x + dx, y + dy);
            if !board::in_bounds(nx, ny) {
                continue;
            }
            if board::is_water_idx((ny * 7 + nx) as u8) {
                if piece.kind == Animal::Rat {
                    mobility += 1;
                }
            } else {
                mobility += 1;
            }
        }
        match piece.kind {
            Animal::Lion => {
                mobility += board::jump_landings(idx as u8, board::JumpKind::Lion).len() as i32 * 3
            }
            Animal::Tiger => {
                mobility += board::jump_landings(idx as u8, board::JumpKind::Tiger).len() as i32 * 3
            }
            _ => {}
        }
        score += mobility as f64 * if piece.owner == player { 1.0 } else { -1.0 };
    }
    score
}

/// Capture moves for `side` in the current position (uses the real generator,
/// so it is always consistent with the rules).
fn capture_moves(board: &[Option<Piece>; 63], side: Side) -> Vec<crate::moves::Move> {
    rules::legal_moves(board, side)
        .into_iter()
        .filter(|m| m.is_capture)
        .collect()
}

fn evaluate_tactics(board: &[Option<Piece>; 63], player: Side) -> f64 {
    let mut score = 0.0f64;
    let enemy = player.opponent();

    let own_caps = capture_moves(board, player);
    let enemy_caps = capture_moves(board, enemy);

    // 1) Hanging pieces.
    for (idx, cell) in board.iter().enumerate() {
        let Some(piece) = cell else { continue };
        let square = idx as u8;
        if piece.owner == player {
            if is_hanging(board, square, piece, &enemy_caps) {
                score -= material_value(piece) as f64 * HANGING_FACTOR;
            }
        } else if is_hanging(board, square, piece, &own_caps) {
            score += material_value(piece) as f64 * HANGING_FACTOR;
        }
    }

    // 2) Den defence: an undefended den next to an enemy piece is about to fall.
    let own_den = own_den_of(player);
    if enemy_adjacent_to_den(board, own_den, enemy) && !den_is_defended(board, player, own_den) {
        score -= DEN_DEFENSE_PENALTY;
    }

    score
}

fn is_hanging(
    board: &[Option<Piece>; 63],
    square: u8,
    piece: &Piece,
    enemy_captures: &[crate::moves::Move],
) -> bool {
    let targets: Vec<&crate::moves::Move> =
        enemy_captures.iter().filter(|m| m.to == square).collect();
    if targets.is_empty() {
        return false;
    }

    // Cheapest defender of the square (adjacent friendly piece).
    let mut cheapest_defender: Option<i32> = None;
    for adj in board::adjacent(square).into_iter().flatten() {
        if let Some(p) = board[adj as usize] {
            if p.owner == piece.owner {
                let v = material_value(&p);
                cheapest_defender = Some(cheapest_defender.map_or(v, |m: i32| m.min(v)));
            }
        }
    }
    // A defender sitting on the square itself counts (it is the piece being defended — ignore).
    let Some(cheapest_defender) = cheapest_defender else {
        return true; // undefended and attacked
    };

    let mut cheapest_attacker = i32::MAX;
    for cap in targets {
        if let Some(att) = board[cap.from as usize] {
            cheapest_attacker = cheapest_attacker.min(material_value(&att));
        }
    }
    cheapest_attacker == i32::MAX || cheapest_attacker <= cheapest_defender
}

fn enemy_adjacent_to_den(board: &[Option<Piece>; 63], den: u8, enemy: Side) -> bool {
    board::adjacent(den)
        .into_iter()
        .flatten()
        .any(|n| matches!(board[n as usize], Some(p) if p.owner == enemy))
}

fn den_is_defended(board: &[Option<Piece>; 63], player: Side, den: u8) -> bool {
    if let Some(p) = board[den as usize] {
        if p.owner == player {
            return true;
        }
    }
    board::adjacent(den)
        .into_iter()
        .flatten()
        .any(|n| matches!(board[n as usize], Some(p) if p.owner == player))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::piece::{initial_board, Animal, Piece, Side};

    #[test]
    fn opening_position_is_roughly_balanced() {
        let board = initial_board();
        let score = evaluate(&board, Side::Red);
        assert!(
            score.abs() < 60.0,
            "opening eval should be near 0, got {score}"
        );
    }

    #[test]
    fn winning_position_scores_positive() {
        // Red lion and tiger vs a lone blue rat: material 130 - 6 = 124.
        let mut board = [None; 63];
        board[42] = Some(Piece::new(Side::Red, Animal::Lion));
        board[56] = Some(Piece::new(Side::Red, Animal::Tiger));
        board[0] = Some(Piece::new(Side::Blue, Animal::Rat));
        let score = evaluate(&board, Side::Red);
        assert!(
            score > 100.0,
            "large material lead should score high, got {score}"
        );
    }

    #[test]
    fn evaluation_is_color_antisymmetric() {
        // evaluate(board, Red) must always equal -evaluate(board, Blue):
        // the two sides must face a mirror-image evaluation function.
        let mut board = initial_board();
        let mut side = Side::Red;
        for ply in 0..16 {
            let score_red = evaluate(&board, Side::Red);
            let score_blue = evaluate(&board, Side::Blue);
            assert!(
                (score_red + score_blue).abs() < 1e-6,
                "not antisymmetric at ply {ply}: {score_red} vs {score_blue}"
            );
            // Play the first legal move for each side in turn to visit a
            // variety of mid-game positions.
            let moves = crate::rules::legal_moves(&board, side);
            let Some(mv) = moves.first() else { break };
            board = crate::rules::apply_move(&board, mv);
            side = side.opponent();
        }
    }

    #[test]
    fn trapped_piece_is_penalized() {
        // Red elephant on a red... no: on a BLUE trap (blue owns 2,4,10).
        let mut free = [None; 63];
        free[20] = Some(Piece::new(Side::Red, Animal::Elephant));
        free[0] = Some(Piece::new(Side::Blue, Animal::Rat));
        let mut trapped = [None; 63];
        trapped[2] = Some(Piece::new(Side::Red, Animal::Elephant)); // blue trap
        trapped[0] = Some(Piece::new(Side::Blue, Animal::Rat));
        let free_score = evaluate_position(&free, Side::Red);
        let trapped_score = evaluate_position(&trapped, Side::Red);
        assert!(trapped_score < free_score);
    }
}
