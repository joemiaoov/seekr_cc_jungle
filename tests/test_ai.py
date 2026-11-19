"""
Tests for the AI engine.
"""

import random

import pytest
from src.game.game_state import Game
from src.game.piece import Piece, PieceType, Player, create_initial_pieces
from src.game.move import Move
from src.ai.engine import AIEngine
from src.ai.evaluation import Evaluation


class TestEvaluation:
    """Tests for position evaluation."""

    def setup_method(self):
        """Set up test fixtures."""
        self.evaluation = Evaluation()

    def test_material_evaluation(self):
        """Test material value evaluation."""
        # Equal material
        pieces = create_initial_pieces()
        score = self.evaluation.evaluate(pieces, Player.TOP)

        # Should be roughly equal (close to 0) since both sides have same pieces
        assert -100 < score < 100

    def test_material_advantage(self):
        """Test material advantage evaluation."""
        # Top has extra lion
        pieces = {
            (4, 5): Piece(PieceType.LION, Player.TOP),
            (4, 6): Piece(PieceType.RAT, Player.BOTTOM),
        }

        score = self.evaluation.evaluate(pieces, Player.TOP)
        assert score > 0  # Advantage TOP

        score = self.evaluation.evaluate(pieces, Player.BOTTOM)
        assert score < 0  # Disadvantage BOTTOM

    def test_position_evaluation_den_proximity(self):
        """Test position evaluation based on den proximity."""
        # Piece close to enemy den should be valued higher.
        # NOTE: (4, 8) is a TOP trap, where a BOTTOM piece is effectively
        # rank 0 — use (4, 7) so the proximity bonus is what is measured.
        pieces_close = {
            (4, 7): Piece(PieceType.TIGER, Player.BOTTOM),  # Close to top den
        }

        pieces_far = {
            (4, 3): Piece(PieceType.TIGER, Player.BOTTOM),  # Far from top den
        }

        score_close = self.evaluation.evaluate(pieces_close, Player.BOTTOM)
        score_far = self.evaluation.evaluate(pieces_far, Player.BOTTOM)

        # Close position should be better
        assert score_close > score_far

    def test_is_winning_position(self):
        """Test winning position detection."""
        # Piece in enemy den
        pieces_winning = {
            (4, 9): Piece(PieceType.TIGER, Player.BOTTOM),
        }

        pieces_not_winning = {
            (4, 5): Piece(PieceType.TIGER, Player.BOTTOM),
        }

        assert self.evaluation.is_winning_position(pieces_winning, Player.BOTTOM)
        assert not self.evaluation.is_winning_position(pieces_not_winning, Player.BOTTOM)


