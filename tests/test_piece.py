"""
Tests for the Piece module.
"""

import pytest
from src.game.piece import Piece, PieceType, Player, create_initial_pieces


class TestPiece:
    """Tests for Piece class."""

    def test_piece_creation(self):
        """Test creating a piece."""
        piece = Piece(PieceType.LION, Player.TOP)
        assert piece.piece_type == PieceType.LION
        assert piece.player == Player.TOP
        assert piece.rank == 7

    def test_piece_rank(self):
        """Test piece ranks are correct."""
        assert Piece(PieceType.RAT, Player.TOP).rank == 1
        assert Piece(PieceType.CAT, Player.TOP).rank == 2
        assert Piece(PieceType.DOG, Player.TOP).rank == 3
        assert Piece(PieceType.WOLF, Player.TOP).rank == 4
        assert Piece(PieceType.LEOPARD, Player.TOP).rank == 5
        assert Piece(PieceType.TIGER, Player.TOP).rank == 6
        assert Piece(PieceType.LION, Player.TOP).rank == 7
        assert Piece(PieceType.ELEPHANT, Player.TOP).rank == 8

    def test_piece_symbol(self):
        """Test piece symbols."""
        assert Piece(PieceType.LION, Player.TOP).symbol == 'L'
        assert Piece(PieceType.LION, Player.BOTTOM).symbol == 'l'
        assert Piece(PieceType.RAT, Player.TOP).symbol == 'R'
        assert Piece(PieceType.RAT, Player.BOTTOM).symbol == 'r'

    def test_can_capture_higher_rank(self):
        """Test higher rank can capture lower rank."""
        lion = Piece(PieceType.LION, Player.TOP)
        rat = Piece(PieceType.RAT, Player.BOTTOM)

        assert lion.can_capture(rat)

    def test_elephant_cannot_capture_rat(self):
        """Elephant CANNOT capture Rat (only rat beats elephant)."""
        elephant = Piece(PieceType.ELEPHANT, Player.TOP)
        rat = Piece(PieceType.RAT, Player.BOTTOM)

        assert not elephant.can_capture(rat)
        assert rat.can_capture(elephant)

    def test_can_capture_rat_vs_elephant_special(self):
        """Test special case: Rat can capture Elephant."""
        rat = Piece(PieceType.RAT, Player.TOP)
        elephant = Piece(PieceType.ELEPHANT, Player.BOTTOM)

        assert rat.can_capture(elephant)

    def test_same_rank_attacker_wins(self):
        """Test same rank: the attacker wins the capture (no mutual removal)."""
        lion1 = Piece(PieceType.LION, Player.TOP)
        lion2 = Piece(PieceType.LION, Player.BOTTOM)

        assert lion1.can_capture(lion2)
        assert lion2.can_capture(lion1)

    def test_can_be_captured_by(self):
        """Test can_be_captured_by method."""
        rat = Piece(PieceType.RAT, Player.TOP)
        elephant = Piece(PieceType.ELEPHANT, Player.BOTTOM)

        # Elephant can be captured by rat (special case)
        assert elephant.can_be_captured_by(rat)


class TestCreateInitialPieces:
    """Tests for initial piece setup."""

    def test_correct_number_of_pieces(self):
        """Test correct number of initial pieces."""
        pieces = create_initial_pieces()
        assert len(pieces) == 16  # 8 pieces per player

    def test_top_player_pieces(self):
        """Test top player initial positions."""
        pieces = create_initial_pieces()

        # Row 9
        assert pieces[(1, 9)].piece_type == PieceType.LION
        assert pieces[(7, 9)].piece_type == PieceType.TIGER

        # Row 8
        assert pieces[(2, 8)].piece_type == PieceType.DOG
        assert pieces[(6, 8)].piece_type == PieceType.CAT

        # Row 7
        assert pieces[(1, 7)].piece_type == PieceType.RAT
        assert pieces[(3, 7)].piece_type == PieceType.LEOPARD
        assert pieces[(5, 7)].piece_type == PieceType.WOLF
        assert pieces[(7, 7)].piece_type == PieceType.ELEPHANT

    def test_bottom_player_pieces(self):
        """Test bottom player initial positions."""
        pieces = create_initial_pieces()

        # Row 3
        assert pieces[(1, 3)].piece_type == PieceType.ELEPHANT
        assert pieces[(3, 3)].piece_type == PieceType.WOLF
        assert pieces[(5, 3)].piece_type == PieceType.LEOPARD
        assert pieces[(7, 3)].piece_type == PieceType.RAT

        # Row 2
        assert pieces[(2, 2)].piece_type == PieceType.CAT
        assert pieces[(6, 2)].piece_type == PieceType.DOG

        # Row 1
        assert pieces[(1, 1)].piece_type == PieceType.TIGER
        assert pieces[(7, 1)].piece_type == PieceType.LION

    def test_all_pieces_have_correct_player(self):
        """Test all pieces have correct player assignment."""
        pieces = create_initial_pieces()

        for (col, row), piece in pieces.items():
            if row >= 7:
                assert piece.player == Player.TOP
            elif row <= 3:
                assert piece.player == Player.BOTTOM
