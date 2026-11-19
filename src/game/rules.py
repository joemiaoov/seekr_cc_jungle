"""
Rules module for Jungle (Dou Shou Qi) board game.

Implements the standard rule set as described in the README (based on the
Wikipedia article on the Jungle board game):

- One square orthogonally per turn; a den may be entered only to win.
- A piece may not enter its own den.
- Only the rat may enter a river square.
- Lion jumps horizontally across a river span or vertically across a river;
  the tiger jumps vertically only. A rat in any intervening water square
  blocks the jump.
- Rats capture the elephant (from land only); the elephant never captures the
  rat; a rat in the water can only be captured by another rat in the water.
- A piece standing on an enemy trap square has effective rank 0 and may be
  captured by any enemy piece.
- Equal ranks: the attacker wins (no mutual destruction).
- Draws: a position (piece layout + side to move) occurring three times is a
  draw, and a game that reaches the half-move cap (200 plies by default) is a
  draw. The repetition bookkeeping lives in the Game controller; this module
  only provides the shared position key.
"""

from typing import List, Optional

from src.game.piece import Piece, PieceType, Player
from src.game.board import Board, BOARD_WIDTH, BOARD_HEIGHT, TOP_DEN, BOTTOM_DEN
from src.game.move import Move


class Rules:
    """Implements the rules of Jungle (Dou Shou Qi)."""

    #: Default half-move (ply) limit after which a game is declared drawn.
    DEFAULT_PLY_LIMIT = 200

    def __init__(self):
        self.board = Board()

    @staticmethod
    def position_key(pieces: dict, side_to_move: Player):
        """Hashable key identifying a position for repetition detection.

        Two positions are identical when the same kinds of pieces stand on the
        same squares and the same side is to move. This is the same notion of
        identity the AI's transposition table uses.
        """
        items = [(col, row, piece.piece_type.value,
                  1 if piece.player == Player.TOP else 0)
                 for (col, row), piece in pieces.items()]
        items.sort()
        return (tuple(items), 1 if side_to_move == Player.TOP else 0)

    # ------------------------------------------------------------------
    # Effective rank (trap rule)
    # ------------------------------------------------------------------
    def effective_rank(self, piece: Piece, col: int, row: int) -> int:
        """Effective rank of `piece` on square (col, row).

        A piece standing on the *opponent's* trap square is reduced to
        effective rank 0 and may be captured by any piece of the defending
        side (Wikipedia: "A piece that enters one of the opponent's trap
        squares is reduced in rank to 0 ... captured by the defending side
        with any piece, regardless of rank"). A piece on its own trap is
        unaffected.
        """
        owner = self.board.trap_owner(col, row)
        if owner is not None:
            piece_side = 'top' if piece.player == Player.TOP else 'bottom'
            if owner != piece_side:
                # The piece has entered one of the *opponent's* trap squares:
                # reduced to rank 0 and capturable by the defending side with
                # any piece (Wikipedia, "Jungle (board game)" — Traps).
                return 0
        return piece.rank

    # ------------------------------------------------------------------
    # Legal moves
    # ------------------------------------------------------------------
    def get_legal_moves(self, pieces: dict,
                        current_player: Player) -> List[Move]:
        """Get all legal moves for the current player."""
        moves = []

        for (col, row), piece in pieces.items():
            if piece.player != current_player:
                continue

            moves.extend(self._get_normal_moves(col, row, piece, pieces))
            moves.extend(self._get_jump_moves(col, row, piece, pieces))

        return moves

    def _get_normal_moves(self, col: int, row: int, piece: Piece,
                          pieces: dict) -> List[Move]:
        """Get all legal normal (one-square) moves for a piece."""
        moves = []

        for c, r in self.board.get_adjacent_positions(col, row):
            move = self._try_normal_move(col, row, c, r, piece, pieces)
            if move:
                moves.append(move)

        return moves

    def _is_own_den(self, col: int, row: int, piece: Piece) -> bool:
        is_top = piece.player == Player.TOP
        den = (4, 9) if is_top else (4, 1)
        return (col, row) == den

    def _try_normal_move(self, from_col: int, from_row: int,
                         to_col: int, to_row: int, piece: Piece,
                         pieces: dict) -> Optional[Move]:
        """Try to create a normal move, return None if invalid."""
        if self._is_own_den(to_col, to_row, piece):
            return None

        target = pieces.get((to_col, to_row))
        if target is not None and target.player == piece.player:
            return None

        if self.board.is_water(to_col, to_row):
            if piece.piece_type != PieceType.RAT:
                return None

        if target is None:
            return Move(from_col, from_row, to_col, to_row)

        if not self._can_capture(piece, (from_col, from_row),
                                 target, (to_col, to_row)):
            return None
        return Move(from_col, from_row, to_col, to_row, is_capture=True)

    def _get_jump_moves(self, col: int, row: int, piece: Piece,
                        pieces: dict) -> List[Move]:
        """Get all legal jump moves for a piece."""
        moves = []

        if piece.piece_type == PieceType.LION:
            candidates = self.board.get_lion_jump_positions(col, row)
        elif piece.piece_type == PieceType.TIGER:
            candidates = self.board.get_tiger_jump_positions(col, row)
        else:
            return moves

        for to_col, to_row in candidates:
            move = self._try_jump_move(col, row, to_col, to_row,
                                       piece, pieces)
            if move:
                moves.append(move)

        return moves

    def _try_jump_move(self, from_col: int, from_row: int,
                       to_col: int, to_row: int, piece: Piece,
                       pieces: dict) -> Optional[Move]:
        """Try to create a lion/tiger jump move."""
        if self._is_own_den(to_col, to_row, piece):
            return None

        # The jump may not cross a square occupied by a rat (either colour).
        between = self.board.get_positions_between(from_col, from_row,
                                                   to_col, to_row)
        for (c, r) in between:
            blocker = pieces.get((c, r))
            if blocker is not None and blocker.piece_type == PieceType.RAT:
                return None

        target = pieces.get((to_col, to_row))
        if target is not None and target.player == piece.player:
            return None

        if target is None:
            return Move(from_col, from_row, to_col, to_row, is_jump=True)

        if not self._can_capture(piece, (from_col, from_row),
                                 target, (to_col, to_row)):
            return None
        return Move(from_col, from_row, to_col, to_row,
                    is_jump=True, is_capture=True)

    # ------------------------------------------------------------------
    # Capture logic
    # ------------------------------------------------------------------
    def _can_capture(self, attacker: Piece, from_pos: tuple,
                     defender: Piece, to_pos: tuple) -> bool:
        """Standard-rule capture test, including water and trap handling."""
        attacker_in_water = self.board.is_water(*from_pos)
        defender_in_water = self.board.is_water(*to_pos)

        # A rat in the water can only be killed by another rat in the water.
        if defender_in_water:
            return (attacker.piece_type == PieceType.RAT
                    and attacker_in_water)

        attacker_rank = self.effective_rank(attacker, *from_pos)
        defender_rank = self.effective_rank(defender, *to_pos)

        return attacker.can_capture(
            defender,
            attacker_rank=attacker_rank,
            defender_rank=defender_rank,
            attacker_in_water=attacker_in_water,
            defender_in_water=False,
        )

    # ------------------------------------------------------------------
    # Win detection
    # ------------------------------------------------------------------
    def has_legal_move(self, pieces: dict, side_to_move: Player) -> bool:
        """True if `side_to_move` has at least one legal move.

        Short-circuits on the first legal move, so it is much cheaper than
        ``get_legal_moves`` when only existence matters (terminal detection).
        """
        for (col, row), piece in pieces.items():
            if piece.player != side_to_move:
                continue
            for c, r in self.board.get_adjacent_positions(col, row):
                if self._try_normal_move(col, row, c, r, piece, pieces) is not None:
                    return True
            if piece.piece_type == PieceType.LION:
                candidates = self.board.get_lion_jump_positions(col, row)
            elif piece.piece_type == PieceType.TIGER:
                candidates = self.board.get_tiger_jump_positions(col, row)
            else:
                candidates = ()
            for to_col, to_row in candidates:
                if self._try_jump_move(col, row, to_col, to_row,
                                       piece, pieces) is not None:
                    return True
        return False

    def result(self, pieces: dict, side_to_move: Player):
        """
        Determine the game result given the pieces and the player to move.

        Returns the winning Player, or None if the game is still in progress.
        This is symmetric: a game is over as soon as

          1. a piece occupies the opponent's den square, or
          2. one side has no pieces left (the other side wins), or
          3. the player to move has no legal moves (they lose).
        """
        # 1. Den occupancy — only one piece on the board can be on a den in a
        #    legal position, so check the two den squares directly.
        den_piece = pieces.get(TOP_DEN)
        if den_piece is not None:
            return den_piece.player
        den_piece = pieces.get(BOTTOM_DEN)
        if den_piece is not None:
            return den_piece.player

        # 2. Material exhaustion — a single sweep, usually decisive-free.
        has_top = False
        has_bottom = False
        for p in pieces.values():
            if p.player == Player.TOP:
                has_top = True
            else:
                has_bottom = True
            if has_top and has_bottom:
                break
        if not has_top:
            return Player.BOTTOM
        if not has_bottom:
            return Player.TOP

        # 3. Side to move has no legal moves.
        if not self.has_legal_move(pieces, side_to_move):
            return side_to_move.opponent()

        return None

    def check_win_condition(self, pieces: dict,
                            current_player: Player) -> Optional[Player]:
        """
        Backwards-compatible alias for :meth:`result`.

        `current_player` is the player to move; returns the winner or None.
        """
        return self.result(pieces, current_player)

    def is_in_enemy_den(self, col: int, row: int, piece_player: Player) -> bool:
        """Check if a position is the enemy's den for `piece_player`."""
        if piece_player == Player.TOP:
            return (col, row) == (4, 1)
        return (col, row) == (4, 9)

    # ----------------------------------------------------------------------
    # Applying moves
    # ------------------------------------------------------------------
    def apply_move(self, pieces: dict, move: Move) -> dict:
        """Apply a move and return the resulting piece dictionary."""
        new_pieces = dict(pieces)
        piece = new_pieces.pop((move.from_col, move.from_row))
        # Standard capture: the attacker replaces the defender. If the move is
        # not a capture the destination square is empty by construction.
        new_pieces[(move.to_col, move.to_row)] = piece
        return new_pieces
