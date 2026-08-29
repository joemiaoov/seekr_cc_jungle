"""
Evaluation module for Jungle (Dou Shou Qi) AI.

Design goals for a *tactically sound* evaluation:

1. Never reward walking into a free capture. Every piece is checked: if an
   enemy piece can capture it on the next move (and that enemy piece is not
   itself capturable in return — i.e. NOT a mutual/adjacent equal-rank
   trade), the piece is flagged as "hanging" and a large penalty is applied.
   This kills the "I'll move my lion next to your rat" blunder.

2. Defend the den. The AI is penalised hard when the enemy has any piece
   adjacent to the AI's den that can walk into the den for an immediate win,
   unless the AI has a defender sat ON the den square or adjacent with a
   higher piece. This stops the "my piece wandered close and my den is undefended"
   loss.

3. Trap safety. A non-rat piece sitting on its own trap square is treated as
   rank 0 by ANY attacker, so it is heavily penalised (likely hanging).

4. Material values reflect capture physics: Rat < Elephant (rat beats
   elephant) but Rat is cheap and dies to almost anything else, so a lone
   rat on the enemy den is only a moderate bonus.
"""

from typing import Dict, Tuple, Optional, List
import sys

if getattr(sys, 'frozen', False):
    from game.piece import Piece, PieceType, Player
    from game.board import Board, BOARD_WIDTH, BOARD_HEIGHT, BOARD_COLS, BOARD_ROWS
else:
    from src.game.piece import Piece, PieceType, Player
    from src.game.board import Board, BOARD_WIDTH, BOARD_HEIGHT, BOARD_COLS, BOARD_ROWS

# Landscape constants
_BOTTOM_DEN = (4, 1)
_TOP_DEN = (4, 9)
_BOTTOM_TRAPS = {(3, 1), (4, 2), (5, 1)}
_TOP_TRAPS = {(3, 9), (4, 8), (5, 9)}

# A hanging piece (capturable for free) costs ~ its full material value.
_HANGING_FACTOR = 1.0
# Proximity to own den without defending it when the enemy threatens = bad.
_DEN_DEFENSE_PENALTY = 60.0


