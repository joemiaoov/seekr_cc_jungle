"""
Seekr Jungle (Dou Shou Qi) - Main Entry Point

A Windows desktop Jungle board game with AI opponent.
Built with Python and PyQt6.
"""

import sys
import os

# Handle PyInstaller bundled environment
if getattr(sys, 'frozen', False):
    # Running as compiled executable
    application_path = os.path.dirname(sys.executable)
    internal_path = os.path.join(application_path, '_internal')

    # Add _internal folder to sys.path so imports work
    if os.path.exists(internal_path):
        sys.path.insert(0, internal_path)
        # Also add it to PYTHONPATH for PyQt6
        os.environ['PYTHONPATH'] = internal_path
else:
    # Running as script
    application_path = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, application_path)

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont

# Import after path is set up
from ui.main_window import MainWindow
from utils.config import Config


def main():
    """Main entry point for the application."""
    # Enable high DPI scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    # Create application
    app = QApplication(sys.argv)
    app.setApplicationName("Jungle (Dou Shou Qi)")
    app.setOrganizationName("Seekr")

    # Set default font
    font = QFont("Segoe UI", 10)
    app.setFont(font)

    # Load config
    config = Config.load("jungle_config.json")

    # Apply config
    app.setStyle("Fusion")

    # Create and show main window
    window = MainWindow()
    window.show()

    # Run event loop
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
