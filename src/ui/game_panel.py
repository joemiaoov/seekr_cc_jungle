"""
Game panel module for Jungle (Dou Shou Qi).
Displays game status, controls, and provides user interaction.
"""

from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QComboBox, QGroupBox, QFormLayout,
                             QMessageBox, QFrame)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
import sys

# Determine import style based on how the code is being run
if getattr(sys, 'frozen', False):
    from game.piece import Player
    from game.move import Move
else:
    from src.game.piece import Player
    from src.game.move import Move


class GamePanel(QWidget):
    """Side panel for game controls and status."""

    new_game_requested = pyqtSignal(bool)
    board_flip_toggled = pyqtSignal(bool)
    difficulty_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(260)
        self.setMaximumWidth(320)
        self._setup_ui()

    def _setup_ui(self):
        """Set up the user interface."""
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(16, 16, 16, 16)

        # --- Game status group ---
        status_group = QGroupBox("Game Status")
        status_group.setObjectName("statusGroup")
        status_layout = QVBoxLayout()
        status_layout.setSpacing(8)

        self.turn_label = QLabel("Your Turn")
        self.turn_label.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        self.turn_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._set_turn_style(True)
        status_layout.addWidget(self.turn_label)

        self.status_label = QLabel("Game in progress")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setWordWrap(True)
        status_layout.addWidget(self.status_label)

        self.move_count_label = QLabel("Moves: 0")
        self.move_count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        status_layout.addWidget(self.move_count_label)

        status_group.setLayout(status_layout)
        layout.addWidget(status_group)

        # --- Player legend ---
        legend = QGroupBox("Players")
        legend_layout = QVBoxLayout()
        legend_layout.setSpacing(4)

        top_lbl = QLabel("BLUE ◉  AI (Top)")
        top_lbl.setStyleSheet("color: #3b82f6; font-weight: bold;")
        legend_layout.addWidget(top_lbl)
        bot_lbl = QLabel("RED ◉  You (Bottom)")
        bot_lbl.setStyleSheet("color: #ef4444; font-weight: bold;")
        legend_layout.addWidget(bot_lbl)

        legend.setLayout(legend_layout)
        layout.addWidget(legend)

        # --- Controls group ---
        controls_group = QGroupBox("Controls")
        controls_layout = QFormLayout()
        controls_layout.setSpacing(10)

        self.difficulty_combo = QComboBox()
        self.difficulty_combo.addItems(["Easy", "Medium", "Hard"])
        self.difficulty_combo.currentTextChanged.connect(
            lambda t: self.difficulty_changed.emit(t.lower())
        )
        controls_layout.addRow("Difficulty:", self.difficulty_combo)

        self.flip_button = QPushButton("Flip Board")
        self.flip_button.setCheckable(True)
        self.flip_button.clicked.connect(
            lambda: self.board_flip_toggled.emit(self.flip_button.isChecked())
        )
        controls_layout.addRow(self.flip_button)

        self.first_move_combo = QComboBox()
        self.first_move_combo.addItems(["Human First", "AI First"])
        controls_layout.addRow("First Move:", self.first_move_combo)

        self.new_game_button = QPushButton("New Game")
        self.new_game_button.setObjectName("newGameBtn")
        self.new_game_button.clicked.connect(self._on_new_game)
        controls_layout.addRow(self.new_game_button)

        controls_group.setLayout(controls_layout)
        layout.addWidget(controls_group)

        # --- Instructions ---
        inst_group = QGroupBox("How to Play")
        inst_layout = QVBoxLayout()
        inst_layout.setSpacing(6)

        instructions = [
            "• Click your piece (bottom) to select",
            "• Green dots show legal moves",
            "• Click a green dot to move",
            "• Reach enemy den (top) to win",
            "• Or capture all enemy pieces",
        ]

        for instruction in instructions:
            label = QLabel(instruction)
            label.setWordWrap(True)
            inst_layout.addWidget(label)

        inst_group.setLayout(inst_layout)
        layout.addWidget(inst_group)

        layout.addStretch()

        # Apply panel styling
        self.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 1px solid #475569;
                border-radius: 6px;
                margin-top: 10px;
                padding-top: 8px;
            }
            QGroupBox::title {
                color: #94a3b8;
                padding: 0 6px;
            }
            QPushButton#newGameBtn {
                background: #2563eb;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px 14px;
            }
            QPushButton#newGameBtn:hover {
                background: #1d4ed8;
            }
            QPushButton#newGameBtn:pressed {
                background: #1e40af;
            }
            QComboBox {
                border: 1px solid #475569;
                border-radius: 4px;
                padding: 4px 8px;
            }
        """)

    def _set_turn_style(self, is_human_turn: bool):
        """Apply styling for the turn label."""
        if is_human_turn:
            self.turn_label.setText("Your Turn")
            self.turn_label.setStyleSheet("color: #4ade80;")  # green
        else:
            self.turn_label.setText("AI Thinking...")
            self.turn_label.setStyleSheet("color: #fb9244;")  # orange

    def _on_new_game(self):
        """Handle new game button click."""
        human_first = self.first_move_combo.currentIndex() == 0
        self.new_game_requested.emit(human_first)

    def update_turn(self, is_human_turn: bool):
        """Update the turn indicator."""
        self._set_turn_style(is_human_turn)

    def update_status(self, status: str):
        """Update the game status message."""
        self.status_label.setText(status)

    def update_move_count(self, count: int):
        """Update the move counter."""
        self.move_count_label.setText(f"Moves: {count}")

    def show_game_over(self, winner: str, message: str):
        """Show game over dialog."""
        self.status_label.setText(f"Game Over - {winner}")

        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("Game Over")
        msg_box.setText(f"{winner} Wins!")
        msg_box.setInformativeText(message)
        msg_box.setIcon(QMessageBox.Icon.Information)
        msg_box.addButton(QMessageBox.StandardButton.Ok)
        msg_box.exec()

    def set_difficulty(self, difficulty: str):
        """Set the difficulty level."""
        index = {"easy": 0, "medium": 1, "hard": 2}.get(difficulty, 1)
        self.difficulty_combo.setCurrentIndex(index)
