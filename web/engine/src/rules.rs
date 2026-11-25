//! Rules engine for the `desktop-jungle-v2` profile.
//!
//! Representation: the board is `[Option<Piece>; 63]`, `index = row * 7 + col`.
//! Red moves first by default. This module implements:
//!   * legal move generation (normal moves, lion/tiger jumps),
//!   * the capture predicate (trap rank-zeroing, rat/elephant exceptions,
//!     water/land boundary: no captures across it, water rats only by water rats),
//!   * repetition keys, terminal-state detection and adjudication helpers.
//!
//! Move lists returned by `legal_moves` are sorted by `(src, dst)` and contain
//! no duplicates — the Arena indexes into this exact order.

use crate::board::{self, is_water_idx, jump_landings, JumpKind, BLUE_DEN, RED_DEN};
use crate::moves::Move;
use crate::piece::{Animal, Piece, Side};

#[inline]
pub fn piece_on(board: &[Option<Piece>; 63], idx: usize) -> Option<Piece> {
    board[idx]
}

/// Effective rank for capture resolution.
/// A piece standing on a trap owned by the *opponent* fights at rank 0.
/// Traps are owned by the side whose den they guard (red traps at 52/58/60,
/// blue traps at 2/4/10). A piece on its own trap is unaffected.
#[inline]
pub fn effective_rank(piece: Piece, square: u8) -> u8 {
    match board::owner_of_trap(square) {
        Some(owner) if owner != piece.owner => 0,
        _ => piece.rank(),
    }
}

/// Can `attacker` (at `from`) capture `defender` (at `to`)?
///
/// Applies the full v2 capture rules:
///   * no capture across the water/land boundary in either direction;
///   * a rat in water may only be captured by a rat in water;
///   * a defender on an enemy trap has effective rank 0 and may be captured
///     by anything (rank read pre-move);
///   * a trapped attacker (effective rank 0) cannot capture an untrapped
///     defender;
///   * a rat on land captures an elephant (but only while the attacker is
///     not itself trapped);
///   * an elephant never captures a rat (unless the rat is trapped, handled
///     by the rank-0 clause);
///   * otherwise the higher (or equal) effective rank wins.
#[inline]
pub fn can_capture(
    _board: &[Option<Piece>; 63],
    attacker: Piece,
    from: u8,
    defender: Piece,
    to: u8,
) -> bool {
    let atk_water = is_water_idx(from);
    let def_water = is_water_idx(to);

    // No capture across the water/land boundary, in either direction.
    if atk_water != def_water {
        return false;
    }
    // A rat in the water is capturable only by another rat in the water.
    if def_water {
        return attacker.kind == Animal::Rat;
    }

    let atk_rank = effective_rank(attacker, from);
    let def_rank = effective_rank(defender, to);

    // A trapped defender (effective rank 0) may be captured by anything.
    if def_rank == 0 {
        return true;
    }
    // A trapped attacker cannot capture an untrapped defender.
    if atk_rank == 0 {
        return false;
    }
    // Rat beats the elephant (both on land — water already excluded).
    if attacker.kind == Animal::Rat && defender.kind == Animal::Elephant {
        return true;
    }
    // Elephant never takes the rat.
    if attacker.kind == Animal::Elephant && defender.kind == Animal::Rat {
        return false;
    }
    atk_rank >= def_rank
}

#[inline]
fn own_den(side: Side) -> u8 {
    match side {
        Side::Red => RED_DEN,
        Side::Blue => BLUE_DEN,
    }
}

#[inline]
pub fn enemy_den(side: Side) -> u8 {
    match side {
        Side::Red => BLUE_DEN,
        Side::Blue => RED_DEN,
    }
}

/// True if any piece of `side` occupies a square adjacent (or jump-reachable)
/// to the enemy den — used for heuristics, not rules.
#[allow(dead_code)]
pub fn any_piece_near_den(board: &[Option<Piece>; 63], side: Side, den: u8) -> bool {
    board.iter().enumerate().any(|(i, cell)| {
        matches!(cell, Some(p) if p.owner == side)
            && board::adjacent(i as u8)
                .into_iter()
                .flatten()
                .any(|n| n == den)
    })
}

