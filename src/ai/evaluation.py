"""
Evaluation module for Jungle (Dou Shou Qi) AI.
Provides position evaluation functions for the AI engine.
"""

from typing import Dict, Tuple
import sys

if getattr(sys, 'frozen', False):
    from game.piece import Piece, PieceType, Player
    from game.board import Board, BOARD_WIDTH, BOARD_HEIGHT
else:
    from src.game.piece import Piece, PieceType, Player
    from src.game.board import Board, BOARD_WIDTH, BOARD_HEIGHT


class Evaluation:
    """Evaluates board positions for the AI."""

    MATERIAL_VALUES = {
        PieceType.RAT: 10,
        PieceType.CAT: 20,
        PieceType.DOG: 30,
        PieceType.WOLF: 40,
        PieceType.LEOPARD: 50,
        PieceType.TIGER: 60,
        PieceType.LION: 70,
        PieceType.ELEPHANT: 80,
    }

    def __init__(self):
        self.board = Board()

    def evaluate(self, pieces: Dict[Tuple[int, int], Piece],
                 player: Player) -> float:
        """Evaluate the position from the perspective of the given player."""
        material = self._evaluate_material(pieces, player)
        position = self._evaluate_position(pieces, player)
        mobility = self._evaluate_mobility(pieces, player)

        score = (material * 1.0 +
                 position * 0.3 +
                 mobility * 0.2)

        return score

    def _evaluate_material(self, pieces: Dict[Tuple[int, int], Piece],
                           player: Player) -> float:
        """Evaluate material advantage."""
        score = 0.0

        for (col, row), piece in pieces.items():
            value = self.MATERIAL_VALUES[piece.piece_type]

            if piece.piece_type == PieceType.ELEPHANT:
                value *= 0.9

            if piece.player == player:
                score += value
            else:
                score -= value

        return score

    def _evaluate_position(self, pieces: Dict[Tuple[int, int], Piece],
                           player: Player) -> float:
        """Evaluate positional advantages."""
        score = 0.0

        if player == Player.BOTTOM:
            enemy_den = (4, 9)
            own_den = (4, 1)
        else:
            enemy_den = (4, 1)
            own_den = (4, 9)

        for (col, row), piece in pieces.items():
            is_own_piece = piece.player == player

            dist_to_enemy = abs(col - enemy_den[0]) + abs(row - enemy_den[1])
            dist_to_own = abs(col - own_den[0]) + abs(row - own_den[1])

            position_bonus = (10 - dist_to_enemy) * 2

            if piece.piece_type in [PieceType.TIGER, PieceType.LION,
                                   PieceType.LEOPARD, PieceType.WOLF]:
                position_bonus += (dist_to_own - 5)

            if is_own_piece:
                score += position_bonus
            else:
                score -= position_bonus

        return score

    def _evaluate_mobility(self, pieces: Dict[Tuple[int, int], Piece],
                           player: Player) -> float:
        """Evaluate mobility."""
        score = 0.0

        for (col, row), piece in pieces.items():
            mobility = 0

            for dc, dr in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                new_col, new_row = col + dc, row + dr
                if 1 <= new_col <= BOARD_WIDTH and 1 <= new_row <= BOARD_HEIGHT:
                    if not self.board.is_water(new_col, new_row):
                        mobility += 1
                    elif piece.piece_type == PieceType.RAT:
                        mobility += 1

            if piece.piece_type == PieceType.LION:
                mobility += len(self.board.get_lion_jump_positions(col, row))
            elif piece.piece_type == PieceType.TIGER:
                mobility += len(self.board.get_tiger_jump_positions(col, row))

            if piece.player == player:
                score += mobility
            else:
                score -= mobility

        return score

    def evaluate_static(self, pieces: Dict[Tuple[int, int], Piece],
                        player: Player) -> float:
        """Static evaluation without mobility."""
        material = self._evaluate_material(pieces, player)
        position = self._evaluate_position(pieces, player)

        return material * 1.0 + position * 0.3

    def is_winning_position(self, pieces: Dict[Tuple[int, int], Piece],
                            player: Player) -> bool:
        """Check if this is a winning position."""
        enemy_den_row = 1 if player == Player.TOP else 9

        for (col, row), piece in pieces.items():
            if piece.player == player and row == enemy_den_row and col == 4:
                return True

        return False
