"""
Tests for the Board module.
"""

import pytest
from src.game.board import Board, Position, Terrain, BOARD_WIDTH, BOARD_HEIGHT


class TestPosition:
    """Tests for Position class."""

    def test_position_creation(self):
        """Test creating a position."""
        pos = Position(3, 5)
        assert pos.col == 3
        assert pos.row == 5

    def test_position_is_valid(self):
        """Test position validation."""
        assert Position(1, 1).is_valid()
        assert Position(7, 9).is_valid()
        assert Position(0, 5).is_valid() == False
        assert Position(8, 5).is_valid() == False
        assert Position(3, 0).is_valid() == False
        assert Position(3, 10).is_valid() == False


class TestBoard:
    """Tests for Board class."""

    def test_board_dimensions(self):
        """Test board has correct dimensions."""
        board = Board()
        assert BOARD_WIDTH == 7
        assert BOARD_HEIGHT == 9

    def test_river_positions(self):
        """Test river positions are correct."""
        board = Board()

        # Left river (columns 2-3, rows 4-6)
        for col in [2, 3]:
            for row in [4, 5, 6]:
                assert board.is_river(col, row)
                assert board.get_terrain(col, row) == Terrain.RIVER

        # Right river (columns 5-6, rows 4-6)
        for col in [5, 6]:
            for row in [4, 5, 6]:
                assert board.is_river(col, row)
                assert board.get_terrain(col, row) == Terrain.RIVER

    def test_den_positions(self):
        """Test den positions are correct."""
        board = Board()

        # Top den
        assert board.is_den(4, 9)
        assert board.get_terrain(4, 9) == Terrain.DEN

        # Bottom den
        assert board.is_den(4, 1)
        assert board.get_terrain(4, 1) == Terrain.DEN

    def test_trap_positions(self):
        """Test trap positions are correct."""
        board = Board()

        # Top traps (surrounding top den)
        assert board.is_trap(3, 9)
        assert board.is_trap(5, 9)
        assert board.is_trap(4, 8)

        # Bottom traps (surrounding bottom den)
        assert board.is_trap(3, 1)
        assert board.is_trap(5, 1)
        assert board.is_trap(4, 2)

    def test_land_positions(self):
        """Test land positions are correct."""
        board = Board()

        # Edges should be land
        assert board.get_terrain(1, 5) == Terrain.LAND  # Left edge
        assert board.get_terrain(7, 5) == Terrain.LAND  # Right edge
        assert board.get_terrain(4, 5) == Terrain.LAND  # Center column

    def test_get_adjacent_positions(self):
        """Test getting adjacent positions."""
        board = Board()

        # Center position
        adj = board.get_adjacent_positions(4, 5)
        assert len(adj) == 4
        assert Position(4, 6) in adj
        assert Position(4, 4) in adj
        assert Position(5, 5) in adj
        assert Position(3, 5) in adj

        # Corner position
        adj = board.get_adjacent_positions(1, 1)
        assert len(adj) == 2
        assert Position(1, 2) in adj
        assert Position(2, 1) in adj

    def test_lion_jump_positions(self):
        """Test lion jump positions."""
        board = Board()

        # Horizontal jumps from left edge
        jumps = board.get_lion_jump_positions(1, 4)
        assert Position(5, 4) in jumps

        jumps = board.get_lion_jump_positions(1, 5)
        assert Position(5, 5) in jumps

        jumps = board.get_lion_jump_positions(1, 6)
        assert Position(5, 6) in jumps

        # Vertical jumps
        jumps = board.get_lion_jump_positions(2, 3)
        assert Position(2, 7) in jumps

        jumps = board.get_lion_jump_positions(3, 3)
        assert Position(3, 7) in jumps

    def test_tiger_jump_positions(self):
        """Test tiger jump positions (vertical only)."""
        board = Board()

        # Vertical jumps should work
        jumps = board.get_tiger_jump_positions(2, 3)
        assert Position(2, 7) in jumps

        jumps = board.get_tiger_jump_positions(3, 3)
        assert Position(3, 7) in jumps

        jumps = board.get_tiger_jump_positions(5, 3)
        assert Position(5, 7) in jumps

        jumps = board.get_tiger_jump_positions(6, 3)
        assert Position(6, 7) in jumps

        # Horizontal jumps should NOT work for tiger
        jumps = board.get_tiger_jump_positions(1, 4)
        assert Position(5, 4) not in jumps

    def test_is_valid_tiger_jump(self):
        """Test tiger jump validation."""
        board = Board()

        # Valid vertical jumps
        assert board.is_valid_tiger_jump(2, 3, 2, 7)
        assert board.is_valid_tiger_jump(3, 7, 3, 3)

        # Invalid horizontal jumps
        assert not board.is_valid_tiger_jump(1, 4, 5, 4)

    def test_is_valid_lion_jump(self):
        """Test lion jump validation."""
        board = Board()

        # Valid horizontal jumps
        assert board.is_valid_lion_jump(1, 4, 5, 4)
        assert board.is_valid_lion_jump(5, 5, 1, 5)

        # Valid vertical jumps
        assert board.is_valid_lion_jump(2, 3, 2, 7)
        assert board.is_valid_lion_jump(3, 7, 3, 3)

    def test_get_positions_between(self):
        """Test getting positions between two points."""
        board = Board()

        # Vertical
        positions = board.get_positions_between(2, 3, 2, 7)
        assert len(positions) == 3
        assert Position(2, 4) in positions
        assert Position(2, 5) in positions
        assert Position(2, 6) in positions

        # Horizontal
        positions = board.get_positions_between(1, 4, 5, 4)
        assert len(positions) == 3
        assert Position(2, 4) in positions
        assert Position(3, 4) in positions
        assert Position(4, 4) in positions

    def test_board_string_representation(self):
        """Test board string representation."""
        board = Board()
        board_str = str(board)

        assert "1 2 3 4 5 6 7" in board_str
        assert "~" in board_str  # River symbols
        assert "@" in board_str  # Den symbols
        assert "X" in board_str  # Trap symbols
