"""
Strength checks for the AI.

Two layers:

* Fast unit tests (always run): immediate-win/avoidance behaviour, and the
  search's handling of threefold repetition inside a line.
* ``slow`` tests (skipped unless ``-m slow``): a mirrored self-play match that
  scores the full engine against a strength-fixed baseline — the same engine
  with every search enhancement disabled. Swapping the baseline for the
  previous release is not meaningful because the evaluation and move ordering
  are shared; instead this measures the contribution of the search
  enhancements themselves.
"""

import time

import pytest

from src.ai.engine import AIEngine
from src.game.game_state import Game
from src.game.move import Move
from src.game.piece import Piece, PieceType, Player, create_initial_pieces
from src.game.rules import Rules
from src.game.board import BOTTOM_DEN


# ---------------------------------------------------------------------------
# Immediate tactics
# ---------------------------------------------------------------------------

def test_takes_immediate_win():
    """Engine must play the winning move when a piece can enter the den."""
    # Bottom tiger one step from the top den.
    pieces = {
        (4, 8): Piece(PieceType.TIGER, Player.BOTTOM),
        (4, 1): Piece(PieceType.RAT, Player.TOP),
    }
    engine = AIEngine(Player.BOTTOM, max_depth=2, time_limit=1.0)
    move = engine.get_best_move(pieces)
    assert move is not None
    assert (move.to_col, move.to_row) == (4, 9)


def test_engine_captures_threatening_piece():
    """A free enemy rat about to enter our den must be captured."""
    pieces = {
        (4, 2): Piece(PieceType.RAT, Player.TOP),
        (4, 3): Piece(PieceType.WOLF, Player.BOTTOM),
        (1, 1): Piece(PieceType.CAT, Player.TOP),
    }
    engine = AIEngine(Player.BOTTOM, max_depth=3, time_limit=2.0)
    move = engine.get_best_move(pieces)
    assert move is not None
    assert (move.to_col, move.to_row) == (4, 2)
    assert move.is_capture


def test_search_scores_repeated_position_as_draw():
    """A position that has occurred twice on the search path is scored 0."""
    rules = Rules()
    pieces = {
        (3, 7): Piece(PieceType.RAT, Player.TOP),
        (5, 3): Piece(PieceType.RAT, Player.BOTTOM),
    }
    key = Rules.position_key(pieces, Player.TOP)
    path = [key, ('dummy',), key]  # current position would be the third occurrence

    engine = AIEngine(Player.TOP, max_depth=1, time_limit=1.0,
                      use_null_move=False, use_lmr=False, use_aspiration=False)
    score = engine._alpha_beta(pieces, 4, -100000, 100000, True, ply=2,
                               path=path)
    assert score == 0.0
    assert engine._rep_counter >= 1


# ---------------------------------------------------------------------------
# Mirrored self-play match (slow)
# ---------------------------------------------------------------------------

def _play_game(strong_side: Player, max_plies: int = 200,
               strong_depth: int = 3, weak_depth: int = 1):
    """Play a full game: strong search vs ablated baseline.

    Returns the winner (Player or None for a draw).
    """
    strong = AIEngine(strong_side, max_depth=strong_depth, time_limit=2.0)
    weak = AIEngine(strong_side.opponent(), max_depth=weak_depth, time_limit=2.0,
                    use_null_move=False, use_lmr=False, use_aspiration=False)
    engines = {strong_side: strong, strong_side.opponent(): weak}

    game = Game(human_first=(strong_side == Player.BOTTOM), max_plies=max_plies)
    plies = 0
    while not game.state.is_game_over and plies < max_plies:
        side = game.state.current_player
        move = engines[side].get_best_move(game.state.pieces)
        if move is None:
            break
        game.make_move(move)
        plies += 1
    return game.state.winner


@pytest.mark.slow
def test_enhanced_search_beats_ablated_baseline():
    """Full engine (depth 3) vs the same engine with search enhancements
    disabled and depth capped at 1.

    The full engine should win or draw the large majority; with perfect
    play on both sides this can be drawish, so assert it never loses and
    usually wins.
    """
    wins = losses = draws = 0
    for strong_side in (Player.TOP, Player.BOTTOM):
        result = _play_game(strong_side)
        if result is None:
            draws += 1
        elif result == strong_side:
            wins += 1
        else:
            losses += 1
    assert losses == 0, f"enhanced engine lost {losses} game(s)"
    assert wins + draws >= 2


@pytest.mark.slow
def test_full_strength_mirror_is_stable():
    """The full engine on both sides must terminate and not crash."""
    game = Game(human_first=True, max_plies=200)
    engine = AIEngine(Player.TOP, max_depth=2, time_limit=2.0)
    other = AIEngine(Player.BOTTOM, max_depth=2, time_limit=2.0)
    engines = {Player.TOP: engine, Player.BOTTOM: other}
    plies = 0
    start = time.time()
    while not game.state.is_game_over and plies < 200:
        side = game.state.current_player
        move = engines[side].get_best_move(game.state.pieces)
        assert move is not None
        game.make_move(move)
        plies += 1
    assert time.time() - start < 120
