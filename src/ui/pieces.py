"""Piece painting for the Lacquer & Jade theme.

Paints each piece as a cached radial-gradient disc: dark rim, coloured face
(jade for the bottom player, cinnabar for the top player), a gold ring, a
specular highlight, the animal glyph and a small rank numeral. Pixmaps are
cached by (piece type, side, pixel size) so a full board repaint costs
almost nothing.
"""

from typing import Dict, Tuple

from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import (QPixmap, QPainter, QPainterPath, QRadialGradient,
                         QLinearGradient, QColor, QPen, QBrush, QFont)

from src.game.piece import PieceType, Player
from src.ui import theme

EMOJI = {
    PieceType.RAT: '🐭',
    PieceType.CAT: '🐱',
    PieceType.DOG: '🐶',
    PieceType.WOLF: '🐺',
    PieceType.LEOPARD: '🐆',
    PieceType.TIGER: '🐯',
    PieceType.LION: '🦁',
    PieceType.ELEPHANT: '🐘',
}

RANK_NUMERAL = {
    PieceType.RAT: '1',
    PieceType.CAT: '2',
    PieceType.DOG: '3',
    PieceType.WOLF: '4',
    PieceType.LEOPARD: '5',
    PieceType.TIGER: '6',
    PieceType.LION: '7',
    PieceType.ELEPHANT: '8',
}


class PiecePainter:
    """Renders cached piece pixmaps."""

    def __init__(self):
        self._cache: Dict[Tuple[PieceType, Player, int], QPixmap] = {}

    def clear_cache(self):
        self._cache.clear()

    def piece_pixmap(self, piece_type: PieceType, player: Player,
                      size: int) -> QPixmap:
        key = (piece_type, player, size)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        pixmap = self._render(piece_type, player, size)
        self._cache[key] = pixmap
        return pixmap

    # ------------------------------------------------------------------
    def _render(self, piece_type: PieceType, player: Player,
                size: int) -> QPixmap:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        s = float(size)
        cx, cy = s / 2.0, s / 2.0
        radius = s * 0.46

        if player == Player.TOP:
            face, face_hi, rim = theme.TOP_FACE, theme.TOP_FACE_HI, theme.TOP_RIM
            gold_rim = theme.TOP_GOLD_RIM
        else:
            face, face_hi, rim = theme.BOTTOM_FACE, theme.BOTTOM_FACE_HI, theme.BOTTOM_RIM
            gold_rim = theme.BOTTOM_GOLD_RIM

        # --- Drop shadow / depth ring (outer rim) ---
        rim_grad = QRadialGradient(cx, cy, radius, cx, cy, radius)
        rim_grad.setColorAt(0.0, QColor(face_hi))
        rim_grad.setColorAt(0.78, QColor(face))
        rim_grad.setColorAt(0.94, QColor(rim))
        rim_grad.setColorAt(1.0, QColor("#050b09"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(rim_grad))
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        # --- Face: radial gradient, highlight offset upper-left ---
        face_r = radius * 0.80
        face_grad = QRadialGradient(cx - face_r * 0.35, cy - face_r * 0.4,
                                    face_r * 1.35)
        face_grad.setColorAt(0.0, QColor(face_hi))
        face_grad.setColorAt(0.55, QColor(face))
        face_grad.setColorAt(1.0, QColor(rim))
        painter.setBrush(QBrush(face_grad))
        painter.drawEllipse(QPointF(cx, cy), face_r, face_r)

        # --- Gold ring between rim and face ---
        ring_pen = QPen(QColor(gold_rim), max(1.5, s * 0.028))
        painter.setPen(ring_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        ring_r = (radius + face_r) / 2.0
        painter.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        # --- Fine inner gold hairline ---
        hair = QPen(QColor(theme.GOLD_BRIGHT), max(1.0, s * 0.008))
        hair.setColor(QColor(240, 208, 96, 190))
        painter.setPen(hair)
        painter.drawEllipse(QPointF(cx, cy), face_r * 0.97, face_r * 0.97)

        # --- Specular highlight (soft ellipse, upper left) ---
        spec = QRadialGradient(cx - face_r * 0.35, cy - face_r * 0.45,
                               face_r * 0.75)
        spec.setColorAt(0.0, QColor(255, 255, 255, 95))
        spec.setColorAt(0.6, QColor(255, 255, 255, 22))
        spec.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(spec))
        painter.drawEllipse(QPointF(cx, cy), face_r, face_r)

        # --- Animal glyph with soft shadow ---
        glyph = EMOJI.get(piece_type, '?')
        glyph_size = int(s * 0.46)
        font = QFont("Segoe UI Emoji")
        font.setPixelSize(glyph_size)
        painter.setFont(font)
        glyph_rect = QRectF(0, cy - s * 0.34, s, s * 0.56)
        painter.setPen(QColor(0, 0, 0, 150))
        painter.drawText(glyph_rect.translated(0, s * 0.018),
                         int(Qt.AlignmentFlag.AlignCenter), glyph)
        painter.setPen(QColor(theme.PIECE_TEXT))
        painter.drawText(glyph_rect, int(Qt.AlignmentFlag.AlignCenter), glyph)

        # --- Rank numeral, bottom-right, cream on a small dark disc ---
        numeral = RANK_NUMERAL.get(piece_type, "?")
        badge_r = s * 0.115
        bx = cx + face_r * 0.62
        by = cy + face_r * 0.62
        badge_grad = QRadialGradient(bx, by - badge_r * 0.3, badge_r * 1.2)
        badge_grad.setColorAt(0.0, QColor("#2a2118"))
        badge_grad.setColorAt(1.0, QColor("#120d07"))
        painter.setPen(QPen(QColor(gold_rim), max(1.0, s * 0.012)))
        painter.setBrush(QBrush(badge_grad))
        painter.drawEllipse(QPointF(bx, by), badge_r, badge_r)

        num_font = QFont(theme.FONT_SERIF)
        num_font.setBold(True)
        num_font.setPixelSize(int(s * 0.16))
        painter.setFont(num_font)
        painter.setPen(QColor(theme.PIECE_TEXT))
        painter.drawText(QRectF(bx - badge_r, by - badge_r,
                                badge_r * 2, badge_r * 2),
                         int(Qt.AlignmentFlag.AlignCenter), numeral)

        painter.end()
        return pixmap
