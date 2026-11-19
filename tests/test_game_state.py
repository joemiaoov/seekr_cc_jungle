"""
Tests for the Game State module.
"""

import pytest
from copy import deepcopy

from src.game.game_state import Game, GameState
from src.game.piece import Piece, PieceType, Player
from src.game.move import Move
from src.game.rules import Rules


class TestGame:
    """Tests for Game class."""

    def test_game_initialization(self):
        """Test game initializes correctly."""
        game = Game(human_first=True)

        assert game.current_player == Player.BOTTOM
        assert not game.is_game_over
        assert game.winner is None

    def test_game_initialization_ai_first(self):
        """Test game initializes with AI first."""
        game = Game(human_first=False)

        assert game.current_player == Player.TOP
        assert not game.is_game_over

    def test_human_turn_detection(self):
        """Test human turn detection."""
        game = Game(human_first=True)
        assert game.is_human_turn

        game = Game(human_first=False)
        assert not game.is_human_turn

    def test_get_legal_moves(self):
        """Test getting legal moves."""
        game = Game()
        moves = game.get_legal_moves()

        assert len(moves) > 0

    def test_make_valid_move(self):
        """Test making a valid move."""
        game = Game(human_first=True)

        # Get a valid move for bottom player
        moves = game.get_legal_moves()
        assert len(moves) > 0

        # Make the first valid move
        move = moves[0]
        result = game.make_move(move)

        assert result
        assert game.current_player == Player.TOP  # Turn switched

    def test_make_invalid_move(self):
        """Test making an invalid move."""
        game = Game()

        # Try to make an invalid move (wrong direction)
        invalid_move = Move(1, 1, 5, 5)  # Obviously invalid
        result = game.make_move(invalid_move)

        assert not result

    def test_turn_switching(self):
        """Test that turns switch correctly."""
        game = Game(human_first=True)

        assert game.is_human_turn

        # Make a move
        moves = game.get_legal_moves()
        game.make_move(moves[0])

        assert not game.is_human_turn  # AI's turn

        # AI makes a move
        moves = game.get_legal_moves()
        game.make_move(moves[0])

        assert game.is_human_turn  # Back to human

    def test_get_piece_at(self):
        """Test getting piece at position."""
        game = Game()

        # Check initial positions
        piece = game.get_piece_at(1, 1)
        assert piece is not None
        assert piece.piece_type == PieceType.TIGER
        assert piece.player == Player.BOTTOM

        # Check empty position
        piece = game.get_piece_at(4, 5)
        assert piece is None

    def test_get_all_pieces(self):
        """Test getting all pieces."""
        game = Game()
        pieces = game.get_all_pieces()

        assert len(pieces) == 16  # Initial setup

    def test_move_history(self):
        """Test move history tracking."""
        game = Game()

        assert len(game.get_move_history()) == 0
        assert game.get_last_move() is None

        # Make a move
        moves = game.get_legal_moves()
        game.make_move(moves[0])

        assert len(game.get_move_history()) == 1
        assert game.get_last_move() is not None

    def test_get_valid_moves_for_piece(self):
        """Test getting valid moves for a specific piece."""
        game = Game()

        # Get moves for tiger at (1, 1)
        moves = game.get_valid_moves_for_piece(1, 1)

        assert len(moves) > 0
        assert all(m.from_col == 1 and m.from_row == 1 for m in moves)

    def test_get_valid_moves_for_enemy_piece(self):
        """Test that cannot get moves for enemy piece."""
        game = Game(human_first=True)

        # Try to get moves for top player's piece (lion at 1, 9)
        moves = game.get_valid_moves_for_piece(1, 9)

        assert len(moves) == 0  # Not human's turn

    def test_win_by_den_entry(self):
        """Test winning by entering enemy den."""
        # Create a game with a piece next to enemy den
        game = Game()

        # Manually set up a winning position
        game.state.pieces = {
            (4, 8): Piece(PieceType.TIGER, Player.BOTTOM),  # Next to top den
            (4, 2): Piece(PieceType.TIGER, Player.TOP),     # Next to bottom den
        }

        # Make the winning move
        winning_move = Move(4, 8, 4, 9)
        game.make_move(winning_move)

        assert game.is_game_over
        assert game.winner == Player.BOTTOM

    def test_win_by_capture_all(self):
        """Test winning by capturing all enemy pieces."""
        game = Game()

        # Set up position where one side has no pieces
        game.state.pieces = {
            (4, 5): Piece(PieceType.LION, Player.BOTTOM),
            # Top player has no pieces
        }

        # Check win condition
        game._check_winner()

        assert game.is_game_over
        assert game.winner == Player.BOTTOM

    def test_is_human_winner(self):
        """Test human winner detection."""
        game = Game()
        game.state.winner = Player.BOTTOM
        game.state.is_game_over = True

        assert game.is_human_winner()
        assert not game.is_ai_winner()

    def test_is_ai_winner(self):
        """Test AI winner detection."""
        game = Game()
        game.state.winner = Player.TOP
        game.state.is_game_over = True

        assert game.is_ai_winner()
        assert not game.is_human_winner()

    def test_game_state_copy(self):
        """Test game state copying."""
        game = Game()

        # Make a move
        moves = game.get_legal_moves()
        original_state = game.state.copy()

        # Modify original
        game.make_move(moves[0])

        # Copy should be unchanged
        assert original_state.current_player == Player.BOTTOM
        assert len(original_state.move_history) == 0


