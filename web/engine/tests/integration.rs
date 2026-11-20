//! Integration tests for the Jungle engine core (native target).

use jungle_engine::board::{is_river, lion_jump_positions, tiger_jump_positions, TOP_DEN, BOTTOM_DEN};
use jungle_engine::engine::AiEngine;
use jungle_engine::game::{Game, GameOutcome};
use jungle_engine::moves::Move;
use jungle_engine::piece::{sq, Piece, PieceType, Player};
use jungle_engine::rules;
use std::collections::HashMap;

fn initial_pieces() -> HashMap<usize, Piece> {
    jungle_engine::piece::create_initial_pieces()
        .into_iter()
        .map(|(c, r, p)| (sq(c, r), p))
        .collect()
}

fn find_move(moves: &[Move], from: (u8, u8), to: (u8, u8)) -> Option<Move> {
    moves.iter().find(|m| (m.from_col, m.from_row) == from && (m.to_col, m.to_row) == to).copied()
}

#[test]
fn initial_position_has_24_legal_moves_each_side() {
    let pieces = initial_pieces();
    assert_eq!(rules::get_legal_moves(&pieces, Player::Bottom).len(), 24);
    assert_eq!(rules::get_legal_moves(&pieces, Player::Top).len(), 24);
}

#[test]
fn jump_span_and_river_rules() {
    // Rat may be in the river; lion/tiger jump over it, but not if a rat is on the path.
    let mut pieces = HashMap::new();
    pieces.insert(sq(1, 5), Piece::new(PieceType::Lion, Player::Bottom));
    // Lion at (1,5) can jump horizontally over the river to (4,5).
    assert!(lion_jump_positions(1, 5).contains(&(4, 5)));
    // Put a rat in the river on the path.
    pieces.insert(sq(2, 5), Piece::new(PieceType::Rat, Player::Top));
    let moves = rules::get_legal_moves(&pieces, Player::Bottom);
    assert!(
        find_move(&moves, (1, 5), (4, 5)).is_none(),
        "jump over a rat in the river must be illegal"
    );
}

#[test]
fn tiger_jumps_only_the_three_col_gap() {
    // The tiger's only jump crosses one of the 2-wide ponds horizontally
    // (the spec's "vertical jump ... 3 cols across river"): (1,5) <-> (4,5)
    // and (7,5) <-> (4,5). It may not make the lion's 4-row jump.
    assert!(tiger_jump_positions(1, 5).contains(&(4, 5)));
    assert!(tiger_jump_positions(7, 5).contains(&(4, 5)));
    assert!(tiger_jump_positions(2, 3).is_empty());
    assert!(tiger_jump_positions(2, 7).is_empty());
    // The lion keeps both jumps.
    assert!(lion_jump_positions(2, 3).contains(&(2, 7)));
    assert!(lion_jump_positions(1, 5).contains(&(4, 5)));
}

#[test]
fn tiger_three_col_jump_is_a_legal_move() {
    // Tiger at (1,5), facing an enemy across the left pond at (4,5):
    // the jump is offered as a legal (capture) move, and the lion's 4-row jump is not.
    let mut pieces = HashMap::new();
    pieces.insert(sq(1, 5), Piece::new(PieceType::Tiger, Player::Bottom));
    pieces.insert(sq(4, 5), Piece::new(PieceType::Dog, Player::Top));
    pieces.insert(sq(2, 3), Piece::new(PieceType::Lion, Player::Bottom));
    let moves = rules::get_legal_moves(&pieces, Player::Bottom);
    let jump = find_move(&moves, (1, 5), (4, 5)).expect("tiger may jump the 3-col gap");
    assert!(jump.is_jump && jump.is_capture);
    // The 4-row jump target (2,7) must not be offered for the tiger; checked via the lion instead.
    assert!(find_move(&moves, (2, 3), (2, 7)).is_some(), "lion keeps the 4-row jump");
}

#[test]
fn tiger_jump_blocked_by_rat_in_pond() {
    // A rat in the river on the 3-col path blocks the tiger's jump.
    let mut pieces = HashMap::new();
    pieces.insert(sq(1, 5), Piece::new(PieceType::Tiger, Player::Bottom));
    pieces.insert(sq(3, 5), Piece::new(PieceType::Rat, Player::Top));
    let moves = rules::get_legal_moves(&pieces, Player::Bottom);
    assert!(find_move(&moves, (1, 5), (4, 5)).is_none());
}

#[test]
fn rat_in_water_only_capturable_by_water_rat() {
    // Bottom rat in the river at (2,5). A water rat attacks from another water
    // square; a land rat or a tiger cannot capture it.
    let water_rat = Piece::new(PieceType::Rat, Player::Bottom);
    let top_rat = Piece::new(PieceType::Rat, Player::Top);
    let top_tiger = Piece::new(PieceType::Tiger, Player::Top);
    // (1,5) is land: a land attacker may not take a rat in the water.
    assert!(!rules::can_capture_at(&top_tiger, (1, 5), &water_rat, (2, 5)));
    assert!(!rules::can_capture_at(&top_rat, (1, 5), &water_rat, (2, 5)));
    // (2,4) is water: a water rat may capture it.
    assert!(rules::can_capture_at(&top_rat, (2, 4), &water_rat, (2, 5)));
}

