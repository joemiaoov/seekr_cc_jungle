"""
Evaluation module for Jungle (Dou Shou Qi) AI.

Design goals:
  1. Material with a trap adjustment: a piece standing on the opponent's trap
     has effective rank 0, i.e. it is as good as lost for tactics and cheap to
     grab in the eval.
  2. Positional pressure toward the enemy den.
  3. Mobility via the real rules engine (adjacent + jump destinations).
  4. Tactical safety: a piece that can be legally captured next move and is
     not adequately defended is penalised.

All capture legality goes through `src.game.rules.Rules` so the evaluator can
never disagree with the move generator about traps, water and the rat/elephant
special cases.
"""

from typing import Dict, Tuple, Optional, List

from src.game.piece import Piece, PieceType, Player
from src.game.board import Board, TOP_TRAPS, BOTTOM_TRAPS, TOP_DEN, BOTTOM_DEN, BOARD_WIDTH, BOARD_HEIGHT
from src.game.move import Move
from src.game.rules import Rules

# Material values (the rat beats the elephant, but is fragile).
MATERIAL_VALUES = {
    PieceType.RAT: 6,
    PieceType.CAT: 20,
    PieceType.DOG: 30,
    PieceType.WOLF: 40,
    PieceType.LEOPARD: 50,
    PieceType.TIGER: 60,
    PieceType.LION: 70,
    PieceType.ELEPHANT: 90,
}

# A hanging (en prise, undefended) piece costs roughly its full value.
_HANGING_FACTOR = 1.0
# Adjacent to the enemy den with no answer from us: heavy penalty.
_DEN_DEFENSE_PENALTY = 120.0
# A piece standing on its own trap is effectively worthless to its owner.
_TRAP_DISCOUNT = 0.8

_BOTTOM_DEN = BOTTOM_DEN
_TOP_DEN = TOP_DEN
_BOTTOM_TRAPS = set(BOTTOM_TRAPS)
_TOP_TRAPS = set(TOP_TRAPS)


