//! Board module for Jungle (Dou Shou Qi).
//! Mirrors `src/game/board.py`.

use crate::piece::{sq, Player, PieceType};

pub const BOARD_WIDTH: u8 = 7;
pub const BOARD_HEIGHT: u8 = 9;
pub const BOARD_COLS: u8 = BOARD_WIDTH;
pub const BOARD_ROWS: u8 = BOARD_HEIGHT;

/// Trap squares owned by each player (the traps guarding that player's den).
pub const TOP_TRAPS: [(u8, u8); 3] = [(3, 9), (5, 9), (4, 8)];
pub const BOTTOM_TRAPS: [(u8, u8); 3] = [(3, 1), (5, 1), (4, 2)];
pub const TOP_DEN: (u8, u8) = (4, 9);
pub const BOTTOM_DEN: (u8, u8) = (4, 1);

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Terrain {
    Land,
    River,
    Trap,
    Den,
}

/// Flat lookup: terrain[row][col], 1-indexed with a 1-wide LAND border so the
/// hot paths never bounds-check the interior. Border cells are Land and never
/// queried through the public API without validation.
const FLAT_TERRAIN: [[Terrain; 8]; 10] = build_flat_terrain();

const fn build_flat_terrain() -> [[Terrain; 8]; 10] {
    let mut grid = [[Terrain::Land; 8]; 10];
    let mut row = 4;
    while row <= 6 {
        let mut col = 2;
        while col <= 3 {
            grid[row][col] = Terrain::River;
            col += 1;
        }
        col = 5;
        while col <= 6 {
            grid[row][col] = Terrain::River;
            col += 1;
        }
        row += 1;
    }
    // Traps
    grid[9][3] = Terrain::Trap;
    grid[9][5] = Terrain::Trap;
    grid[8][4] = Terrain::Trap;
    grid[1][3] = Terrain::Trap;
    grid[1][5] = Terrain::Trap;
    grid[2][4] = Terrain::Trap;
    // Dens
    grid[9][4] = Terrain::Den;
    grid[1][4] = Terrain::Den;
    grid
}

/// Orthogonal neighbour offsets in (dc, dr).
pub const ORTHO_DELTAS: [(i8, i8); 4] = [(0, 1), (0, -1), (1, 0), (-1, 0)];

#[inline]
pub fn in_bounds(col: i32, row: i32) -> bool {
    col >= 1 && col <= BOARD_WIDTH as i32 && row >= 1 && row <= BOARD_HEIGHT as i32
}

#[inline]
pub fn terrain_at(col: u8, row: u8) -> Terrain {
    FLAT_TERRAIN[row as usize][col as usize]
}

#[inline]
pub fn is_river(col: u8, row: u8) -> bool {
    terrain_at(col, row) == Terrain::River
}

#[inline]
pub fn is_trap(col: u8, row: u8) -> bool {
    terrain_at(col, row) == Terrain::Trap
}

#[inline]
pub fn is_den(col: u8, row: u8) -> bool {
    terrain_at(col, row) == Terrain::Den
}

/// Returns 'top' / 'bottom' if (col, row) is that side's trap, else None.
pub fn trap_owner(col: u8, row: u8) -> Option<&'static str> {
    if TOP_TRAPS.contains(&(col, row)) {
        return Some("top");
    }
    if BOTTOM_TRAPS.contains(&(col, row)) {
        return Some("bottom");
    }
    None
}

/// The den belonging to `player` ('top' or 'bottom').
pub fn den_of(player: &str) -> (u8, u8) {
    if player == "top" {
        TOP_DEN
    } else {
        BOTTOM_DEN
    }
}

/// The den `player` is trying to reach.
pub fn enemy_den_of(player: Player) -> (u8, u8) {
    match player {
        Player::Top => BOTTOM_DEN,
        Player::Bottom => TOP_DEN,
    }
}

/// All in-board orthogonally adjacent positions.
pub fn adjacent_positions(col: u8, row: u8) -> Vec<(u8, u8)> {
    let mut out = Vec::with_capacity(4);
    for (dc, dr) in ORTHO_DELTAS {
        let c = col as i32 + dc as i32;
        let r = row as i32 + dr as i32;
        if in_bounds(c, r) {
            out.push((c as u8, r as u8));
        }
    }
    out
}

fn jump_targets(col: u8, row: u8, directions: &[(i32, i32)], max_span: u8) -> Vec<(u8, u8)> {
    let mut targets = Vec::new();
    if is_river(col, row) {
        return targets;
    }
    for &(dc, dr) in directions {
        let mut span: u8 = 0;
        let mut c = col as i32 + dc;
        let mut r = row as i32 + dr;
        let mut crossed_water = false;
        while in_bounds(c, r) {
            span += 1;
            let cu = c as u8;
            let ru = r as u8;
            if terrain_at(cu, ru) == Terrain::River {
                if span > max_span {
                    break;
                }
                crossed_water = true;
                c += dc;
                r += dr;
                continue;
            }
            if crossed_water && span <= max_span {
                targets.push((cu, ru));
            }
            break;
        }
    }
    targets
}

/// Lion jumps: both the 4-row river gap and the 3-column river gap, in any
/// straight line (the spec: "horizontal" = 4 rows, "vertical" = 3 cols).
pub fn lion_jump_positions(col: u8, row: u8) -> Vec<(u8, u8)> {
    jump_targets(col, row, &[(1, 0), (-1, 0), (0, 1), (0, -1)], 4)
}

