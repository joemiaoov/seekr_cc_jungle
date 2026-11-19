"""
Piece module for Jungle (Dou Shou Qi) board game.
Defines piece types, ranks, and capture logic.
"""

from enum import Enum
from dataclasses import dataclass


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
    BOTTOM = "bottom"  # Lowercase pieces, starts at rows 1-3

    def opponent(self) -> "Player":
        return Player.BOTTOM if self == Player.TOP else Player.TOP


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
            PieceType.DOG: 'D',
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

    def can_capture(self, other: 'Piece', attacker_rank: int = None,
                    defender_rank: int = None, attacker_in_water: bool = False,
                    defender_in_water: bool = False) -> bool:
        """
        Determine if this piece can capture another piece.

        Standard rule set (see README and Wikipedia):
          - Higher rank captures lower rank; equal rank -> attacker wins.
          - A piece standing on the opponent's trap square has effective rank 0,
            so any enemy piece may capture it (pass ``defender_rank=0``).
          - Rat captures the elephant, but only from a land square.
          - The elephant can never capture the rat, unless the rat is standing
            on the opponent's trap (handled by ``defender_rank == 0``).
          - A rat in the water cannot be captured by anything but another rat
            in the water.
          - ``attacker_rank``/``defender_rank`` default to the intrinsic rank;
            callers pass effective ranks (0 for a piece on an enemy trap).
        """
        atk = self.rank if attacker_rank is None else attacker_rank
        dfn = other.rank if defender_rank is None else defender_rank

        # A rat in the water is only vulnerable to another rat in the water.
        if defender_in_water:
            return attacker_in_water and self.piece_type == PieceType.RAT

        # Defender is on the attacker's side's trap square -> effective rank 0.
        if dfn == 0:
            return True

        # Rat takes the elephant, but not from the water.
        if (self.piece_type == PieceType.RAT and
                other.piece_type == PieceType.ELEPHANT):
            return not attacker_in_water

        # Elephant never takes a rat.
        if (self.piece_type == PieceType.ELEPHANT and
                other.piece_type == PieceType.RAT):
            return False

        return atk >= dfn

    def can_be_captured_by(self, other: 'Piece') -> bool:
        """Determine if this piece can be captured by another piece."""
        return other.can_capture(self)

    def __str__(self) -> str:
        return f"{self.player.value[0].upper()}{self.symbol}"

    def __repr__(self) -> str:
        return f"Piece({self.piece_type.name}, {self.player.value})"


def create_initial_pieces() -> dict:
    """
    Create and return the initial piece positions.
    Uses coordinate system: (col, row) where col 1-7, row 1-9.
    """
    pieces = {}

    # TOP PLAYER (rows 7-9)
    pieces[(1, 9)] = Piece(PieceType.LION, Player.TOP)
    pieces[(7, 9)] = Piece(PieceType.TIGER, Player.TOP)
    pieces[(2, 8)] = Piece(PieceType.DOG, Player.TOP)
    pieces[(6, 8)] = Piece(PieceType.CAT, Player.TOP)
    pieces[(1, 7)] = Piece(PieceType.RAT, Player.TOP)
    pieces[(3, 7)] = Piece(PieceType.LEOPARD, Player.TOP)
    pieces[(5, 7)] = Piece(PieceType.WOLF, Player.TOP)
    pieces[(7, 7)] = Piece(PieceType.ELEPHANT, Player.TOP)

    # BOTTOM PLAYER (rows 1-3)
    pieces[(1, 3)] = Piece(PieceType.ELEPHANT, Player.BOTTOM)
    pieces[(3, 3)] = Piece(PieceType.WOLF, Player.BOTTOM)
    pieces[(5, 3)] = Piece(PieceType.LEOPARD, Player.BOTTOM)
    pieces[(7, 3)] = Piece(PieceType.RAT, Player.BOTTOM)
    pieces[(2, 2)] = Piece(PieceType.CAT, Player.BOTTOM)
    pieces[(6, 2)] = Piece(PieceType.DOG, Player.BOTTOM)
    pieces[(1, 1)] = Piece(PieceType.TIGER, Player.BOTTOM)
    pieces[(7, 1)] = Piece(PieceType.LION, Player.BOTTOM)

    return pieces
