"""
AI engine module for Jungle (Dou Shou Qi).
Implements minimax with alpha-beta pruning and iterative deepening.
"""

import time
from typing import Optional, Tuple, List, Dict
from copy import deepcopy
import sys

# Determine import style based on how the code is being run
if getattr(sys, 'frozen', False):
    # PyInstaller: modules live under their package subdirs in _internal
    from game.piece import Piece, Player
    from game.move import Move
    from game.rules import Rules
    from game.board import BOARD_WIDTH, BOARD_HEIGHT
    from ai.evaluation import Evaluation
else:
    # Development: use src package imports
    from src.game.piece import Piece, Player
    from src.game.move import Move
    from src.game.rules import Rules
    from src.game.board import BOARD_WIDTH, BOARD_HEIGHT
    from src.ai.evaluation import Evaluation


class AIEngine:
    """
    AI engine using minimax with alpha-beta pruning.
    """

    def __init__(self, ai_player: Player = Player.TOP,
                 max_depth: int = 4,
                 time_limit: float = 1.0):
        self.ai_player = ai_player
        self.human_player = Player.BOTTOM if ai_player == Player.TOP else Player.TOP
        self.max_depth = max_depth
        self.time_limit = time_limit

        self.rules = Rules()
        self.evaluation = Evaluation()

        self._nodes_searched = 0
        self._start_time = 0.0
        self._best_move: Optional[Move] = None

    def get_best_move(self, pieces: Dict[Tuple[int, int], Piece],
                      depth: Optional[int] = None) -> Optional[Move]:
        """Find the best move for the current position."""
        if depth is None:
            depth = self.max_depth

        self._start_time = time.time()
        self._nodes_searched = 0
        self._best_move = None

        legal_moves = self.rules.get_legal_moves(pieces, self.ai_player)

        if not legal_moves:
            return None

        if len(legal_moves) == 1:
            return legal_moves[0]

        ordered_moves = self._order_moves(legal_moves, pieces)

        best_score = float('-inf')
        alpha = float('-inf')
        beta = float('inf')

        for move in ordered_moves:
            if self._time_elapsed() > self.time_limit:
                break

            new_pieces = self.rules.apply_move(pieces, move)
            score = self._minimax(new_pieces, depth - 1, alpha, beta, False)

            if score > best_score:
                best_score = score
                self._best_move = move

            alpha = max(alpha, score)

        if self._best_move is None and ordered_moves:
            self._best_move = ordered_moves[0]

        return self._best_move

    def _minimax(self, pieces: Dict[Tuple[int, int], Piece],
                 depth: int, alpha: float, beta: float,
                 is_maximizing: bool) -> float:
        """Minimax algorithm with alpha-beta pruning."""
        self._nodes_searched += 1

        if depth == 0:
            return self._quiescence_search(pieces, alpha, beta, is_maximizing)

        current_player = self.ai_player if is_maximizing else self.human_player
        winner = self.rules.check_win_condition(pieces, current_player)

        if winner == self.ai_player:
            return 10000 + depth
        elif winner == self.human_player:
            return -10000 - depth
        elif winner is not None:
            return 0

        legal_moves = self.rules.get_legal_moves(
            pieces,
            self.ai_player if is_maximizing else self.human_player
        )

        if not legal_moves:
            if winner == self.ai_player:
                return 10000 + depth
            elif winner == self.human_player:
                return -10000 - depth
            return 0

        if is_maximizing:
            max_eval = float('-inf')
            for move in self._order_moves(legal_moves, pieces):
                new_pieces = self.rules.apply_move(pieces, move)
                eval_score = self._minimax(new_pieces, depth - 1, alpha, beta, False)
                max_eval = max(max_eval, eval_score)
                alpha = max(alpha, eval_score)
                if beta <= alpha:
                    break
            return max_eval
        else:
            min_eval = float('inf')
            for move in self._order_moves(legal_moves, pieces):
                new_pieces = self.rules.apply_move(pieces, move)
                eval_score = self._minimax(new_pieces, depth - 1, alpha, beta, True)
                min_eval = min(min_eval, eval_score)
                beta = min(beta, eval_score)
                if beta <= alpha:
                    break
            return min_eval

    def _quiescence_search(self, pieces: Dict[Tuple[int, int], Piece],
                           alpha: float, beta: float,
                           is_maximizing: bool) -> float:
        """Quiescence search to avoid horizon effect."""
        stand_pat = self.evaluation.evaluate_static(pieces, self.ai_player)

        if is_maximizing:
            if stand_pat >= beta:
                return beta
            alpha = max(alpha, stand_pat)
        else:
            if stand_pat <= alpha:
                return alpha
            beta = min(beta, stand_pat)

        current_player = self.ai_player if is_maximizing else self.human_player
        all_moves = self.rules.get_legal_moves(pieces, current_player)
        capture_moves = [m for m in all_moves if m.is_capture]

        if not capture_moves:
            return stand_pat

        capture_moves = self._order_capture_moves(capture_moves, pieces)

        if is_maximizing:
            best_eval = stand_pat
            for move in capture_moves:
                new_pieces = self.rules.apply_move(pieces, move)
                eval_score = self._quiescence_search(new_pieces, alpha, beta, False)
                if eval_score > best_eval:
                    best_eval = eval_score
                alpha = max(alpha, eval_score)
                if beta <= alpha:
                    break
            return best_eval
        else:
            best_eval = stand_pat
            for move in capture_moves:
                new_pieces = self.rules.apply_move(pieces, move)
                eval_score = self._quiescence_search(new_pieces, alpha, beta, True)
                if eval_score < best_eval:
                    best_eval = eval_score
                beta = min(beta, eval_score)
                if beta <= alpha:
                    break
            return best_eval

    def _order_moves(self, moves: List[Move],
                     pieces: Dict[Tuple[int, int], Piece]) -> List[Move]:
        """Order moves for better alpha-beta pruning."""
        def move_score(move: Move) -> float:
            score = 0.0

            if move.is_capture:
                target = pieces.get((move.to_col, move.to_row))
                if target:
                    score += 100 + self.evaluation.MATERIAL_VALUES[target.piece_type]

            if self.ai_player == Player.TOP:
                enemy_den_row = 1
            else:
                enemy_den_row = 9

            row_diff = abs(move.to_row - enemy_den_row) - abs(move.from_row - enemy_den_row)
            score -= row_diff * 5

            if move.is_capture:
                score += 50

            return score

        return sorted(moves, key=move_score, reverse=True)

    def _order_capture_moves(self, moves: List[Move],
                             pieces: Dict[Tuple[int, int], Piece]) -> List[Move]:
        """Order capture moves by value."""
        def capture_score(move: Move) -> float:
            target = pieces.get((move.to_col, move.to_row))
            if not target:
                return 0

            attacker = pieces.get((move.from_col, move.from_row))
            if not attacker:
                return 0

            victim_value = self.evaluation.MATERIAL_VALUES[target.piece_type]
            attacker_value = self.evaluation.MATERIAL_VALUES[attacker.piece_type]

            return victim_value - attacker_value * 0.1

        return sorted(moves, key=capture_score, reverse=True)

    def _time_elapsed(self) -> float:
        """Get time elapsed since search started."""
        return time.time() - self._start_time

    def set_difficulty(self, difficulty: str):
        """Set AI difficulty level."""
        if difficulty == 'easy':
            self.max_depth = 2
            self.time_limit = 0.5
        elif difficulty == 'medium':
            self.max_depth = 4
            self.time_limit = 1.0
        elif difficulty == 'hard':
            self.max_depth = 6
            self.time_limit = 2.0
        else:
            raise ValueError(f"Unknown difficulty: {difficulty}")

    def get_nodes_searched(self) -> int:
        """Get the number of nodes searched."""
        return self._nodes_searched

    def get_best_move_cached(self) -> Optional[Move]:
        """Get the best move from the last search."""
        return self._best_move
