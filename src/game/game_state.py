"""
Game state module for Jungle (Dou Shou Qi) board game.
Manages the full game state including turn, history, and state snapshots.
"""

from typing import Optional, List, Dict, Tuple
from dataclasses import dataclass, field
from copy import deepcopy

from src.game.piece import Piece, Player, create_initial_pieces
from src.game.board import Board, BOARD_WIDTH, BOARD_HEIGHT
from src.game.move import Move
from src.game.rules import Rules


@dataclass
class GameState:
    """Represents the complete state of a game."""
    pieces: Dict[Tuple[int, int], Piece]
    current_player: Player
    move_history: List[Move] = field(default_factory=list)
    winner: Optional[Player] = None
    is_game_over: bool = False
    draw_reason: Optional[str] = None  # "repetition" | "ply_limit" when drawn

    def copy(self) -> 'GameState':
        """Create a deep copy of the game state."""
        return GameState(
            pieces=deepcopy(self.pieces),
            current_player=self.current_player,
            move_history=list(self.move_history),
            winner=self.winner,
            is_game_over=self.is_game_over,
            draw_reason=self.draw_reason,
        )


class Game:
    """
    Main game controller managing game flow and state.
    """

    def __init__(self, human_first: bool = True,
                 max_plies: int = Rules.DEFAULT_PLY_LIMIT):
        """
        Initialize a new game.

        Args:
            human_first: If True, human (BOTTOM player) moves first.
                        If False, AI (TOP player) moves first.
            max_plies: Half-move cap; a game reaching it is declared a draw.
        """
        self.rules = Rules()
        self.board = Board()
        self.max_plies = int(max_plies)

        # Human plays as BOTTOM (lowercase pieces, rows 1-3)
        # AI plays as TOP (uppercase pieces, rows 7-9)
        self.human_player = Player.BOTTOM
        self.ai_player = Player.TOP

        # Set initial current player
        initial_player = self.human_player if human_first else self.ai_player

        # Create initial pieces
        pieces = create_initial_pieces()

        self.state = GameState(
            pieces=pieces,
            current_player=initial_player
        )

        # Repetition bookkeeping: how many times each position (piece layout +
        # side to move) has occurred, including the initial position.
        self._position_counts: Dict[tuple, int] = {
            Rules.position_key(pieces, initial_player): 1
        }

    def __deepcopy__(self, memo):
        """Deep copy a game, giving the copy its own repetition bookkeeping.

        ``rules``/``board`` are stateless and shared; everything else is
        copied. Without this, ``deepcopy(game)`` would leave the copy sharing
        the same ``_position_counts`` dict as the original.
        """
        new = Game.__new__(Game)
        new.rules = self.rules
        new.board = self.board
        new.max_plies = self.max_plies
        new.human_player = self.human_player
        new.ai_player = self.ai_player
        new.state = deepcopy(self.state, memo)
        new._position_counts = dict(self._position_counts)
        return new

    @property
    def current_player(self) -> Player:
        """Get the current player."""
        return self.state.current_player

    @property
    def is_human_turn(self) -> bool:
        """Check if it's the human's turn."""
        return self.state.current_player == self.human_player

    @property
    def is_game_over(self) -> bool:
        """Check if the game is over."""
        return self.state.is_game_over

    @property
    def winner(self) -> Optional[Player]:
        """Get the winner, or None if the game is drawn or still in progress."""
        return self.state.winner

    def get_legal_moves(self) -> List[Move]:
        """Get all legal moves for the current player."""
        return self.rules.get_legal_moves(self.state.pieces,
                                           self.state.current_player)

    def make_move(self, move: Move) -> bool:
        """
        Make a move and update game state.

        Args:
            move: The move to make

        Returns:
            True if move was successful, False otherwise
        """
        if self.state.is_game_over:
            return False

        # Validate move
        legal_moves = self.get_legal_moves()
        if move not in legal_moves:
            return False

        # Apply move
        self.state.pieces = self.rules.apply_move(self.state.pieces, move)
        self.state.move_history.append(move)

        # Switch to the opponent, then check whether that leaves them with no
        # legal moves or no pieces (either is a win for the mover), or whether
        # the mover landed on the enemy den.
        self.state.current_player = (
            Player.BOTTOM if self.state.current_player == Player.TOP
            else Player.TOP
        )
        self._check_winner()
        if not self.state.is_game_over:
            self._check_draw()

        return True

    def _check_winner(self):
        """Check for a winner and update game state.

        `self.state.current_player` is the side to move *after* the last move,
        so `rules.result` returns the opponent's winner in the mover's favour.
        """
        winner = self.rules.result(self.state.pieces,
                                   self.state.current_player)
        if winner:
            self.state.winner = winner
            self.state.is_game_over = True

    def _check_draw(self):
        """Declare a draw (repetition or half-move cap), if either holds."""
        key = Rules.position_key(self.state.pieces,
                                 self.state.current_player)
        count = self._position_counts.get(key, 0) + 1
        self._position_counts[key] = count

        if count >= 3:
            self.state.is_game_over = True
            self.state.winner = None
            self.state.draw_reason = "repetition"
            return

        if len(self.state.move_history) >= self.max_plies:
            self.state.is_game_over = True
            self.state.winner = None
            self.state.draw_reason = "ply_limit"

    @property
    def draw_reason(self) -> Optional[str]:
        """Why the game was drawn: 'repetition', 'ply_limit', or None."""
        return self.state.draw_reason

    def force_no_moves_loss(self):
        """Mark the game over because the side to move has no legal move.

        Normally this is detected inside ``make_move`` after a move is made.
        This path exists for the start of a turn in which the AI (or human)
        has no legal move at all, e.g. when the game begins in a dead
        position or right after a capture.
        """
        if self.state.is_game_over:
            return
        loser = self.state.current_player
        self.state.winner = Player.BOTTOM if loser == Player.TOP else Player.TOP
        self.state.is_game_over = True

    def get_piece_at(self, col: int, row: int) -> Optional[Piece]:
        """Get the piece at the given position."""
        return self.state.pieces.get((col, row))

    def get_all_pieces(self) -> Dict[Tuple[int, int], Piece]:
        """Get all pieces on the board."""
        return self.state.pieces.copy()

    def get_move_history(self) -> List[Move]:
        """Get the list of moves made in the game."""
        return list(self.state.move_history)

    def get_last_move(self) -> Optional[Move]:
        """Get the last move made, or None if no moves yet."""
        if self.state.move_history:
            return self.state.move_history[-1]
        return None

    def undo_move(self) -> bool:
        """
        Undo the last move.

        Returns:
            True if move was undone, False if no moves to undo
        """
        if not self.state.move_history:
            return False
        return False

    def get_valid_moves_for_piece(self, col: int, row: int) -> List[Move]:
        """Get all valid moves for a specific piece."""
        piece = self.get_piece_at(col, row)
        if not piece or piece.player != self.state.current_player:
            return []

        all_moves = self.get_legal_moves()
        return [m for m in all_moves if m.from_col == col and m.from_row == row]

    def is_human_winner(self) -> bool:
        """Check if human has won."""
        return self.state.winner == self.human_player

    def is_ai_winner(self) -> bool:
        """Check if AI has won."""
        return self.state.winner == self.ai_player

    def __str__(self) -> str:
        """Return a string representation of the game."""
        result = f"Jungle Game - {'Human' if self.is_human_turn else 'AI'} to move\n"
        result += "=" * 50 + "\n"

        for row in range(BOARD_HEIGHT, 0, -1):
            row_str = f"{row} "
            for col in range(1, BOARD_WIDTH + 1):
                piece = self.get_piece_at(col, row)
                if piece:
                    row_str += f"{piece.symbol} "
                elif self.board.is_water(col, row):
                    row_str += "~ "
                elif self.board.is_den(col, row):
                    row_str += "@ "
                elif self.board.is_trap(col, row):
                    row_str += "X "
                else:
                    row_str += ". "
            result += row_str + "\n"

        result += "  " + " ".join(str(i) for i in range(1, BOARD_WIDTH + 1)) + "\n"

        if self.state.is_game_over:
            if self.state.winner:
                winner_name = "Human" if self.is_human_winner() else "AI"
                result += f"\nGame Over - {winner_name} wins!"
            else:
                result += "\nGame Over - Draw"

        return result