class Evaluation:
    """Evaluates board positions for the AI with tactical safeguards."""

    MATERIAL_VALUES = MATERIAL_VALUES

    def __init__(self, rules: Optional[Rules] = None):
        self._board = Board()
        self._rules = rules if rules is not None else Rules()

    # ------------------------------------------------------------------
    # Public evaluation
    # ------------------------------------------------------------------
    def evaluate(self, pieces: Dict[Tuple[int, int], Piece],
                 player: Player) -> float:
        """Full evaluation: material + positional + mobility + tactics."""
        material = self._evaluate_material(pieces, player)
        position = self._evaluate_position(pieces, player)
        mobility = self._evaluate_mobility(pieces, player)
        tactics = self._evaluate_tactics(pieces, player)

        return (material * 1.0
                + position * 0.4
                + mobility * 0.3
                + tactics)

    def evaluate_static(self, pieces: Dict[Tuple[int, int], Piece],
                        player: Player,
                        with_tactics: bool = True) -> float:
        """Static eval without mobility (used by quiescence).

        ``with_tactics=False`` skips the capture-enumeration pass — used on
        interior nodes of the move-ordering hot path where only the material
        and positional terms are needed for pruning heuristics.
        """
        score = (self._evaluate_material(pieces, player)
                 + self._evaluate_position(pieces, player) * 0.4)
        if with_tactics:
            score += self._evaluate_tactics(pieces, player)
        return score

    def is_winning_position(self, pieces: Dict[Tuple[int, int], Piece],
                            player: Player) -> bool:
        """Immediate win: a piece of `player` is sitting on the enemy den."""
        enemy_den = _BOTTOM_DEN if player == Player.TOP else _TOP_DEN
        for (col, row), piece in pieces.items():
            if piece.player == player and (col, row) == enemy_den:
                return True
        return False

    # ------------------------------------------------------------------
    # Material
    # ------------------------------------------------------------------
    def _evaluate_material(self, pieces: Dict[Tuple[int, int], Piece],
                           player: Player) -> float:
        score = 0.0
        for piece in pieces.values():
            value = self.MATERIAL_VALUES[piece.piece_type]
            if piece.player == player:
                score += value
            else:
                score -= value
        return score

    # ------------------------------------------------------------------
    # Position
    # ------------------------------------------------------------------
    def _evaluate_position(self, pieces: Dict[Tuple[int, int], Piece],
                           player: Player) -> float:
        score = 0.0
        if player == Player.BOTTOM:
            enemy_den, own_den = _TOP_DEN, _BOTTOM_DEN
        else:
            enemy_den, own_den = _BOTTOM_DEN, _TOP_DEN

        enemy_c, enemy_r = enemy_den
        top_pieces = PieceType.LION, PieceType.TIGER, PieceType.WOLF, PieceType.LEOPARD
        for (col, row), piece in pieces.items():
            is_own = piece.player == player
            sign = 1.0 if is_own else -1.0

            dist_to_enemy = abs(col - enemy_c) + abs(row - enemy_r)

            if dist_to_enemy <= 3 and piece.piece_type in top_pieces:
                score += sign * (30 - dist_to_enemy * 8)

            if piece.piece_type == PieceType.RAT:
                if (col, row) == enemy_den:
                    score += sign * 50  # rat sitting on the den: about to win
                score += sign * max(0, 18 - dist_to_enemy * 2)

            # Piece standing on its own trap is rank 0 and about to be lost.
            if self._is_on_enemy_trap(piece, col, row):
                score -= sign * self.MATERIAL_VALUES[piece.piece_type] * _TRAP_DISCOUNT

        return score

    def _is_on_enemy_trap(self, piece: Piece, col: int, row: int) -> bool:
        owner = self._board.trap_owner(col, row)
        if owner is None:
            return False
        # Mirrors Rules.effective_rank: a piece on the OPPONENT's trap
        # square is reduced to rank 0 and is capturable by anything.
        piece_side = 'top' if piece.player == Player.TOP else 'bottom'
        return owner != piece_side

    # ------------------------------------------------------------------
    # Mobility
    # ------------------------------------------------------------------
    def _evaluate_mobility(self, pieces: Dict[Tuple[int, int], Piece],
                           player: Player) -> float:
        score = 0.0
        board = self._board
        for (col, row), piece in pieces.items():
            mob = 0
            for dc, dr in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                nc, nr = col + dc, row + dr
                if not (1 <= nc <= BOARD_WIDTH and 1 <= nr <= BOARD_HEIGHT):
                    continue
                if board.is_water(nc, nr):
                    if piece.piece_type == PieceType.RAT:
                        mob += 1
                else:
                    mob += 1
            # jump mobility is disproportionately strong
            if piece.piece_type == PieceType.LION:
                mob += len(board.get_lion_jump_positions(col, row)) * 3
            elif piece.piece_type == PieceType.TIGER:
                mob += len(board.get_tiger_jump_positions(col, row)) * 3
            sign = 1.0 if piece.player == player else -1.0
            score += mob * sign
        return score

    # ------------------------------------------------------------------
    # Tactics
    # ------------------------------------------------------------------
    def _evaluate_tactics(self, pieces: Dict[Tuple[int, int], Piece],
                          player: Player) -> float:
        """Penalty for hanging pieces and undefended-den threats.

        Uses a single pass over the board plus per-side capture enumeration,
        which is far cheaper than calling ``get_legal_moves`` twice (which
        would regenerate every non-capture move as well).
        """
        score = 0.0
        own = player
        enemy = Player.BOTTOM if own == Player.TOP else Player.TOP

        if own == Player.BOTTOM:
            own_den = _BOTTOM_DEN
        else:
            own_den = _TOP_DEN

        enemy_captures = self._capture_moves(pieces, enemy)
        own_captures = self._capture_moves(pieces, own)

        # 1) Hanging pieces: penalise our own, reward the enemy's.
        for pos, piece in pieces.items():
            if piece.player == own:
                if self._is_hanging(pos, piece, pieces, enemy_captures):
                    score -= self.material_value(piece) * _HANGING_FACTOR
            else:
                if self._is_hanging(pos, piece, pieces, own_captures):
                    score += self.material_value(piece) * _HANGING_FACTOR

        # 2) Den defence: enemy adjacent to our den and we cannot capture it
        #    on the square it would enter from -> heavy penalty.
        if self._enemy_can_enter_den(pieces, own_den, enemy):
            if not self._den_is_defended(pieces, own, own_den):
                score -= _DEN_DEFENSE_PENALTY

        return score

    def _capture_moves(self, pieces: Dict[Tuple[int, int], Piece],
                       side: Player) -> List[Move]:
        """Only the capture moves for ``side`` — avoids generating quiet moves."""
        moves = []
        for (col, row), piece in pieces.items():
            if piece.player != side:
                continue
            for c, r in self._board.get_adjacent_positions(col, row):
                target = pieces.get((c, r))
                if (target is not None and target.player != side
                        and self._rules._try_normal_move(col, row, c, r,
                                                         piece, pieces)
                        is not None):
                    moves.append(Move(col, row, c, r, is_capture=True))
            if piece.piece_type == PieceType.LION:
                candidates = self._board.get_lion_jump_positions(col, row)
            elif piece.piece_type == PieceType.TIGER:
                candidates = self._board.get_tiger_jump_positions(col, row)
            else:
                candidates = ()
            for c, r in candidates:
                target = pieces.get((c, r))
                if (target is not None and target.player != side
                        and self._rules._try_jump_move(col, row, c, r,
                                                       piece, pieces)
                        is not None):
                    moves.append(Move(col, row, c, r, is_jump=True,
                                      is_capture=True))
        return moves

    # ------------------------------------------------------------------
    # Tactical helpers
    # ------------------------------------------------------------------
    @staticmethod
    def material_value(piece: Piece) -> int:
        return Evaluation.MATERIAL_VALUES[piece.piece_type]

    # Backwards-compatible alias kept for any external callers.
    MATERL_VALUE = material_value

    def _enemy_can_enter_den(self, pieces, den, enemy) -> bool:
        """True if an enemy piece can step into `den` next move."""
        c, r = den
        for dc, dr in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            attacker = pieces.get((c + dc, r + dr))
            if attacker is None or attacker.player != enemy:
                continue
            # A rat can also enter the den and win; anything adjacent wins.
            return True
        return False

    def _den_is_defended(self, pieces, player, den) -> bool:
        """True if `player` can recapture on the den square or already occupies it."""
        c, r = den
        on_den = pieces.get((c, r))
        if on_den is not None and on_den.player == player:
            return True
        for dc, dr in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            p = pieces.get((c + dc, r + dr))
            if p is not None and p.player == player:
                # Anything adjacent to the den can recapture on it, subject to
                # the normal capture rules; good enough for a static heuristic.
                return True
        return False

    def _is_hanging(self, pos, piece, pieces, attacker_captures) -> bool:
        """True if `piece` can be captured by `attacker_side` right now and is
        not defended in return."""
        col, row = pos
        if isinstance(attacker_captures, dict):
            attacker_captures = attacker_captures.values()
        targets = [cap for cap in attacker_captures
                   if (cap.to_col, cap.to_row) == (col, row)]
        if not targets:
            return False

        # Defended if one of our pieces could recapture on that square.
        defenders = []
        for (dc, dr) in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            src = (col + dc, row + dr)
            p = pieces.get(src)
            if p is not None and p.player == piece.player:
                defenders.append(p)
        if not defenders:
            return True

        # If any attacker is worth at least as much as the cheapest defender
        # recapture, treat the piece as hanging (conservative).
        attacker_pieces = []
        for cap in targets:
            atk = pieces.get((cap.from_col, cap.from_row))
            if atk is not None:
                attacker_pieces.append(atk)
        if not attacker_pieces:
            return True

        cheapest_attacker = min(self.MATERIAL_VALUES[a.piece_type] for a in attacker_pieces)
        cheapest_defender = min(self.MATERIAL_VALUES[d.piece_type] for d in defenders)
        return cheapest_attacker <= cheapest_defender
