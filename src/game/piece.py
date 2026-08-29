"""
Piece module for Jungle (Dou Shou Qi) board game.
Defines piece types, ranks, and comparison logic.
"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional


class PieceType(Enum):
    """Animal piece types with their ranks."""
    RAT = 1       # 鼠
    CAT = 2       # 貓
    DOG = 3       # 狗
    WOLF = 4      # 狼
    LEOPARD = 5   # 豹
    TIGER = 6     # 虎
    LION = 7      # 獅
    ELEPHANT = 8  # 象


class Player(Enum):
    """Player sides."""
    TOP = "top"       # Uppercase pieces, starts at rows 7-9
    BOTTOM = "bottom" # Lowercase pieces, starts at rows 1-3


@dataclass
class Piece:
    """Represents a game piece."""
    piece_type: PieceType
    player: Player

    @property
    def rank(self) -> int:
        """Return the piece rank (1-8)."""
        return self.piece_type.value

    @property
    def symbol(self) -> str:
        """Return the display symbol for the piece."""
        symbols = {
            PieceType.RAT: 'R',
            PieceType.CAT: 'C',
            PieceType.DOG: 'd',
            PieceType.WOLF: 'W',
            PieceType.LEOPARD: 'P',
            PieceType.TIGER: 'T',
            PieceType.LION: 'L',
            PieceType.ELEPHANT: 'E',
        }
        symbol = symbols[self.piece_type]
        return symbol.upper() if self.player == Player.TOP else symbol.lower()

    @property
    def chinese_name(self) -> str:
        """Return the Chinese name of the piece."""
        names = {
            PieceType.RAT: '鼠',
            PieceType.CAT: '貓',
            PieceType.DOG: '狗',
            PieceType.WOLF: '狼',
            PieceType.LEOPARD: '豹',
            PieceType.TIGER: '虎',
            PieceType.LION: '獅',
            PieceType.ELEPHANT: '象',
        }
        return names[self.piece_type]

    def can_capture(self, other: 'Piece') -> bool:
        """
        Determine if this piece can capture another piece.

        Rules:
        - Same rank: both pieces are removed (mutual capture)
        - Higher rank captures lower rank
        - Rat (rank 1) can capture Elephant (rank 8) - special case
        - Elephant (rank 8) CANNOT capture Rat (rank 1) - special exception
        """
        # Special case: Rat can capture Elephant
        if (self.piece_type == PieceType.RAT and
            other.piece_type == PieceType.ELEPHANT):
            return True

        # Special case: Elephant cannot capture Rat
        if (self.piece_type == PieceType.ELEPHANT and
            other.piece_type == PieceType.RAT):
            return False

        # Normal rank comparison
        if self.rank > other.rank:
            return True

        # Same rank: mutual capture
        if self.rank == other.rank:
            return True

        return False

    def can_be_captured_by(self, other: 'Piece') -> bool:
        """Determine if this piece can be captured by another piece."""
        return other.can_capture(self)

    def __str__(self) -> str:
        return f"{self.player.value[0].upper()}{self.symbol}"

    def __repr__(self) -> str:
        return f"Piece({self.piece_type.name}, {self.player.value})"


def create_initial_pieces() -> dict[tuple[int, int], Piece]:
    """
    Create and return the initial piece positions.
    Uses coordinate system: (col, row) where col 1-7, row 1-9.
    """
    pieces = {}

    # TOP PLAYER (rows 7-9, uppercase)
    pieces[(1, 9)] = Piece(PieceType.LION, Player.TOP)
    pieces[(7, 9)] = Piece(PieceType.TIGER, Player.TOP)
    pieces[(2, 8)] = Piece(PieceType.DOG, Player.TOP)
    pieces[(6, 8)] = Piece(PieceType.CAT, Player.TOP)
    pieces[(1, 7)] = Piece(PieceType.RAT, Player.TOP)
    pieces[(3, 7)] = Piece(PieceType.LEOPARD, Player.TOP)
    pieces[(5, 7)] = Piece(PieceType.WOLF, Player.TOP)
    pieces[(7, 7)] = Piece(PieceType.ELEPHANT, Player.TOP)

    # BOTTOM PLAYER (rows 1-3, lowercase)
    pieces[(1, 3)] = Piece(PieceType.ELEPHANT, Player.BOTTOM)
    pieces[(3, 3)] = Piece(PieceType.WOLF, Player.BOTTOM)
    pieces[(5, 3)] = Piece(PieceType.LEOPARD, Player.BOTTOM)
    pieces[(7, 3)] = Piece(PieceType.RAT, Player.BOTTOM)
    pieces[(2, 2)] = Piece(PieceType.CAT, Player.BOTTOM)
    pieces[(6, 2)] = Piece(PieceType.DOG, Player.BOTTOM)
    pieces[(1, 1)] = Piece(PieceType.TIGER, Player.BOTTOM)
    pieces[(7, 1)] = Piece(PieceType.LION, Player.BOTTOM)

    return pieces
