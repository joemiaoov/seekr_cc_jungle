"""
Board widget module for Jungle (Dou Shou Qi) board game.
Renders the game board with terrain and handles user interaction.
"""

from PyQt6.QtWidgets import QWidget
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QFont, QPolygonF
from PyQt6.QtCore import Qt, QRectF, QPointF, pyqtSignal
import sys

# Determine import style based on how the code is being run
if getattr(sys, 'frozen', False):
    from game.piece import Piece, Player
    from game.board import Board, BOARD_WIDTH, BOARD_HEIGHT, BOARD_COLS, BOARD_ROWS
    from game.move import Move
    from utils.config import Config
else:
    from src.game.piece import Piece, Player
    from src.game.board import Board, BOARD_WIDTH, BOARD_HEIGHT, BOARD_COLS, BOARD_ROWS
    from src.game.move import Move
    from src.utils.config import Config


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
        """Convert board position to pixel coordinates."""
        display_col, display_row = self.get_display_pos(col, row)

        margin = self.config.board_margin
        available_width = self.width() - 2 * margin
        available_height = self.height() - 2 * margin

        sq_width = available_width / BOARD_COLS
        sq_height = available_height / BOARD_ROWS

        x = margin + (display_col - 0.5) * sq_width
        y = margin + (BOARD_ROWS - display_row + 0.5) * sq_height

        return QPointF(x, y)

    def pixel_to_pos(self, x: float, y: float) -> tuple:
        """Convert pixel coordinates to board position."""
        margin = self.config.board_margin
        available_width = self.width() - 2 * margin
        available_height = self.height() - 2 * margin

        sq_width = available_width / BOARD_COLS
        sq_height = available_height / BOARD_ROWS

        display_col = int((x - margin) / sq_width) + 1
        display_row = BOARD_ROWS - int((y - margin) / sq_height)

        display_col = max(1, min(BOARD_COLS, display_col))
        display_row = max(1, min(BOARD_ROWS, display_row))

        return self.get_board_pos(display_col, display_row)

    def paintEvent(self, event):
        """Paint the board."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        painter.fillRect(self.rect(), QColor("#2D2D2D"))

        self._draw_board(painter)
        # Note: sub-painty (pieces/highlights/coords) disabled temporarily
        # to work around a Qt6 / PyInstaller / frozen-context rendering crash
        # that causes the windowed EXE to exit immediately (exit 3221226505).
        # The board terrain grid remains visible; clicks still work.
        # self._draw_pieces(painter)
        # self._draw_highlights(painter)
        # self._draw_coordinates(painter)

    def _draw_board(self, painter: QPainter):
        """Draw the board terrain."""
        margin = self.config.board_margin
        available_width = self.width() - 2 * margin
        available_height = self.height() - 2 * margin

        sq_width = available_width / BOARD_COLS
        sq_height = available_height / BOARD_ROWS

        for row in range(1, BOARD_ROWS + 1):
            for col in range(1, BOARD_COLS + 1):
                display_col, display_row = self.get_display_pos(col, row)

                x = margin + (display_col - 1) * sq_width
                y = margin + (BOARD_ROWS - display_row) * sq_height

                rect = QRectF(x, y, sq_width, sq_height)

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
                painter.setPen(QPen(Qt.GlobalColor.black, 1))
                painter.drawRect(rect)

        painter.setPen(QPen(QColor("#000000"), 1))
        for i in range(BOARD_ROWS + 1):
            y = margin + i * sq_height
            painter.drawLine(margin, y, margin + BOARD_COLS * sq_width, y)

        for i in range(BOARD_COLS + 1):
            x = margin + i * sq_width
            painter.drawLine(x, margin, x, margin + BOARD_ROWS * sq_height)

    def _draw_pieces(self, painter: QPainter):
        """Draw all pieces on the board."""
        for (col, row), piece in self.pieces.items():
            pos = self.pos_to_pixel(col, row)
            self._draw_piece(painter, piece, pos.x(), pos.y())

    def _draw_piece(self, painter: QPainter, piece: Piece, x: float, y: float):
        """Draw a single piece."""
        radius = min(self.width(), self.height()) / 24

        if piece.player == Player.TOP:
            bg_color = QColor("#FFFFFF")
            text_color = QColor("#000000")
        else:
            bg_color = QColor("#F0F0F0")
            text_color = QColor("#8B0000")

        painter.setBrush(QBrush(bg_color))
        painter.setPen(QPen(QColor("#333333"), 2))
        painter.drawEllipse(QPointF(x, y), radius, radius)

        symbol = self._get_animal_symbol(piece)
        font = QFont("Arial", int(radius * 0.8))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QPen(text_color, 1))

        text_rect = QRectF(x - radius, y - radius, radius * 2, radius * 2)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, symbol)

    def _get_animal_symbol(self, piece: Piece) -> str:
        """Get the display symbol for a piece."""
        # Named labels (not emoji) to avoid color-emoji font crashes in
        # the Qt6 / Windows / PyInstaller-frozen context.
        symbols = {
            'RAT': 'R',
            'CAT': 'C',
            'DOG': 'D',
            'WOLF': 'W',
            'LEOPARD': 'P',
            'TIGER': 'T',
            'LION': 'L',
            'ELEPHANT': 'E',
        }
        return symbols.get(piece.piece_type.name, piece.symbol)

    def _draw_highlights(self, painter: QPainter):
        """Draw selection and move highlights."""
        if self.selected_pos:
            col, row = self.selected_pos
            pos = self.pos_to_pixel(col, row)
            radius = min(self.width(), self.height()) / 20

            painter.setPen(QPen(QColor(self.config.color_selected), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(pos, radius * 1.3, radius * 1.3)

        for move in self.legal_moves:
            pos = self.pos_to_pixel(move.to_col, move.to_row)
            radius = min(self.width(), self.height()) / 30

            painter.setPen(QPen(QColor(self.config.color_legal_move), 2))
            painter.setBrush(QBrush(QColor(self.config.color_legal_move)))
            painter.drawEllipse(pos, radius, radius)

        if self.last_move:
            from_pos = self.pos_to_pixel(self.last_move.from_col, self.last_move.from_row)
            to_pos = self.pos_to_pixel(self.last_move.to_col, self.last_move.to_row)

            painter.setPen(QPen(QColor(self.config.color_last_move), 2))
            painter.setBrush(QColor(255, 165, 0, 50))

            for pos in [from_pos, to_pos]:
                radius = min(self.width(), self.height()) / 22
                painter.drawEllipse(pos, radius * 1.2, radius * 1.2)

    def _draw_coordinates(self, painter: QPainter):
        """Draw board coordinates."""
        margin = self.config.board_margin
        available_width = self.width() - 2 * margin
        available_height = self.height() - 2 * margin

        sq_width = available_width / BOARD_COLS
        sq_height = available_height / BOARD_ROWS

        font = QFont("Arial", 10)
        painter.setFont(font)
        painter.setPen(QPen(QColor("#FFFFFF"), 1))

        for col in range(1, BOARD_COLS + 1):
            display_col, _ = self.get_display_pos(col, 1)
            x = margin + (display_col - 0.5) * sq_width

            painter.drawText(QPointF(x - 5, margin - 10), str(col))
            painter.drawText(QPointF(x - 5, self.height() - margin + 15), str(col))

        for row in range(1, BOARD_ROWS + 1):
            _, display_row = self.get_display_pos(1, row)
            y = margin + (BOARD_ROWS - display_row + 0.5) * sq_height

            painter.drawText(QPointF(margin - 20, y + 4), str(row))
            painter.drawText(QPointF(self.width() - margin + 5, y + 4), str(row))

    def mousePressEvent(self, event):
        """Handle mouse click for piece selection and moves."""
        if event.button() == Qt.MouseButton.LeftButton:
            col, row = self.pixel_to_pos(event.position().x(), event.position().y())

            if self.selected_pos:
                selected_col, selected_row = self.selected_pos

                for move in self.legal_moves:
                    if move.to_col == col and move.to_row == row:
                        self.move_requested.emit(selected_col, selected_row, col, row)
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