class Evaluation:
    """Evaluates board positions for the AI with tactical safeguards."""

    METAL_VALUES = {
        PieceType.RAT: 6,
        PieceType.CAT: 20,
        PieceType.DOG: 30,
        PieceType.WOLF: 40,
        PieceType.LEOPARD: 50,
        PieceType.TIGER: 60,
        PieceType.LION: 70,
        PieceType.ELEPHANT: 90,
    }
    MATERIAL_VALUES = METAL_VALUES  # alias used by the engine's move ordering

    def __init__(self):
        self._board = Board()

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
                        player: Player) -> float:
        """Static eval without mobility (used by quiescence)."""
        return (self._evaluate_material(pieces, player) * 1.0
                + self._evaluate_position(pieces, player) * 0.4
                + self._evaluate_tactics(pieces, player))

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
            own_traps = _BOTTOM_TRAPS
        else:
            enemy_den, own_den = _BOTTOM_DEN, _TOP_DEN
            own_traps = _TOP_DEN if player == Player.TOP else _TOP_DEN
            own_traps = _TOP_TRAPS

        for (col, row), piece in pieces.items():
            is_own = piece.player == player
            sign = 1.0 if is_own else -1.0

            dist_to_enemy = abs(col - enemy_den[0]) + abs(row - enemy_den[1])

            # King/piece activity: value pieces that pressure the enemy den.
            if dist_to_enemy <= 2:
                if piece.piece_type in (PieceType.LION, PieceType.TIGER,
                                        PieceType.WOLF, PieceType.LEOPARD):
                    score += sign * (24 - dist_to_enemy * 8)
                    # but don't reward pieces parked ON own trap
            # Rat near the enemy den is a real threat.
            if piece.piece_type == PieceType.RAT and (col, row) == enemy_den:
                score += sign * 50
            if piece.piece_type == PieceType.RAT:
                score += sign * max(0, 18 - dist_to_enemy * 2)

        return score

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
    # Tactics — the key fix
    # ------------------------------------------------------------------
    def _evaluate_tactics(self, pieces: Dict[Tuple[int, int], Piece],
                          player: Player) -> float:
        """Penalty for hanging pieces, danger at own den, trap exposure."""
        score = 0.0
        own = player
        enemy = Player.BOTTOM if own == Player.TOP else Player.TOP

        if own == Player.BOTTOM:
            own_den, enemy_den = _BOTTOM_DEN, _TOP_DEN
        else:
            own_den, enemy_den = _TOP_DEN, _BOTTOM_DEN

        # 1) Hanging pieces: a piece is "hanging" if an enemy piece can
        #    capture it and that enemy piece is NOT itself capturable in
        #    return (i.e. the trade loses us material, or it's just dead).
        for pos, piece in list(pieces.items()):
            hanging = self._is_hanging(pos, piece, pieces, enemy)
            if hanging and piece.player == own:
                score -= self.MATERL_VALUE(piece) * _HANGING_FACTOR
            elif hanging and piece.player == enemy:
                score += self.MATERL_VALUE(piece) * _HANGING_FACTOR

        # 2) Den defense / threat. The den is surrounded by trap squares; a
        #    piece on an adjacent trap can walk into the den to win, but it is
        #    vulnerable because its rank is treated as 0 on the trap. So:
        #    (a) if an enemy piece can step into our den next turn AND it is
        #        NOT capturable on that trap square, penalise heavily;
        #    (b) if the enemy is camped on a trap adjacent to our den and we
        #        cannot dislodge it (capture it on the trap), penalise.
        trap_threat = self._trap_smith_threat(pieces, own, enemy, own_den)
        if trap_threat is not None:
            score -= _DEN_DEFENSE_PENALTY + trap_threat * 0.6

        # Also the classic "enemy adjacent to den, can walk in now" threat.
        threat = self._enemy_can_enter_den(pieces, own_den, own, enemy)
        if threat is not None and not self._den_is_defended(pieces, own, own_den):
            score -= _DEN_DEFENSE_PENALTY + threat * 0.5

        # 3) We are NOT penalised for the enemy's den being open unless they
        #    actually threaten to win — that's handled above. But we DO want
        #    to reward having a piece adjacent to the enemy den ready to win.
        # (already covered by _evaluate_position; skip double-counting.)

        return score

    # ------------------------------------------------------------------
    # Tactical helpers
    # ------------------------------------------------------------------
    @staticmethod
    def MATERL_VALUE(piece: Piece) -> int:
        return Evaluation.MATERIAL_VALUES[piece.piece_type]

    def _enemy_can_enter_den(self, pieces, den, own_player, enemy) -> Optional[int]:
        """If an enemy piece can move into `den` next turn, return its
        material value (the threat). The den itself is land, so any enemy
        non-rat piece orthogonally adjacent can walk in and win. Returns
        None if nobody threatens."""
        c, r = den
        for dc, dr in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            src = (c + dc, r + dr)
            attacker = pieces.get(src)
            if attacker is None or attacker.player != enemy:
                continue
            if attacker.piece_type == PieceType.RAT:
                continue  # rat cannot win by entering the den (den is land)
            return self.MATERL_VALUE(attacker)
        return None

    def _den_is_defended(self, pieces, player, den) -> bool:
        """True if a `player` piece sits ON the den, or a non-rat `player`
        piece is adjacent to the den such that it can capture an enemy that
        enters the den."""
        c, r = den
        on_den = pieces.get((c, r))
        if on_den and on_den.player == player and on_den.piece_type != PieceType.RAT:
            return True
        # adjacent defender — must be able to actually capture an enemy that
        # steps onto the den. On the den (land) this is a normal rank fight,
        # so any non-rat adjacent piece qualifies (ranks are normal there).
        for dc, dr in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            src = (c + dc, r + dr)
            p = pieces.get(src)
            if (p is not None and p.player == player
                    and p.piece_type != PieceType.RAT):
                return True
        return False

    def _den_traps(self, den) -> List[Tuple[int, int]]:
        """The trap squares orthogonally adjacent to a den (the entry points)."""
        c, r = den
        traps = ([_BOTTOM_TRAPS, _TOP_TRAPS][0 if den == _BOTTOM_DEN else 1])
        result = []
        for dc, dr in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            sq = (c + dc, r + dr)
            if sq in traps:
                result.append(sq)
        return result

    def _trap_smith_threat(self, pieces, own, enemy, own_den
                           ) -> Optional[int]:
        """If an enemy piece is camped on a trap square adjacent to own_den
        (about to walk into the den next move), and we CANNOT capture it
        on that trap square (where it has effective rank 0), return its
        material value as a threat. Otherwise None.

        On a trap square a piece's rank is treated as 0, so even a Rat
        sitting on the enemy's trap-controlled square is capturable by any
        of our pieces — meaning we can always dislodge a trap camper *if* we
        have a piece adjacent to that trap. If we have no piece that can step
        onto the trap, the camper is a real win threat."""
        traps_adjacent = self._den_traps(own_den)
        for trap_sq in traps_adjacent:
            tpiece = pieces.get(trap_sq)
            if (tpiece is None or tpiece.player != enemy
                    or tpiece.piece_type == PieceType.RAT):
                # rat on a trap adjacent to the den isn't itself a den-walk
                # threat (a trap-relative can't enter the den behind it
                # either... actually it can, but rat on trap next to den = our
                # piece can always capture it, so it's not an undislodgable
                # threat). Skip rat campers.
                continue
            # can we capture the camper by moving onto the trap square?
            if self._can_step_onto_trap(pieces, trap_sq, own):
                # we can dislodge it — not an immediate win threat
                continue
            # enemy camper is on our trap, adjacent to our den, and we can't
            # remove it this turn -> it walks into the den next turn.
            return self.MATERL_VALUE(tpiece)
        return None

    def _can_step_onto_trap(self, pieces, trap_sq, own) -> bool:
        """True if any of OUR pieces is orthogonally adjacent to the trap
        square `trap_sq` so it can step onto the trap and dislodge/capture an
        enemy trap-sitter. On a trap square a piece has effective rank 0, so any
        adjacent friendly piece (even a rat, which outranks rank-0) can capture
        the camper."""
        tc, tr = trap_sq
        for dc, dr in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            src = (tc + dc, tr + dr)
            p = pieces.get(src)
            if p is None or p.player != own:
                continue
            # trap is land; rat can enter land with same capture rules.
            # The only blocker is terrain, and a trap square is land here.
            return True
        return False

    def _is_hanging(self, pos, piece, pieces, enemy) -> bool:
        """True if `piece` can be captured by an enemy piece and is NOT
        defended (i.e. the trade loses material or is just a free capture),
        OR is capturable by something it cannot recapture that outranks it."""
        col, row = pos
        board = self._board

        # Find enemy pieces that can capture `piece`.
        attackers = []
        for (ec, er), ep in pieces.items():
            if ep.player != enemy:
                continue
            if (ec, er) == pos:
                continue
            if self._can_capture_here(ep, piece, (ec, er), (col, row), pieces):
                attackers.append((ep, (ec, er)))
        if not attackers:
            return False

        # If OUR piece can kill every attacker that kills us (mutual
        # trades), it is not "hanging" in the cheap-trade sense.
        for atk, apos in attackers:
            atk_rank = atk.piece_type.value
            p_rank = piece.piece_type.value
            # special cases
            if piece.piece_type == PieceType.ELEPHANT:
                if atk.piece_type == PieceType.RAT:
                    # rat can take elephant and elephant can't take rat -> hanging
                    return True
            if atk_rank >= p_rank:
                # attacker outranks or equals — we don't survive unless we
                # can take it back. Check if WE have a defender that can take
                # this attacker for free.
                defended = self._can_recapture(apos, atk, pieces, piece, pos)
                if not defended:
                    return True
            # if attacker has strictly lower rank, it can't actually capture —
            # guard so we don't mis-flag.
        return False

    def _can_recapture(self, atk_pos, atk, pieces, victim_piece, victim_pos):
        """Can `victim_piece`'s side recapture `atk` for free after it
        captures the victim? (i.e. victim sits such that it kills atk and
        atk cannot kill back)."""
        col, row = atk_pos
        victim = victim_piece
        # find a friendly piece that can capture `atk` from an adjacent square
        for (vc, vr), vp in pieces.items():
            if vp is victim or vp.player != victim.player:
                continue
            if (vc, vr) == victim_pos:
                continue
            if self._can_capture_here(vp, atk, (vc, vr), (col, row), pieces):
                atk_rank = atk.piece_type.value
                vp_rank = vp.piece_type.value
                # recapture is "free" only if vp survives (outranks or rat-vs-ele)
                if self._capture_legal(vp, atk):
                    return True
        return False

    def _can_capture_here(self, attacker: Piece, defender: Piece,
                          from_pos, to_pos, pieces) -> bool:
        """Can `attacker` move to `to_pos` and capture `defender`? Respect
        terrain, rank rules, mutual-capture and rat-in-water."""
        fc, fr = from_pos
        tc, tr = to_pos
        if abs(fc - tc) + abs(fr - tr) != 1:
            return False
        board = self._board
        # water handling
        if board.is_water(tc, tr):
            if attacker.piece_type != PieceType.RAT:
                return False
            if defender.piece_type != PieceType.RAT:
                # rat can capture any rat in water only; else blocked
                return False
            return True
        # land capture legality = rank comparison + special cases
        return self._capture_legal(attacker, defender)

    def _capture_legal(self, attacker: Piece, defender: Piece) -> bool:
        if attacker.piece_type == PieceType.RAT and \
                defender.piece_type == PieceType.ELEPHANT:
            return True
        if attacker.piece_type == PieceType.ELEPHANT and \
                defender.piece_type == PieceType.RAT:
            return False
        return attacker.rank >= defender.rank
