"""
AI engine module for Jungle (Dou Shou Qi).
Implements minimax with alpha-beta pruning, iterative deepening, a
transposition table, killer-move / history move ordering and a
quiescence search.

The biggest practical strength fix: reaching the enemy den or eliminating
all enemy pieces is recognised *immediately* inside the search (via
check_win_condition on every node), rather than only lazily on the
opponent's next turn.
"""

import time
from typing import Optional, Tuple, List, Dict
import sys

# Determine import style based on how the code is being run
if getattr(sys, 'frozen', False):
    from game.piece import Piece, PieceType, Player
    from game.move import Move
    from game.rules import Rules
    from game.board import BOARD_WIDTH, BOARD_HEIGHT, BOARD_COLS, BOARD_ROWS
    from ai.evaluation import Evaluation
else:
    from src.game.piece import Piece, PieceType, Player
    from src.game.move import Move
    from src.game.rules import Rules
    from src.game.board import BOARD_WIDTH, BOARD_HEIGHT, BOARD_COLS, BOARD_ROWS
    from src.ai.evaluation import Evaluation

TT_EXACT = 0
TT_LOWER = 1
TT_UPPER = 2
_MAX_KILLERS = 2


class AIEngine:
    """
    AI engine: minimax + alpha-beta + iterative deepening + transposition
    table + killer/history ordering + quiescence search.
    """

    def __init__(self, ai_player: Player = Player.TOP,
                 max_depth: int = 4,
                 time_limit: float = 1.0):
        self.ai_player = ai_player
        self.human_player = (Player.BOTTOM if ai_player == Player.TOP
                             else Player.TOP)
        self.max_depth = max_depth
        self.time_limit = time_limit

        self.rules = Rules()
        self.evaluation = Evaluation()

        self._nodes_searched = 0
        self._start_time = 0.0
        self._best_move: Optional[Move] = None
        self._time_up = False

        # transposition table: key -> [depth, value, flag, best_move]
        self._transposition: Dict[int, list] = {}
        # killer moves: ply -> [move, move]
        self._killers: Dict[int, List[Move]] = {}
        # history heuristic: move -> score
        self._history: Dict[Move, int] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def get_best_move(self, pieces: Dict[Tuple[int, int], Piece],
                      depth: Optional[int] = None) -> Optional[Move]:
        """Find the best move using iterative deepening. Returns the best
        move found so far, even if the time budget is exhausted mid-search."""
        if depth is None:
            depth = self.max_depth

        self._start_time = time.time()
        self._nodes_searched = 0
        self._best_move = None
        self._time_up = False
        self._transposition.clear()
        self._killers.clear()
        self._history.clear()

        legal_moves = self.rules.get_legal_moves(pieces, self.ai_player)
        if not legal_moves:
            return None
        if len(legal_moves) == 1:
            return legal_moves[0]

        # Iterative deepening: depth 1, 2, ... depth.
        # The best move from each completed depth seeds the next and is the
        # fallback if we run out of time.
        for cur_depth in range(1, depth + 1):
            if self._time_up:
                break
            self._search_root(pieces, cur_depth, float('-inf'), float('inf'))

        return self._best_move

    def get_nodes_searched(self) -> int:
        return self._nodes_searched

    # ------------------------------------------------------------------
    # Capture-exchange rejection (anti-fork filter)
    # ------------------------------------------------------------------
    def _capture_loses_material(self, pieces, move: Move) -> bool:
        """Static Exchange Evaluation reject: if executing `move` (a capture by
        our side) leaves our captured piece on the enemy's turn able to be
        taken for free by a recapture that nets the opponent material, return
        True so the search skips this move.

        Conservative heuristic checked one ply deep at the destination:
        - simulate the capture (our piece lands on the victim's square),
        - if there is exactly an enemy recapture that wins material, reject.
        This is intentionally shallow to keep it cheap inside the search."""
        if not move.is_capture:
            return False

        from_pos = (move.from_col, move.from_row)
        to_pos = (move.to_col, move.to_row)
        capturer = pieces.get(from_pos)
        if capturer is None:
            return False
        victim = pieces.get(to_pos)
        if victim is None:
            return False

        # simulate the capture
        sim = dict(pieces)
        del sim[from_pos]
        del sim[to_pos]
        sim[to_pos] = capturer

        # find enemy recaptors on the destination square
        enemy = self.human_player if capturer.player == self.ai_player \
            else self.ai_player
        board = self.rules.board

        # determine effective rank of the capturer on the destination square
        # (traps make rank 0; den is land with normal ranks for the entrant)
        dest_is_trap = board.is_trap(move.to_col, move.to_row)

        capturer_rank = capturer.piece_type.value
        if dest_is_trap:
            capturer_rank = 0  # trapped pieces are effectively rank 0

        # gather recaptors
        recaptors = []
        for dc, dr in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            src = (move.to_col + dc, move.to_row + dr)
            rp = sim.get(src)
            if rp is None or rp.player != enemy:
                continue
            # rat can recapture rat in water only; for land squares ordinary
            water_dest = board.is_water(move.to_col, move.to_row)
            if water_dest:
                if rp.piece_type != PieceType.RAT or capturer.piece_type != PieceType.RAT:
                    continue
            recaptors.append(rp)

        if not recaptors:
            return False

        # if ANY recaptor has strictly higher effective rank than the capturer,
        # the capturer dies for free -> reject this capture.
        # Handle rat-vs-elephant specials:
        for rp in recaptors:
            rp_rank = rp.piece_type.value
            if (rp.piece_type == PieceType.RAT and
                    capturer.piece_type == PieceType.ELEPHANT):
                return True  # rat kills elephant
            if (rp.piece_type == PieceType.ELEPHANT and
                    capturer.piece_type == PieceType.RAT):
                continue  # elephant can't take rat
            if rp_rank > capturer_rank or \
                    (rp_rank >= capturer_rank and dest_is_trap):
                # recaptor outranks or equal-rank-on-trap beats a trapped
                # (rank-0) capturer. Reject only if it nets material.
                if self.evaluation.MATERL_VALUE(rp) >= \
                        self.evaluation.MATERL_VALUE(capturer):
                    return True
        return False

    def get_best_move_cached(self) -> Optional[Move]:
        return self._best_move

    def set_difficulty(self, difficulty: str):
        if difficulty == 'easy':
            self.max_depth = 2
            self.time_limit = 0.5
        elif difficulty == 'medium':
            self.max_depth = 4
            self.time_limit = 1.0
        elif difficulty == 'hard':
            self.max_depth = 6
            self.time_limit = 2.5
        else:
            raise ValueError(f"Unknown difficulty: {difficulty}")

    # ------------------------------------------------------------------
    # Timing / terminal detection
    # ------------------------------------------------------------------
    def _check_time(self) -> bool:
        if self._time_elapsed() > self.time_limit:
            self._time_up = True
            return True
        return False

    def _time_elapsed(self) -> float:
        return time.time() - self._start_time

    def _terminal_value(self, pieces, current_player) -> Optional[float]:
        """Return a terminal score for the current player, or None if not
        terminal. Immediate wins/losses are detected here on every node."""
        winner = self.rules.check_win_condition(pieces, current_player)
        if winner is None:
            return None
        if winner == self.ai_player:
            return 100000.0
        if winner == self.human_player:
            return -100000.0
        return 0.0  # draw

    # ------------------------------------------------------------------
    # Transposition-table helpers
    # ------------------------------------------------------------------
    def _board_key(self, pieces: Dict[Tuple[int, int], Piece]) -> int:
        """Compact hash of the board state."""
        h = 0
        for (col, row), piece in pieces.items():
            tp = piece.piece_type.value
            player = 2 if piece.player == Player.TOP else 3
            h ^= (hash((col, row, tp, player)) & 0x7FFFFFFF)
            h = (h * 1000003) & 0x7FFFFFFF
        return h

    def _probe_tt(self, key, depth):
        """Return (value, tt_move) or None."""
        entry = self._transposition.get(key)
        if not entry:
            return None
        d, val, flag, mv = entry
        if d < depth:
            return None
        return val, flag, mv

    # ------------------------------------------------------------------
    # Root search (commits best move per depth)
    # ------------------------------------------------------------------
    def _search_root(self, pieces, depth, alpha, beta) -> float:
        """Search the root and commit the best move found at this depth."""
        legal_moves = self.rules.get_legal_moves(pieces, self.ai_player)
        if not legal_moves:
            return 0.0

        # seed ordering with the previous best move
        ordered = self._order_moves(legal_moves, pieces,
                                    tt_move=self._best_move, ply=0,
                                    is_maximizing=True)

        best_score = float('-inf')
        best_move = None

        for move in ordered:
            if self._time_up:
                break
            new_pieces = self.rules.apply_move(pieces, move)
            val = self._alpha_beta(new_pieces, depth - 1, alpha, beta, False,
                                   ply=1)

            if val > best_score:
                best_score = val
                best_move = move
            if val > alpha:
                alpha = val

        # commit this depth's best as the overall best
        if best_move is not None:
            self._best_move = best_move
        elif ordered and self._best_move is None:
            self._best_move = ordered[0]

        return best_score

    # ------------------------------------------------------------------
    # Alpha-beta recursion
    # ------------------------------------------------------------------
    def _alpha_beta(self, pieces, depth, alpha, beta, is_maximizing,
                    ply=0) -> float:
        self._nodes_searched += 1

        if self._time_up:
            return 0.0

        current_player = (self.ai_player if is_maximizing
                          else self.human_player)

        # immediate terminal check on every node — KEY fix
        term = self._terminal_value(pieces, current_player)
        if term is not None:
            if term > 0:
                return term - ply
            if term < 0:
                return term + ply
            return term

        if depth <= 0:
            return self._quiescence(pieces, alpha, beta, is_maximizing)

        if self._check_time():
            # time out — fall back to static eval so the caller doesn't get 0
            return self.evaluation.evaluate_static(pieces, self.ai_player)

        # transposition-table probe
        key = self._board_key(pieces)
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
            # no moves and not terminal-picked-up -> treat as draw
            return 0.0

        ordered = self._order_moves(legal_moves, pieces, tt_move, ply,
                                    is_maximizing)

        best_score = float('-inf') if is_maximizing else float('inf')
        best_move_local = None
        orig_alpha, orig_beta = alpha, beta

        for move in ordered:
            if self._time_up:
                break
            # --- SEE-style capture reject (stop walking into recapture forks)
            # If this is a capture and our capturing piece would be capturable
            # for free on the destination square (i.e. the opponent can kill it
            # back with a defender, netting material), skip it. This prevents
            # the AI from capturing only to be recaptured by a second enemy
            # piece (a fork / deflection blunder).
            if move.is_capture and self._capture_loses_material(pieces, move):
                continue
            new_pieces = self.rules.apply_move(pieces, move)
            val = self._alpha_beta(new_pieces, depth - 1, alpha, beta,
                                   not is_maximizing, ply + 1)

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
                # cutoff — record killers / history
                if not move.is_capture:
                    self._add_killer(ply, move)
                self._add_history(move, depth)
                break

        # store in TT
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
    def _quiescence(self, pieces, alpha, beta, is_maximizing) -> float:
        self._nodes_searched += 1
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

        current_player = (self.ai_player if is_maximizing
                          else self.human_player)
        all_moves = self.rules.get_legal_moves(pieces, current_player)
        cap_moves = [m for m in all_moves if m.is_capture]
        if not cap_moves:
            return stand_pat
        cap_moves = self._order_capture_moves(cap_moves, pieces)

        if is_maximizing:
            best = stand_pat
            for move in cap_moves:
                new_pieces = self.rules.apply_move(pieces, move)
                val = self._quiescence(new_pieces, alpha, beta, False)
                if val > best:
                    best = val
                if best > alpha:
                    alpha = best
                if alpha >= beta:
                    break
            return best
        else:
            best = stand_pat
            for move in cap_moves:
                new_pieces = self.rules.apply_move(pieces, move)
                val = self._quiescence(new_pieces, alpha, beta, True)
                if val < best:
                    best = val
                if best < beta:
                    beta = best
                if alpha >= beta:
                    break
            return best

    # ------------------------------------------------------------------
    # Move ordering
    # ------------------------------------------------------------------
    def _order_moves(self, moves: List[Move],
                     pieces: Dict[Tuple[int, int], Piece],
                     tt_move: Optional[Move] = None,
                     ply: int = 0,
                     is_maximizing: bool = True) -> List[Move]:
        """Order: TT best, captures (MVV-LVA), killers, history, heuristics."""
        enemy_den_row = 1 if self.ai_player == Player.TOP else 9

        def move_score(move: Move) -> float:
            if tt_move is not None and move == tt_move:
                return 1_000_000 + 1000

            score = 0.0

            # captures: MVV-LVA
            if move.is_capture:
                target = pieces.get((move.to_col, move.to_row))
                attacker = pieces.get((move.from_col, move.from_row))
                if target:
                    victim_val = self.evaluation.MATERIAL_VALUES[target.piece_type]
                    score += 100000 + victim_val
                    if attacker:
                        atk_val = self.evaluation.MATERIAL_VALUES[attacker.piece_type]
                        score -= atk_val * 0.3

            # killers
            killers = self._killers.get(ply, [])
            if move in killers:
                score += 90000 + (len(killers) - killers.index(move)) * 1000

            # history
            if move in self._history:
                score += self._history[move]

            # progress toward the enemy den
            sign = 1.0 if is_maximizing else -1.0
            row_diff = (abs(move.to_row - enemy_den_row) -
                        abs(move.from_row - enemy_den_row))
            score += sign * row_diff * 3

            # jumps are generally good (escape / reposition)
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
            victim = self.evaluation.MATERIAL_VALUES[target.piece_type]
            atk = self.evaluation.MATERIAL_VALUES[attacker.piece_type]
            return victim - atk * 0.3

        return sorted(moves, key=capture_score, reverse=True)

    # ------------------------------------------------------------------
    # Killer / history helpers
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