/// Tiger jumps: the 3-column river gap only — the spec's "vertical" jump.
/// The tiger may not make the lion's 4-row river jump.
pub fn tiger_jump_positions(col: u8, row: u8) -> Vec<(u8, u8)> {
    jump_targets(col, row, &[(1, 0), (-1, 0)], 4)
}

/// Jump destinations for a piece type, if any.
pub fn jump_positions(piece_type: PieceType, col: u8, row: u8) -> Vec<(u8, u8)> {
    match piece_type {
        PieceType::Lion => lion_jump_positions(col, row),
        PieceType::Tiger => tiger_jump_positions(col, row),
        _ => Vec::new(),
    }
}

/// Positions strictly between two points in a straight line (jump blocking).
pub fn positions_between(
    from_col: u8,
    from_row: u8,
    to_col: u8,
    to_row: u8,
) -> Vec<(u8, u8)> {
    let mut positions = Vec::new();
    if from_col == to_col {
        let step: i32 = if to_row > from_row { 1 } else { -1 };
        let mut r = from_row as i32 + step;
        while r != to_row as i32 {
            positions.push((from_col, r as u8));
            r += step;
        }
    } else if from_row == to_row {
        let step: i32 = if to_col > from_col { 1 } else { -1 };
        let mut c = from_col as i32 + step;
        while c != to_col as i32 {
            positions.push((c as u8, from_row));
            c += step;
        }
    }
    positions
}

/// Human-readable board, mirrors Board.__str__.
#[allow(dead_code)]
pub fn render_board(pieces: &[(u8, u8, crate::piece::Piece)]) -> String {
    let mut map = std::collections::HashMap::new();
    for &(c, r, p) in pieces {
        map.insert((c, r), p);
    }
    let mut out = String::new();
    out.push_str("   1 2 3 4 5 6 7\n");
    for row in (1..=BOARD_HEIGHT).rev() {
        out.push_str(&format!("{row} "));
        for col in 1..=BOARD_WIDTH {
            if let Some(p) = map.get(&(col, row)) {
                out.push_str(&p.symbol());
            } else {
                match terrain_at(col, row) {
                    Terrain::River => out.push('~'),
                    Terrain::Trap => out.push('X'),
                    Terrain::Den => out.push('@'),
                    Terrain::Land => out.push('.'),
                }
            }
            out.push(' ');
        }
        out.push('\n');
    }
    out
}

/// Board size in square-index units (used by the state encoder).
pub const SQUARE_COUNT: usize = 16 * 16;

/// Compact index for (col, row) — re-exported for the engine.
pub fn square_index(col: u8, row: u8) -> usize {
    sq(col, row)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn terrain_layout() {
        assert_eq!(terrain_at(2, 4), Terrain::River);
        assert_eq!(terrain_at(6, 6), Terrain::River);
        assert_eq!(terrain_at(4, 4), Terrain::Land);
        assert_eq!(terrain_at(4, 1), Terrain::Den);
        assert_eq!(terrain_at(4, 9), Terrain::Den);
        assert_eq!(terrain_at(3, 1), Terrain::Trap);
        assert_eq!(terrain_at(4, 8), Terrain::Trap);
    }

    #[test]
    fn lion_jumps_over_river_horizontally() {
        // Lion at (1,5) jumps over river to (4,5)? No: lion starts on land,
        // river spans cols 2-3 and 5-6 on rows 4-6, so from (1,5) it jumps to (4,5).
        let targets = lion_jump_positions(1, 5);
        assert!(targets.contains(&(4, 5)));
    }

    #[test]
    fn lion_jumps_vertically() {
        // Lion at (2,3) jumps down over river (rows 4..6) to (2,7).
        let targets = lion_jump_positions(2, 3);
        assert!(targets.contains(&(2, 7)));
    }

    #[test]
    fn tiger_jumps_only_the_three_col_gap() {
        // Tiger may jump the 3-column gap: (1,5) <-> (4,5) across cols 2-3,
        // and mirrors on the right pond (7,5) <-> (4,5) across cols 5-6.
        assert!(tiger_jump_positions(1, 5).contains(&(4, 5)));
        assert!(tiger_jump_positions(4, 5).contains(&(1, 5)));
        assert!(tiger_jump_positions(7, 5).contains(&(4, 5)));
        assert!(tiger_jump_positions(4, 5).contains(&(7, 5)));
        // ...but not the 4-row gap across rows 4..6.
        assert!(tiger_jump_positions(2, 3).is_empty());
        assert!(tiger_jump_positions(2, 7).is_empty());
        // The lion keeps both jumps.
        assert!(lion_jump_positions(2, 3).contains(&(2, 7)));
        assert!(lion_jump_positions(1, 5).contains(&(4, 5)));
    }

    #[test]
    fn positions_between_works() {
        assert_eq!(positions_between(2, 3, 2, 7), vec![(2, 4), (2, 5), (2, 6)]);
        assert_eq!(positions_between(1, 5, 4, 5), vec![(2, 5), (3, 5)]);
        assert_eq!(positions_between(1, 1, 1, 2), Vec::<(u8, u8)>::new());
    }
}
