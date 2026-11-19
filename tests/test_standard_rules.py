"""
Regression tests for the standard-rules behavior.

These cover the rules that were fixed during the refactor:
- enemy trap => effective rank 0
- rat-in-water interactions
- lion/tiger river jump geometry (landing on land)
- jump blocking by a rat in the river
- Rules.result as the single source of truth for game end
"""

from src.game.piece import Piece, PieceType, Player
from src.game.rules import Rules


class TestTrapRule:
    """
    Wikipedia: "A piece that enters one of the opponent's trap squares is
    reduced in rank to 0 ... captured by the defending side with any piece,
    regardless of rank."

    Trap ownership: traps belong to the side whose den they guard
    (TOP traps guard the TOP den at (4,9); BOTTOM traps guard (4,1)).
    A piece is rank 0 only on the opponent's trap.
    """

    def test_trapped_piece_captured_by_rat(self):
        rules = Rules()
        # (4, 2) is a BOTTOM trap. A TOP elephant that has entered it is
        # rank 0, so a BOTTOM rat captures it from (4, 3).
        test_pieces = {
            (4, 2): Piece(PieceType.ELEPHANT, Player.TOP),
            (4, 3): Piece(PieceType.RAT, Player.BOTTOM),
        }
        moves = rules.get_legal_moves(test_pieces, Player.BOTTOM)
        assert any(m.is_capture and (m.to_col, m.to_row) == (4, 2)
                   for m in moves)

    def test_trapped_piece_captured_by_any_rank(self):
        rules = Rules()
        # (3, 1) is a BOTTOM trap: a TOP lion there is rank 0, so even the
        # BOTTOM cat may capture it.
        test_pieces = {
            (3, 1): Piece(PieceType.LION, Player.TOP),
            (3, 2): Piece(PieceType.CAT, Player.BOTTOM),
        }
        moves = rules.get_legal_moves(test_pieces, Player.BOTTOM)
        assert any(m.is_capture and (m.to_col, m.to_row) == (3, 1)
                   for m in moves)

    def test_own_trap_keeps_rank(self):
        rules = Rules()
        # A TOP lion on TOP's own trap (3, 9) keeps its rank: BOTTOM cat
        # (rank 2) may NOT capture it.
        test_pieces = {
            (3, 9): Piece(PieceType.LION, Player.TOP),
            (3, 8): Piece(PieceType.CAT, Player.BOTTOM),
        }
        moves = rules.get_legal_moves(test_pieces, Player.BOTTOM)
        assert not any(m.is_capture and (m.to_col, m.to_row) == (3, 9)
                       for m in moves)
        # A BOTTOM lion on BOTTOM's own trap (3, 1) keeps its rank: TOP
        # cat cannot capture it either.
        test_pieces = {
            (3, 1): Piece(PieceType.LION, Player.BOTTOM),
            (3, 2): Piece(PieceType.CAT, Player.TOP),
        }
        moves = rules.get_legal_moves(test_pieces, Player.TOP)
        assert not any(m.is_capture and (m.to_col, m.to_row) == (3, 1)
                       for m in moves)

    def test_enemy_trap_nullifies_rank(self):
        rules = Rules()
        # BOTTOM lion on TOP's trap (3, 9): rank 0 for the BOTTOM lion,
        # capturable by the TOP cat.
        test_pieces = {
            (3, 9): Piece(PieceType.LION, Player.BOTTOM),
            (3, 8): Piece(PieceType.CAT, Player.TOP),
        }
        moves = rules.get_legal_moves(test_pieces, Player.TOP)
        assert any(m.is_capture and (m.to_col, m.to_row) == (3, 9)
                   for m in moves)

    def test_effective_rank_trap(self):
        rules = Rules()
        top_on_top_trap = Piece(PieceType.LION, Player.TOP)
        bottom_on_top_trap = Piece(PieceType.LION, Player.BOTTOM)
        assert rules.effective_rank(top_on_top_trap, 3, 9) == 7   # own trap
        assert rules.effective_rank(bottom_on_top_trap, 3, 9) == 0  # enemy trap
        assert rules.effective_rank(bottom_on_top_trap, 3, 8) == 7  # off trap


class TestWaterCaptureRules:
    """Rat-vs-rat interactions in the river."""

    def test_rat_in_water_cannot_capture_elephant_on_land(self):
        rules = Rules()
        test_pieces = {
            (2, 5): Piece(PieceType.RAT, Player.BOTTOM),    # in the river
            (1, 5): Piece(PieceType.ELEPHANT, Player.TOP),  # on land
        }
        moves = rules.get_legal_moves(test_pieces, Player.BOTTOM)
        assert not any(m.is_capture for m in moves)

    def test_land_piece_cannot_capture_rat_in_water(self):
        rules = Rules()
        test_pieces = {
            (1, 5): Piece(PieceType.ELEPHANT, Player.BOTTOM),  # land
            (2, 5): Piece(PieceType.RAT, Player.TOP),          # in river
        }
        moves = rules.get_legal_moves(test_pieces, Player.BOTTOM)
        assert not any(m.is_capture for m in moves)

    def test_rat_in_water_captures_rat_in_water(self):
        rules = Rules()
        test_pieces = {
            (2, 5): Piece(PieceType.RAT, Player.BOTTOM),
            (3, 5): Piece(PieceType.RAT, Player.TOP),
        }
        moves = rules.get_legal_moves(test_pieces, Player.BOTTOM)
        assert any(m.is_capture and (m.to_col, m.to_row) == (3, 5)
                   for m in moves)

    def test_land_rat_cannot_capture_rat_in_water(self):
        """Wikipedia: a rat in the water is invulnerable to any land piece,
        including a rat on land. Only a rat in the water may kill it."""
        rules = Rules()
        test_pieces = {
            (1, 5): Piece(PieceType.RAT, Player.BOTTOM),
            (2, 5): Piece(PieceType.RAT, Player.TOP),
        }
        moves = rules.get_legal_moves(test_pieces, Player.BOTTOM)
        assert not any(m.is_capture and (m.to_col, m.to_row) == (2, 5)
                       for m in moves)

    def test_equal_rank_capture_attacker_wins(self):
        rules = Rules()
        test_pieces = {
            (4, 5): Piece(PieceType.WOLF, Player.BOTTOM),
            (4, 6): Piece(PieceType.WOLF, Player.TOP),
        }
        moves = rules.get_legal_moves(test_pieces, Player.BOTTOM)
        move = next(m for m in moves
                    if m.is_capture and (m.to_col, m.to_row) == (4, 6))
        new_pieces = rules.apply_move(test_pieces, move)
        assert new_pieces[(4, 6)].player == Player.BOTTOM
        assert (4, 5) not in new_pieces