/// Generate the legal moves for `side`, sorted by `(src, dst)` and deduplicated.
pub fn legal_moves(board: &[Option<Piece>; 63], side: Side) -> Vec<Move> {
    let mut out: Vec<Move> = Vec::with_capacity(48);
    for idx in 0..63usize {
        let piece = match board[idx] {
            Some(p) if p.owner == side => p,
            _ => continue,
        };
        let from = idx as u8;

        // Normal one-step moves.
        for next in board::adjacent(from).into_iter().flatten() {
            try_push_move(board, side, piece, from, next, false, &mut out);
        }

        // Jumps (lion/tiger only, from land, over water).
        let kind = match piece.kind {
            Animal::Lion => Some(JumpKind::Lion),
            Animal::Tiger => Some(JumpKind::Tiger),
            _ => None,
        };
        if let Some(kind) = kind {
            for landing in jump_landings(from, kind) {
                // Every square between `from` and `landing` must be free of rats.
                let blocked = board::squares_between(from, landing)
                    .into_iter()
                    .any(|sq_| matches!(board[sq_ as usize], Some(p) if p.kind == Animal::Rat));
                if blocked {
                    continue;
                }
                try_push_move(board, side, piece, from, landing, true, &mut out);
            }
        }
    }
    out.sort_unstable();
    out.dedup();
    out
}

fn try_push_move(
    board: &[Option<Piece>; 63],
    side: Side,
    piece: Piece,
    from: u8,
    to: u8,
    is_jump: bool,
    out: &mut Vec<Move>,
) {
    // Own den is off limits entirely.
    if to == own_den(side) {
        return;
    }
    let target = board[to as usize];
    if let Some(t) = target {
        if t.owner == side {
            return; // no capturing own pieces
        }
    }
    // Only rats may enter water.
    if is_water_idx(to) && piece.kind != Animal::Rat {
        return;
    }
    let is_capture = target.is_some();
    if let Some(defender) = target {
        if !can_capture(board, piece, from, defender, to) {
            return;
        }
    }
    out.push(Move::with_kind(from, to, is_capture, is_jump));
}

/// True if `side` has at least one legal move.
pub fn has_legal_move(board: &[Option<Piece>; 63], side: Side) -> bool {
    !legal_moves(board, side).is_empty()
}

/// Apply a previously validated move. Caller must ensure legality.
pub fn apply_move(board: &[Option<Piece>; 63], m: &Move) -> [Option<Piece>; 63] {
    let mut next = *board;
    let piece = next[m.from as usize]
        .take()
        .expect("apply_move: empty source");
    next[m.to as usize] = Some(piece);
    next
}

/// Compact position key for repetition detection: 63 cells of piece codes plus
/// the side to move. Codes: 0 empty, 1..=8 red rat..elephant, 9..=16 blue.
pub type PositionKey = [u8; 64];

