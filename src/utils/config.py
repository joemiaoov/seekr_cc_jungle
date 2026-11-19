"""
Configuration module for Jungle game.
Application settings and constants.

Visual styling (colours, fonts, stylesheets) lives in ``src.ui.theme``; this
module only keeps user-settable settings plus the board geometry constants
used across the UI.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import json
import sys


def default_config_path() -> Path:
    """Where jungle_config.json lives.

    Frozen (PyInstaller) builds keep it next to the executable; source runs
    keep it at the repository root. It is never written into the current
    working directory.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "jungle_config.json"
    # src/utils/config.py -> repo root is three levels up
    return Path(__file__).resolve().parent.parent.parent / "jungle_config.json"


@dataclass
class Config:
    """Application configuration."""

    # Window settings
    window_width: int = 1280
    window_height: int = 800
    min_window_width: int = 960
    min_window_height: int = 640

    # Board settings
    board_margin: int = 34

    # Game settings
    default_difficulty: str = "medium"
    human_first: bool = True
    board_flipped: bool = False
    ai_vs_ai: bool = False
    sound_enabled: bool = True

    ai_enabled: bool = True

    _VALID_DIFFICULTIES = ("easy", "medium", "hard")

    def save(self, path: Optional[str] = None):
        """Save configuration to file (defaults to the standard location)."""
        target = Path(path) if path else default_config_path()
        data = {
            "window_width": int(self.window_width),
            "window_height": int(self.window_height),
            "default_difficulty": self.default_difficulty,
            "human_first": bool(self.human_first),
            "board_flipped": bool(self.board_flipped),
            "ai_vs_ai": bool(self.ai_vs_ai),
            "sound_enabled": bool(self.sound_enabled),
        }
        try:
            with open(target, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
        except OSError:
            pass  # Config is best-effort; never crash the game over settings.

    @classmethod
    def load(cls, path: Optional[str] = None) -> 'Config':
        """Load configuration from file (defaults to the standard location)."""
        config = cls()
        source = Path(path) if path else default_config_path()
        if source.exists():
            try:
                with open(source, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                for key, value in data.items():
                    if hasattr(config, key):
                        setattr(config, key, value)
            except (json.JSONDecodeError, OSError):
                pass
        config.sound_enabled = bool(config.sound_enabled)
        if isinstance(config.default_difficulty, str):
            config.default_difficulty = config.default_difficulty.lower()
        if config.default_difficulty not in cls._VALID_DIFFICULTIES:
            config.default_difficulty = "medium"
        return config


# Board geometry constants (UI-wide)
BOARD_COLS = 7
BOARD_ROWS = 9

# Short English animal labels, kept for callers that want a short tag.
ANIMAL_LABELS = {
    'RAT': 'RAT',
    'CAT': 'CAT',
    'DOG': 'DOG',
    'WOLF': 'WOLF',
    'LEOPARD': 'LEOPARD',
    'TIGER': 'TIGER',
    'LION': 'LION',
    'ELEPHANT': 'ELEPHANT',
}