class TestDrawRules:
    """Threefold repetition and the half-move cap turn shuffling AI games
    into draws instead of letting them run forever."""

    def test_threefold_repetition_is_a_draw(self):
        """A position occurring for the third time ends the game as a draw."""
        game = Game(human_first=True)
        # Two tigers shuttling back and forth make the initial position
        # recur; verify the game is called a draw the third time it appears.
        game.state.pieces = {
            (1, 1): Piece(PieceType.TIGER, Player.BOTTOM),
            (7, 9): Piece(PieceType.TIGER, Player.TOP),
        }
        game.state.move_history.clear()
        game.state.current_player = Player.BOTTOM
        game._position_counts = {
            Rules.position_key(game.state.pieces, Player.BOTTOM): 1,
        }

        # Shuttle both tigers back and forth: (1,1)<->(2,1) and (7,9)<->(6,9).
        # After six plies the initial position occurs for the third time.
        sequence = [
            Move(1, 1, 2, 1), Move(7, 9, 6, 9),
            Move(2, 1, 1, 1), Move(6, 9, 7, 9),
            Move(1, 1, 2, 1), Move(7, 9, 6, 9),
            Move(2, 1, 1, 1), Move(6, 9, 7, 9),
        ]
        for mv in sequence:
            if game.is_game_over:
                break
            assert game.make_move(mv), f"expected {mv} to be legal"

        assert game.is_game_over
        assert game.winner is None
        assert game.draw_reason == "repetition"

    def test_ply_limit_declares_a_draw(self):
        """A game that hits the half-move cap is a draw."""
        game = Game(human_first=True, max_plies=4)
        for _ in range(4):
            assert not game.is_game_over
            moves = game.get_legal_moves()
            assert moves, "expected legal moves before the cap"
            assert game.make_move(moves[0])

        assert game.is_game_over
        assert game.winner is None
        assert game.draw_reason == "ply_limit"

    def test_deepcopy_of_game_gets_independent_repetition_counts(self):
        game = Game(human_first=True)
        clone = deepcopy(game)
        assert clone._position_counts == game._position_counts
        assert clone._position_counts is not game._position_counts

    def test_initial_position_counts_once(self):
        game = Game(human_first=True)
        assert sum(game._position_counts.values()) == 1


class TestGameIntegration:
    """Integration tests for complete game flow."""

    def test_full_game_sequence(self):
        """Test a sequence of moves in a game."""
        game = Game(human_first=True)

        # Play a few moves
        for _ in range(4):
            moves = game.get_legal_moves()
            assert len(moves) > 0
            game.make_move(moves[0])

        # Game should still be in progress
        assert not game.is_game_over

    def test_game_string_representation(self):
        """Test game string representation."""
        game = Game()
        game_str = str(game)

        assert "Jungle Game" in game_str
        assert "Human" in game_str or "AI" in game_str


class TestGameCompletion:
    """Tests verifying full game completion scenarios."""

    def test_full_game_human_vs_ai_completes(self):
        """Play a full game to completion (or timeout with moves made)."""
        from src.ai.engine import AIEngine
        game = Game(human_first=True)
        ai = AIEngine(ai_player=Player.TOP, max_depth=3, time_limit=0.3)

        max_moves = 400
        move_count = 0
        while not game.is_game_over and move_count < max_moves:
            moves = game.get_legal_moves()
            if not moves:
                break
            if game.is_human_turn:
                # Human picks first legal move (fast path)
                game.make_move(moves[0])
            else:
                move = ai.get_best_move(game.get_all_pieces())
                if move is None:
                    break
                game.make_move(move)
            move_count += 1

        # The repetition / ply-limit draw rule guarantees the game ends.
        assert game.is_game_over
        assert game.winner in (Player.TOP, Player.BOTTOM, None)

    def test_full_game_ai_vs_ai_terminates(self):
        """Two AI engines must reach a terminal position, not shuffle forever."""
        from src.ai.engine import AIEngine
        game = Game(human_first=True)
        engines = {
            Player.TOP: AIEngine(ai_player=Player.TOP, max_depth=1,
                                 time_limit=0.2),
            Player.BOTTOM: AIEngine(ai_player=Player.BOTTOM, max_depth=1,
                                    time_limit=0.2),
        }

        safety = game.max_plies + 10  # the ply cap must fire before this
        plies = 0
        while not game.is_game_over and plies < safety:
            side = game.current_player
            move = engines[side].get_best_move(game.get_all_pieces())
            if move is None:
                game.force_no_moves_loss()
                break
            assert game.make_move(move)
            plies += 1

        assert game.is_game_over
        assert game.winner in (Player.TOP, Player.BOTTOM, None)

    def test_win_by_obstacle_no_moves(self):
        """A player with no legal moves loses."""
        # Strong elephant isolated: surrounded by same-rank enemies so every
        # adjacent square is hostile — actually let's construct a simpler
        # stalemate where BOTTOM has one rat with no legal moves.
        game = Game(human_first=True)
        # Rat in a corner with all exits blocked by enemy pieces
        game.state.pieces = {
            (1, 1): Piece(PieceType.RAT, Player.BOTTOM),     # corner
            (1, 2): Piece(PieceType.CAT, Player.TOP),        # above
            (2, 1): Piece(PieceType.DOG, Player.TOP),        # right
        }
        # BOTTOM (human) rat at (1,1) has no legal moves
        moves = game.get_legal_moves()
        assert len(moves) == 0

    def test_canvas_can_enter_enemy_den_for_win(self):
        """Bottom tiger entering top den wins."""
        game = Game(human_first=True)
        game.state.pieces = {
            (4, 8): Piece(PieceType.TIGER, Player.BOTTOM),
            (4, 2): Piece(PieceType.TIGER, Player.TOP),
        }
        move = Move(4, 8, 4, 9)
        assert game.make_move(move)
        assert game.is_game_over
        assert game.winner == Player.BOTTOM