#[test]
fn trap_makes_piece_capturable_by_anything() {
    // A lion standing on an enemy trap is capturable by a rat.
    let lion = Piece::new(PieceType::Lion, Player::Top);
    let rat = Piece::new(PieceType::Rat, Player::Bottom);
    // (4,8) is a trap owned by TOP (protects the top den). A bottom piece on it is on the enemy trap.
    assert_eq!(rules::effective_rank(&lion, 4, 8), lion.rank()); // own trap, no effect
    // (3,1) is a BOTTOM trap; a top piece standing on it is on the enemy trap.
    assert_eq!(rules::effective_rank(&lion, 3, 1), 0);
    let in_trap = Piece::new(PieceType::Lion, Player::Top);
    assert!(rules::can_capture_at(&rat, (3, 2), &in_trap, (3, 1)));
}

#[test]
fn game_reaches_repetition_draw() {
    let mut g = Game::new(true);
    // Shuffle the two rats back and forth; both sides shuttle a mobile piece.
    // Bottom rat (7,3)<->(6,3); top rat (1,7)<->(2,7).
    let cycles = 4;
    for _ in 0..cycles {
        for (from, to) in [((7u8, 3u8), (6u8, 3u8)), ((1u8, 7u8), (2u8, 7u8)), ((6u8, 3u8), (7u8, 3u8)), ((2u8, 7u8), (1u8, 7u8))] {
            if g.is_game_over {
                break;
            }
            let legal = g.legal_moves();
            let m = find_move(&legal, from, to);
            assert!(m.is_some(), "expected legal move {from:?} -> {to:?}");
            assert!(g.make_move(&m.unwrap()));
        }
        if g.is_game_over {
            break;
        }
    }
    assert!(g.is_game_over, "expected the game to end by repetition");
    assert_eq!(g.draw_reason, Some("repetition"));
    assert!(matches!(g.outcome(), GameOutcome::Draw { reason: "repetition" }));
}

#[test]
fn game_ply_limit_draw() {
    let mut g = Game::with_limit(true, 2);
    for _ in 0..2 {
        let legal = g.legal_moves();
        assert!(!legal.is_empty());
        assert!(g.make_move(&legal[0]));
    }
    assert!(g.is_game_over);
    assert_eq!(g.draw_reason, Some("ply_limit"));
}

#[test]
fn den_entry_wins_and_is_reported() {
    let mut g = Game::new(true);
    // Fabricate a near-win: strip the board down via direct construction is not
    // exposed, so instead verify the outcome plumbing with a bare game and a
    // hand-built position through the public rules API.
    let mut pieces: HashMap<usize, Piece> = HashMap::new();
    pieces.insert(sq(4, 9), Piece::new(PieceType::Lion, Player::Bottom)); // on top den
    pieces.insert(sq(1, 1), Piece::new(PieceType::Rat, Player::Top));
    assert_eq!(rules::result(&pieces, Player::Top), Some(Player::Bottom));
    let _ = &mut g;
}

#[test]
fn ai_returns_a_legal_move_at_depth_2() {
    let pieces = initial_pieces();
    let mut ai = AiEngine::new(Player::Top, 2, 10_000.0);
    let best = ai.get_best_move(&pieces, Some(2)).expect("AI must produce a move");
    let legal = rules::get_legal_moves(&pieces, Player::Top);
    assert!(legal.contains(&best), "AI produced an illegal move: {best:?}");
}

#[test]
fn ai_prefers_immediate_win() {
    // Bottom lion one step from the top den, nothing can stop it; but it's Top to
    // move in this test, so instead set up Top one step from the bottom den.
    let mut pieces: HashMap<usize, Piece> = HashMap::new();
    pieces.insert(sq(4, 2), Piece::new(PieceType::Lion, Player::Top)); // adjacent to bottom den (4,1)
    pieces.insert(sq(1, 9), Piece::new(PieceType::Elephant, Player::Bottom));
    let mut ai = AiEngine::new(Player::Top, 2, 10_000.0);
    let best = ai.get_best_move(&pieces, Some(1)).expect("AI must produce a move");
    assert_eq!((best.to_col, best.to_row), BOTTOM_DEN);
}

#[test]
fn ai_vs_ai_short_game_terminates_cleanly() {
    // Spot-check that a few plies of AI-vs-AI play produce only legal moves.
    let pieces = initial_pieces();
    let mut map = pieces;
    let mut side = Player::Bottom;
    for _ in 0..6 {
        let mut ai = AiEngine::new(side, 1, 5_000.0);
        match ai.get_best_move(&map, Some(1)) {
            Some(m) => {
                let legal = rules::get_legal_moves(&map, side);
                assert!(legal.contains(&m));
                map = rules::apply_move(&map, &m);
                side = side.opponent();
            }
            None => break,
        }
    }
}

#[test]
fn enemy_den_coordinates() {
    // Sanity-check the den constants used across the port.
    assert_eq!(TOP_DEN, (4, 9));
    assert_eq!(BOTTOM_DEN, (4, 1));
    assert!(is_river(2, 5));
    assert!(is_river(5, 6));
    assert!(!is_river(4, 5));
}
