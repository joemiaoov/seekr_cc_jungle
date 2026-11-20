//! Rules module for Jungle (Dou Shou Qi).
//! Mirrors `src/game/rules.py`.
//!
//! Representation: `pieces` is a `HashMap<usize, Piece>` keyed by
//! `sq(col, row) = col * 16 + row` (col 1-7, row 1-9).

use crate::board::{
    adjacent_positions, is_river, jump_positions, positions_between, trap_owner, BOTTOM_DEN,
    TOP_DEN,
};
use crate::moves::Move;
use crate::piece::{sq, unsq, Piece, PieceType, Player};
use std::collections::HashMap;

pub const DEFAULT_PLY_LIMIT: u32 = 200;

/// Hashable key identifying a position for repetition detection.
/// Two positions are identical when the same kinds of pieces stand on the
/// same squares and the same side is to move.
pub type PositionKey = (Vec<(u8, u8, u8, u8)>, u8);

pub fn position_key(pieces: &HashMap<usize, Piece>, side_to_move: Player) -> PositionKey {
    let mut items: Vec<(u8, u8, u8, u8)> = pieces
        .iter()
        .map(|(&key, p)| {
            let (col, row) = unsq(key);
            (col, row, p.piece_type.rank(), p.player.flag())
        })
        .collect();
    items.sort_unstable();
    (items, side_to_move.flag())
}

/// Effective rank: a piece standing on the *opponent's* trap square is reduced
/// to rank 0 (capturable by anything). A piece on its own trap is unaffected.
pub fn effective_rank(piece: &Piece, col: u8, row: u8) -> u8 {
    if let Some(owner) = trap_owner(col, row) {
        let piece_side = piece.player.as_str();
        if owner != piece_side {
            return 0;
        }
    }
    piece.rank()
}

pub fn get_legal_moves(pieces: &HashMap<usize, Piece>, current_player: Player) -> Vec<Move> {
    let mut moves = Vec::with_capacity(64);
    for (&key, piece) in pieces.iter() {
        if piece.player != current_player {
            continue;
        }
        let (col, row) = unsq(key);
        moves.extend(normal_moves(col, row, piece, pieces));
        moves.extend(jump_moves(col, row, piece, pieces));
    }
    moves
}

fn is_own_den(col: u8, row: u8, piece: &Piece) -> bool {
    let den = match piece.player {
        Player::Top => TOP_DEN,
        Player::Bottom => BOTTOM_DEN,
    };
    (col, row) == den
}

fn normal_moves(
    col: u8,
    row: u8,
    piece: &Piece,
    pieces: &HashMap<usize, Piece>,
) -> Vec<Move> {
    let mut moves = Vec::new();
    for (c, r) in adjacent_positions(col, row) {
        if let Some(m) = try_normal_move(col, row, c, r, piece, pieces) {
            moves.push(m);
        }
    }
    moves
}

fn try_normal_move(
    from_col: u8,
    from_row: u8,
    to_col: u8,
    to_row: u8,
    piece: &Piece,
    pieces: &HashMap<usize, Piece>,
) -> Option<Move> {
    if is_own_den(to_col, to_row, piece) {
        return None;
    }

    let target = pieces.get(&sq(to_col, to_row));
    if let Some(t) = target {
        if t.player == piece.player {
            return None;
        }
    }

    if is_river(to_col, to_row) && piece.piece_type != PieceType::Rat {
        return None;
    }

    match target {
        None => Some(Move::new(from_col, from_row, to_col, to_row)),
        Some(t) => {
            if can_capture_at(piece, (from_col, from_row), t, (to_col, to_row)) {
                Some(Move::with_kind(from_col, from_row, to_col, to_row, false, true))
            } else {
                None
            }
        }
    }
}

fn jump_moves(
    col: u8,
    row: u8,
    piece: &Piece,
    pieces: &HashMap<usize, Piece>,
) -> Vec<Move> {
    let mut moves = Vec::new();
    for (to_col, to_row) in jump_positions(piece.piece_type, col, row) {
        if let Some(m) = try_jump_move(col, row, to_col, to_row, piece, pieces) {
            moves.push(m);
        }
    }
    moves
}

fn try_jump_move(
    from_col: u8,
    from_row: u8,
    to_col: u8,
    to_row: u8,
    piece: &Piece,
    pieces: &HashMap<usize, Piece>,
) -> Option<Move> {
    if is_own_den(to_col, to_row, piece) {
        return None;
    }

    // The jump may not cross a square occupied by a rat (either colour).
    for (c, r) in positions_between(from_col, from_row, to_col, to_row) {
        if let Some(blocker) = pieces.get(&sq(c, r)) {
            if blocker.piece_type == PieceType::Rat {
                return None;
            }
        }
    }

    let target = pieces.get(&sq(to_col, to_row));
    if let Some(t) = target {
        if t.player == piece.player {
            return None;
        }
    }

    match target {
        None => Some(Move::with_kind(from_col, from_row, to_col, to_row, true, false)),
        Some(t) => {
            if can_capture_at(piece, (from_col, from_row), t, (to_col, to_row)) {
                Some(Move::with_kind(from_col, from_row, to_col, to_row, true, true))
            } else {
                None
            }
        }
    }
}