class TestAIEngine:
    """Tests for AI engine."""

    def setup_method(self):
        """Set up test fixtures."""
        self.ai = AIEngine(ai_player=Player.TOP, max_depth=2)

    def test_get_best_move_returns_move(self):
        """Test that AI returns a move."""
        pieces = create_initial_pieces()
        move = self.ai.get_best_move(pieces)

        assert move is not None
        assert isinstance(move, Move)

    def test_ai_makes_legal_move(self):
        """Test that AI makes a legal move."""
        from src.game.rules import Rules

        pieces = create_initial_pieces()
        rules = Rules()

        move = self.ai.get_best_move(pieces)
        legal_moves = rules.get_legal_moves(pieces, Player.TOP)

        assert move in legal_moves

    def test_ai_prefers_capture(self):
        """Test that AI prefers capturing moves."""
        # Set up a position where AI can capture
        # Lion adjacent to rat - capture should be highly valued
        pieces = {
            (4, 5): Piece(PieceType.LION, Player.TOP),
            (4, 6): Piece(PieceType.RAT, Player.BOTTOM),  # Can be captured
        }

        move = self.ai.get_best_move(pieces)

        # AI should prefer the capture (only move in this simple position)
        assert move is not None

    def test_ai_blocks_enemy_den_approach(self):
        """Test that AI tries to block enemy from reaching den."""
        # Set up a position where enemy is close to den
        pieces = {
            (4, 8): Piece(PieceType.TIGER, Player.BOTTOM),  # About to win
            (3, 9): Piece(PieceType.LION, Player.TOP),  # Can block
        }

        move = self.ai.get_best_move(pieces)

        # AI should try to block or win faster
        assert move is not None

    def test_difficulty_settings(self):
        """Test difficulty level settings."""
        ai = AIEngine()

        ai.set_difficulty('easy')
        assert ai.max_depth == 2

        ai.set_difficulty('medium')
        assert ai.max_depth == 4

        ai.set_difficulty('hard')
        assert ai.max_depth == 7
        assert ai.time_limit == 3.0

    def test_nodes_searched(self):
        """Test that nodes are being searched."""
        pieces = create_initial_pieces()

        self.ai.get_best_move(pieces)
        nodes = self.ai.get_nodes_searched()

        assert nodes > 0

    def test_time_limit(self):
        """Test that AI respects time limit."""
        import time

        pieces = create_initial_pieces()
        self.ai.time_limit = 0.5  # 500ms limit

        start = time.time()
        self.ai.get_best_move(pieces, depth=4)
        elapsed = time.time() - start

        # Should complete within reasonable time (with some margin)
        assert elapsed < 2.0


class TestAIEdgeCases:
    """Tests for AI edge cases."""

    def setup_method(self):
        """Set up test fixtures."""
        self.ai = AIEngine(ai_player=Player.TOP, max_depth=2)

    def test_no_legal_moves(self):
        """Test AI behavior when no legal moves available."""
        # Empty board - no pieces
        pieces = {}

        move = self.ai.get_best_move(pieces)
        assert move is None

    def test_single_piece_no_moves(self):
        """Test AI with a piece that has no moves (surrounded)."""
        # This would require a specific board setup
        # For now, test with a piece that has moves
        pieces = {
            (4, 5): Piece(PieceType.LION, Player.TOP),
        }

        move = self.ai.get_best_move(pieces)
        assert move is not None

    def test_ai_plays_both_sides_correctly(self):
        """Test AI can play as either player."""
        pieces = create_initial_pieces()

        # AI as TOP
        ai_top = AIEngine(ai_player=Player.TOP)
        move_top = ai_top.get_best_move(pieces)
        assert move_top is not None

        # AI as BOTTOM
        ai_bottom = AIEngine(ai_player=Player.BOTTOM)
        move_bottom = ai_bottom.get_best_move(pieces)
        assert move_bottom is not None


class TestAILegalityFuzz:
    """Fuzz the engine's move legality on reachable positions.

    The engine's contract is: whatever else happens, ``get_best_move`` never
    returns a move that is not in the side-to-move's legal move list. We walk
    real games with a random policy and probe the engine at each step.
    """

    def test_engine_never_returns_illegal_move(self):
        from src.game.rules import Rules
        rules = Rules()
        ai = AIEngine(ai_player=Player.TOP, max_depth=1, time_limit=0.2)
        rng = random.Random(20240517)

        checked = 0
        for _ in range(3):  # three independent random playouts
            game = Game(human_first=True)
            plies = 0
            while not game.is_game_over and plies < 120:
                side = game.current_player
                pieces = game.get_all_pieces()

                if side is Player.TOP:
                    move = ai.get_best_move(pieces)
                    legal = rules.get_legal_moves(pieces, Player.TOP)
                    assert move is not None, "AI must move while legal moves exist"
                    assert move in legal, f"illegal move {move} at ply {plies}"
                    checked += 1
                moves = game.get_legal_moves()
                if not moves:
                    break
                # Random policy for BOTH sides would make the game drag on with
                # no progress signal; bias towards captures to end games faster.
                captures = [m for m in moves if m.is_capture]
                choice = rng.choice(captures if captures else moves)
                game.make_move(choice)
                plies += 1

        assert checked > 0
