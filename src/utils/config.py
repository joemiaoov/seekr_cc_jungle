"""
Configuration module for Jungle game.
Application settings and constants.
"""

from dataclasses import dataclass
from typing import Optional
import json
import os


@dataclass
class Config:
    """Application configuration."""

    # Window settings
    window_width: int = 1100
    window_height: int = 760
    min_window_width: int = 700
    min_window_height: int = 600

    # Board settings
    board_margin: int = 36
    square_size: int = 60

    # Colors — Jungle theme
    color_board_bg: str = "#2b3a42"        # dark slate board background
    color_land_light: str = "#e6d3a7"     # light sand
    color_land_dark: str = "#d4b982"      # darker sand
    color_river: str = "#4178ce"          # river blue
    color_river_center: str = "#2a6bb8"   # deeper river center
    color_trap: str = "#8b4513"           # saddle brown
    color_trap_center: str = "#a0522d"    # darker trap center
    color_den: str = "#c0392b"            # brick red den
    color_den_center: str = "#a93226"     # deeper den
    color_grid: str = "#1a252f"           # dark grid lines

    # Piece colors — TOP = blue, BOTTOM = red (obvious contrast)
    color_top_piece: str = "#3b82f6"        # blue (AI / Top player)
    color_top_piece_text: str = "#ffffff"
    color_top_icon: str = "#0f172a"     # deep dark icon against blue
    color_bottom_piece: str = "#ef4444"     # red (Human / Bottom player)
    color_bottom_piece_text: str = "#ffffff"
    color_bottom_icon: str = "#0f172a"  # deep dark icon against red
    color_piece_outline: str = "#1e293b"

    # Highlight colors
    color_selected: str = "#ffd43b"       # amber
    color_legal_move: str = "#22c55e"     # green
    color_last_move: str = "#f59e0b"      # amber-orange
    color_hover: str = "#cbd5e1"          # slate

    # Game settings
    default_difficulty: str = "medium"
    human_first: bool = True
    board_flipped: bool = False

    # AI settings
    ai_enabled: bool = True
    ai_think_time: float = 1.0

    def save(self, path: str):
        """Save configuration to file."""
        data = {
            "window_width": self.window_width,
            "window_height": self.window_height,
            "default_difficulty": self.default_difficulty,
            "human_first": self.human_first,
            "board_flipped": self.board_flipped,
        }
        with open(path, 'w') as f:
            json.dump(data, f, indent=2)

    @classmethod
    def load(cls, path: str) -> 'Config':
        """Load configuration from file."""
        config = cls()
        if os.path.exists(path):
            try:
                with open(path, 'r') as f:
                    data = json.load(f)
                for key, value in data.items():
                    if hasattr(config, key):
                        setattr(config, key, value)
            except (json.JSONDecodeError, IOError):
                pass
        return config


# UI Constants
SQ_SIZE = 60  # Default square size
BOARD_COLS = 7
BOARD_ROWS = 9

# Short English animal labels shown on each piece.
# Keyed by PieceType.name so the board widget can look them up directly.
ANIMAL_LABELS = {
    'RAT': 'RAT',
    'CAT': 'CAT',
    'DOG': 'DOG',
    'WOLF': 'WOLF',
    'LEOPARD': 'LEO',
    'TIGER': 'TIG',
    'LION': 'LIO',
    'ELEPHANT': 'ELE',
}

# Piece image mapping (animal type to filename)
PIECE_IMAGES = {
    'rat': 'rat.svg',
    'cat': 'cat.svg',
    'dog': 'dog.svg',
    'wolf': 'wolf.svg',
    'leopard': 'leopard.svg',
    'tiger': 'tiger.svg',
    'lion': 'lion.svg',
    'elephant': 'elephant.svg',
}
