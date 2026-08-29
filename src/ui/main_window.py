"""
Main window module for Jungle (Dou Shou Qi) board game.
The main application window integrating all UI components.
"""

from PyQt6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                             QMenuBar, QMenu, QMessageBox, QLabel, QSizePolicy,
                             QApplication)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QFont, QIcon
import sys

# Determine import style based on how the code is being run
if getattr(sys, 'frozen', False):
    # PyInstaller: modules are inside the frozen package
    from game.game_state import Game
    from game.piece import Player
    from game.move import Move
    from ai.engine import AIEngine
    from utils.config import Config
    from .board_widget import BoardWidget
    from .game_panel import GamePanel
else:
    # Development: use src package imports
    from src.game.game_state import Game
    from src.game.piece import Player
    from src.game.move import Move
    from src.ai.engine import AIEngine
    from src.utils.config import Config
    from src.ui.board_widget import BoardWidget
    from src.ui.game_panel import GamePanel


class MainWindow(QMainWindow):
    """
    Main application window for Jungle board game.
    """

    def __init__(self):
        super().__init__()

        self.config = Config()
        self.game = None
        self.ai = None

        self._setup_ui()
        self._setup_menu()
        self._start_new_game()

    def _setup_ui(self):
        """Set up the main window UI."""
        self.setWindowTitle("Jungle (Dou Shou Qi)")
        self.setWindowIconText("Jungle")
        self.setMinimumSize(self.config.min_window_width,
                           self.config.min_window_height)
        self.resize(self.config.window_width, self.config.window_height)

        # Apply a clean font globally
        QApplication.instance().setFont(QFont("Segoe UI", 9))

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)

        # Board takes the expanding space
        self.board_widget = BoardWidget(self.config)
        self.board_widget.setSizePolicy(QSizePolicy.Policy.Expanding,
                                        QSizePolicy.Policy.Expanding)
        self.board_widget.piece_clicked.connect(self._on_piece_clicked)
        self.board_widget.move_requested.connect(self._on_move_requested)
        main_layout.addWidget(self.board_widget, stretch=1)

        # Game panel on the right
        self.game_panel = GamePanel()
        self.game_panel.setSizePolicy(QSizePolicy.Policy.Preferred,
                                      QSizePolicy.Policy.Minimum)
        self.game_panel.new_game_requested.connect(self._on_new_game_requested)
        self.game_panel.board_flip_toggled.connect(self._on_board_flip_toggled)
        self.game_panel.difficulty_changed.connect(self._on_difficulty_changed)
        main_layout.addWidget(self.game_panel)

        self.statusBar().showMessage("Welcome to Jungle! Your turn.")
        self._apply_window_style()

    def _apply_window_style(self):
        """Apply visual styling to the main window chrome."""
        self.setStyleSheet("""
            QMainWindow {
                background: #1e293b;
            }
            QMenuBar {
                background: #0f172a;
                color: #cbd5e1;
                border-bottom: 1px solid #334155;
                padding: 2px 8px;
            }
            QMenuBar::item:selected {
                background: #334155;
            }
            QMenuBar::item:pressed {
                background: #475569;
            }
            QMenu {
                background: #1e293b;
                color: #cbd5e1;
                border: 1px solid #334155;
                padding: 4px;
            }
            QMenu::item:selected {
                background: #334155;
            }
            QStatusBar {
                background: #0f172a;
                color: #94a3b8;
                border-top: 1px solid #334155;
                padding: 4px 8px;
            }
        """)

    def _setup_menu(self):
        """Set up the menu bar."""
        menubar = self.menuBar()

        game_menu = menubar.addMenu("Game")

        new_game_action = QAction("New Game", self)
        new_game_action.setShortcut("Ctrl+N")
        new_game_action.triggered.connect(self._on_new_game_requested)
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
            lambda: self.board_widget.set_board_flipped(
                not self.board_widget.board_flipped)
        )
        view_menu.addAction(flip_action)

        help_menu = menubar.addMenu("Help")

        rules_action = QAction("Rules", self)
        rules_action.triggered.connect(self._show_rules)
        help_menu.addAction(rules_action)

        about_action = QAction("About", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _start_new_game(self, human_first: bool = True):
        """Start a new game."""
        self.game = Game(human_first=human_first)

        self.ai = AIEngine(ai_player=Player.TOP)
        difficulty = self.game_panel.difficulty_combo.currentText().lower()
        self.ai.set_difficulty(difficulty)

        self._update_board()
        self._update_status()

        if not human_first:
            self.game_panel.update_turn(False)
            self.statusBar().showMessage("AI is thinking...")
            QTimer.singleShot(500, self._ai_move)

    def _update_board(self):
        """Update the board display."""
        if self.game:
            self.board_widget.set_pieces(self.game.get_all_pieces())

            last_move = self.game.get_last_move()
            if last_move:
                self.board_widget.set_last_move(last_move)

    def _update_status(self):
        """Update the game status display."""
        if not self.game:
            return

        is_human_turn = self.game.is_human_turn
        self.game_panel.update_turn(is_human_turn)

        move_count = len(self.game.get_move_history())
        self.game_panel.update_move_count(move_count)

        if self.game.is_game_over:
            self._handle_game_over()
        elif is_human_turn:
            self.statusBar().showMessage("Your turn - select a piece to move")
        else:
            self.statusBar().showMessage("AI is thinking...")

    def _handle_game_over(self):
        """Handle game over state."""
        if self.game.is_human_winner():
            winner = "You"
            message = "Congratulations! You defeated the AI!"
        elif self.game.is_ai_winner():
            winner = "AI"
            message = "The AI has won this game. Try again!"
        else:
            winner = "No one"
            message = "The game ended in a draw."

        self.game_panel.show_game_over(winner, message)
        self.statusBar().showMessage(f"Game Over - {winner} wins!")

    def _on_piece_clicked(self, col: int, row: int):
        """Handle piece selection."""
        if not self.game or self.game.is_game_over:
            return

        if not self.game.is_human_turn:
            self.statusBar().showMessage("Wait for AI's turn...")
            return

        piece = self.game.get_piece_at(col, row)
        if not piece:
            self.board_widget.clear_selection()
            self.board_widget.set_legal_moves([])
            return

        if piece.player != Player.BOTTOM:
            self.statusBar().showMessage("Select your own pieces (bottom player)")
            return

        self.board_widget.set_selected(col, row)
        moves = self.game.get_valid_moves_for_piece(col, row)
        self.board_widget.set_legal_moves(moves)

        if moves:
            self.statusBar().showMessage(f"Selected piece at ({col}, {row}). Click a green dot to move.")
        else:
            self.statusBar().showMessage(f"No legal moves for this piece.")

    def _on_move_requested(self, from_col: int, from_row: int,
                           to_col: int, to_row: int):
        """Handle move request from board widget."""
        if not self.game or self.game.is_game_over:
            return

        move = Move(from_col, from_row, to_col, to_row)

        if self.game.make_move(move):
            self._update_board()
            self._update_status()

            if not self.game.is_game_over and not self.game.is_human_turn:
                QTimer.singleShot(500, self._ai_move)
        else:
            self.statusBar().showMessage("Invalid move!")

    def _ai_move(self):
        """Let the AI make a move."""
        if not self.game or self.game.is_game_over or self.game.is_human_turn:
            return

        pieces = self.game.get_all_pieces()
        move = self.ai.get_best_move(pieces)

        if move:
            if self.game.make_move(move):
                self._update_board()
                self._update_status()

                nodes = self.ai.get_nodes_searched()
                self.statusBar().showMessage(
                    f"AI moved {move}. Searched {nodes} positions.")
            else:
                self.statusBar().showMessage("AI failed to make a move.")
        else:
            self._update_status()

    def _on_new_game_requested(self, human_first: bool = True):
        """Handle new game request."""
        self._start_new_game(human_first=human_first)

    def _on_board_flip_toggled(self, flipped: bool):
        """Handle board flip toggle."""
        self.board_widget.set_board_flipped(flipped)
        self.config.board_flipped = flipped

    def _on_difficulty_changed(self, difficulty: str):
        """Handle difficulty change."""
        if self.ai:
            self.ai.set_difficulty(difficulty)

    def _show_rules(self):
        """Show game rules dialog."""
        rules_text = """
<h2>Jungle (Dou Shou Qi) Rules</h2>

<h3>Objective</h3>
<p>Reach the enemy's den OR capture all enemy pieces.</p>

<h3>Piece Rankings (highest to lowest)</h3>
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

<h3>Movement</h3>
<ul>
<li>All pieces move 1 square orthogonally (up/down/left/right)</li>
<li>Lion and Tiger can jump across rivers</li>
<li>Only Rat can enter water</li>
</ul>

<h3>Capture Rules</h3>
<ul>
<li>Higher rank captures lower rank</li>
<li>Same rank: both pieces removed (mutual capture)</li>
<li>Rat (rank 1) can capture Elephant (rank 8)</li>
<li>Rat in water cannot be captured by land pieces</li>
</ul>

<h3>Special Rules</h3>
<ul>
<li><b>Lion:</b> Can jump horizontally (4 cols) and vertically (3 rows)</li>
<li><b>Tiger:</b> Can only jump vertically (3 rows)</li>
<li><b>Rat in water:</b> Cannot capture Elephant, cannot be captured by land pieces</li>
<li><b>Den:</b> Cannot enter your own den</li>
<li><b>Trap:</b> No special effect (standard rules)</li>
</ul>
"""
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("Game Rules")
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(rules_text)
        msg_box.exec()

    def _show_about(self):
        """Show about dialog."""
        about_text = """
<h2>Jungle (Dou Shou Qi)</h2>
<p>Version 1.0.0</p>
<p>A classic Chinese board game also known as Dou Shou Qi.</p>

<h3>Credits</h3>
<ul>
<li><b>Model:</b> seekr-laguna-s-2.1</li>
<li><b>Code Agent:</b> Claude Code (Anthropic)</li>
<li><b>Framework:</b> PyQt6</li>
</ul>

<p>© 2024 Seekr</p>
"""
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("About Jungle")
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(about_text)
        msg_box.exec()

    def closeEvent(self, event):
        """Handle window close."""
        self.config.save("jungle_config.json")
        event.accept()