class TestJumpGeometry:
    """Lion and tiger river jumps: jump over water, land on land."""

    def setup_method(self):
        self.rules = Rules()

    def test_lion_horizontal_jump_each_row(self):
        for row in (4, 5, 6):
            pieces = {(1, row): Piece(PieceType.LION, Player.BOTTOM)}
            moves = self.rules.get_legal_moves(pieces, Player.BOTTOM)
            jumps = {(m.to_col, m.to_row) for m in moves if m.is_jump}
            assert (4, row) in jumps
            # Never lands in the river
            assert all(not self.rules.board.is_water(c, r) for (c, r) in jumps)

    def test_lion_horizontal_jump_from_middle_strip(self):
        pieces = {(4, 5): Piece(PieceType.LION, Player.BOTTOM)}
        moves = self.rules.get_legal_moves(pieces, Player.BOTTOM)
        jumps = {(m.to_col, m.to_row) for m in moves if m.is_jump}
        assert (1, 5) in jumps and (7, 5) in jumps

    def test_lion_vertical_jump(self):
        pieces = {(2, 3): Piece(PieceType.LION, Player.BOTTOM)}
        moves = self.rules.get_legal_moves(pieces, Player.BOTTOM)
        jumps = {(m.to_col, m.to_row) for m in moves if m.is_jump}
        assert (2, 7) in jumps

    def test_tiger_vertical_jump_only(self):
        pieces = {(2, 3): Piece(PieceType.TIGER, Player.BOTTOM)}
        moves = self.rules.get_legal_moves(pieces, Player.BOTTOM)
        assert any(m.is_jump and (m.to_col, m.to_row) == (2, 7)
                   for m in moves)

        pieces = {(1, 4): Piece(PieceType.TIGER, Player.BOTTOM)}
        moves = self.rules.get_legal_moves(pieces, Player.BOTTOM)
        assert not any(m.is_jump for m in moves)

    def test_rat_in_river_blocks_jump(self):
        pieces = {
            (1, 5): Piece(PieceType.LION, Player.BOTTOM),
            (2, 5): Piece(PieceType.RAT, Player.TOP),
        }
        moves = self.rules.get_legal_moves(pieces, Player.BOTTOM)
        assert not any(m.is_jump for m in moves)

    def test_rat_in_far_river_column_blocks_jump(self):
        pieces = {
            (1, 5): Piece(PieceType.LION, Player.BOTTOM),
            (3, 5): Piece(PieceType.RAT, Player.TOP),  # second water column
        }
        moves = self.rules.get_legal_moves(pieces, Player.BOTTOM)
        assert not any(m.is_jump for m in moves)

    def test_lion_jump_capture_on_landing(self):
        pieces = {
            (1, 5): Piece(PieceType.LION, Player.BOTTOM),
            (4, 5): Piece(PieceType.WOLF, Player.TOP),  # landing square
        }
        moves = self.rules.get_legal_moves(pieces, Player.BOTTOM)
        jump_captures = [m for m in moves if m.is_jump and m.is_capture]
        assert len(jump_captures) == 1
        assert (jump_captures[0].to_col, jump_captures[0].to_row) == (4, 5)

    def test_lion_jump_cannot_land_on_own_piece(self):
        pieces = {
            (1, 5): Piece(PieceType.LION, Player.BOTTOM),
            (4, 5): Piece(PieceType.WOLF, Player.BOTTOM),
        }
        moves = self.rules.get_legal_moves(pieces, Player.BOTTOM)
        assert not any(m.is_jump for m in moves)


class TestResult:
    """Rules.result: single source of truth for game end."""

    def test_den_entry_wins(self):
        rules = Rules()
        pieces = {(4, 9): Piece(PieceType.TIGER, Player.BOTTOM)}
        assert rules.result(pieces, Player.TOP) == Player.BOTTOM

    def test_elimination_wins(self):
        rules = Rules()
        pieces = {(4, 5): Piece(PieceType.TIGER, Player.BOTTOM)}
        assert rules.result(pieces, Player.TOP) == Player.BOTTOM

    def test_game_in_progress_returns_none(self):
        rules = Rules()
        pieces = {
            (4, 5): Piece(PieceType.TIGER, Player.BOTTOM),
            (4, 7): Piece(PieceType.TIGER, Player.TOP),
        }
        assert rules.result(pieces, Player.BOTTOM) is None