pub fn position_key(board: &[Option<Piece>; 63], side_to_move: Side) -> PositionKey {
    let mut key = [0u8; 64];
    for (i, cell) in board.iter().enumerate() {
        key[i] = match cell {
            None => 0,
            Some(p) => {
                let base = match p.owner {
                    Side::Red => 0,
                    Side::Blue => 8,
                };
                base + p.kind.rank()
            }
        };
    }
    key[63] = match side_to_move {
        Side::Red => 0,
        Side::Blue => 1,
    };
    key
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::piece::{Animal::*, Side::*};

    fn board_with(pieces: &[(u8, Piece)]) -> [Option<Piece>; 63] {
        let mut b = [None; 63];
        for (sq_, p) in pieces {
            b[*sq_ as usize] = Some(*p);
        }
        b
    }

    fn p(owner: Side, kind: Animal) -> Piece {
        Piece::new(owner, kind)
    }

    // Squares (row, col) with row*7+col:
    //   22,23,25,26,29,30,32,33,36,37,39,40 are water.
    // Row 2: squares 14..20 ; row 3: 21..27 ; row 4: 28..34 ; row 5: 35..41.

    #[test]
    fn lion_jump_over_three_water_vertical() {
        // The river runs in columns 1-2 across rows 3..=5. A lion on square 15
        // (row 2, col 1) jumps the 3-water river to land on square 43 (row 6, col 1).
        let b = board_with(&[(15, p(Red, Lion))]);
        let moves = legal_moves(&b, Red);
        assert!(moves
            .iter()
            .any(|m| m.from == 15 && m.to == 43 && m.is_jump));
    }

    #[test]
    fn tiger_cannot_jump_three_water() {
        let b = board_with(&[(15, p(Red, Tiger))]);
        let moves = legal_moves(&b, Red);
        assert!(!moves.iter().any(|m| m.from == 15 && m.to == 43));
    }

    #[test]
    fn lion_jump_two_water_horizontal() {
        // 21 is land (row 3 col 0). Jumping right: 22,23 are water, 24 is
        // land — a legal 2-water lion jump.
        let b = board_with(&[(21, p(Red, Lion))]);
        let moves = legal_moves(&b, Red);
        assert!(moves
            .iter()
            .any(|m| m.from == 21 && m.to == 24 && m.is_jump));
    }

    #[test]
    fn jump_blocked_by_rat_on_water() {
        let b = board_with(&[(21, p(Red, Lion)), (22, p(Blue, Rat))]);
        let moves = legal_moves(&b, Red);
        assert!(!moves.iter().any(|m| m.from == 21 && m.to == 24));
    }

    #[test]
    fn enemy_den_entry_is_generated() {
        // Red lion on square 10 (adjacent to the blue den at 3) must have
        // the winning move into the den. The win itself is adjudicated by
        // the game layer; generation just allows it.
        let b = board_with(&[(10, p(Red, Lion))]);
        let moves = legal_moves(&b, Red);
        assert!(moves.iter().any(|m| m.from == 10 && m.to == 3));
    }

    #[test]
    fn own_den_is_never_a_legal_target() {
        // A red lion next to its own den (59) must not be able to enter it.
        let b = board_with(&[(58, p(Red, Lion))]); // 58 is a red trap, adjacent to 59
        let moves = legal_moves(&b, Red);
        assert!(!moves.iter().any(|m| m.to == 59));
    }

    #[test]
    fn rat_beats_elephant_on_land() {
        // Rat at 50, elephant at 43 (adjacent, both land).
        let b = board_with(&[(50, p(Red, Rat)), (43, p(Blue, Elephant))]);
        assert!(can_capture(&b, p(Red, Rat), 50, p(Blue, Elephant), 43));
        // ...and the reverse is false.
        assert!(!can_capture(&b, p(Blue, Elephant), 43, p(Red, Rat), 50));
    }

    #[test]
    fn trapped_attacker_cannot_capture_untrapped_defender() {
        // Red dog (rank 3) standing on blue trap (2) has effective rank 0.
        let b = board_with(&[(2, p(Red, Dog)), (1, p(Blue, Rat))]);
        assert!(!can_capture(&b, p(Red, Dog), 2, p(Blue, Rat), 1));
    }

    #[test]
    fn untrapped_attacker_captures_trapped_defender() {
        // Blue rat (rank 1) standing on red trap (58) has effective rank 0;
        // a red cat (rank 2) standing at 51 (adjacent, same column) may capture it.
        let mut board = [None; 63];
        board[58] = Some(p(Blue, Rat));
        board[51] = Some(p(Red, Cat));
        assert_eq!(51 % 7, 58 % 7);
        assert!(can_capture(&board, p(Red, Cat), 51, p(Blue, Rat), 58));
    }

    #[test]
    fn swimming_rats_capture_each_other() {
        // Water square 32, land boundary check both ways.
        let b = board_with(&[(32, p(Red, Rat)), (33, p(Blue, Rat))]);
        assert!(can_capture(&b, p(Red, Rat), 32, p(Blue, Rat), 33));
    }

    #[test]
    fn no_capture_across_water_land_boundary() {
        // Rat on land (21) cannot capture a rat in water (22) — and a swimming
        // rat cannot capture a land animal either.
        let b = board_with(&[(21, p(Red, Rat)), (22, p(Blue, Rat)), (28, p(Blue, Rat))]);
        assert!(!can_capture(&b, p(Red, Rat), 21, p(Blue, Rat), 22));
        assert!(!can_capture(&b, p(Red, Rat), 22, p(Blue, Rat), 21));
    }

    #[test]
    fn normal_capture_rules_apply() {
        // Dog (3) captures cat (2); cat cannot capture dog.
        let b = board_with(&[(50, p(Red, Dog)), (43, p(Blue, Cat)), (49, p(Blue, Dog))]);
        assert!(can_capture(&b, p(Red, Dog), 50, p(Blue, Cat), 43));
        assert!(!can_capture(&b, p(Blue, Cat), 43, p(Red, Dog), 50));
        // Equal rank may capture.
        assert!(can_capture(&b, p(Blue, Dog), 49, p(Red, Dog), 50));
    }

    #[test]
    fn legal_moves_are_sorted_and_deduplicated() {
        let b = crate::piece::initial_board();
        let moves = legal_moves(&b, Red);
        let mut sorted = moves.clone();
        sorted.sort_unstable();
        sorted.dedup();
        assert_eq!(
            moves, sorted,
            "moves must be sorted by (src,dst) and unique"
        );
    }

    #[test]
    fn opening_has_24_legal_moves_per_side() {
        let b = crate::piece::initial_board();
        assert_eq!(legal_moves(&b, Red).len(), 24);
        assert_eq!(legal_moves(&b, Blue).len(), 24);
    }
}
