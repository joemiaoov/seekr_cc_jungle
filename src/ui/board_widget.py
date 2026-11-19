"""
Board widget module for Jungle (Dou Shou Qi).

Renders the board with the Lacquer & Jade look: pre-rendered gradient terrain
(river with shimmer, sunken trap roundels, cinnabar dens), gold-trimmed land
cells, and animated piece movement. Terrain is cached in an offscreen pixmap
that is only rebuilt on resize/flip/theme change.
"""

import math

from PyQt6.QtWidgets import QWidget
from PyQt6.QtGui import (QPainter, QColor, QPen, QBrush, QFont,
                         QRadialGradient, QLinearGradient, QPixmap,
                         QPolygonF)
from PyQt6.QtCore import (Qt, QRectF, QPointF, pyqtSignal, QVariantAnimation,
                          QEasingCurve)

from src.game.piece import Piece, Player
from src.game.board import (Board, BOARD_COLS, BOARD_ROWS, TOP_DEN, BOTTOM_DEN,
                            TOP_TRAPS, BOTTOM_TRAPS)
from src.game.move import Move
from src.utils.config import Config
from src.ui import theme
from src.ui.pieces import PiecePainter

_ANIM_DURATION_MS = 200


class BoardWidget(QWidget):
    """Widget that renders the Jungle game board."""

    piece_clicked = pyqtSignal(int, int)
    move_requested = pyqtSignal(int, int, int, int)

    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.config = config
        self.board = Board()
        self._painter = PiecePainter()

        self.pieces = {}
        self.selected_pos = None
        self.legal_moves = []
        self.last_move = None
        self.board_flipped = False

        self.setMouseTracking(True)
        self.hover_pos = None
        self._cell_size = 0.0
        self._terrain_cache = None
        self._terrain_cache_key = None

        # --- move animation state ---
        self._anim = None
        self._anim_progress = 1.0
        self._anim_from = None          # board coords (col, row)
        self._anim_to = None
        self._anim_piece = None
        self._anim_captured_piece = None
        self._anim_captured_pos = None

        self.setMinimumSize(420, 540)

    # ------------------------------------------------------------------
    # Public API used by the main window
    # ------------------------------------------------------------------
    def set_pieces(self, pieces: dict):
        self.pieces = pieces
        self.update()

    def animate_move(self, from_col, from_row, to_col, to_row, pieces_after,
                     captured=None):
        """Apply the post-move piece set and animate the moving piece.

        ``captured`` is the Piece that was removed by the move, if any.
        """
        moving = pieces_after.get((to_col, to_row))
        if moving is None:
            self.pieces = pieces_after
            self.update()
            return

        self._anim_from = (from_col, from_row)
        self._anim_to = (to_col, to_row)
        self._anim_piece = moving
        self._anim_captured_piece = captured
        self._anim_captured_pos = (to_col, to_row) if captured is not None else None
        self._anim_progress = 0.0

        self.pieces = dict(pieces_after)
        del self.pieces[(to_col, to_row)]
        self.update()

        if self._anim is not None:
            self._anim.stop()
        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(_ANIM_DURATION_MS)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(self._on_anim_frame)
        anim.finished.connect(self._on_anim_finished)
        self._anim = anim
        anim.start()

    def is_animating(self) -> bool:
        return self._anim is not None and self._anim.state() == self._anim.State.Running

    def _on_anim_frame(self, value):
        self._anim_progress = float(value)
        self.update()

    def _on_anim_finished(self):
        if self._anim_piece is not None and self._anim_to is not None:
            self.pieces[self._anim_to] = self._anim_piece
        self._anim = None
        self._anim_piece = None
        self._anim_from = None
        self._anim_to = None
        self._anim_captured_piece = None
        self._anim_captured_pos = None
        self._anim_progress = 1.0
        self.update()

    def set_selected(self, col: int, row: int):
        self.selected_pos = (col, row)
        self.update()

    def clear_selection(self):
        self.selected_pos = None
        self.update()

    def set_legal_moves(self, moves: list):
        self.legal_moves = moves
        self.update()

    def set_last_move(self, move: Move):
        self.last_move = move
        self.update()

    def set_board_flipped(self, flipped: bool):
        if self.board_flipped != bool(flipped):
            self.board_flipped = bool(flipped)
            self._terrain_cache_key = None
            self.update()
    # ------------------------------------------------------------------
    # Coordinate conversion
    # ------------------------------------------------------------------
    def get_display_pos(self, col: int, row: int) -> tuple:
        if self.board_flipped:
            return (BOARD_COLS + 1 - col, BOARD_ROWS + 1 - row)
        return (col, row)

    def get_board_pos(self, display_col: int, display_row: int) -> tuple:
        if self.board_flipped:
            return (BOARD_COLS + 1 - display_col, BOARD_ROWS + 1 - display_row)
        return (display_col, display_row)

    def _board_geometry(self):
        margin = self.config.board_margin
        available_width = max(1.0, self.width() - 2 * margin)
        available_height = max(1.0, self.height() - 2 * margin)
        cell = min(available_width / BOARD_COLS, available_height / BOARD_ROWS)
        board_x = margin + (available_width - cell * BOARD_COLS) / 2
        board_y = margin + (available_height - cell * BOARD_ROWS) / 2
        return board_x, board_y, cell

    def pos_to_pixel(self, col: int, row: int) -> QPointF:
        display_col, display_row = self.get_display_pos(col, row)
        board_x, board_y, cell = self._board_geometry()
        self._cell_size = cell
        x = board_x + (display_col - 0.5) * cell
        y = board_y + (BOARD_ROWS - display_row + 0.5) * cell
        return QPointF(x, y)

    def pixel_to_pos(self, x: float, y: float) -> tuple:
        board_x, board_y, cell = self._board_geometry()
        display_col = int((x - board_x) / cell) + 1
        display_row = BOARD_ROWS - int((y - board_y) / cell)
        display_col = max(1, min(BOARD_COLS, display_col))
        display_row = max(1, min(BOARD_ROWS, display_row))
        return self.get_board_pos(display_col, display_row)

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
    def resizeEvent(self, event):
        self._terrain_cache_key = None
        self._painter.clear_cache()
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        bg = QRadialGradient(self.width() / 2, self.height() / 2,
                             max(self.width(), self.height()) * 0.75)
        bg.setColorAt(0.0, QColor(theme.PANEL_RAISED))
        bg.setColorAt(1.0, QColor(theme.INK))
        painter.fillRect(self.rect(), QBrush(bg))

        terrain = self._terrain_pixmap()
        if terrain is not None:
            painter.drawPixmap(0, 0, terrain)

        self._draw_highlights(painter)
        self._draw_pieces(painter)
        self._draw_coordinates(painter)
        painter.end()
    # --- cached terrain -------------------------------------------------
    def _terrain_pixmap(self) -> QPixmap:
        key = (self.width(), self.height(), self.board_flipped)
        if self._terrain_cache_key == key and self._terrain_cache is not None:
            return self._terrain_cache

        pixmap = QPixmap(max(1, self.width()), max(1, self.height()))
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        board_x, board_y, cell = self._board_geometry()
        grid_w = cell * BOARD_COLS
        grid_h = cell * BOARD_ROWS

        frame_pad = max(10.0, cell * 0.16)
        outer = QRectF(board_x - frame_pad, board_y - frame_pad,
                       grid_w + 2 * frame_pad, grid_h + 2 * frame_pad)
        self._draw_carved_frame(painter, outer, frame_pad)

        for row in range(1, BOARD_ROWS + 1):
            for col in range(1, BOARD_COLS + 1):
                self._paint_cell(painter, col, row, board_x, board_y, cell)

        self._paint_river(painter, board_x, board_y, cell)
        for (col, row) in TOP_TRAPS:
            self._paint_trap(painter, col, row, board_x, board_y, cell)
        for (col, row) in BOTTOM_TRAPS:
            self._paint_trap(painter, col, row, board_x, board_y, cell)
        self._paint_den(painter, TOP_DEN, board_x, board_y, cell)
        self._paint_den(painter, BOTTOM_DEN, board_x, board_y, cell)

        pen = QPen(QColor(theme.GOLD), max(1.5, cell * 0.018))
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(board_x, board_y, grid_w, grid_h))

        painter.end()
        self._terrain_cache = pixmap
        self._terrain_cache_key = key
        return pixmap

    def _draw_carved_frame(self, painter, outer, pad):
        shadow = QRectF(outer)
        shadow.translate(0, max(2.0, pad * 0.18))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 120))
        painter.drawRoundedRect(shadow, pad * 0.55, pad * 0.55)

        grad = QLinearGradient(outer.topLeft(), outer.bottomLeft())
        grad.setColorAt(0.0, QColor('#2a2016'))
        grad.setColorAt(0.12, QColor('#3d2f21'))
        grad.setColorAt(0.5, QColor('#241a12'))
        grad.setColorAt(0.88, QColor('#33271c'))
        grad.setColorAt(1.0, QColor('#1a130d'))
        painter.setBrush(QBrush(grad))
        painter.drawRoundedRect(outer, pad * 0.55, pad * 0.55)

        inset = pad * 0.34
        inner = outer.adjusted(inset, inset, -inset, -inset)
        painter.setPen(QPen(QColor(theme.GOLD_DIM), max(1.0, pad * 0.10)))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(inner, pad * 0.3, pad * 0.3)

        painter.setPen(QPen(QColor(theme.GOLD), max(1.2, pad * 0.06)))
        highlight = outer.adjusted(inset * 0.45, inset * 0.45,
                                   -inset * 0.45, -inset * 0.45)
        painter.drawRoundedRect(highlight, pad * 0.4, pad * 0.4)

        r = pad * 0.34
        for cx, cy in ((outer.left(), outer.top()), (outer.right(), outer.top()),
                       (outer.left(), outer.bottom()), (outer.right(), outer.bottom())):
            diamond = QPolygonF([
                QPointF(cx, cy - r), QPointF(cx + r, cy),
                QPointF(cx, cy + r), QPointF(cx - r, cy),
            ])
            dgrad = QRadialGradient(QPointF(cx, cy), r)
            dgrad.setColorAt(0.0, QColor(theme.GOLD_BRIGHT))
            dgrad.setColorAt(0.7, QColor(theme.GOLD))
            dgrad.setColorAt(1.0, QColor(theme.GOLD_DEEP))
            painter.setPen(QPen(QColor('#2a2110'), 1))
            painter.setBrush(QBrush(dgrad))
            painter.drawPolygon(diamond)
            painter.setBrush(QColor(theme.GOLD_DEEP))
            painter.drawEllipse(QPointF(cx, cy), r * 0.28, r * 0.28)

    def _cell_rect(self, col, row, board_x, board_y, cell):
        display_col, display_row = self.get_display_pos(col, row)
        x = board_x + (display_col - 1) * cell
        y = board_y + (BOARD_ROWS - display_row) * cell
        return QRectF(x, y, cell, cell)

    def _paint_cell(self, painter, col, row, board_x, board_y, cell):
        terrain = self.board.get_terrain(col, row)
        rect = self._cell_rect(col, row, board_x, board_y, cell)

        if terrain.value == 'river':
            return
        if terrain.value == 'den':
            base = QLinearGradient(rect.topLeft(), rect.bottomRight())
            base.setColorAt(0.0, QColor('#2c3a33'))
            base.setColorAt(1.0, QColor('#22302a'))
            painter.fillRect(rect, base)
            return

        light = (col + row) % 2 == 0
        top = QColor(theme.LAND_LIGHT if light else theme.LAND_DARK)
        bottom = QColor(top).darker(118)
        grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        grad.setColorAt(0.0, top)
        grad.setColorAt(1.0, bottom)
        painter.fillRect(rect, QBrush(grad))

        if terrain.value == 'trap':
            painter.fillRect(rect.adjusted(cell * 0.06, cell * 0.06,
                                           -cell * 0.06, -cell * 0.06),
                             QColor(0, 0, 0, 45))

    def _paint_river(self, painter, board_x, board_y, cell):
        river_cells = [(c, r) for c in (2, 3, 5, 6) for r in (4, 5, 6)]
        rects = [self._cell_rect(c, r, board_x, board_y, cell) for c, r in river_cells]
        x0 = min(r.left() for r in rects)
        x1 = max(r.right() for r in rects)
        y0 = min(r.top() for r in rects)
        y1 = max(r.bottom() for r in rects)

        river = QRectF(x0, y0, x1 - x0, y1 - y0)
        grad = QLinearGradient(river.topLeft(), river.bottomLeft())
        grad.setColorAt(0.0, QColor(theme.RIVER_MID))
        grad.setColorAt(0.18, QColor(theme.RIVER_DEEP))
        grad.setColorAt(0.38, QColor('#17373f'))
        grad.setColorAt(0.5, QColor(theme.RIVER_MID))
        grad.setColorAt(0.62, QColor('#17373f'))
        grad.setColorAt(0.82, QColor(theme.RIVER_DEEP))
        grad.setColorAt(1.0, QColor(theme.RIVER_MID))
        painter.fillRect(river, QBrush(grad))

        painter.setClipRect(river)
        for k in range(6):
            y_base = river.top() + river.height() * (0.12 + k * 0.15)
            amp = cell * 0.045
            pen = QPen(QColor(47, 111, 122, 110), max(1.0, cell * 0.012))
            painter.setPen(pen)
            steps = 48
            prev = None
            for i in range(steps + 1):
                t = i / steps
                x = river.left() + t * river.width()
                y = y_base + math.sin(t * math.pi * 4 + k * 1.7) * amp
                pt = QPointF(x, y)
                if prev is not None:
                    painter.drawLine(prev, pt)
                prev = pt
        painter.setClipping(False)

        painter.setPen(QPen(QColor(theme.GOLD_DEEP), max(1.0, cell * 0.015)))
        painter.drawLine(QPointF(river.left(), river.top()),
                         QPointF(river.right(), river.top()))
        painter.drawLine(QPointF(river.left(), river.bottom()),
                         QPointF(river.right(), river.bottom()))
    def _paint_trap(self, painter, col, row, board_x, board_y, cell):
        rect = self._cell_rect(col, row, board_x, board_y, cell)
        cx, cy = rect.center().x(), rect.center().y()
        r = cell * 0.33

        well = QRadialGradient(cx, cy, r)
        well.setColorAt(0.0, QColor('#05070a'))
        well.setColorAt(0.72, QColor(theme.TRAP_FILL))
        well.setColorAt(1.0, QColor('#3a2c1c'))
        painter.setBrush(QBrush(well))
        painter.setPen(QPen(QColor('#0b0f0d'), 1.5))
        painter.drawEllipse(QPointF(cx, cy), r, r)

        pen = QPen(QColor(theme.TRAP_RING), max(1.6, cell * 0.028),
                   Qt.PenStyle.DashLine)
        pen.setDashPattern([4.0, 2.6])
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), r * 0.72, r * 0.72)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.TRAP_RING))
        painter.drawEllipse(QPointF(cx, cy), r * 0.12, r * 0.12)

    def _paint_den(self, painter, den_pos, board_x, board_y, cell):
        col, row = den_pos
        rect = self._cell_rect(col, row, board_x, board_y, cell)
        cx, cy = rect.center().x(), rect.center().y()
        r = cell * 0.36

        outer = QRadialGradient(cx, cy, r * 1.15)
        outer.setColorAt(0.0, QColor(theme.DEN_HI))
        outer.setColorAt(0.75, QColor(theme.DEN_FILL))
        outer.setColorAt(1.0, QColor('#2a0d07'))
        painter.setBrush(QBrush(outer))
        painter.setPen(QPen(QColor('#1a0a06'), 1.5))
        painter.drawEllipse(QPointF(cx, cy), r, r)

        painter.setPen(QPen(QColor(theme.DEN_RING), max(1.8, cell * 0.032)))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), r * 0.78, r * 0.78)

        painter.setPen(QColor(theme.GOLD_BRIGHT))
        font = QFont(theme.FONT_CJK)
        font.setBold(True)
        font.setPixelSize(int(cell * 0.34))
        painter.setFont(font)
        painter.drawText(QRectF(cx - r, cy - r, 2 * r, 2 * r),
                         int(Qt.AlignmentFlag.AlignCenter), '穴')

    def _draw_highlights(self, painter):
        cell = self._cell_size or min(self.width(), self.height()) / max(BOARD_COLS, BOARD_ROWS)
        board_x, board_y, _ = self._board_geometry()

        if self.last_move:
            pen = QPen(QColor(theme.LAST_MOVE), max(2.0, cell * 0.035))
            painter.setPen(pen)
            painter.setBrush(QColor(224, 166, 60, 46))
            for c, r in ((self.last_move.from_col, self.last_move.from_row),
                         (self.last_move.to_col, self.last_move.to_row)):
                rect = self._cell_rect(c, r, board_x, board_y, cell)
                inset = cell * 0.07
                painter.drawRoundedRect(rect.adjusted(inset, inset, -inset, -inset),
                                        cell * 0.12, cell * 0.12)

        if self.hover_pos and not self.is_animating():
            hc, hr = self.hover_pos
            rect = self._cell_rect(hc, hr, board_x, board_y, cell)
            grad = QRadialGradient(rect.center(), cell * 0.62)
            grad.setColorAt(0.0, QColor(212, 175, 55, 60))
            grad.setColorAt(1.0, QColor(212, 175, 55, 0))
            painter.fillRect(rect, QBrush(grad))

        if self.selected_pos:
            col, row = self.selected_pos
            pos = self.pos_to_pixel(col, row)
            r = cell * 0.42
            glow = QRadialGradient(pos, r * 1.35)
            glow.setColorAt(0.72, QColor(255, 216, 102, 0))
            glow.setColorAt(0.88, QColor(255, 216, 102, 110))
            glow.setColorAt(1.0, QColor(255, 216, 102, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(glow))
            painter.drawEllipse(pos, r * 1.35, r * 1.35)
            painter.setPen(QPen(QColor(theme.SELECT), max(2.5, cell * 0.035)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(pos, r, r)

        for move in self.legal_moves:
            pos = self.pos_to_pixel(move.to_col, move.to_row)
            target = self.pieces.get((move.to_col, move.to_row))
            if target is not None:
                pen = QPen(QColor(theme.CAPTURE_RING), max(2.5, cell * 0.035))
                painter.setPen(pen)
                painter.setBrush(QColor(226, 87, 76, 46))
                painter.drawEllipse(pos, cell * 0.40, cell * 0.40)
                continue
            r = cell * 0.13
            dot = QRadialGradient(pos, r * 1.6)
            dot.setColorAt(0.0, QColor(theme.GOLD_BRIGHT))
            dot.setColorAt(0.55, QColor(theme.LEGAL_DOT))
            dot.setColorAt(1.0, QColor(theme.LEGAL_DOT))
            painter.setPen(QPen(QColor(theme.LEGAL_DOT_EDGE), 1.2))
            painter.setBrush(QBrush(dot))
            painter.drawEllipse(pos, r, r)
    def _draw_pieces(self, painter):
        cell = self._cell_size or min(self.width(), self.height()) / max(BOARD_COLS, BOARD_ROWS)
        size = max(16, int(cell * 0.86))

        # Fading captured piece, if any
        if self._anim_captured_piece is not None and self._anim_captured_pos is not None:
            pos = self.pos_to_pixel(*self._anim_captured_pos)
            alpha = int(255 * max(0.0, 1.0 - self._anim_progress * 1.15))
            pixmap = self._painter.piece_pixmap(self._anim_captured_piece.piece_type,
                                                self._anim_captured_piece.player,
                                                size)
            painter.setOpacity(max(0.0, alpha / 255.0))
            scale = 1.0 + 0.25 * self._anim_progress
            scaled = pixmap.scaled(int(size * scale), int(size * scale),
                                   Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(int(pos.x() - scaled.width() / 2),
                               int(pos.y() - scaled.height() / 2), scaled)
            painter.setOpacity(1.0)

        for (col, row), piece in self.pieces.items():
            pos = self.pos_to_pixel(col, row)
            pixmap = self._painter.piece_pixmap(piece.piece_type, piece.player, size)
            painter.drawPixmap(int(pos.x() - size / 2), int(pos.y() - size / 2), pixmap)

        if self._anim_piece is not None and self._anim_from and self._anim_to:
            start = self.pos_to_pixel(*self._anim_from)
            end = self.pos_to_pixel(*self._anim_to)
            t = self._anim_progress
            # Slight arc: lift the piece off the board mid-flight
            arc = math.sin(math.pi * t) * cell * 0.18
            x = start.x() + (end.x() - start.x()) * t
            y = start.y() + (end.y() - start.y()) * t - arc
            pixmap = self._painter.piece_pixmap(self._anim_piece.piece_type,
                                                self._anim_piece.player, size)
            painter.drawPixmap(int(x - size / 2), int(y - size / 2), pixmap)

    def _draw_coordinates(self, painter):
        if self.width() < 720:
            return
        board_x, board_y, cell = self._board_geometry()
        margin = self.config.board_margin

        font = QFont(theme.FONT_SERIF)
        font.setPointSize(9)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QPen(QColor(theme.GOLD), 1))

        for col in range(1, BOARD_COLS + 1):
            display_col, _ = self.get_display_pos(col, 1)
            x = board_x + (display_col - 0.5) * cell
            painter.drawText(QPointF(x - 4, board_y - 8), str(col))
            painter.drawText(QPointF(x - 4,
                                     board_y + BOARD_ROWS * cell + cell * 0.30),
                             str(col))

        for row in range(1, BOARD_ROWS + 1):
            _, display_row = self.get_display_pos(1, row)
            y = board_y + (BOARD_ROWS - display_row + 0.5) * cell
            painter.drawText(QPointF(board_x - margin * 0.62, y + 4), str(row))
            painter.drawText(QPointF(board_x + BOARD_COLS * cell + margin * 0.30,
                                     y + 4), str(row))

    # ------------------------------------------------------------------
    # Mouse handling
    # ------------------------------------------------------------------
    def mousePressEvent(self, event):
        if self.is_animating():
            return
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
        col, row = self.pixel_to_pos(event.position().x(), event.position().y())
        if (col, row) != self.hover_pos:
            self.hover_pos = (col, row)
            self.update()

    def leaveEvent(self, event):
        self.hover_pos = None
        self.update()
