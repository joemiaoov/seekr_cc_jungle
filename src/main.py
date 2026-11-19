"""
Seekr Jungle (Dou Shou Qi) — main entry point.

Run from the repository root:

    python -m src.main            # normal launch
    python -m src.main --smoke    # construct the window, then quit (headless check)

`python src/main.py` also works: the repo root is added to sys.path when the
file is executed directly (PyInstaller freezes it the same way).
"""

import os
import sys

if getattr(sys, 'frozen', False):
    # PyInstaller bundle: modules live in the extraction dir (_MEIPASS).
    base = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    if base not in sys.path:
        sys.path.insert(0, base)
elif __package__ in (None, ""):
    # Executed as `python src/main.py` — put the repo root on sys.path so
    # absolute `src.*` imports resolve.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont


def main() -> int:
    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        print("Usage: python -m src.main [--smoke]")
        print("  (no args)  launch the game")
        print("  --smoke    construct the window, wait ~1.5s, exit (headless checks)")
        return 0

    smoke = "--smoke" in sys.argv

    # High-DPI scaling: pass through the OS scale factor.
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("Jungle (Dou Shou Qi)")
    app.setOrganizationName("Seekr")
    app.setApplicationVersion("1.0.0")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))

    # Import here so sys.path is set up first and --smoke stays cheap to test.
    from src.ui.main_window import MainWindow

    window = MainWindow()
    window.show()

    if smoke:
        QTimer.singleShot(1500, app.quit)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
