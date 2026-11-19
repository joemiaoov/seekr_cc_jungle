"""
Board module for Jungle (Dou Shou Qi) board game.
Defines the board layout, terrain types, and position utilities.
"""

from enum import Enum
from dataclasses import dataclass
from typing import List


class Terrain(Enum):
    """Terrain types on the board."""
    LAND = "land"       # Normal land
    RIVER = "river"     # Water/river
    TRAP = "trap"       # A player's trap (guards that player's den)
    DEN = "den"         # A player's den


BOARD_WIDTH = 7   # Columns 1-7
BOARD_HEIGHT = 9  # Rows 1-9
BOARD_COLS = BOARD_WIDTH
BOARD_ROWS = BOARD_HEIGHT

# Trap squares owned by each player (the traps guarding that player's den).
TOP_TRAPS = frozenset({(3, 9), (5, 9), (4, 8)})
BOTTOM_TRAPS = frozenset({(3, 1), (5, 1), (4, 2)})
TOP_DEN = (4, 9)
BOTTOM_DEN = (4, 1)


def _build_flat_terrain():
    """Module-level flat terrain grid: index [row][col] -> Terrain.

    Padded with a one-square border of LAND so callers can index without
    bounds checks for the interior; out-of-board queries still go through
    ``Board.get_terrain`` which validates.
    """
    grid = [[Terrain.LAND] * (BOARD_WIDTH + 1) for _ in range(BOARD_HEIGHT + 1)]
    for col in (2, 3, 5, 6):
        for row in (4, 5, 6):
            grid[row][col] = Terrain.RIVER
    for (col, row) in TOP_TRAPS | BOTTOM_TRAPS:
        grid[row][col] = Terrain.TRAP
    grid[TOP_DEN[1]][TOP_DEN[0]] = Terrain.DEN
    grid[BOTTOM_DEN[1]][BOTTOM_DEN[0]] = Terrain.DEN
    return grid


_FLAT_TERRAIN = _build_flat_terrain()

# Neighbour offsets in (dc, dr).
ORTHO_DELTAS = ((0, 1), (0, -1), (1, 0), (-1, 0))

# Row-major indices of the two dens and of every trap, precomputed.
_DEN_SQUARES = (TOP_DEN, BOTTOM_DEN)


@dataclass(frozen=True)
class Position:
    """Represents a position on the board."""
    col: int  # 1-7
    row: int  # 1-9

    def is_valid(self) -> bool:
        """Check if position is within board bounds."""
        return 1 <= self.col <= BOARD_WIDTH and 1 <= self.row <= BOARD_HEIGHT

    def __tuple__(self) -> tuple:
        return (self.col, self.row)


