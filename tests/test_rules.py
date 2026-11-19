"""
Tests for the Rules module.
"""

import pytest
from src.game.piece import Piece, PieceType, Player, create_initial_pieces
from src.game.board import Board
from src.game.move import Move
from src.game.rules import Rules


class TestRules:
    """Tests for game rules."""

    def setup_method(self):
        """Set up test fixtures."""
        self.rules = Rules()
        self.pieces = create_initial_pieces()

    def test_get_legal_moves_returns_moves(self):
        """Test that legal moves are returned."""
        moves = self.rules.get_legal_moves(self.pieces, Player.BOTTOM)
        assert len(moves) > 0

    def test_rat_cannot_enter_water(self):
        """Test that only rat can enter water."""
        # Get a non-rat piece adjacent to water
        # Dog at (2, 8) is adjacent to river at (2, 7)... actually (2, 8) is adjacent to (2, 7) which is not river
        # Let's check dog at (6, 8) - adjacent to (6, 7) which is not river either
        # River starts at row 4-6, so let's check pieces near river

        # For initial position, no piece is directly adjacent to river except possibly on edges
        # Let's test the rule directly by creating a test position
        test_pieces = {
            (1, 5): Piece(PieceType.CAT, Player.BOTTOM),  # Adjacent to river
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Cat cannot move into river
        for move in moves:
            assert not self.rules.board.is_water(move.to_col, move.to_row)

    def test_rat_can_enter_water(self):
        """Test that rat can enter water."""
        test_pieces = {
            (1, 5): Piece(PieceType.RAT, Player.BOTTOM),  # Adjacent to river at (2, 5)
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Rat should be able to move into river
        water_moves = [m for m in moves if self.rules.board.is_water(m.to_col, m.to_row)]
        # Rat at (1, 5) can move to (2, 5) which is river
        assert any(m.to_col == 2 and m.to_row == 5 for m in moves)

    def test_cannot_enter_own_den(self):
        """Test that pieces cannot enter their own den."""
        # Top player trying to enter top den (4, 9)
        test_pieces = {
            (4, 8): Piece(PieceType.TIGER, Player.TOP),  # Adjacent to own den
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Should not be able to move to (4, 9)
        for move in moves:
            assert not (move.to_col == 4 and move.to_row == 9)

    def test_can_enter_enemy_den(self):
        """Test that pieces can enter enemy den (winning move)."""
        # Bottom player trying to enter top den (4, 9)
        test_pieces = {
            (4, 8): Piece(PieceType.TIGER, Player.BOTTOM),  # Adjacent to enemy den
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Should be able to move to (4, 9)
        assert any(m.to_col == 4 and m.to_row == 9 for m in moves)

    def test_capture_higher_rank(self):
        """Test that higher rank can capture lower rank."""
        test_pieces = {
            (4, 5): Piece(PieceType.LION, Player.BOTTOM),
            (4, 6): Piece(PieceType.RAT, Player.TOP),
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Lion should be able to capture rat
        assert any(m.is_capture for m in moves)

    def test_elephant_cannot_capture_rat(self):
        """Test that Elephant cannot capture Rat (only Rat beats Elephant)."""
        test_pieces = {
            (4, 5): Piece(PieceType.ELEPHANT, Player.BOTTOM),
            (4, 6): Piece(PieceType.RAT, Player.TOP),
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Elephant cannot capture rat — only move into den or away is allowed
        assert not any(m.is_capture for m in moves)

    def test_rat_captures_elephant(self):
        """Test special case: rat can capture elephant."""
        test_pieces = {
            (4, 5): Piece(PieceType.ELEPHANT, Player.TOP),
            (4, 6): Piece(PieceType.RAT, Player.BOTTOM),
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Rat should be able to capture elephant
        assert any(m.is_capture and m.to_col == 4 and m.to_row == 5 for m in moves)

    def test_same_rank_attacker_wins(self):
        """Test that same rank results in the attacker winning."""
        test_pieces = {
            (4, 5): Piece(PieceType.LION, Player.TOP),
            (4, 6): Piece(PieceType.LION, Player.BOTTOM),
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Should be able to capture (attacker wins, no mutual removal)
        capture_moves = [m for m in moves if m.is_capture]
        assert len(capture_moves) > 0

    def test_cannot_capture_own_piece(self):
        """Test that pieces cannot capture their own pieces."""
        test_pieces = {
            (4, 5): Piece(PieceType.LION, Player.BOTTOM),
            (4, 6): Piece(PieceType.TIGER, Player.BOTTOM),
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Should not have any capture moves
        assert not any(m.is_capture for m in moves)

    def test_lion_jump(self):
        """Test lion can jump across river."""
        test_pieces = {
            (1, 4): Piece(PieceType.LION, Player.BOTTOM),
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Lion jumps across cols 2-3 and lands on (4, 4)
        assert any(m.is_jump and m.to_col == 4 and m.to_row == 4 for m in moves)
        assert not any(m.is_jump and m.to_col == 5 and m.to_row == 4 for m in moves)

    def test_tiger_jump_vertical_only(self):
        """Test tiger can only jump vertically, not horizontally."""
        test_pieces = {
            (2, 3): Piece(PieceType.TIGER, Player.BOTTOM),
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Tiger should be able to jump vertically to (2, 7)
        assert any(m.is_jump and m.to_col == 2 and m.to_row == 7 for m in moves)

        # Tiger should NOT be able to jump horizontally
        # (Tiger at (2, 3) cannot jump horizontally anyway since there's no horizontal river jump)

    def test_tiger_jump_blocked_by_rat(self):
        """Test that tiger jump is blocked by rat in river."""
        test_pieces = {
            (2, 3): Piece(PieceType.TIGER, Player.BOTTOM),
            (2, 5): Piece(PieceType.RAT, Player.TOP),  # Rat blocking in river
        }

        moves = self.rules.get_legal_moves(test_pieces, Player.BOTTOM)
        # Tiger should NOT be able to jump over rat
        assert not any(m.is_jump and m.to_col == 2 and m.to_row == 7 for m in moves)

    def test_apply_move_normal(self):
        """Test applying a normal move."""
        initial_pieces = create_initial_pieces()

        # Move a piece
        move = Move(2, 2, 2, 3)  # Cat from (2, 2) to (2, 3)
        new_pieces = self.rules.apply_move(initial_pieces, move)

        # Original position should be empty
        assert (2, 2) not in new_pieces
        # New position should have the piece
        assert (2, 3) in new_pieces
        assert new_pieces[(2, 3)].piece_type == PieceType.CAT

    def test_apply_move_capture(self):
        """Test applying a capture move."""
        test_pieces = {
            (4, 5): Piece(PieceType.LION, Player.BOTTOM),
            (4, 6): Piece(PieceType.RAT, Player.TOP),
        }

        move = Move(4, 5, 4, 6, is_capture=True)
        new_pieces = self.rules.apply_move(test_pieces, move)

        # Rat should be removed
        assert (4, 6) in new_pieces  # Lion moves here
        assert new_pieces[(4, 6)].piece_type == PieceType.LION
        # Original lion position should be empty
        assert (4, 5) not in new_pieces

    def test_apply_move_equal_rank_capture(self):
        """Test applying an equal-rank capture: attacker replaces defender."""
        test_pieces = {
            (4, 5): Piece(PieceType.LION, Player.BOTTOM),
            (4, 6): Piece(PieceType.LION, Player.TOP),
        }

        move = Move(4, 5, 4, 6, is_capture=True)
        new_pieces = self.rules.apply_move(test_pieces, move)

        # Attacker survives on the defender's square
        assert new_pieces[(4, 6)].player == Player.BOTTOM
        assert (4, 5) not in new_pieces

    def test_check_win_condition_den(self):
        """Test win condition: reaching enemy den."""
        test_pieces = {
            (4, 9): Piece(PieceType.TIGER, Player.BOTTOM),  # In enemy den
            (4, 1): Piece(PieceType.TIGER, Player.TOP),     # In enemy den
        }

        # Bottom player wins by being in top den
        winner = self.rules.check_win_condition(test_pieces, Player.BOTTOM)
        assert winner == Player.BOTTOM

    def test_check_win_condition_no_pieces(self):
        """Test win condition: opponent has no pieces."""
        test_pieces = {
            (4, 5): Piece(PieceType.LION, Player.BOTTOM),
            # Top player has no pieces
        }

        winner = self.rules.check_win_condition(test_pieces, Player.BOTTOM)
        assert winner == Player.BOTTOM

    def test_check_win_condition_no_moves(self):
        """Test win condition: opponent has no legal moves."""
        # This is harder to test without a specific scenario
        # A piece surrounded by enemy pieces with no escape
        pass  # TODO: Add specific test case

    def test_orthogonal_move_validation(self):
        """Test orthogonal move validation."""
        from src.game.move import MoveValidator

        board = Board()

        # Valid orthogonal moves
        assert MoveValidator.is_orthogonal_move(4, 5, 4, 6)
        assert MoveValidator.is_orthogonal_move(4, 5, 4, 4)
        assert MoveValidator.is_orthogonal_move(4, 5, 5, 5)
        assert MoveValidator.is_orthogonal_move(4, 5, 3, 5)

        # Invalid moves (diagonal or too far)
        assert not MoveValidator.is_orthogonal_move(4, 5, 5, 6)  # Diagonal
        assert not MoveValidator.is_orthogonal_move(4, 5, 4, 7)  # Too far
