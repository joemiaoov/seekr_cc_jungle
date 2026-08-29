"""
Move module for Jungle (Dou Shou Qi) board game.
Defines move representation and validation.
"""

from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING
import sys

if TYPE_CHECKING:
    if getattr(sys, 'frozen', False):
        from .piece import Piece
        from .board import Board
    else:
        from .piece import Piece
        from .board import Board


@dataclass
class Move:
    """Represents a move in the game."""
    from_col: int
    from_row: int
    to_col: int
    to_row: int
    is_jump: bool = False
    is_capture: bool = False
    mutual_capture: bool = False

    def __eq__(self, other) -> bool:
        if not isinstance(other, Move):
            return False
        return (self.from_col == other.from_col and
                self.from_row == other.from_row and
                self.to_col == other.to_col and
                self.to_row == other.to_row)

    def __hash__(self) -> int:
        return hash((self.from_col, self.from_row, self.to_col, self.to_row))

    def __str__(self) -> str:
        capture_symbol = "x" if self.is_capture else "-"
        mutual = "!" if self.mutual_capture else ""
        jump = "J" if self.is_jump else ""
        return f"({self.from_col},{self.from_row}){capture_symbol}{mutual}{jump}({self.to_col},{self.to_row})"

    def __repr__(self) -> str:
        return f"Move({self.from_col},{self.from_row}->{self.to_col},{self.to_row})"


class MoveValidator:
    """Validates moves according to game rules."""

    @staticmethod
    def is_orthogonal_move(from_col: int, from_row: int,
                           to_col: int, to_row: int) -> bool:
        """Check if move is exactly one square orthogonally."""
        col_diff = abs(to_col - from_col)
        row_diff = abs(to_row - from_row)
        return (col_diff + row_diff == 1)

    @staticmethod
    def is_adjacent(from_col: int, from_row: int,
                    to_col: int, to_row: int) -> bool:
        """Check if positions are orthogonally adjacent."""
        return MoveValidator.is_orthogonal_move(from_col, from_row,
                                                 to_col, to_row)

    @staticmethod
    def validate_basic_move(move: Move, board: 'Board',
                            piece: 'Piece', target_piece: Optional['Piece'],
                            is_rat_in_water: bool = False) -> tuple[bool, str]:
        """Validate a basic move (not a jump)."""
        if not (1 <= move.to_col <= 7 and 1 <= move.to_row <= 9):
            return False, "Destination out of bounds"

        if not MoveValidator.is_orthogonal_move(
                move.from_col, move.from_row, move.to_col, move.to_row):
            return False, "Must move exactly one square orthogonally"

        if getattr(sys, 'frozen', False):
            from .piece import Player, PieceType
        else:
            from .piece import Player, PieceType

        if board.is_den(move.to_col, move.to_row):
            if (piece.player == Player.TOP and move.to_row == 9) or \
               (piece.player == Player.BOTTOM and move.to_row == 1):
                return False, "Cannot enter own den"

        if board.is_water(move.to_col, move.to_row):
            if piece.piece_type != PieceType.RAT:
                return False, "Only rat can enter water"

        return True, ""

    @staticmethod
    def validate_lion_jump(move: Move, board: 'Board',
                           piece: 'Piece',
                           target_piece: Optional['Piece']) -> tuple[bool, str]:
        """Validate a lion river jump."""
        if getattr(sys, 'frozen', False):
            from .piece import PieceType
        else:
            from .piece import PieceType

        if piece.piece_type != PieceType.LION:
            return False, "Only lion can make this jump"

        if not board.is_valid_lion_jump(move.from_col, move.from_row,
                                         move.to_col, move.to_row):
            return False, "Invalid lion jump position"

        return True, ""

    @staticmethod
    def validate_tiger_jump(move: Move, board: 'Board',
                            piece: 'Piece',
                            target_piece: Optional['Piece']) -> tuple[bool, str]:
        """Validate a tiger river jump."""
        if getattr(sys, 'frozen', False):
            from .piece import PieceType
        else:
            from .piece import PieceType

        if piece.piece_type != PieceType.TIGER:
            return False, "Only tiger can make this jump"

        if not board.is_valid_tiger_jump(move.from_col, move.from_row,
                                          move.to_col, move.to_row):
            return False, "Invalid tiger jump position"

        return True, ""
