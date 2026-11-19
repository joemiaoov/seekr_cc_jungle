"""Lacquer & Jade theme for the Jungle UI.

Single source of truth for the look and feel: colours, gradients, font
families and the Qt stylesheets used by the main window, side panel and
board. Nothing here is user-configurable — user-settable settings live in
``src.utils.config.Config``.

The palette: deep charcoal-jade panels, warm cream text, gold trim,
rubbed-jade board, cinnabar-red (TOP) and jade-green (BOTTOM) pieces.
"""

from PyQt6.QtGui import QColor

# ---------------------------------------------------------------------------
# Core palette
# ---------------------------------------------------------------------------

INK = "#0d1512"            # deepest background shadow
PANEL = "#15211d"          # charcoal-jade panel fill
PANEL_ALT = "#1b2a26"      # slightly lighter panel (cards)
PANEL_RAISED = "#22332e"   # raised card / hover
PANEL_SUNKEN = "#101a17"   # inset areas (move list)

GOLD = "#d4af37"
GOLD_BRIGHT = "#f0d060"
GOLD_DIM = "#8a7330"
GOLD_DEEP = "#5e4f1e"

CREAM = "#f3e9d2"          # warm cream text
CREAM_DIM = "#b9ac8f"      # dimmed cream for secondary text

# Board
BOARD_BG = "#0f1a16"       # table felt behind the board
LAND_LIGHT = "#3a5a4f"     # jade-light land cell
LAND_DARK = "#314f45"      # jade-dark land cell
LAND_EDGE = "#243a33"      # grid line / cell seam
RIVER_DEEP = "#10333a"     # river gradient, deep end
RIVER_MID = "#1b4a52"      # river gradient, middle
RIVER_SHIMMER = "#2f6f7a"  # river highlight line
TRAP_FILL = "#241a12"      # trap roundel fill (sunken)
TRAP_RING = "#c9a437"      # trap dashed ring (gold)
DEN_FILL = "#5e1f14"       # den disc (dark cinnabar)
DEN_HI = "#8a2f1d"         # den disc highlight
DEN_RING = GOLD

# Pieces
TOP_FACE = "#8f2b1e"       # cinnabar face (top / AI)
TOP_FACE_HI = "#b8483a"    # cinnabar highlight
TOP_RIM = "#5d1a12"        # cinnabar rim (dark)
BOTTOM_FACE = "#1f6b46"    # jade face (bottom / player)
BOTTOM_FACE_HI = "#338a5d"  # jade highlight
BOTTOM_RIM = "#123b26"     # jade rim (dark)
PIECE_TEXT = "#f6efdd"     # animal label cream
PIECE_TEXT_SHADOW = "#1a0f08"
TOP_GOLD_RIM = "#d8c26a"   # "pale bronze" rim for TOP pieces
BOTTOM_GOLD_RIM = GOLD     # bright gold rim for BOTTOM pieces

# Selection / highlights
SELECT = "#ffd866"         # selected piece ring
LEGAL_DOT = "#e7c65a"      # legal-move dot fill
LEGAL_DOT_EDGE = "#7a6420" # legal-move dot edge
LAST_MOVE = "#e0a63c"      # last-move marker
CAPTURE_RING = "#e2574c"   # capturable-enemy ring
HOVER_GLOW = "#d4af37"

# Status hues
OK_GREEN = "#7dd6a4"
WARN_AMBER = "#e8b34b"
INFO_BLUE = "#7fb4d8"
DANGER = "#e2604f"

# Fonts
FONT_UI = "Segoe UI"
FONT_SERIF = "Georgia"
FONT_CJK = "Microsoft YaHei"

EMOJI_FONT = '"Segoe UI Emoji", "Segoe UI Symbol", "Noto Color Emoji"'


