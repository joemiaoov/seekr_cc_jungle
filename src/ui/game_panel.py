"""
Side panel for the Jungle (Dou Shou Qi) game.

The panel hosts the three cards that sit to the right of the board:

* **Turn card** — whose turn it is, a short status line, the captured-pieces
  trays for both sides and the material balance.
* **Controls card** — new game, first move, difficulty, AI vs AI and the
  board-flip / sound toggles.
* **Move list card** — scrollable, numbered move history.

All styling comes from :mod:`src.ui.theme`; the panel holds no game logic.
The owning ``MainWindow`` drives it through the public API (``set_*`` /
``update_*`` methods) and reacts to the signals emitted here.
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
                             QFrame, QLabel, QPushButton, QButtonGroup,
                             QListWidget, QMessageBox, QSizePolicy)

from src.game.piece import Player, PieceType
from src.ui import theme
from src.ui.pieces import EMOJI

_DIFFICULTIES = ("easy", "medium", "hard")
_DIFFICULTY_LABELS = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}


def _card(object_name: str) -> QFrame:
    frame = QFrame()
    frame.setObjectName(object_name)
    frame.setStyleSheet(theme.card_stylesheet(object_name))
    return frame


def _card_title(text: str) -> QLabel:
    label = QLabel(text.upper())
    label.setStyleSheet(
        f"color: {theme.GOLD}; font-size: 8pt; font-weight: 700;"
        f" letter-spacing: 2px; background: transparent; border: none;")
    return label


class GamePanel(QWidget):
    """Right-hand control panel: turn indicator, controls, move list."""

    new_game_requested = pyqtSignal(bool)
    board_flip_toggled = pyqtSignal(bool)
    difficulty_changed = pyqtSignal(str)
    ai_vs_ai_toggled = pyqtSignal(bool)
    sound_toggled = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._difficulty = "medium"
        self._build_ui()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        layout.addWidget(self._build_turn_card())
        layout.addWidget(self._build_controls_card())
        layout.addWidget(self._build_moves_card(), stretch=1)

        self.setMinimumWidth(264)
        self.setMaximumWidth(340)

    # --- Turn card ----------------------------------------------------
    def _build_turn_card(self) -> QFrame:
        card = _card("turnCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        layout.addWidget(_card_title("Turn"))

        # Side indicator row: coloured disc + name + status line
        row = QHBoxLayout()
        row.setSpacing(10)

        self._side_disc = QLabel()
        self._side_disc.setFixedSize(34, 34)
        self._side_disc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self._side_disc)

        text_col = QVBoxLayout()
        text_col.setSpacing(0)
        self._turn_label = QLabel("Your turn")
        self._turn_label.setStyleSheet(
            f"color: {theme.CREAM}; font-size: 12pt; font-weight: 700;"
            f" background: transparent; border: none;")
        self._status_line = QLabel("Select a piece to move")
        self._status_line.setStyleSheet(
            f"color: {theme.CREAM_DIM}; font-size: 8pt;"
            f" background: transparent; border: none;")
        text_col.addWidget(self._turn_label)
        text_col.addWidget(self._status_line)
        row.addLayout(text_col, stretch=1)
        layout.addLayout(row)

        #Captured trays
        trays = QGridLayout()
        trays.setHorizontalSpacing(8)
        trays.setVerticalSpacing(2)

        trays.addWidget(self._tray_caption("You captured", theme.BOTTOM_FACE_HI),
                        0, 0)
        trays.addWidget(self._tray_caption("AI captured", theme.TOP_FACE_HI),
                        0, 1)

        self._captured_by_you = QLabel("—")
        self._captured_by_ai = QLabel("—")
        for label in (self._captured_by_you, self._captured_by_ai):
            label.setWordWrap(True)
            label.setMinimumHeight(30)
            label.setStyleSheet(
                f"color: {theme.CREAM}; font-size: 13pt;"
                f" background: {theme.PANEL_SUNKEN}; border: 1px solid"
                f" {theme.GOLD_DEEP}; border-radius: 6px; padding: 3px 6px;")
        trays.addWidget(self._captured_by_you, 1, 0)
        trays.addWidget(self._captured_by_ai, 1, 1)

        self._material_label = QLabel("Material: level")
        self._material_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._material_label.setStyleSheet(
            f"color: {theme.CREAM_DIM}; font-size: 8pt; font-weight: 600;"
            f" background: transparent; border: none;")
        trays.addWidget(self._material_label, 2, 0, 1, 2)

        layout.addLayout(trays)
        return card

    def _tray_caption(self, text: str, color: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(
            f"color: {color}; font-size: 7pt; font-weight: 700;"
            f" letter-spacing: 1px; background: transparent; border: none;")
        return label

    # --- Controls card --------------------------------------------------
    def _build_controls_card(self) -> QFrame:
        card = _card("controlsCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        layout.addWidget(_card_title("Controls"))

        # New game — the single gold call-to-action
        self.new_game_button = QPushButton("New Game")
        self.new_game_button.setObjectName("primaryBtn")
        self.new_game_button.setStyleSheet(theme.primary_button_qss("primaryBtn"))
        self.new_game_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_game_button.clicked.connect(
            lambda: self.new_game_requested.emit(self.current_human_first()))
        layout.addWidget(self.new_game_button)

        # First move selector
        first_row = QHBoxLayout()
        first_row.setSpacing(6)
        first_caption = QLabel("First move")
        first_caption.setStyleSheet(
            f"color: {theme.CREAM_DIM}; font-size: 9pt;"
            f" background: transparent; border: none;")
        first_row.addWidget(first_caption)
        first_row.addStretch(1)

        self._first_move_group = QButtonGroup(self)
        self._first_move_group.setExclusive(True)
        self.you_first_button = self._pill("You", "firstYou")
        self.ai_first_button = self._pill("AI", "firstAI")
        self.you_first_button.setChecked(True)
        self._first_move_group.addButton(self.you_first_button, 0)
        self._first_move_group.addButton(self.ai_first_button, 1)
        first_row.addWidget(self.you_first_button)
        first_row.addWidget(self.ai_first_button)
        layout.addLayout(first_row)

        # Difficulty pills
        diff_caption = QLabel("Difficulty")
        diff_caption.setStyleSheet(
            f"color: {theme.CREAM_DIM}; font-size: 9pt;"
            f" background: transparent; border: none;")
        layout.addWidget(diff_caption)

        diff_row = QHBoxLayout()
        diff_row.setSpacing(0)
        self._difficulty_group = QButtonGroup(self)
        self._difficulty_group.setExclusive(True)
        self._difficulty_buttons = {}
        for i, key in enumerate(_DIFFICULTIES):
            btn = self._pill(_DIFFICULTY_LABELS[key], "difficultyPill")
            btn.clicked.connect(lambda checked, k=key: self._on_difficulty_pill(k))
            self._difficulty_group.addButton(btn, i)
            self._difficulty_buttons[key] = btn
            diff_row.addWidget(btn)
        # Rounded ends on the segmented control
        base = theme.radio_pill_qss("difficultyPill")
        self._difficulty_buttons["easy"].setStyleSheet(
            base + "QPushButton#difficultyPill { border-top-left-radius: 7px;"
                   " border-bottom-left-radius: 7px; }")
        self._difficulty_buttons["hard"].setStyleSheet(
            base + "QPushButton#difficultyPill { border-top-right-radius: 7px;"
                   " border-bottom-right-radius: 7px; }")
        layout.addLayout(diff_row)

        # Toggles: AI vs AI, flip board, sound — as one tidy row
        toggles = QHBoxLayout()
        toggles.setSpacing(6)
        self.ai_vs_ai_button = self._toggle("AI vs AI", "toggleAiVsAi")
        self.ai_vs_ai_button.toggled.connect(self._on_ai_vs_ai_toggled)
        self.flip_button = self._toggle("Flip", "toggleFlip")
        self.flip_button.setToolTip("Flip the board (Ctrl+F)")
        self.flip_button.toggled.connect(self.board_flip_toggled.emit)
        self.sound_button = self._toggle("Sound", "toggleSound")
        self.sound_button.setChecked(True)
        self.sound_button.toggled.connect(self.sound_toggled.emit)
        toggles.addWidget(self.ai_vs_ai_button)
        toggles.addWidget(self.flip_button)
        toggles.addWidget(self.sound_button)
        layout.addLayout(toggles)

        # Move counter line
        self.move_count_label = QLabel("Move 0")
        self.move_count_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.move_count_label.setStyleSheet(
            f"color: {theme.CREAM_DIM}; font-size: 8pt;"
            f" background: transparent; border: none;")
        layout.addWidget(self.move_count_label)

        return card

    def _pill(self, text: str, object_name: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName(object_name)
        btn.setCheckable(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(theme.radio_pill_qss(object_name))
        return btn

    def _toggle(self, text: str, object_name: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName(object_name)
        btn.setCheckable(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(theme.tool_button_qss(object_name))
        return btn

    # --- Move history card ----------------------------------------------
    def _build_moves_card(self) -> QFrame:
        card = _card("movesCard")
        card.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Expanding)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        layout.addWidget(_card_title("Move History"))

        self.move_list = QListWidget()
        self.move_list.setObjectName("moveList")
        self.move_list.setStyleSheet(
            theme.list_stylesheet("moveList") + theme.scrollbar_qss())
        self.move_list.setAlternatingRowColors(True)
        self.move_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.move_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.move_list.setUniformItemSizes(True)
        layout.addWidget(self.move_list, stretch=1)
        return card

    # ------------------------------------------------------------------
    # Internal slots
    # ------------------------------------------------------------------
    def _on_difficulty_pill(self, key: str):
        self._difficulty = key
        self.difficulty_changed.emit(key)

    def _on_ai_vs_ai_toggled(self, enabled: bool):
        # In AI-vs-AI mode the "who moves first" choice is meaningless.
        self.you_first_button.setEnabled(not enabled)
        self.ai_first_button.setEnabled(not enabled)
        self.ai_vs_ai_toggled.emit(enabled)

    # ------------------------------------------------------------------
    # Public API used by MainWindow
    # ------------------------------------------------------------------
    def current_human_first(self) -> bool:
        return self.you_first_button.isChecked()

    def current_difficulty(self) -> str:
        return self._difficulty

    def set_human_first(self, human_first: bool):
        self.you_first_button.setChecked(bool(human_first))
        self.ai_first_button.setChecked(not human_first)

    def set_difficulty(self, difficulty: str):
        key = (difficulty or "medium").lower()
        if key not in _DIFFICULTY_LABELS:
            key = "medium"
        self._difficulty = key
        button = self._difficulty_buttons.get(key)
        if button is not None:
            button.setChecked(True)

    def set_ai_vs_ai(self, enabled: bool):
        self.ai_vs_ai_button.blockSignals(True)
        self.ai_vs_ai_button.setChecked(bool(enabled))
        self.ai_vs_ai_button.blockSignals(False)
        self.you_first_button.setEnabled(not enabled)
        self.ai_first_button.setEnabled(not enabled)

    def set_board_flipped(self, flipped: bool):
        self.flip_button.blockSignals(True)
        self.flip_button.setChecked(bool(flipped))
        self.flip_button.blockSignals(False)

    def set_sound_enabled(self, enabled: bool):
        self.sound_button.blockSignals(True)
        self.sound_button.setChecked(bool(enabled))
        self.sound_button.blockSignals(False)

    # --- Dynamic state ---------------------------------------------------
    def update_turn(self, human_to_move: bool, ai_vs_ai: bool = False,
                    side_to_move=None):
        """Refresh the turn indicator.

        ``human_to_move`` is ignored when ``ai_vs_ai`` is set; the side to
        move is derived from ``side_to_move`` (a ``Player``) instead.
        """
        if ai_vs_ai:
            side_name = "Top AI" if side_to_move == Player.TOP else "Bottom AI"
            self._turn_label.setText(f"{side_name} to move")
            self._status_line.setText("Watching AI vs AI")
            disc = theme.TOP_FACE if side_to_move == Player.TOP else theme.BOTTOM_FACE
        elif human_to_move:
            self._turn_label.setText("Your turn")
            self._status_line.setText("Select a piece to move")
            disc = theme.BOTTOM_FACE
        else:
            self._turn_label.setText("AI is thinking")
            self._status_line.setText("Calculating the best move…")
            disc = theme.TOP_FACE
        self._set_disc(disc)
    def _set_disc(self, color: str):
        self._side_disc.setStyleSheet(
            f"background: {color}; border-radius: 17px;"
            f" border: 2px solid {theme.GOLD};")

    def update_move_count(self, count: int):
        self.move_count_label.setText(f"Move {count}")

    def update_captured(self, captured_by_bottom: dict, captured_by_top: dict,
                        material_score: int):
        """Refresh the captured-piece trays and material balance.

        ``captured_by_bottom`` / ``captured_by_top`` map ``PieceType`` to
        the number of enemy pieces the bottom (human) / top (AI) side has
        captured.
        ``material_score`` is from the bottom (human) player's perspective.
        """
        self._captured_by_you.setText(self._format_tray(captured_by_bottom))
        self._captured_by_ai.setText(self._format_tray(captured_by_top))

        if material_score > 0:
            text, color = f"Material: you +{material_score}", theme.OK_GREEN
        elif material_score < 0:
            text, color = f"Material: AI +{abs(material_score)}", theme.DANGER
        else:
            text, color = "Material: level", theme.CREAM_DIM
        self._material_label.setText(text)
        self._material_label.setStyleSheet(
            f"color: {color}; font-size: 8pt; font-weight: 700;"
            f" background: transparent; border: none;")

    @staticmethod
    def _format_tray(counter) -> str:
        if not counter:
            return "—"
        order = [PieceType.ELEPHANT, PieceType.LION, PieceType.TIGER,
                 PieceType.LEOPARD, PieceType.WOLF, PieceType.DOG,
                 PieceType.CAT, PieceType.RAT]
        parts = []
        for ptype in order:
            n = counter.get(ptype, 0)
            if n:
                parts.append(f"{EMOJI[ptype]}×{n}" if n > 1 else EMOJI[ptype])
        return " ".join(parts)

    def update_move_list(self, history):
        """Rebuild the move list from a list of ``Move`` objects.

        The move list shows one row per half-move ("ply"): the piece glyph,
        the origin and destination squares, and × for captures. Piece types
        are recovered by replaying the game from the initial setup, since
        ``Move`` itself does not record which piece moved.
        """
        from src.game.piece import create_initial_pieces
        from src.game.rules import Rules

        rules = Rules()
        pieces = create_initial_pieces()
        rows = []
        for i, move in enumerate(history, start=1):
            moving = pieces.get((move.from_col, move.from_row))
            glyph = EMOJI.get(moving.piece_type, "●") if moving else "●"
            sep = "×" if move.is_capture else "→"
            rows.append(
                f"{i:>2}. {glyph} ({move.from_col},{move.from_row}) "
                f"{sep} ({move.to_col},{move.to_row})")
            pieces = rules.apply_move(pieces, move)

        self.move_list.clear()
        self.move_list.addItems(rows)
        self.move_list.scrollToBottom()

    def clear_move_history(self):
        self.move_list.clear()

    # --- Game over dialog ------------------------------------------------
    def show_game_over(self, winner: str, message: str):
        box = QMessageBox(self)
        box.setWindowTitle("Game Over")
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(f"<div style='text-align:center'>"
                    f"<div style='font-size:22pt; color:{theme.GOLD};"
                    f" font-family:Georgia,serif; font-weight:700'>"
                    f"{winner}</div>"
                    f"<div style='color:{theme.CREAM}; font-size:10pt;"
                    f" margin-top:6px'>{message}</div></div>")
        box.setStyleSheet(theme.dialog_stylesheet())
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.exec()
