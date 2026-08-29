"""
Board module for Jungle (Dou Shou Qi) board game.
Defines the board layout, terrain types, and position utilities.
"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional, List, Tuple


class Terrain(Enum):
    """Terrain types on the board."""
    LAND = "land"       # Normal land
    RIVER = "river"     # Water/river
    TRAP = "trap"       # Player's trap
    DEN = "den"         # Player's den


# Board dimensions
BOARD_WIDTH = 7   # Columns 1-7
BOARD_HEIGHT = 9  # Rows 1-9
BOARD_COLS = BOARD_WIDTH
BOARD_ROWS = BOARD_HEIGHT


@dataclass
class Position:
    """Represents a position on the board."""
    col: int  # 1-7
    row: int  # 1-9

    def is_valid(self) -> bool:
        """Check if position is within board bounds."""
        return 1 <= self.col <= BOARD_WIDTH and 1 <= self.row <= BOARD_HEIGHT

    def __eq__(self, other) -> bool:
        if not isinstance(other, Position):
            return False
        return self.col == other.col and self.row == other.row

    def __hash__(self) -> int:
        return hash((self.col, self.row))

    def __tuple__(self) -> tuple:
        return (self.col, self.row)


class Board:
    """
    Represents the Jungle game board.

    Board layout (7 columns x 9 rows):
    - Rivers at columns 2-3 and 5-6, rows 4-6
    - Dens at (4, 1) for bottom player and (4, 9) for top player
    - Traps surround each den
    """

    def __init__(self):
        """Initialize the board with terrain."""
        self._terrain: List[List[Terrain]] = [[Terrain.LAND] * (BOARD_HEIGHT + 1)
                                               for _ in range(BOARD_WIDTH + 1)]
        self._setup_terrain()

    def _setup_terrain(self):
        """Set up the board terrain."""
        # Rivers: columns 2-3, rows 4-6 (left river)
        for col in [2, 3]:
            for row in [4, 5, 6]:
                self._terrain[col][row] = Terrain.RIVER

        # Rivers: columns 5-6, rows 4-6 (right river)
        for col in [5, 6]:
            for row in [4, 5, 6]:
                self._terrain[col][row] = Terrain.RIVER

        # Top player traps (surrounding den at (4, 9))
        self._terrain[3][9] = Terrain.TRAP
        self._terrain[5][9] = Terrain.TRAP
        self._terrain[4][8] = Terrain.TRAP

        # Bottom player traps (surrounding den at (4, 1))
        self._terrain[3][1] = Terrain.TRAP
        self._terrain[5][1] = Terrain.TRAP
        self._terrain[4][2] = Terrain.TRAP

        # Top player den
        self._terrain[4][9] = Terrain.DEN

        # Bottom player den
        self._terrain[4][1] = Terrain.DEN

    def get_terrain(self, col: int, row: int) -> Terrain:
        """Get the terrain at the given position."""
        if not Position(col, row).is_valid():
            raise ValueError(f"Invalid position: ({col}, {row})")
        return self._terrain[col][row]

    def get_terrain_at(self, pos: Position) -> Terrain:
        """Get the terrain at the given position."""
        return self.get_terrain(pos.col, pos.row)

    def is_river(self, col: int, row: int) -> bool:
        """Check if position is river."""
        return self.get_terrain(col, row) == Terrain.RIVER

    def is_trap(self, col: int, row: int) -> bool:
        """Check if position is a trap."""
        return self.get_terrain(col, row) == Terrain.TRAP

    def is_den(self, col: int, row: int) -> bool:
        """Check if position is a den."""
        return self.get_terrain(col, row) == Terrain.DEN

    def is_water(self, col: int, row: int) -> bool:
        """Check if position is water (river)."""
        return self.is_river(col, row)

    def get_adjacent_positions(self, col: int, row: int) -> List[Position]:
        """Get all orthogonally adjacent positions (up, down, left, right)."""
        positions = []
        for dc, dr in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            new_col, new_row = col + dc, row + dr
            pos = Position(new_col, new_row)
            if pos.is_valid():
                positions.append(pos)
        return positions

    def get_lion_jump_positions(self, col: int, row: int) -> List[Position]:
        """
        Get positions the lion can jump to across rivers.

        Per the ruleset:
        - Lion can jump horizontally 4 columns across the river.
        - Lion can jump vertically 3 rows across the river.
        The lion is stronger than the tiger and may jump in both axes; the
        tiger jumps only vertically (3 rows).
        """
        jumps = []

        # Horizontal jumps across the left river block (cols 2-3).
        # Landing on the far bank (col 4) or skipping to col 5 (right river).
        if col == 1 and row in [4, 5, 6]:
            jumps.append(Position(4, row))   # 1 -> 4 (lands on far bank past cols 2-3)
            jumps.append(Position(5, row))   # 1 -> 5 (spans left river cols 2-3)
        elif col == 5 and row in [4, 5, 6]:
            jumps.append(Position(1, row))

        # Horizontal jumps across the right river block (cols 5-6).
        # From the right bank (col 7), jump left to the far bank of the right
        # river (col 4); from col 4, jump right to the right bank (col 7).
        if col == 4 and row in [4, 5, 6]:
            jumps.append(Position(7, row))   # 4 -> 7 (far bank past cols 5-6)
        elif col == 7 and row in [4, 5, 6]:
            jumps.append(Position(4, row))   # 7 -> 4 (far bank past cols 5-6)

        # Jumps starting mid-river, landing on a far bank.
        if col == 2 and row in [4, 5, 6]:
            jumps.append(Position(6, row))   # 2 -> 6 (spans cols 3-5)
        elif col == 6 and row in [4, 5, 6]:
            jumps.append(Position(2, row))

        # Vertical jumps (3 rows across the river)
        if row == 3 and col in [2, 3]:
            jumps.append(Position(col, 7))
        elif row == 7 and col in [2, 3]:
            jumps.append(Position(col, 3))

        if row == 3 and col in [5, 6]:
            jumps.append(Position(col, 7))
        elif row == 7 and col in [5, 6]:
            jumps.append(Position(col, 3))

        return [p for p in jumps if p.is_valid()]

    def get_tiger_jump_positions(self, col: int, row: int) -> List[Position]:
        """
        Get positions the tiger can jump to across rivers.
        Tiger can only jump vertically (3 rows), not horizontally.
        """
        jumps = []

        # Vertical jumps only (3 rows across)
        if row == 3 and col in [2, 3]:
            jumps.append(Position(col, 7))
        elif row == 7 and col in [2, 3]:
            jumps.append(Position(col, 3))

        if row == 3 and col in [5, 6]:
            jumps.append(Position(col, 7))
        elif row == 7 and col in [5, 6]:
            jumps.append(Position(col, 3))

        return [p for p in jumps if p.is_valid()]

    def is_valid_tiger_jump(self, from_col: int, from_row: int,
                            to_col: int, to_row: int) -> bool:
        """Check if a tiger jump is valid."""
        if from_col != to_col:
            return False
        jumps = self.get_tiger_jump_positions(from_col, from_row)
        return any(p.col == to_col and p.row == to_row for p in jumps)

    def is_valid_lion_jump(self, from_col: int, from_row: int,
                           to_col: int, to_row: int) -> bool:
        """Check if a lion jump is valid."""
        jumps = self.get_lion_jump_positions(from_col, from_row)
        return any(p.col == to_col and p.row == to_row for p in jumps)

    def get_positions_between(self, from_col: int, from_row: int,
                              to_col: int, to_row: int) -> List[Position]:
        """Get positions between two points (for checking jump paths)."""
        positions = []

        if from_col == to_col:  # Vertical move
            step = 1 if to_row > from_row else -1
            for row in range(from_row + step, to_row, step):
                positions.append(Position(from_col, row))
        elif from_row == to_row:  # Horizontal move
            step = 1 if to_col > from_col else -1
            for col in range(from_col + step, to_col, step):
                positions.append(Position(col, from_row))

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
