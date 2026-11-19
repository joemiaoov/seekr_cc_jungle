"""
Background AI search worker.

Runs the engine's search off the UI thread so the board stays responsive
while the AI is thinking. One worker is created per search; results are
delivered via the ``move_ready`` signal.
"""

from PyQt6.QtCore import QThread, pyqtSignal

from src.ai.engine import AIEngine


class AIWorker(QThread):
    """Worker thread that computes the AI's next move."""

    move_ready = pyqtSignal(object)  # Move or None when no legal move exists

    def __init__(self, pieces: dict, engine: AIEngine, parent=None):
        super().__init__(parent)
        # Shallow copy: apply_move never mutates the pieces dict in place,
        # but copying avoids surprising aliasing with the UI's snapshot.
        self._pieces = dict(pieces)
        self._engine = engine

    def run(self):
        move = self._engine.get_best_move(self._pieces)
        self.move_ready.emit(move)