/// Standard-rule capture test, including water and trap handling.
/// Public so integration tests (and future tooling) can exercise the rule
/// directly; the move generator remains the primary consumer.
pub fn can_capture_at(
    attacker: &Piece,
    from_pos: (u8, u8),
    defender: &Piece,
    to_pos: (u8, u8),
) -> bool {
    let attacker_in_water = is_river(from_pos.0, from_pos.1);
    let defender_in_water = is_river(to_pos.0, to_pos.1);

    // A rat in the water can only be killed by another rat in the water.
    if defender_in_water {
        return attacker.piece_type == PieceType::Rat && attacker_in_water;
    }

    let attacker_rank = effective_rank(attacker, from_pos.0, from_pos.1);
    let defender_rank = effective_rank(defender, to_pos.0, to_pos.1);

    attacker.can_capture(
        defender,
        Some(attacker_rank),
        Some(defender_rank),
        attacker_in_water,
        false,
    )
}

/// True if `side_to_move` has at least one legal move (short-circuits).
pub fn has_legal_move(pieces: &HashMap<usize, Piece>, side_to_move: Player) -> bool {
    for (&key, piece) in pieces.iter() {
        if piece.player != side_to_move {
            continue;
        }
        let (col, row) = unsq(key);
        for (c, r) in adjacent_positions(col, row) {
            if try_normal_move(col, row, c, r, piece, pieces).is_some() {
                return true;
            }
        }
        for (to_col, to_row) in jump_positions(piece.piece_type, col, row) {
            if try_jump_move(col, row, to_col, to_row, piece, pieces).is_some() {
                return true;
            }
        }
    }
    false
}

/// Determine the game result given the pieces and the player to move.
/// Returns `Some(winner)` or `None` if the game is still in progress.
///
/// Note on den occupancy: this returns the *occupant's* player (matching the
/// Python behaviour), so a piece sitting on the enemy den means that piece's
/// side wins.
pub fn result(pieces: &HashMap<usize, Piece>, side_to_move: Player) -> Option<Player> {
    // 1. Den occupancy — at most one piece can legally occupy a den.
    if let Some(p) = pieces.get(&sq(TOP_DEN.0, TOP_DEN.1)) {
        return Some(p.player);
    }
    if let Some(p) = pieces.get(&sq(BOTTOM_DEN.0, BOTTOM_DEN.1)) {
        return Some(p.player);
    }

    // 2. Material exhaustion.
    let mut has_top = false;
    let mut has_bottom = false;
    for p in pieces.values() {
        match p.player {
            Player::Top => has_top = true,
            Player::Bottom => has_bottom = true,
        }
        if has_top && has_bottom {
            break;
        }
    }
    if !has_top {
        return Some(Player::Bottom);
    }
    if !has_bottom {
        return Some(Player::Top);
    }

    // 3. Side to move has no legal moves.
    if !has_legal_move(pieces, side_to_move) {
        return Some(side_to_move.opponent());
    }

    None
}

/// Is (col, row) the enemy den for `piece_player`?
pub fn is_in_enemy_den(col: u8, row: u8, piece_player: Player) -> bool {
    match piece_player {
        Player::Top => (col, row) == BOTTOM_DEN,
        Player::Bottom => (col, row) == TOP_DEN,
    }
}

/// Apply a move, returning the resulting piece map.
/// The caller must have validated the move via `get_legal_moves` (or an
/// equivalent check) beforehand.
pub fn apply_move(pieces: &HashMap<usize, Piece>, m: &Move) -> HashMap<usize, Piece> {
    let mut new_pieces = pieces.clone();
    let piece = new_pieces
        .remove(&sq(m.from_col, m.from_row))
        .expect("apply_move: no piece on from-square");
    new_pieces.insert(sq(m.to_col, m.to_row), piece);
    new_pieces
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::piece::create_initial_pieces;

    fn initial_map() -> HashMap<usize, Piece> {
        create_initial_pieces()
            .into_iter()
            .map(|(c, r, p)| (sq(c, r), p))
            .collect()
    }

    #[test]
    fn initial_move_count() {
        let pieces = initial_map();
        // Initial position: 24 legal moves for either side (matches Python).
        let moves = get_legal_moves(&pieces, Player::Bottom);
        assert_eq!(moves.len(), 24);
        let moves_top = get_legal_moves(&pieces, Player::Top);
        assert_eq!(moves_top.len(), 24);
    }

    #[test]
    fn den_occupancy_wins() {
        let mut pieces = HashMap::new();
        pieces.insert(sq(4, 9), Piece::new(PieceType::Rat, Player::Bottom));
        assert_eq!(result(&pieces, Player::Bottom), Some(Player::Bottom));
    }
}