class Board:
    """
    Represents the Jungle game board.

    Board layout (7 columns x 9 rows):
    - Rivers at columns 2-3 and 5-6, rows 4-6
    - Dens at (4, 1) for the bottom player and (4, 9) for the top player
    - Three traps guarding each den
    """

    def __init__(self):
        """Initialize the board with a flat terrain lookup table."""
        # Kept as attributes so existing callers (and tests) that reach into
        # the board still find a 2-D structure; the hot paths use the module
        # level `_FLAT_TERRAIN` instead.
        self._terrain: List[List[Terrain]] = [
            [_FLAT_TERRAIN[row][col] for row in range(BOARD_HEIGHT + 1)]
            for col in range(BOARD_WIDTH + 1)
        ]

    # ------------------------------------------------------------------
    # Terrain queries
    # ------------------------------------------------------------------
    def get_terrain(self, col: int, row: int) -> Terrain:
        """Get the terrain at the given position."""
        if not (1 <= col <= BOARD_WIDTH and 1 <= row <= BOARD_HEIGHT):
            raise ValueError(f"Invalid position: ({col}, {row})")
        return _FLAT_TERRAIN[row][col]

    def get_terrain_at(self, pos: Position) -> Terrain:
        """Get the terrain at the given position."""
        return self.get_terrain(pos.col, pos.row)

    def is_river(self, col: int, row: int) -> bool:
        return _FLAT_TERRAIN[row][col] is Terrain.RIVER

    def is_water(self, col: int, row: int) -> bool:
        return _FLAT_TERRAIN[row][col] is Terrain.RIVER

    def is_trap(self, col: int, row: int) -> bool:
        return _FLAT_TERRAIN[row][col] is Terrain.TRAP

    def is_den(self, col: int, row: int) -> bool:
        return _FLAT_TERRAIN[row][col] is Terrain.DEN

    def trap_owner(self, col: int, row: int):
        """Return 'top' / 'bottom' if (col, row) is that side's trap, else None."""
        if (col, row) in TOP_TRAPS:
            return 'top'
        if (col, row) in BOTTOM_TRAPS:
            return 'bottom'
        return None

    @staticmethod
    def den_of(player: str) -> tuple:
        """Return the den belonging to `player` ('top' or 'bottom')."""
        return TOP_DEN if player == 'top' else BOTTOM_DEN

    @staticmethod
    def enemy_den_of(player: str) -> tuple:
        """Return the den `player` is trying to reach."""
        return BOTTOM_DEN if player == 'top' else TOP_DEN

    # ------------------------------------------------------------------
    # Movement helpers
    # ------------------------------------------------------------------
    def get_adjacent_positions(self, col: int, row: int):
        """Get all orthogonally adjacent in-board positions.

        Returns a list of (col, row) tuples — deliberately not ``Position``
        objects, since this is on the hottest path in the move generator.
        """
        positions = []
        for dc, dr in ORTHO_DELTAS:
            c, r = col + dc, row + dr
            if 1 <= c <= BOARD_WIDTH and 1 <= r <= BOARD_HEIGHT:
                positions.append((c, r))
        return positions

    def _jump_targets(self, col: int, row: int, directions, max_span: int):
        """
        Generic river-jump generator.

        A jump starts on a non-water square, crosses at least one contiguous
        run of water squares in a straight line, and lands on the first
        non-water square beyond it. The whole span may not exceed `max_span`.

        Returns a list of (col, row) tuples.
        """
        targets = []
        if self.is_water(col, row):
            return targets

        flat = _FLAT_TERRAIN
        for dc, dr in directions:
            span = 0
            c, r = col + dc, row + dr
            crossed_water = False
            while 1 <= c <= BOARD_WIDTH and 1 <= r <= BOARD_HEIGHT:
                span += 1
                if flat[r][c] is Terrain.RIVER:
                    if span > max_span:
                        break
                    crossed_water = True
                    c += dc
                    r += dr
                    continue
                if crossed_water and span <= max_span:
                    targets.append((c, r))
                break
        return targets

    def get_lion_jump_positions(self, col: int, row: int):
        """Lion jumps: horizontally or vertically across the river.

        Returns a list of (col, row) tuples.
        """
        return self._jump_targets(col, row, [(1, 0), (-1, 0), (0, 1), (0, -1)], 4)

    def get_tiger_jump_positions(self, col: int, row: int):
        """Tiger jumps: vertically across the river only.

        Returns a list of (col, row) tuples.
        """
        return self._jump_targets(col, row, [(0, 1), (0, -1)], 4)

    def is_valid_tiger_jump(self, from_col: int, from_row: int,
                            to_col: int, to_row: int) -> bool:
        return (to_col, to_row) in self.get_tiger_jump_positions(from_col, from_row)

    def is_valid_lion_jump(self, from_col: int, from_row: int,
                           to_col: int, to_row: int) -> bool:
        return (to_col, to_row) in self.get_lion_jump_positions(from_col, from_row)

    def get_positions_between(self, from_col: int, from_row: int,
                              to_col: int, to_row: int):
        """Positions strictly between two points (jump-blocking check).

        Returns a list of (col, row) tuples.
        """
        positions = []

        if from_col == to_col:
            step = 1 if to_row > from_row else -1
            for row in range(from_row + step, to_row, step):
                positions.append((from_col, row))
        elif from_row == to_row:
            step = 1 if to_col > from_col else -1
            for col in range(from_col + step, to_col, step):
                positions.append((col, from_row))

        return positions

    def __str__(self) -> str:
        """Return a string representation of the board terrain."""
        result = "   " + " ".join(str(i) for i in range(1, BOARD_WIDTH + 1)) + "\n"
        for row in range(BOARD_HEIGHT, 0, -1):
            result += f"{row} "
            for col in range(1, BOARD_WIDTH + 1):
                terrain = self._terrain[col][row]
                if terrain == Terrain.RIVER:
                    result += "~ "
                elif terrain == Terrain.TRAP:
                    result += "X "
                elif terrain == Terrain.DEN:
                    result += "@ "
                else:
                    result += ". "
            result += "\n"
        return result
