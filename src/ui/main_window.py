"""
Main window module for Jungle (Dou Shou Qi) board game.

The window is split into three regions:

* **Toolbar** — title, and quick actions (new game, flip, sound, rules,
  about).
* **Board** — the interactive :class:`BoardWidget`.
* **Side panel** — turn indicator, captured pieces, move history and the
  control cards (see :class:`GamePanel`).

All styling lives in :mod:`src.ui.theme`; this file only wires behaviour.
"""

from collections import Counter

from PyQt6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                             QMessageBox,
                             QLabel, QPushButton, QFrame, QSizePolicy,
                             QApplication, QStatusBar)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QFont

from src.game.game_state import Game
from src.game.piece import Player, PieceType, create_initial_pieces
from src.game.move import Move
from src.ai.engine import AIEngine
from src.ai.evaluation import Evaluation
from src.ai.worker import AIWorker
from src.utils.config import Config
from src.ui import theme
from src.ui.board_widget import BoardWidget
from src.ui.game_panel import GamePanel
from src.ui.sounds import SoundBank


class MainWindow(QMainWindow):
    """Main application window for the Jungle board game."""

    def __init__(self):
        super().__init__()

        self.config = Config.load()
        self.game = None
        self.ai_top = None    # engine for the TOP side
        self.ai_bottom = None  # engine for the BOTTOM side (AI vs AI only)
        self._ai_worker = None
        self._ai_vs_ai = bool(getattr(self.config, 'ai_vs_ai', False))
        self._sounds = SoundBank()
        self._sounds.set_enabled(getattr(self.config, 'sound_enabled', True))
        # Remember the pre-human-move position so captures can be shown.
        self._pieces_before_move = None

        self._setup_ui()
        self._setup_menu()
        self._apply_saved_settings()
        self._start_new_game()

    # ─────────────────────────────────────────────────────────────────
    # Construction
    # ─────────────────────────────────────────────────────────────────
    def _setup_ui(self):
        """Set up the main window UI."""
        self.setWindowTitle("Jungle · 鬥獸棋")
        self.setWindowIconText("Jungle")
        self.setMinimumSize(self.config.min_window_width,
                           self.config.min_window_height)
        self.resize(self.config.window_width, self.config.window_height)

        QApplication.instance().setFont(QFont(theme.FONT_UI, 9))

        central = QWidget()
        self.setCentralWidget(central)

        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_toolbar())

        body = QHBoxLayout()
        body.setContentsMargins(14, 12, 14, 12)
        body.setSpacing(14)

        self.board_widget = BoardWidget(self.config)
        self.board_widget.setSizePolicy(QSizePolicy.Policy.Expanding,
                                        QSizePolicy.Policy.Expanding)
        self.board_widget.piece_clicked.connect(self._on_piece_clicked)
        self.board_widget.move_requested.connect(self._on_move_requested)
        body.addWidget(self.board_widget, stretch=1)

        self.game_panel = GamePanel()
        self.game_panel.setSizePolicy(QSizePolicy.Policy.Preferred,
                                      QSizePolicy.Policy.Expanding)
        self.game_panel.new_game_requested.connect(self._on_new_game_requested)
        self.game_panel.board_flip_toggled.connect(self._on_board_flip_toggled)
        self.game_panel.difficulty_changed.connect(self._on_difficulty_changed)
        self.game_panel.ai_vs_ai_toggled.connect(self._on_ai_vs_ai_toggled)
        self.game_panel.sound_toggled.connect(self._on_sound_toggled)
        body.addWidget(self.game_panel)

        outer.addLayout(body, stretch=1)

        self.setStatusBar(QStatusBar(self))
        self.statusBar().showMessage("Welcome to Jungle! Your turn.")

        self._apply_window_style()

    def _build_toolbar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("toolbar")
        bar.setStyleSheet(theme.toolbar_stylesheet())
        bar.setFixedHeight(54)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 6, 12, 6)
        layout.setSpacing(10)

        title = QLabel("Jungle · 鬥獸棋")
        title.setObjectName("appTitle")
        layout.addWidget(title)

        subtitle = QLabel("DOU SHOU QI")
        subtitle.setObjectName("appSubtitle")
        subtitle.setStyleSheet(
            f"color: {theme.CREAM_DIM}; font-size: 8pt; letter-spacing: 3px;"
            f" background: transparent; border: none;")
        layout.addWidget(subtitle)
        layout.addStretch(1)

        for text, handler, tip in (
                ("New Game", lambda: self._on_new_game_requested(
                    self.game_panel.current_human_first()), "Start a new game (Ctrl+N)"),
                ("Flip", lambda: self._on_board_flip_toggled(
                    not self.board_widget.board_flipped), "Flip the board (Ctrl+F)"),
                ("Rules", self._show_rules, "How to play"),
                ("About", self._show_about, "About this game")):
            btn = QPushButton(text)
            btn.setObjectName("toolBtn")
            btn.setToolTip(tip)
            btn.setStyleSheet(theme.tool_button_qss("toolBtn"))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(handler)
            layout.addWidget(btn)

        return bar

    def _apply_window_style(self):
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.app_stylesheet())
        self.setStyleSheet(theme.window_stylesheet())

    def _setup_menu(self):
        """Set up the menu bar."""
        menubar = self.menuBar()

        game_menu = menubar.addMenu("Game")

        new_game_action = QAction("New Game", self)
        new_game_action.setShortcut("Ctrl+N")
        new_game_action.triggered.connect(
            lambda: self._on_new_game_requested(
                self.game_panel.current_human_first()))
        game_menu.addAction(new_game_action)

        game_menu.addSeparator()

        exit_action = QAction("Exit", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        game_menu.addAction(exit_action)

        view_menu = menubar.addMenu("View")

        flip_action = QAction("Flip Board", self)
        flip_action.setShortcut("Ctrl+F")
        flip_action.triggered.connect(
            lambda: self._on_board_flip_toggled(not self.board_widget.board_flipped)
        )
        view_menu.addAction(flip_action)

        help_menu = menubar.addMenu("Help")

        rules_action = QAction("Rules", self)
        rules_action.triggered.connect(self._show_rules)
        help_menu.addAction(rules_action)

        about_action = QAction("About", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _apply_saved_settings(self):
        """Apply persisted settings to the panel and board (called once)."""
        self.game_panel.set_human_first(self.config.human_first)
        self.game_panel.set_ai_vs_ai(self._ai_vs_ai)
        self.game_panel.set_board_flipped(self.config.board_flipped)
        self.board_widget.set_board_flipped(self.config.board_flipped)
        self.game_panel.set_difficulty(self.config.default_difficulty)
        self.game_panel.set_sound_enabled(getattr(self.config, 'sound_enabled', True))

    def _difficulty(self) -> str:
        return self.game_panel.current_difficulty()

    def _make_engine(self, ai_player: Player) -> AIEngine:
        engine = AIEngine(ai_player=ai_player)
        engine.set_difficulty(self._difficulty())
        return engine

    def _start_new_game(self, human_first: bool = True):
        """Start a new game."""
        self._cancel_ai_worker()

        self.game = Game(human_first=human_first)
        self.ai_top = self._make_engine(Player.TOP)
        self.ai_bottom = self._make_engine(Player.BOTTOM) if self._ai_vs_ai else None
        self._pieces_before_move = None

        self._update_board(animate=False)
        self._refresh_captured()
        self._refresh_move_list()
        self._update_status()
        self._maybe_start_ai_turn()

    def _ai_turn_pending(self) -> bool:
        if not self.game or self.game.is_game_over:
            return False
        if self._ai_vs_ai:
            return True
        return not self.game.is_human_turn

    def _maybe_start_ai_turn(self):
        """Kick off the AI for the side to move, if an AI is to move."""
        if not self._ai_turn_pending():
            return
        side = self.game.current_player
        self.game_panel.update_turn(False, self._ai_vs_ai, side)
        self.statusBar().showMessage(
            f"AI is thinking ({'top' if side == Player.TOP else 'bottom'})...")
        QTimer.singleShot(400, self._start_ai_worker)

    def _start_ai_worker(self):
        """Launch the background search for the current side to move."""
        if not self._ai_turn_pending():
            return
        if self._ai_worker is not None:
            return  # a search is already running

        side = self.game.current_player
        engine = self.ai_top if side == Player.TOP else self.ai_bottom
        if engine is None:
            engine = self._make_engine(side)
            if side == Player.TOP:
                self.ai_top = engine
            else:
                self.ai_bottom = engine

        pieces = self.game.get_all_pieces()
        worker = AIWorker(pieces, engine, self)
        worker.move_ready.connect(self._on_ai_move_ready)
        worker.finished.connect(self._on_ai_worker_finished)
        self._ai_worker = worker
        worker.start()

    def _cancel_ai_worker(self):
        """Stop tracking the current AI worker (used on new game)."""
        worker, self._ai_worker = self._ai_worker, None
        if worker is not None:
            try:
                worker.move_ready.disconnect(self._on_ai_move_ready)
            except TypeError:
                pass
            worker.wait(3000)

    def _on_ai_worker_finished(self):
        worker = self.sender()
        if worker is self._ai_worker:
            self._ai_worker = None
        worker.deleteLater()

    # ─────────────────────────────────────────────────────────────────
    # Board / panel updates
    # ─────────────────────────────────────────────────────────────────
    def _update_board(self, animate: bool = True, move: Move = None,
                      captured=None):
        """Push the current game state to the board widget."""
        if not self.game:
            return
        pieces = self.game.get_all_pieces()

        if animate and move is not None:
            self.board_widget.animate_move(move.from_col, move.from_row,
                                           move.to_col, move.to_row,
                                           pieces, captured=captured)
        else:
            self.board_widget.set_pieces(pieces)

        last_move = self.game.get_last_move()
        if last_move:
            self.board_widget.set_last_move(last_move)

    def _refresh_captured(self):
        """Recompute captured pieces and the material balance."""
        if not self.game:
            return
        initial_pieces = list(create_initial_pieces().values())
        initial_top = Counter(p.piece_type for p in initial_pieces if p.player == Player.TOP)
        initial_bottom = Counter(p.piece_type
                                 for p in initial_pieces if p.player == Player.BOTTOM)
        pieces_now = list(self.game.get_all_pieces().values())
        current = Counter(p.piece_type for p in pieces_now if p.player == Player.TOP)
        current_bottom = Counter(p.piece_type
                                 for p in pieces_now if p.player == Player.BOTTOM)

        captured_by_bottom = initial_top - current   # pieces TOP lost
        captured_by_top = initial_bottom - current_bottom  # pieces BOTTOM lost

        values = Evaluation.MATERIAL_VALUES
        bot_score = sum(values[t] * n for t, n in captured_by_bottom.items())
        top_score = sum(values[t] * n for t, n in captured_by_top.items())
        self.game_panel.update_captured(captured_by_bottom, captured_by_top,
                                       bot_score - top_score)

    def _refresh_move_list(self):
        if not self.game:
            return
        self.game_panel.update_move_list(self.game.get_move_history())

    def _apply_move_effects(self, move: Move, captured):
        """Shared post-move bookkeeping: board, trays, list, sounds."""
        self._update_board(animate=True, move=move, captured=captured)
        self._refresh_captured()
        self._refresh_move_list()
        if captured is not None:
            self._sounds.play('capture')
        else:
            self._sounds.play('move')

    def _captured_on_move(self, move: Move):
        """Return the piece that sat on the destination before the move."""
        if self._pieces_before_move is None:
            return None
        return self._pieces_before_move.get((move.to_col, move.to_row))

    def _update_status(self):
        """Update the game status display."""
        if not self.game:
            return

        ai_turn = self._ai_turn_pending()
        self.game_panel.update_turn(not ai_turn, self._ai_vs_ai,
                                    self.game.current_player)

        move_count = len(self.game.get_move_history())
        self.game_panel.update_move_count(move_count)

        if self.game.is_game_over:
            self._handle_game_over()
        elif ai_turn:
            side = "Top" if self.game.current_player == Player.TOP else "Bottom"
            self.statusBar().showMessage(f"AI ({side}) is thinking...")
        else:
            self.statusBar().showMessage("Your turn - select a piece to move")

    def _draw_reason_label(self) -> str:
        reason = getattr(self.game, "draw_reason", None)
        if reason == "repetition":
            return "threefold repetition"
        if reason == "ply_limit":
            return "move limit reached"
        return "draw"

    def _draw_message(self) -> str:
        return f"The game ended in a draw ({self._draw_reason_label()})."

    def _handle_game_over(self):
        """Handle game over state."""
        winner_player = self.game.winner

        if self._ai_vs_ai:
            if winner_player == Player.TOP:
                winner, message = "Top AI wins", "The top AI wins this game."
            elif winner_player == Player.BOTTOM:
                winner, message = "Bottom AI wins", "The bottom AI wins this game."
            else:
                winner, message = "Draw", self._draw_message()
        else:
            if self.game.is_human_winner():
                winner, message = "You win!", "Congratulations! You defeated the AI!"
            elif self.game.is_ai_winner():
                winner, message = "AI wins", "The AI has won this game. Try again!"
            else:
                winner, message = "Draw", self._draw_message()

        if winner_player is None:
            self._sounds.play('draw')
        else:
            self._sounds.play('win')

        self.game_panel.show_game_over(winner, message)
        if winner_player is None and self.game.draw_reason:
            self.statusBar().showMessage(
                f"Game Over - Draw ({self._draw_reason_label()})")
        else:
            self.statusBar().showMessage(f"Game Over - {winner}")

    def _on_piece_clicked(self, col: int, row: int):
        """Handle piece selection."""
        if not self.game or self.game.is_game_over:
            return

        if self._ai_turn_pending():
            if self._ai_vs_ai:
                self.statusBar().showMessage("AI vs AI is playing...")
            else:
                self.statusBar().showMessage("Wait for AI's turn...")
            return

        piece = self.game.get_piece_at(col, row)
        if not piece:
            self.board_widget.clear_selection()
            self.board_widget.set_legal_moves([])
            return

        if piece.player != self.game.human_player:
            self.statusBar().showMessage("Select your own pieces (bottom player)")
            self._sounds.play('invalid')
            return

        self.board_widget.set_selected(col, row)
        moves = self.game.get_valid_moves_for_piece(col, row)
        self.board_widget.set_legal_moves(moves)
        self._sounds.play('select')

        if moves:
            self.statusBar().showMessage(f"Selected ({col}, {row}). Click a gold dot to move.")
        else:
            self.statusBar().showMessage("No legal moves for this piece.")

    def _on_move_requested(self, from_col: int, from_row: int,
                           to_col: int, to_row: int):
        """Handle move request from board widget."""
        if not self.game or self.game.is_game_over:
            return

        move = Move(from_col, from_row, to_col, to_row)

        if self._ai_turn_pending():
            return  # AI's turn — board input is disabled

        self._pieces_before_move = self.game.get_all_pieces()
        if self.game.make_move(move):
            captured = self._captured_on_move(move)
            self._apply_move_effects(move, captured)
            self._update_status()
            self._maybe_start_ai_turn()
        else:
            self._pieces_before_move = None
            self._sounds.play('invalid')
            self.statusBar().showMessage("Invalid move!")

    def _on_ai_move_ready(self, move):
        """Handle a move delivered by the AI worker thread."""
        if not self.game or self.game.is_game_over:
            return

        if move is None:
            # The side to move has no legal move: the side to move loses.
            # The normal game-over check only runs inside make_move(), so
            # force it here.
            self.game.force_no_moves_loss()
            self._update_board(animate=False)
            self._refresh_captured()
            self._refresh_move_list()
            self._update_status()
            return

        self._pieces_before_move = self.game.get_all_pieces()
        if self.game.make_move(move):
            captured = self._captured_on_move(move)
            self._apply_move_effects(move, captured)
            self._update_status()
            if not self.game.is_game_over:
                self.statusBar().showMessage(f"AI moved {move}.")
            self._maybe_start_ai_turn()
        else:
            self._pieces_before_move = None
            self.statusBar().showMessage("AI produced an illegal move; game halted.")

    def _on_new_game_requested(self, human_first: bool = True):
        """Handle new game request."""
        self.config.human_first = human_first
        self.config.ai_vs_ai = self._ai_vs_ai
        self.config.default_difficulty = self._difficulty()
        self._start_new_game(human_first=human_first)

    def _on_board_flip_toggled(self, flipped: bool):
        """Handle board flip toggle (view only — game state is untouched)."""
        self.board_widget.set_board_flipped(flipped)
        self.game_panel.set_board_flipped(flipped)
        self.config.board_flipped = flipped

    def _on_ai_vs_ai_toggled(self, enabled: bool):
        """Toggle AI-vs-AI mode and start a fresh game with it applied."""
        self._ai_vs_ai = enabled
        self.config.ai_vs_ai = enabled
        self._start_new_game(human_first=self.game_panel.current_human_first())

    def _on_sound_toggled(self, enabled: bool):
        self._sounds.set_enabled(enabled)
        self.config.sound_enabled = bool(enabled)
        if enabled:
            self._sounds.play('select')

    def _on_difficulty_changed(self, difficulty: str):
        """Handle difficulty change."""
        for engine in (self.ai_top, self.ai_bottom):
            if engine is not None:
                engine.set_difficulty(difficulty)
        self.config.default_difficulty = difficulty

    def _show_rules(self):
        """Show game rules dialog."""
        rules_text = """
<h2 style='color:#d4af37'>Jungle (Dou Shou Qi) Rules</h2>

<h3 style='color:#f3e9d2'>Objective</h3>
<p>Reach the enemy's den OR capture all enemy pieces.</p>

<h3 style='color:#f3e9d2'>Piece Rankings (highest to lowest)</h3>
<ol>
<li>Elephant (象) - Rank 8</li>
<li>Lion (獅) - Rank 7</li>
<li>Tiger (虎) - Rank 6</li>
<li>Leopard (豹) - Rank 5</li>
<li>Wolf (狼) - Rank 4</li>
<li>Dog (狗) - Rank 3</li>
<li>Cat (貓) - Rank 2</li>
<li>Rat (鼠) - Rank 1</li>
</ol>

<h3 style='color:#f3e9d2'>Movement</h3>
<ul>
<li>All pieces move 1 square orthogonally (up/down/left/right)</li>
<li>Lion and Tiger can jump across rivers</li>
<li>Only Rat can enter water</li>
</ul>

<h3 style='color:#f3e9d2'>Capture Rules</h3>
<ul>
<li>Higher rank captures lower rank</li>
<li>Equal rank: the attacker wins (no mutual capture)</li>
<li>Rat (rank 1) can capture Elephant (rank 8), but not from the water</li>
<li>A rat in the water can only be captured by another rat in the water</li>
<li>A piece standing on one of the opponent's traps has effective rank 0 — any piece can capture it</li>
</ul>

<h3 style='color:#f3e9d2'>Special Rules</h3>
<ul>
<li><b>Lion:</b> Jumps over a river horizontally or vertically; lands on the first square past the river</li>
<li><b>Tiger:</b> Jumps over a river vertically only</li>
<li><b>Jumps:</b> A rat on any river square blocks the jump</li>
<li><b>Den:</b> Cannot enter your own den; first piece into the enemy den wins</li>
<li><b>Traps:</b> A piece standing on one of the opponent's traps loses all rank</li>
<li><b>Stalemate:</b> A player with no legal move loses</li>
<li><b>Draws:</b> A position repeated three times is a draw; a game reaching 200 half-moves is a draw</li>
</ul>
"""
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("Game Rules")
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(rules_text)
        msg_box.setStyleSheet(theme.dialog_stylesheet())
        msg_box.exec()

    def _show_about(self):
        """Show about dialog."""
        about_text = """
<h2 style='color:#d4af37'>Jungle (Dou Shou Qi)</h2>
<p>Version 1.0.0</p>
<p>A classic Chinese board game also known as Dou Shou Qi.</p>

<h3 style='color:#f3e9d2'>Credits</h3>
<ul>
<li><b>Model:</b> seekr-inkling-2-small</li>
<li><b>Code Agent:</b> Claude Code</li>
<li><b>Framework:</b> PyQt6</li>
</ul>

<p>© 2024 Seekr</p>
"""
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("About Jungle")
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(about_text)
        msg_box.setStyleSheet(theme.dialog_stylesheet())
        msg_box.exec()

    def closeEvent(self, event):
        """Handle window close: persist settings, stop AI cleanly."""
        self._cancel_ai_worker()
        self.config.window_width = self.width()
        self.config.window_height = self.height()
        self.config.board_flipped = self.board_widget.board_flipped
        self.config.human_first = self.game_panel.current_human_first()
        self.config.ai_vs_ai = self._ai_vs_ai
        self.config.default_difficulty = self._difficulty()
        self.config.sound_enabled = self._sounds.is_enabled()
        self.config.save()
        event.accept()
