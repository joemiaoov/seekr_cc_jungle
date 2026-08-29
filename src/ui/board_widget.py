"""
Board widget module for Jungle (Dou Shou Qi) board game.
Renders the board with terrain and handles user interaction.
"""

from PyQt6.QtWidgets import QWidget
from PyQt6.QtGui import (QPainter, QColor, QPen, QBrush, QFont,
                         QFontMetrics, QRadialGradient, QGradient)
from PyQt6.QtCore import Qt, QRectF, QPointF, pyqtSignal
import sys

# Determine import style based on how the code is being run
if getattr(sys, 'frozen', False):
    from game.piece import Piece, Player
    from game.board import Board, BOARD_WIDTH, BOARD_HEIGHT, BOARD_COLS, BOARD_ROWS
    from game.move import Move
    from utils.config import Config, ANIMAL_LABELS
else:
    from src.game.piece import Piece, Player
    from src.game.board import Board, BOARD_WIDTH, BOARD_HEIGHT, BOARD_COLS, BOARD_ROWS
    from src.game.move import Move
    from src.utils.config import Config, ANIMAL_LABELS


class BoardWidget(QWidget):
    """Widget that renders the Jungle game board."""

    piece_clicked = pyqtSignal(int, int)
    move_requested = pyqtSignal(int, int, int, int)

    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.config = config
        self.board = Board()

        self.pieces = {}
        self.selected_pos = None
        self.legal_moves = []
        self.last_move = None
        self.board_flipped = False

        self.setMouseTracking(True)
        self.hover_pos = None
        self._cell_size = 0.0
        self.setMinimumSize(400, 500)

    def set_pieces(self, pieces: dict):
        """Update the pieces on the board."""
        self.pieces = pieces
        self.update()

    def set_selected(self, col: int, row: int):
        """Set the selected piece position."""
        self.selected_pos = (col, row)
        self.update()

    def clear_selection(self):
        """Clear the selected piece."""
        self.selected_pos = None
        self.update()

    def set_legal_moves(self, moves: list):
        """Set the legal moves for the selected piece."""
        self.legal_moves = moves
        self.update()

    def set_last_move(self, move: Move):
        """Set the last move made."""
        self.last_move = move
        self.update()

    def set_board_flipped(self, flipped: bool):
        """Set board flip state (visual only)."""
        self.board_flipped = flipped
        self.update()

    # ------------------------------------------------------------------
    # Coordinate conversion
    # ------------------------------------------------------------------
    def get_display_pos(self, col: int, row: int) -> tuple:
        """Convert board position to display position."""
        if self.board_flipped:
            display_col = BOARD_WIDTH + 1 - col
            display_row = BOARD_HEIGHT + 1 - row
        else:
            display_col = col
            display_row = row
        return (display_col, display_row)

    def get_board_pos(self, display_col: int, display_row: int) -> tuple:
        """Convert display position to board position."""
        if self.board_flipped:
            col = BOARD_WIDTH + 1 - display_col
            row = BOARD_HEIGHT + 1 - display_row
        else:
            col = display_col
            row = display_row
        return (col, row)

    def pos_to_pixel(self, col: int, row: int) -> QPointF:
        """Convert board position to pixel coordinates (square center).

        Uses a uniform square cell size so the board is never stretched: the
        cell size is the smaller of available_width/cols and
        available_height/rows, and the board is centered in the remaining
        space.
        """
        display_col, display_row = self.get_display_pos(col, row)

        margin = self.config.board_margin
        available_width = max(1.0, self.width() - 2 * margin)
        available_height = max(1.0, self.height() - 2 * margin)

        self._cell_size = min(available_width / BOARD_COLS,
                              available_height / BOARD_ROWS)
        board_x = margin + (available_width - self._cell_size * BOARD_COLS) / 2
        board_y = margin + (available_height - self._cell_size * BOARD_ROWS) / 2

        x = board_x + (display_col - 0.5) * self._cell_size
        y = board_y + (BOARD_ROWS - display_row + 0.5) * self._cell_size

        return QPointF(x, y)

    def pixel_to_pos(self, x: float, y: float) -> tuple:
        """Convert pixel coordinates to board position (matches square cells)."""
        margin = self.config.board_margin
        available_width = max(1.0, self.width() - 2 * margin)
        available_height = max(1.0, self.height() - 2 * margin)

        cell_size = min(available_width / BOARD_COLS,
                        available_height / BOARD_ROWS)
        board_x = margin + (available_width - cell_size * BOARD_COLS) / 2
        board_y = margin + (available_height - cell_size * BOARD_ROWS) / 2

        display_col = int((x - board_x) / cell_size) + 1
        display_row = BOARD_ROWS - int((y - board_y) / cell_size)

        display_col = max(1, min(BOARD_COLS, display_col))
        display_row = max(1, min(BOARD_ROWS, display_row))

        return self.get_board_pos(display_col, display_row)

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
    def paintEvent(self, event):
        """Paint the board."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        # Board background
        painter.fillRect(self.rect(), QColor(self.config.color_board_bg))

        self._draw_board(painter)
        self._draw_highlights(painter)
        self._draw_pieces(painter)
        self._draw_coordinates(painter)

    def _draw_board(self, painter: QPainter):
        """Draw the board terrain grid (square cells)."""
        margin = self.config.board_margin
        available_width = max(1.0, self.width() - 2 * margin)
        available_height = max(1.0, self.height() - 2 * margin)

        cell = min(available_width / BOARD_COLS, available_height / BOARD_ROWS)
        board_x = margin + (available_width - cell * BOARD_COLS) / 2
        board_y = margin + (available_height - cell * BOARD_ROWS) / 2

        grid_pen = QPen(QColor(self.config.color_grid), 1)

        # Draw terrain squares
        for row in range(1, BOARD_ROWS + 1):
            for col in range(1, BOARD_COLS + 1):
                display_col, display_row = self.get_display_pos(col, row)

                x = board_x + (display_col - 1) * cell
                y = board_y + (BOARD_ROWS - display_row) * cell

                rect = QRectF(x, y, cell, cell)

                terrain = self.board.get_terrain(col, row)

                if terrain.value == "river":
                    color = QColor(self.config.color_river)
                elif terrain.value == "trap":
                    color = QColor(self.config.color_trap)
                elif terrain.value == "den":
                    color = QColor(self.config.color_den)
                else:
                    if (col + row) % 2 == 0:
                        color = QColor(self.config.color_land_light)
                    else:
                        color = QColor(self.config.color_land_dark)

                painter.setBrush(QBrush(color))
                painter.setPen(grid_pen)
                painter.drawRect(rect)

        # Bold outer grid lines
        bold_pen = QPen(QColor(self.config.color_grid), 2)
        painter.setPen(bold_pen)
        for i in range(BOARD_ROWS + 1):
            y = board_y + i * cell
            painter.drawLine(int(board_x), int(y),
                             int(board_x + BOARD_COLS * cell), int(y))

        for i in range(BOARD_COLS + 1):
            x = board_x + i * cell
            painter.drawLine(int(x), int(board_y),
                             int(x), int(board_y + BOARD_ROWS * cell))

    def _draw_pieces(self, painter: QPainter):
        """Draw all pieces on the board."""
        for (col, row), piece in self.pieces.items():
            pos = self.pos_to_pixel(col, row)
            self._draw_piece(painter, piece, pos.x(), pos.y())

    def _draw_piece(self, painter: QPainter, piece: Piece, x: float, y: float):
        """Draw a single piece: circle with a large animal emoji + English name."""
        sq = min(self.width(), self.height()) / max(BOARD_COLS, BOARD_ROWS)
        radius = sq * 0.38  # slightly larger pieces

        if piece.player == Player.TOP:
            bg_color = QColor(self.config.color_top_piece)
            text_color = QColor(self.config.color_top_piece_text)
            icon_color = QColor(self.config.color_top_icon)
        else:
            bg_color = QColor(self.config.color_bottom_piece)
            text_color = QColor(self.config.color_bottom_piece_text)
            icon_color = QColor(self.config.color_bottom_icon)

        outline_color = QColor(self.config.color_piece_outline)

        # Solid fill, no shading / no oval shadow — clean flat circle
        painter.setBrush(QBrush(bg_color))
        pen = QPen(outline_color, 2)
        painter.setPen(pen)
        painter.drawEllipse(QPointF(x, y), radius, radius)

        # Large animal picture (emoji) in the upper portion of the piece
        icon_size = radius * 0.78
        self._draw_animal_icon(painter, piece.piece_type, x, y - radius * 0.06,
                               icon_size, icon_color)

        # Short English animal name fully below the piece circle so all chars show
        name_size = radius * 0.52
        self._draw_piece_name(painter, piece.piece_type, x, y + radius * 0.7,
                              name_size, text_color)

    # --- Animal picture icons ---
    # Each entry maps a piece type to a Unicode animal emoji that renders as a
    # recognizable picture inside the piece circle. Emoji are used directly via
    # drawText with a color fallback in case the system lacks color emoji; the
    # earlier Qt6/PyInstaller crash was a drawLine int/float issue, now fixed,
    # so emoji rendering is safe.
    _ANIMAL_EMOJI = {
        'RAT':      '🐭',
        'CAT':      '🐱',
        'DOG':      '🐶',
        'WOLF':     '🐺',
        'LEOPARD':  '🐆',
        'TIGER':    '🐯',
        'LION':     '🦁',
        'ELEPHANT': '🐘',
    }

    def _draw_animal_icon(self, painter: QPainter, piece_type,
                          cx: float, cy: float, size: float, color: QColor):
        """Draw a recognizable animal picture (emoji) centered on (cx, cy)."""
        painter.save()
        emoji = self._ANIMAL_EMOJI.get(piece_type.name, '?')
        font = QFont("Segoe UI Emoji", max(8, int(size * 1.0)),
                     QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QPen(color, 1))
        painter.drawText(QRectF(cx - size, cy - size, size * 2, size * 2),
                         Qt.AlignmentFlag.AlignCenter, emoji)
        painter.restore()

    def _draw_piece_name(self, painter: QPainter, piece_type,
                         cx: float, cy: float, size: float, color: QColor):
        """Draw the short English animal name, fully visible & readable.

        The name is drawn just below the piece circle so that all characters
        are visible regardless of how wide the word is. The font size is
        auto-reduced if the text would be wider than the piece diameter.
        """
        painter.save()
        label = ANIMAL_LABELS.get(piece_type.name, piece_type.name[:3])
        # Start large, then shrink the font until it fits the circle width.
        font_size = max(8, int(size * 1.0))
        font = QFont("Segoe UI", font_size, QFont.Weight.Bold)
        fm = QFontMetrics(font)
        max_width = size * 1.6  # draw within ~diameter of the piece circle
        while font_size > 6 and fm.horizontalAdvance(label) > max_width:
            font_size -= 1
            fm = QFontMetrics(QFont("Segoe UI", font_size, QFont.Weight.Bold))
        font.setPointSize(font_size)
        painter.setFont(font)
        painter.setPen(QPen(color, 1))
        # Draw centered just below the piece circle so the full word fits.
        painter.drawText(QRectF(cx - max_width / 2, cy + size * 0.1, max_width, size * 0.8),
                         Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()


    def _draw_highlights(self, painter: QPainter):
        """Draw selection and move highlights."""
        cell = self._cell_size if self._cell_size else \
            min(self.width(), self.height()) / max(BOARD_COLS, BOARD_ROWS)

        # Selected piece ring
        if self.selected_pos:
            col, row = self.selected_pos
            pos = self.pos_to_pixel(col, row)
            r = cell * 0.42
            painter.setPen(QPen(QColor(self.config.color_selected), 4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(pos, r, r)

        # Legal-move dots
        for move in self.legal_moves:
            pos = self.pos_to_pixel(move.to_col, move.to_row)
            r = cell * 0.14
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(self.config.color_legal_move)))
            painter.drawEllipse(pos, r, r)

        # Last-move markers
        if self.last_move:
            from_pos = self.pos_to_pixel(self.last_move.from_col,
                                         self.last_move.from_row)
            to_pos = self.pos_to_pixel(self.last_move.to_col,
                                       self.last_move.to_row)
            r = cell * 0.2
            painter.setPen(QPen(QColor(self.config.color_last_move), 3))
            painter.setBrush(QColor(255, 165, 0, 40))
            painter.drawEllipse(from_pos, r, r)
            painter.drawEllipse(to_pos, r, r)

    def _draw_coordinates(self, painter: QPainter):
        """Draw board coordinates along the edges."""
        margin = self.config.board_margin
        available_width = max(1.0, self.width() - 2 * margin)
        available_height = max(1.0, self.height() - 2 * margin)

        cell = min(available_width / BOARD_COLS,
                   available_height / BOARD_ROWS)
        board_x = margin + (available_width - cell * BOARD_COLS) / 2
        board_y = margin + (available_height - cell * BOARD_ROWS) / 2

        font = QFont("Segoe UI", 9)
        painter.setFont(font)
        painter.setPen(QPen(QColor("#cbd5e1"), 1))

        # Column labels (1-7) at the top and bottom edges
        for col in range(1, BOARD_COLS + 1):
            display_col, _ = self.get_display_pos(col, 1)
            x = board_x + (display_col - 0.5) * cell

            painter.drawText(QPointF(x - 8, margin - 8), str(col))
            painter.drawText(
                QPointF(x - 8, self.height() - margin + 20), str(col))

        # Row labels (1-9) on the left and right edges
        for row in range(1, BOARD_ROWS + 1):
            _, display_row = self.get_display_pos(1, row)
            y = board_y + (BOARD_ROWS - display_row + 0.5) * cell

            painter.drawText(QPointF(margin - 24, y + 4), str(row))
            painter.drawText(
                QPointF(self.width() - margin + 8, y + 4), str(row))

    # ------------------------------------------------------------------
    # Mouse handling
    # ------------------------------------------------------------------
    def mousePressEvent(self, event):
        """Handle mouse click for piece selection and moves."""
        if event.button() == Qt.MouseButton.LeftButton:
            col, row = self.pixel_to_pos(event.position().x(), event.position().y())

            if self.selected_pos:
                selected_col, selected_row = self.selected_pos

                for move in self.legal_moves:
                    if move.to_col == col and move.to_row == row:
                        self.move_requested.emit(selected_col, selected_row,
                                                 col, row)
                        self.clear_selection()
                        return

                piece = self.pieces.get((col, row))
                if piece:
                    self.piece_clicked.emit(col, row)
                else:
                    self.clear_selection()
            else:
                self.piece_clicked.emit(col, row)

        elif event.button() == Qt.MouseButton.RightButton:
            self.clear_selection()

    def mouseMoveEvent(self, event):
        """Handle mouse hover for highlighting."""
        col, row = self.pixel_to_pos(event.position().x(), event.position().y())
        self.hover_pos = (col, row)
        self.update()

    def leaveEvent(self, event):
        """Handle mouse leaving widget."""
        self.hover_pos = None
        self.update()
