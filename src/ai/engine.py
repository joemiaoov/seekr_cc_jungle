"""
AI engine for Jungle (Dou Shou Qi).

Minimax with alpha-beta pruning, iterative deepening with aspiration windows,
late-move reductions, null-move pruning, a transposition table, killer/history
move ordering, static exchange evaluation (SEE), a den-threat extension, and a
capture-only quiescence search. Terminal positions are detected through the
shared Rules engine so the search and the game never disagree about who has
won.

Repetition inside the search
----------------------------
Every node carries the list of position keys on the path from the root. If the
same key occurs three times along the path the node is scored as a draw
(0.0), which stops the engine from shuffling into a threefold repetition when
ahead (and helps it claim one when behind). Nodes whose subtree contained a
repetition are tracked via ``_rep_counter`` and are kept out of the
transposition table (and out of the killer/history tables), so draw scores can
never leak into positions reached by different lines.
"""

import time
from typing import Optional, List, Dict, Tuple

from src.game.piece import Piece, PieceType, Player
from src.game.move import Move
from src.game.rules import Rules
from src.game.board import TOP_DEN, BOTTOM_DEN
from src.ai.evaluation import Evaluation

TT_EXACT = 0
TT_LOWER = 1
TT_UPPER = 2
_MAX_KILLERS = 2
_WIN_SCORE = 100000
_ASP_DELTA = 50          # initial aspiration half-window (evaluation units)
_NULL_MOVE_R = 2         # depth reduction for the null-move search
_LMR_FULL_MOVES = 4      # quiet moves searched at full depth before reducing
_LMR_MIN_DEPTH = 3       # no reductions above this remaining depth


