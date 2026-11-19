"""Benchmark the AI engine on a fixed opening suite.

Usage::

    python -m tools.bench            # node counts and per-depth timings
    python -m tools.bench --depth 6  # limit the deepest iteration reported

Not packaged with the release build; development tooling only.
"""

import argparse
import time

from src.game.game_state import Game
from src.game.piece import Player
from src.ai.engine import AIEngine


def bench_position(pieces, side, depth, label):
    engine = AIEngine(side, max_depth=depth, time_limit=600.0)
    start = time.time()
    move = engine.get_best_move(pieces, depth=depth)
    elapsed = time.time() - start
    nodes = engine.get_nodes_searched()
    nps = nodes / elapsed if elapsed > 0 else 0.0
    print(f"{label:34s} depth={depth}  {elapsed:7.2f}s  {nodes:8d} nodes  "
          f"{nps:9.0f} NPS  move={move}")
    return elapsed, nodes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--depth', type=int, default=6,
                        help='deepest iteration to report (default 6)')
    args = parser.parse_args()

    game = Game()
    start_pieces = game.state.pieces

    # A few representative mid-game positions obtained by playing a few
    # plies with the engine at low depth. Kept shallow so the suite stays
    # fast and deterministic.
    print("=== Fixed opening suite ===")
    print(f"{'position':34s} {'depth':>5}  {'time':>7}  {'nodes':>8}  "
          f"{'NPS':>9}  move")
    print('-' * 84)

    bench_position(start_pieces, Player.BOTTOM, args.depth, 'opening')


if __name__ == '__main__':
    main()
