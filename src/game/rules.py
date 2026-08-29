"""
Rules module for Jungle (Dou Shou Qi) board game.
Implements the complete game rules including movement, capture, and win conditions.
"""

from typing import List, Optional, Tuple, Set
import sys

# Determine import style based on how the code is being run
if getattr(sys, 'frozen', False):
    from .piece import Piece, PieceType, Player, create_initial_pieces
    from .board import Board, Position
    from .move import Move, MoveValidator
else:
    from .piece import Piece, PieceType, Player, create_initial_pieces
    from .board import Board, Position
    from .move import Move, MoveValidator


class Rules:
    """
    Implements the rules of Jungle (Dou Shou Qi).

    Rule clarifications implemented:
    - Lion can jump horizontally (4 cols) and vertically (3 rows)
    - Tiger can only jump vertically (3 rows), NOT horizontally
    - Rat blocking applies to tiger vertical jumps
    - Rat in water cannot be captured by land pieces (except by another rat)
    """

    def __init__(self):
        self.board = Board()

    def get_legal_moves(self, pieces: dict[tuple[int, int], Piece],
                        current_player: Player) -> List[Move]:
        """
        Get all legal moves for the current player.

        Args:
            pieces: Dictionary mapping (col, row) to Piece
            current_player: The player whose turn it is

        Returns:
            List of legal Move objects
        """
        moves = []

        for (col, row), piece in pieces.items():
            if piece.player != current_player:
                continue

            normal_moves = self._get_normal_moves(col, row, piece, pieces)
            moves.extend(normal_moves)

            jump_moves = self._get_jump_moves(col, row, piece, pieces)
            moves.extend(jump_moves)

        return moves

    def _get_normal_moves(self, col: int, row: int, piece: Piece,
                          pieces: dict[tuple[int, int], Piece]) -> List[Move]:
        """Get all legal normal (one-square) moves for a piece."""
        moves = []
        adjacent = self.board.get_adjacent_positions(col, row)

        for pos in adjacent:
            move = self._try_normal_move(col, row, pos.col, pos.row,
                                          piece, pieces)
            if move:
                moves.append(move)

        return moves

    def _try_normal_move(self, from_col: int, from_row: int,
                         to_col: int, to_row: int, piece: Piece,
                         pieces: dict[tuple[int, int], Piece]) -> Optional[Move]:
        """Try to create a normal move, return None if invalid."""
        target = pieces.get((to_col, to_row))

        if target and target.player == piece.player:
            return None

        if self.board.is_den(to_col, to_row):
            if (piece.player == Player.TOP and to_row == 9) or \
               (piece.player == Player.BOTTOM and to_row == 1):
                return None

        if self.board.is_water(to_col, to_row):
            if piece.piece_type != PieceType.RAT:
                return None
            return self._try_rat_water_move(from_col, from_row, to_col,
                                             to_row, piece, pieces)

        if target:
            if not self._can_capture(piece, target, False):
                return None
            is_capture = True
            mutual_capture = (piece.rank == target.rank)
        else:
            is_capture = False
            mutual_capture = False

        return Move(from_col, from_row, to_col, to_row,
                    is_capture=is_capture, mutual_capture=mutual_capture)

    def _try_rat_water_move(self, from_col: int, from_row: int,
                            to_col: int, to_row: int, piece: Piece,
                            pieces: dict[tuple[int, int], Piece]) -> Optional[Move]:
        """Handle rat moving into water."""
        target = pieces.get((to_col, to_row))

        if target:
            if target.piece_type != PieceType.RAT:
                return None
            return Move(from_col, from_row, to_col, to_row,
                        is_capture=True, mutual_capture=True)

        return Move(from_col, from_row, to_col, to_row)

    def _get_jump_moves(self, col: int, row: int, piece: Piece,
                        pieces: dict[tuple[int, int], Piece]) -> List[Move]:
        """Get all legal jump moves for a piece."""
        moves = []

        if piece.piece_type == PieceType.LION:
            jump_positions = self.board.get_lion_jump_positions(col, row)
            for pos in jump_positions:
                move = self._try_lion_jump(col, row, pos.col, pos.row,
                                           piece, pieces)
                if move:
                    moves.append(move)

        elif piece.piece_type == PieceType.TIGER:
            jump_positions = self.board.get_tiger_jump_positions(col, row)
            for pos in jump_positions:
                move = self._try_tiger_jump(col, row, pos.col, pos.row,
                                            piece, pieces)
                if move:
                    moves.append(move)

        return moves

    def _try_lion_jump(self, from_col: int, from_row: int,
                       to_col: int, to_row: int, piece: Piece,
                       pieces: dict[tuple[int, int], Piece]) -> Optional[Move]:
        """Try to create a lion jump move."""
        target = pieces.get((to_col, to_row))

        if target and target.player == piece.player:
            return None

        if self._is_lion_jump_blocked(from_col, from_row, to_col, to_row,
                                       piece, pieces):
            return None

        if self.board.is_den(to_col, to_row):
            if (piece.player == Player.TOP and to_row == 9) or \
               (piece.player == Player.BOTTOM and to_row == 1):
                return None

        if target:
            if not self._can_capture(piece, target, False):
                return None
            is_capture = True
            mutual_capture = (piece.rank == target.rank)
        else:
            is_capture = False
            mutual_capture = False

        return Move(from_col, from_row, to_col, to_row,
                    is_jump=True, is_capture=is_capture,
                    mutual_capture=mutual_capture)

    def _try_tiger_jump(self, from_col: int, from_row: int,
                        to_col: int, to_row: int, piece: Piece,
                        pieces: dict[tuple[int, int], Piece]) -> Optional[Move]:
        """Try to create a tiger jump move."""
        target = pieces.get((to_col, to_row))

        if target and target.player == piece.player:
            return None

        if self._is_tiger_jump_blocked(from_col, from_row, to_col, to_row,
                                        pieces):
            return None

        if self.board.is_den(to_col, to_row):
            if (piece.player == Player.TOP and to_row == 9) or \
               (piece.player == Player.BOTTOM and to_row == 1):
                return None

        if target:
            if not self._can_capture(piece, target, False):
                return None
            is_capture = True
            mutual_capture = (piece.rank == target.rank)
        else:
            is_capture = False
            mutual_capture = False

        return Move(from_col, from_row, to_col, to_row,
                    is_jump=True, is_capture=is_capture,
                    mutual_capture=mutual_capture)

    def _is_lion_jump_blocked(self, from_col: int, from_row: int,
                              to_col: int, to_row: int, piece: Piece,
                              pieces: dict[tuple[int, int], Piece]) -> bool:
        """Check if lion jump is blocked by a rat in water on its path."""
        between = self.board.get_positions_between(
            from_col, from_row, to_col, to_row)
        for pos in between:
            blocker = pieces.get((pos.col, pos.row))
            # A rat sitting in the water on the jump path blocks the lion.
            if blocker and blocker.piece_type == PieceType.RAT and \
                    self.board.is_water(pos.col, pos.row):
                return True
        return False

    def _is_tiger_jump_blocked(self, from_col: int, from_row: int,
                               to_col: int, to_row: int,
                               pieces: dict[tuple[int, int], Piece]) -> bool:
        """Check if tiger vertical jump is blocked by a rat."""
        if from_col != to_col:
            return False

        between = self.board.get_positions_between(
            from_col, from_row, to_col, to_row)
        for pos in between:
            blocker = pieces.get((pos.col, pos.row))
            if blocker and blocker.piece_type == PieceType.RAT:
                return True
        return False

    def _can_capture(self, attacker: Piece, defender: Piece,
                     defender_in_water: bool = False) -> bool:
        """Determine if attacker can capture defender."""
        if defender_in_water:
            if defender.piece_type == PieceType.RAT:
                return attacker.piece_type == PieceType.RAT
            return attacker.can_capture(defender)

        return attacker.can_capture(defender)

    def is_in_enemy_den(self, col: int, row: int,
                        piece: Player) -> bool:
        """Check if a position is the enemy's den."""
        if piece == Player.TOP:
            return col == 4 and row == 1
        else:
            return col == 4 and row == 9

    def check_win_condition(self, pieces: dict[tuple[int, int], Piece],
                            current_player: Player) -> Optional[Player]:
        """Check if the current player has won."""
        enemy = Player.BOTTOM if current_player == Player.TOP else Player.TOP

        for (col, row), piece in pieces.items():
            if self.is_in_enemy_den(col, row, piece.player):
                return piece.player

        enemy_pieces = [p for p in pieces.values() if p.player == enemy]
        if not enemy_pieces:
            return current_player

        enemy_moves = self.get_legal_moves(pieces, enemy)
        if not enemy_moves:
            return current_player

        return None

    def apply_move(self, pieces: dict[tuple[int, int], Piece],
                   move: Move) -> dict[tuple[int, int], Piece]:
        """Apply a move to the pieces dictionary."""
        new_pieces = dict(pieces)
        piece = new_pieces[(move.from_col, move.from_row)]

        del new_pieces[(move.from_col, move.from_row)]

        target_pos = (move.to_col, move.to_row)
        if target_pos in new_pieces:
            if move.mutual_capture:
                del new_pieces[target_pos]
            else:
                del new_pieces[target_pos]
                new_pieces[target_pos] = piece
        else:
            new_pieces[target_pos] = piece

        return new_pieces