def qcol(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if alpha < 255:
        c.setAlpha(alpha)
    return c


# ---------------------------------------------------------------------------
# Stylesheets
# ---------------------------------------------------------------------------

def app_stylesheet() -> str:
    """Global Qt stylesheet applied to the whole application."""
    return f"""
    QMainWindow {{ background: {INK}; }}
    QToolTip {{
        background: {PANEL_ALT};
        color: {CREAM};
        border: 1px solid {GOLD_DIM};
        border-radius: 4px;
        padding: 4px 8px;
    }}
    """


def window_stylesheet() -> str:
    return f"""
    QMainWindow {{
        background: {INK};
    }}
    QMenuBar {{
        background: {PANEL};
        color: {CREAM};
        border-bottom: 1px solid {GOLD_DEEP};
        padding: 2px 8px;
    }}
    QMenuBar::item:selected {{ background: {PANEL_RAISED}; }}
    QMenuBar::item:pressed {{ background: {GOLD_DEEP}; }}
    QMenu {{
        background: {PANEL_ALT};
        color: {CREAM};
        border: 1px solid {GOLD_DIM};
        padding: 4px;
    }}
    QMenu::item {{ padding: 4px 18px 4px 18px; }}
    QMenu::item:selected {{ background: {GOLD_DEEP}; }}
    QStatusBar {{
        background: {PANEL};
        color: {CREAM_DIM};
        border-top: 1px solid {GOLD_DEEP};
        padding: 3px 10px;
    }}
    """


def toolbar_stylesheet() -> str:
    return f"""
    QFrame#toolbar {{
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 {PANEL_RAISED}, stop:1 {PANEL});
        border: none;
        border-bottom: 1px solid {GOLD_DEEP};
    }}
    QLabel#appTitle {{
        color: {GOLD};
        font-family: "{FONT_SERIF}", serif;
        font-size: 15pt;
        font-weight: 700;
    }}
    QLabel#appSubtitle {{
        color: {CREAM_DIM};
        font-size: 8pt;
    }}
    """


def dialog_stylesheet() -> str:
    """Style for QMessageBox-style dialogs (rules, about, game over)."""
    return f"""
    QMessageBox {{
        background: {PANEL_ALT};
    }}
    QMessageBox QLabel {{
        color: {CREAM};
        font-size: 10pt;
    }}
    QMessageBox QPushButton {{
        background: {PANEL_RAISED};
        color: {CREAM};
        border: 1px solid {GOLD_DIM};
        border-radius: 6px;
        padding: 6px 18px;
        min-width: 90px;
    }}
    QMessageBox QPushButton:hover {{
        border-color: {GOLD};
        color: {GOLD_BRIGHT};
    }}
    QMessageBox QPushButton:default {{
        background: {GOLD_DEEP};
        border-color: {GOLD};
        color: {GOLD_BRIGHT};
    }}
    """


def card_stylesheet(object_name: str) -> str:
    return f"""
    QFrame#{object_name} {{
        background: {PANEL_ALT};
        border: 1px solid {GOLD_DEEP};
        border-radius: 10px;
    }}
    """


def primary_button_qss(object_name: str = "primaryBtn") -> str:
    return f"""
    QPushButton#{object_name} {{
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 {GOLD_BRIGHT}, stop:0.5 {GOLD}, stop:1 #b08d2a);
        color: #241a05;
        border: 1px solid #6e5a17;
        border-radius: 8px;
        padding: 9px 16px;
        font-weight: 700;
        font-size: 10pt;
    }}
    QPushButton#{object_name}:hover {{
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #ffe98a, stop:0.5 {GOLD_BRIGHT}, stop:1 {GOLD});
    }}
    QPushButton#{object_name}:pressed {{
        background: {GOLD_DIM};
    }}
    """


def tool_button_qss(object_name: str) -> str:
    return f"""
    QPushButton#{object_name} {{
        background: {PANEL_RAISED};
        color: {CREAM};
        border: 1px solid {GOLD_DEEP};
        border-radius: 6px;
        padding: 6px 10px;
        font-size: 9pt;
    }}
    QPushButton#{object_name}:hover {{
        border-color: {GOLD};
        color: {GOLD_BRIGHT};
    }}
    QPushButton#{object_name}:checked {{
        background: {GOLD_DEEP};
        border-color: {GOLD};
        color: {GOLD_BRIGHT};
    }}
    """


def radio_pill_qss(object_name: str = "difficultyPill") -> str:
    return f"""
    QPushButton#{object_name} {{
        background: {PANEL_SUNKEN};
        color: {CREAM_DIM};
        border: 1px solid {GOLD_DEEP};
        padding: 6px 0px;
        font-size: 9pt;
        font-weight: 600;
    }}
    QPushButton#{object_name}:checked {{
        background: {GOLD_DEEP};
        border-color: {GOLD};
        color: {GOLD_BRIGHT};
    }}
    QPushButton#{object_name}:hover {{
        color: {CREAM};
    }}
    QPushButton#{object_name}:disabled {{
        color: #5a564a;
        border-color: #3a352c;
    }}
    """


def list_stylesheet(object_name: str = "moveList") -> str:
    return f"""
    QListWidget#{object_name} {{
        background: {PANEL_SUNKEN};
        border: 1px solid {GOLD_DEEP};
        border-radius: 6px;
        color: {CREAM};
        font-family: "Consolas", monospace;
        font-size: 9pt;
        outline: 0;
    }}
    QListWidget#{object_name}::item {{
        padding: 3px 6px;
        border-bottom: 1px solid #1e2b27;
    }}
    QListWidget#{object_name}::item:alternate {{
        background: #152019;
    }}
    QListWidget#{object_name}::item:selected {{
        background: {GOLD_DEEP};
        color: {GOLD_BRIGHT};
    }}
    """


def scrollbar_qss() -> str:
    return f"""
    QScrollBar:vertical {{
        background: {PANEL_SUNKEN};
        width: 10px;
        border: none;
        margin: 0;
    }}
    QScrollBar::handle:vertical {{
        background: {GOLD_DEEP};
        border-radius: 5px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {GOLD_DIM}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
    """