class AIEngine:
    """Minimax engine with alpha-beta pruning and iterative deepening."""

    def __init__(self, ai_player: Player = Player.TOP,
                 max_depth: int = 4,
                 time_limit: float = 1.0,
                 use_null_move: bool = True,
                 use_lmr: bool = True,
                 use_aspiration: bool = True):
        self.ai_player = ai_player
        self.human_player = ai_player.opponent()
        self.max_depth = max_depth
        self.time_limit = time_limit
        # Search-feature switches. These exist so the regression harness can
        # A/B individual techniques; production play leaves them all on.
        self.use_null_move = use_null_move
        self.use_lmr = use_lmr
        self.use_aspiration = use_aspiration

        self.rules = Rules()
        self.evaluation = Evaluation(self.rules)

        self._nodes_searched = 0
        self._start_time = 0.0
        self._best_move: Optional[Move] = None
        self._time_up = False

        # Counts nodes whose subtree detected a repetition. Whenever this
        # counter changes during a child search, the parent avoids writing
        # the (poisoned) score back into the TT / killer / history tables.
        self._rep_counter = 0

        # Transposition table: (piece layout + side to move) -> [depth, score, flag, move]
        self._transposition: Dict[tuple, List] = {}
        self._killers: Dict[int, List[Move]] = {}
        self._history: Dict[Move, int] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def get_best_move(self, pieces: Dict[Tuple[int, int], Piece],
                      depth: Optional[int] = None) -> Optional[Move]:
        """Return the best move found within the time limit, or None if no
        legal move exists. Never returns an illegal move."""
        if depth is None:
            depth = self.max_depth

        self._start_time = time.time()
        self._nodes_searched = 0
        self._best_move = None
        self._time_up = False
        self._rep_counter = 0
        self._transposition.clear()
        self._killers.clear()
        self._history.clear()

        legal_moves = self.rules.get_legal_moves(pieces, self.ai_player)
        if not legal_moves:
            return None
        if len(legal_moves) == 1:
            return legal_moves[0]

        # Take an immediate win if one exists.
        for move in legal_moves:
            after = self.rules.apply_move(pieces, move)
            if self.rules.result(after, self.human_player) == self.ai_player:
                return move

        prev_score: Optional[float] = None
        for cur_depth in range(1, max(1, depth) + 1):
            if self._time_up:
                break
            if prev_score is None or cur_depth == 1 or not self.use_aspiration:
                prev_score = self._search_root(pieces, cur_depth,
                                               float('-inf'), float('inf'))
                continue
            prev_score = self._aspiration_search(pieces, cur_depth, prev_score)

        return self._best_move or legal_moves[0]

    def get_nodes_searched(self) -> int:
        return self._nodes_searched

    def set_difficulty(self, difficulty: str):
        level = (difficulty or '').lower()
        if level == 'easy':
            self.max_depth = 2
            self.time_limit = 0.6
        elif level == 'medium':
            self.max_depth = 4
            self.time_limit = 1.0
        elif level == 'hard':
            self.max_depth = 7
            self.time_limit = 3.0
        else:
            raise ValueError(f"Unknown difficulty: {difficulty}")

    # ------------------------------------------------------------------
    # Timing / terminal detection
    # ------------------------------------------------------------------
    def _check_time(self) -> bool:
        if time.time() - self._start_time > self.time_limit:
            self._time_up = True
            return True
        return False

    def _terminal_value(self, pieces: Dict[Tuple[int, int], Piece],
                        side_to_move: Player) -> Optional[float]:
        """Score from the AI's perspective, or None if the game continues."""
        winner = self.rules.result(pieces, side_to_move)
        if winner is None:
            return None
        if winner == self.ai_player:
            return float(_WIN_SCORE)
        if winner == self.human_player:
            return -float(_WIN_SCORE)
        return 0.0

    # ------------------------------------------------------------------
    # Transposition table
    # ------------------------------------------------------------------
    @staticmethod
    def _board_key(pieces: Dict[Tuple[int, int], Piece], side_to_move: Player):
        # Shared with the game's repetition detection so both agree on what a
        # "position" is.
        return Rules.position_key(pieces, side_to_move)

    def _probe_tt(self, key, depth):
        entry = self._transposition.get(key)
        if not entry:
            return None
        d, val, flag, mv = entry
        if d < depth:
            return None
        return val, flag, mv

    # ------------------------------------------------------------------
    # Root search (with aspiration windows)
    # ------------------------------------------------------------------
    def _search_root(self, pieces, depth, alpha, beta) -> float:
        legal_moves = self.rules.get_legal_moves(pieces, self.ai_player)
        if not legal_moves:
            return 0.0

        root_key = self._board_key(pieces, self.ai_player)
        path = [root_key]

        ordered = self._order_moves(legal_moves, pieces,
                                    tt_move=self._best_move, ply=0,
                                    is_maximizing=True)

        best_score = float('-inf')
        best_move = None

        for move in ordered:
            if self._time_up:
                break
            new_pieces = self.rules.apply_move(pieces, move)
            ext = self._den_extension(move, self.ai_player, pieces)
            val = self._alpha_beta(new_pieces, depth - 1 + ext, alpha, beta,
                                   False, ply=1, path=path)
            if val > best_score:
                best_score = val
                best_move = move
            if val > alpha:
                alpha = val

        if best_move is not None:
            self._best_move = best_move
        elif self._best_move is None and ordered:
            self._best_move = ordered[0]

        return best_score

    def _aspiration_search(self, pieces, depth, prev_score) -> float:
        """Re-search `depth` with a window around `prev_score`, widening on
        failure. Falls back to a full window after two widenings."""
        INF = float('inf')
        delta = _ASP_DELTA
        alpha, beta = prev_score - delta, prev_score + delta
        score = self._search_root(pieces, depth, alpha, beta)
        if self._time_up:
            return score
        if score <= alpha:
            alpha = prev_score - 4 * delta
            score = self._search_root(pieces, depth, alpha, beta)
            if not self._time_up and score <= alpha:
                score = self._search_root(pieces, depth, -INF, beta)
        elif score >= beta:
            beta = prev_score + 4 * delta
            score = self._search_root(pieces, depth, alpha, beta)
            if not self._time_up and score >= beta:
                score = self._search_root(pieces, depth, alpha, INF)
        return score

    @staticmethod
    def _den_extension(move: Move, side: Player, pieces) -> int:
        """Extend by one ply when the move lands adjacent to the enemy den.

        Landing on the den itself is a win (and handled by the terminal
        check), so only the threat square matters. The `pieces` argument is
        kept for future den-defence extensions.
        """
        den = BOTTOM_DEN if side == Player.TOP else TOP_DEN
        if abs(move.to_col - den[0]) + abs(move.to_row - den[1]) == 1:
            return 1
        return 0

    # ------------------------------------------------------------------
    # Alpha-beta recursion
    # ------------------------------------------------------------------
    def _alpha_beta(self, pieces, depth, alpha, beta, is_maximizing,
                    ply=0, path=None) -> float:
        self._nodes_searched += 1
        if path is None:
            path = []

        current_player = self.ai_player if is_maximizing else self.human_player
        key = self._board_key(pieces, current_player)

        # --- Repetition along the search path: score as a draw.
        if path.count(key) >= 2:
            self._rep_counter += 1
            return 0.0

        term = self._terminal_value(pieces, current_player)
        if term is not None:
            # Prefer faster wins / slower losses.
            if term > 0:
                return term - ply
            if term < 0:
                return term + ply
            return 0.0

        if self._time_up:
            return self.evaluation.evaluate_static(pieces, self.ai_player)

        if depth <= 0:
            return self._quiescence(pieces, alpha, beta, is_maximizing,
                                    path=path, qs_ply=0)

        if self._check_time():
            return self.evaluation.evaluate_static(pieces, self.ai_player)

        child_path = path + [key]

        tt_entry = self._probe_tt(key, depth)
        tt_move = tt_entry[2] if tt_entry else None
        if tt_entry:
            val, flag, _ = tt_entry
            if flag == TT_EXACT:
                return val
            if flag == TT_LOWER and val > alpha:
                alpha = val
            elif flag == TT_UPPER and val < beta:
                beta = val
            if alpha >= beta:
                return val

        legal_moves = self.rules.get_legal_moves(pieces, current_player)
        if not legal_moves:
            # Not flagged terminal above, which should not happen; treat as a loss
            # for the side to move.
            return (-_WIN_SCORE + ply) if is_maximizing else (_WIN_SCORE - ply)

        # Piece count for the null-move zugzwang guard (cheap: <= 32 entries).
        own_pieces = 0
        enemy_near_own_den = False
        own_den = BOTTOM_DEN if current_player == Player.TOP else TOP_DEN
        for (c, r), p in pieces.items():
            if p.player == current_player:
                own_pieces += 1
            elif abs(c - own_den[0]) + abs(r - own_den[1]) == 1:
                enemy_near_own_den = True

        ordered = self._order_moves(legal_moves, pieces, tt_move, ply,
                                    is_maximizing)

        # --- Null-move pruning (not in quiescence, not near mate scores,
        # not in zugzwang-prone positions, not at the root, and never while
        # the enemy stands next to our den — that's the zugzwang/mate zone).
        if (self.use_null_move
                and depth >= 3 and ply >= 1 and own_pieces > 1
                and not enemy_near_own_den
                and abs(beta) < _WIN_SCORE - 100 and not self._time_up):
            if is_maximizing:
                null_val = self._alpha_beta(pieces, depth - 1 - _NULL_MOVE_R,
                                            beta - 1, beta, False,
                                            ply + 1, child_path)
                if null_val >= beta:
                    return beta
            else:
                null_val = self._alpha_beta(pieces, depth - 1 - _NULL_MOVE_R,
                                            alpha, alpha + 1, True,
                                            ply + 1, child_path)
                if null_val <= alpha:
                    return alpha

        killers = self._killers.get(ply, ())
        rep_before = self._rep_counter

        best_score = float('-inf') if is_maximizing else float('inf')
        best_move_local = None
        orig_alpha, orig_beta = alpha, beta
        child_tainted = False

        move_index = 0
        for move in ordered:
            if self._time_up:
                break

            # Extension: landing next to the enemy den, or the enemy stands
            # next to our den (we need to see the reply accurately).
            ext = self._den_extension(move, current_player, pieces)
            child_depth = depth - 1 + ext

            new_pieces = self.rules.apply_move(pieces, move)

            can_reduce = (self.use_lmr
                          and depth >= _LMR_MIN_DEPTH
                          and move_index >= _LMR_FULL_MOVES
                          and not move.is_capture and move != tt_move
                          and move not in killers and ext == 0)

            if can_reduce:
                val = self._alpha_beta(new_pieces, child_depth - 1, alpha, beta,
                                       not is_maximizing, ply + 1, child_path)
                if val > alpha:
                    # Failed high on a reduced search: re-search at full depth.
                    val = self._alpha_beta(new_pieces, child_depth, alpha, beta,
                                           not is_maximizing, ply + 1, child_path)
            else:
                val = self._alpha_beta(new_pieces, child_depth, alpha, beta,
                                       not is_maximizing, ply + 1, child_path)
            move_index += 1
            if self._rep_counter != rep_before:
                child_tainted = True

            if is_maximizing:
                if val > best_score:
                    best_score = val
                    best_move_local = move
                if val > alpha:
                    alpha = val
            else:
                if val < best_score:
                    best_score = val
                    best_move_local = move
                if val < beta:
                    beta = val

            if alpha >= beta:
                if not child_tainted:
                    if not move.is_capture:
                        self._add_killer(ply, move)
                    self._add_history(move, depth)
                break

        if self._time_up:
            if best_move_local is None:
                return self.evaluation.evaluate_static(pieces, self.ai_player)
            return best_score

        if not child_tainted:
            flag = TT_EXACT
            if best_score <= orig_alpha:
                flag = TT_UPPER
            elif best_score >= orig_beta:
                flag = TT_LOWER
            self._transposition[key] = [depth, best_score, flag, best_move_local]

        return best_score

    # ------------------------------------------------------------------
    # Quiescence search (captures only)
    # ------------------------------------------------------------------
    def _quiescence(self, pieces, alpha, beta, is_maximizing,
                    path=None, qs_ply=0) -> float:
        self._nodes_searched += 1
        if path is None:
            path = []

        current_player = self.ai_player if is_maximizing else self.human_player
        key = self._board_key(pieces, current_player)
        if path.count(key) >= 2:
            self._rep_counter += 1
            return 0.0

        term = self._terminal_value(pieces, current_player)
        if term is not None:
            return term

        stand_pat = self.evaluation.evaluate_static(pieces, self.ai_player)

        if is_maximizing:
            if stand_pat >= beta:
                return beta
            if stand_pat > alpha:
                alpha = stand_pat
        else:
            if stand_pat <= alpha:
                return alpha
            if stand_pat < beta:
                beta = stand_pat

        cap_moves = [m for m in self.rules.get_legal_moves(pieces, current_player)
                     if m.is_capture]
        if not cap_moves:
            return stand_pat

        if qs_ply >= 1:
            # Skip losing captures once we are already exchanging (SEE < 0).
            cap_moves = [m for m in cap_moves if self._see(pieces, m) >= 0]
            if not cap_moves:
                return stand_pat

        cap_moves = self._order_capture_moves(cap_moves, pieces)
        child_path = path + [key]

        if is_maximizing:
            best = stand_pat
            for move in cap_moves:
                if self._time_up:
                    break
                new_pieces = self.rules.apply_move(pieces, move)
                val = self._quiescence(new_pieces, alpha, beta, False,
                                       child_path, qs_ply + 1)
                if val > best:
                    best = val
                if best > alpha:
                    alpha = best
                if alpha >= beta:
                    break
            return best

        best = stand_pat
        for move in cap_moves:
            if self._time_up:
                break
            new_pieces = self.rules.apply_move(pieces, move)
            val = self._quiescence(new_pieces, alpha, beta, True,
                                   child_path, qs_ply + 1)
            if val < best:
                best = val
            if best < beta:
                beta = best
            if alpha >= beta:
                break
        return best

    # ------------------------------------------------------------------
    # Static exchange evaluation
    # ------------------------------------------------------------------
    def _least_valuable_attacker(self, occ, square, side, victim):
        """Cheapest legal attacker of `side` on `square`, or None.

        ``occ`` maps square -> piece and already reflects the pieces captured
        so far in the exchange. Legal captures honour water/trap/rat rules.
        """
        best = None
        values = self.evaluation.MATERIAL_VALUES
        sx, sy = square
        for (c, r), p in occ.items():
            if p.player != side:
                continue
            if abs(c - sx) + abs(r - sy) == 1:
                legal = self.rules._can_capture(p, (c, r), victim, square)
            elif p.piece_type == PieceType.LION:
                legal = (square in self.rules.board.get_lion_jump_positions(c, r)
                         and self.rules._try_jump_move(c, r, sx, sy, p, occ) is not None)
            elif p.piece_type == PieceType.TIGER:
                legal = (square in self.rules.board.get_tiger_jump_positions(c, r)
                         and self.rules._try_jump_move(c, r, sx, sy, p, occ) is not None)
            else:
                legal = False
            if legal:
                cand = (values[p.piece_type], (c, r), p)
                if best is None or cand[0] < best[0]:
                    best = cand
        return best

    def _see(self, pieces: Dict[Tuple[int, int], Piece], move: Move) -> int:
        """Net material (evaluation units) for the side making `move`.

        Negative values mean the exchange loses material. Quiet moves return 0.
        """
        target = pieces.get((move.to_col, move.to_row))
        if target is None:
            return 0

        values = self.evaluation.MATERIAL_VALUES
        to_sq = (move.to_col, move.to_row)
        from_sq = (move.from_col, move.from_row)

        occ = dict(pieces)
        attacker = occ.pop(from_sq)
        occ[to_sq] = attacker

        gain = [values[target.piece_type]]
        side = attacker.player.opponent()
        piece_on_sq = attacker

        for _ in range(32):  # hard cap; exchanges never get this deep
            attacker_info = self._least_valuable_attacker(occ, to_sq, side,
                                                          piece_on_sq)
            if attacker_info is None:
                break
            _, a_sq, a_piece = attacker_info
            gain.append(values[piece_on_sq.piece_type])
            occ.pop(a_sq)
            occ[to_sq] = a_piece
            piece_on_sq = a_piece
            side = side.opponent()

        # Negamax the gain list.
        for i in range(len(gain) - 1, 0, -1):
            gain[i - 1] = gain[i - 1] - max(0, gain[i])
        return gain[0]

    # ------------------------------------------------------------------
    # Move ordering
    # ------------------------------------------------------------------
    def _order_moves(self, moves: List[Move],
                     pieces: Dict[Tuple[int, int], Piece],
                     tt_move: Optional[Move] = None,
                     ply: int = 0,
                     is_maximizing: bool = True) -> List[Move]:
        """Order: TT move, captures (SEE, MVV-LVA tiebreak), killers, history,
        den pressure."""
        enemy_den_row = 1 if self.ai_player == Player.TOP else 9

        def move_score(move: Move) -> float:
            if tt_move is not None and move == tt_move:
                return 1_000_000.0

            score = 0.0

            if move.is_capture:
                target = pieces.get((move.to_col, move.to_row))
                attacker = pieces.get((move.from_col, move.from_row))
                if target:
                    score += 100_000
                    see = self._see(pieces, move)
                    score += 10 * max(-2000, min(2000, see))
                    if attacker:
                        score -= self.evaluation.MATERIAL_VALUES[attacker.piece_type]

            killers = self._killers.get(ply, [])
            if move in killers:
                score += 9000 + (len(killers) - killers.index(move)) * 100

            score += self._history.get(move, 0)

            sign = 1.0 if is_maximizing else -1.0
            row_diff = (abs(move.to_row - enemy_den_row) -
                        abs(move.from_row - enemy_den_row))
            score += sign * row_diff * 3

            if move.is_jump:
                score += 20

            return score

        return sorted(moves, key=move_score, reverse=True)

    def _order_capture_moves(self, moves: List[Move],
                             pieces: Dict[Tuple[int, int], Piece]) -> List[Move]:
        def capture_score(move: Move) -> float:
            target = pieces.get((move.to_col, move.to_row))
            attacker = pieces.get((move.from_col, move.from_row))
            if not target or not attacker:
                return 0
            see = self._see(pieces, move)
            victim = self.evaluation.MATERIAL_VALUES[target.piece_type]
            atk = self.evaluation.MATERIAL_VALUES[attacker.piece_type]
            return see * 10 + victim * 10 - atk

        return sorted(moves, key=capture_score, reverse=True)

    # ------------------------------------------------------------------
    # Killer / history heuristics
    # ------------------------------------------------------------------
    def _add_killer(self, ply: int, move: Move):
        killers = self._killers.setdefault(ply, [])
        if move in killers:
            killers.remove(move)
        killers.insert(0, move)
        if len(killers) > _MAX_KILLERS:
            self._killers[ply] = killers[:_MAX_KILLERS]

    def _add_history(self, move: Move, depth: int):
        self._history[move] = self._history.get(move, 0) + (1 << depth)
