"""
Game state module for Jungle (Dou Shou Qi) board game.
Manages the full game state including turn, history, and state snapshots.
"""

from typing import Optional, List, Dict, Tuple
from dataclasses import dataclass, field
from copy import deepcopy
import sys

# Determine import style based on how the code is being run
# When frozen (PyInstaller), modules are at top level
# When running as source, use relative imports within src package
if getattr(sys, 'frozen', False):
    # PyInstaller: modules are in same package, use relative package imports
    from .piece import Piece, Player, create_initial_pieces
    from .board import Board, BOARD_WIDTH, BOARD_HEIGHT
    from .move import Move
    from .rules import Rules
else:
    # Development: use relative imports
    from .piece import Piece, Player, create_initial_pieces
    from .board import Board, BOARD_WIDTH, BOARD_HEIGHT
    from .move import Move
    from .rules import Rules


@dataclass
class GameState:
    """Represents the complete state of a game."""
    pieces: Dict[Tuple[int, int], Piece]
    current_player: Player
    move_history: List[Move] = field(default_factory=list)
    winner: Optional[Player] = None
    is_game_over: bool = False

    def copy(self) -> 'GameState':
        """Create a deep copy of the game state."""
        return GameState(
            pieces=deepcopy(self.pieces),
            current_player=self.current_player,
            move_history=list(self.move_history),
            winner=self.winner,
            is_game_over=self.is_game_over
        )


class Game:
    """
    Main game controller managing game flow and state.
    """

    def __init__(self, human_first: bool = True):
        """
        Initialize a new game.

        Args:
            human_first: If True, human (BOTTOM player) moves first.
                        If False, AI (TOP player) moves first.
        """
        self.rules = Rules()
        self.board = Board()

        # Human plays as BOTTOM (lowercase pieces, rows 1-3)
        # AI plays as TOP (uppercase pieces, rows 7-9)
        self.human_player = Player.BOTTOM
        self.ai_player = Player.TOP

        # Set initial current player
        initial_player = self.human_player if human_first else self.ai_player

        # Create initial pieces
        pieces = create_initial_pieces()

        self.state = GameState(
            pieces=pieces,
            current_player=initial_player
        )

    @property
    def current_player(self) -> Player:
        """Get the current player."""
        return self.state.current_player

    @property
    def is_human_turn(self) -> bool:
        """Check if it's the human's turn."""
        return self.state.current_player == self.human_player

    @property
    def is_game_over(self) -> bool:
        """Check if the game is over."""
        return self.state.is_game_over

    @property
    def winner(self) -> Optional[Player]:
        """Get the winner, or None if no winner yet."""
        return self.state.winner

    def get_legal_moves(self) -> List[Move]:
        """Get all legal moves for the current player."""
        return self.rules.get_legal_moves(self.state.pieces,
                                           self.state.current_player)

    def make_move(self, move: Move) -> bool:
        """
        Make a move and update game state.

        Args:
            move: The move to make

        Returns:
            True if move was successful, False otherwise
        """
        if self.state.is_game_over:
            return False

        # Validate move
        legal_moves = self.get_legal_moves()
        if move not in legal_moves:
            return False

        # Apply move
        self.state.pieces = self.rules.apply_move(self.state.pieces, move)
        self.state.move_history.append(move)

        # Check win condition
        self._check_winner()

        # Switch turns if game not over
        if not self.state.is_game_over:
            self.state.current_player = (
                Player.BOTTOM if self.state.current_player == Player.TOP
                else Player.TOP
            )

        return True

    def _check_winner(self):
        """Check for a winner and update game state."""
        winner = self.rules.check_win_condition(
            self.state.pieces,
            self.state.current_player
        )

        if winner:
            self.state.winner = winner
            self.state.is_game_over = True

    def get_piece_at(self, col: int, row: int) -> Optional[Piece]:
        """Get the piece at the given position."""
        return self.state.pieces.get((col, row))

    def get_all_pieces(self) -> Dict[Tuple[int, int], Piece]:
        """Get all pieces on the board."""
        return self.state.pieces.copy()

    def get_move_history(self) -> List[Move]:
        """Get the list of moves made in the game."""
        return list(self.state.move_history)

    def get_last_move(self) -> Optional[Move]:
        """Get the last move made, or None if no moves yet."""
        if self.state.move_history:
            return self.state.move_history[-1]
        return None

    def undo_move(self) -> bool:
        """
        Undo the last move.

        Returns:
            True if move was undone, False if no moves to undo
        """
        if not self.state.move_history:
            return False
        return False

    def get_valid_moves_for_piece(self, col: int, row: int) -> List[Move]:
        """Get all valid moves for a specific piece."""
        piece = self.get_piece_at(col, row)
        if not piece or piece.player != self.state.current_player:
            return []

        all_moves = self.get_legal_moves()
        return [m for m in all_moves if m.from_col == col and m.from_row == row]

    def is_human_winner(self) -> bool:
        """Check if human has won."""
        return self.state.winner == self.human_player

    def is_ai_winner(self) -> bool:
        """Check if AI has won."""
        return self.state.winner == self.ai_player

    def __str__(self) -> str:
        """Return a string representation of the game."""
        result = f"Jungle Game - {'Human' if self.is_human_turn else 'AI'} to move\n"
        result += "=" * 50 + "\n"

        for row in range(BOARD_HEIGHT, 0, -1):
            row_str = f"{row} "
            for col in range(1, BOARD_WIDTH + 1):
                piece = self.get_piece_at(col, row)
                if piece:
                    row_str += f"{piece.symbol} "
                elif self.board.is_water(col, row):
                    row_str += "~ "
                elif self.board.is_den(col, row):
                    row_str += "@ "
                elif self.board.is_trap(col, row):
                    row_str += "X "
                else:
                    row_str += ". "
            result += row_str + "\n"

        result += "  " + " ".join(str(i) for i in range(1, BOARD_WIDTH + 1)) + "\n"

        if self.state.is_game_over:
            if self.state.winner:
                winner_name = "Human" if self.is_human_winner() else "AI"
                result += f"\nGame Over - {winner_name} wins!"
            else:
                result += "\nGame Over - Draw"

        return result
