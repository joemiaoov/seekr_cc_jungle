//! Board geometry for the 7×9 `desktop-jungle-v2` profile.
//!
//! Square index: `row * 7 + col`, `row` 0 = top edge (blue home), `row` 8 =
//! bottom edge (red home), `col` 0 = left. Water squares (two-row ponds on
//! each side of the central column pair) are rows 3–5, cols 1–2 and 4–5.
//! Dens and traps come straight from the pinned profile.

use crate::piece::Side;

pub const BOARD_WIDTH: usize = 7;
pub const BOARD_HEIGHT: usize = 9;
pub const SQUARE_COUNT: usize = 63;

/// Water squares per the `desktop-jungle-v2` profile.
pub const WATER: [u8; 12] = [22, 23, 25, 26, 29, 30, 32, 33, 36, 37, 39, 40];

/// Den squares per side.
pub const RED_DEN: u8 = 59;
pub const BLUE_DEN: u8 = 3;
pub const RED_TRAPS: [u8; 3] = [52, 58, 60];
pub const BLUE_TRAPS: [u8; 3] = [2, 4, 10];

#[inline]
fn sq(x: u8, y: u8) -> u8 {
    y * 7 + x
}

#[inline]
pub fn col_of(idx: u8) -> u8 {
    idx % 7
}

#[inline]
pub fn row_of(idx: u8) -> u8 {
    idx / 7
}

#[inline]
pub fn in_bounds(x: i32, y: i32) -> bool {
    (0..BOARD_WIDTH as i32).contains(&x) && (0..BOARD_HEIGHT as i32).contains(&y)
}

#[inline]
pub fn is_water_idx(idx: u8) -> bool {
    WATER.contains(&idx)
}

#[inline]
pub fn owner_of_trap(idx: u8) -> Option<Side> {
    if RED_TRAPS.contains(&idx) {
        Some(Side::Red)
    } else if BLUE_TRAPS.contains(&idx) {
        Some(Side::Blue)
    } else {
        None
    }
}

/// The den owned by `side` (where its own pieces may not enter).
#[inline]
pub fn own_den(side: Side) -> u8 {
    match side {
        Side::Red => RED_DEN,
        Side::Blue => BLUE_DEN,
    }
}

/// The den `side` is trying to enter.
#[inline]
pub fn enemy_den(side: Side) -> u8 {
    match side {
        Side::Red => BLUE_DEN,
        Side::Blue => RED_DEN,
    }
}

/// Orthogonal neighbours that exist on the board.
pub fn adjacent(idx: u8) -> [Option<u8>; 4] {
    let x = col_of(idx) as i32;
    let y = row_of(idx) as i32;
    let offs = [(0, -1), (0, 1), (-1, 0), (1, 0)];
    let mut out = [None; 4];
    for (i, (dx, dy)) in offs.into_iter().enumerate() {
        let (nx, ny) = (x + dx, y + dy);
        if in_bounds(nx, ny) {
            out[i] = Some(sq(nx as u8, ny as u8));
        }
    }
    out
}

/// The squares strictly between `from` and `to` on a straight line.
/// Caller guarantees straightness and non-equality.
pub fn squares_between(from: u8, to: u8) -> Vec<u8> {
    let (x0, y0) = (col_of(from) as i32, row_of(from) as i32);
    let (x1, y1) = (col_of(to) as i32, row_of(to) as i32);
    let dx = (x1 - x0).signum();
    let dy = (y1 - y0).signum();
    debug_assert!(dx == 0 || dy == 0, "squares_between: not a straight line");
    let mut out = Vec::with_capacity(6);
    let (mut x, mut y) = (x0 + dx, y0 + dy);
    while (x, y) != (x1, y1) {
        out.push(sq(x as u8, y as u8));
        x += dx;
        y += dy;
    }
    out
}

/// Jump landing squares for lions and tigers.
///
/// Both animals leap along a straight line over a contiguous run of water
/// and land on the first non-water square beyond the run. Lions may cross a
/// run of exactly 2 or exactly 3 water squares (the 2-square pond jump and
/// the 3-square river jump); tigers only the 2-square run. Any animal may
/// hold up the jump: a rat standing on any traversed water square blocks it
/// (rats are the only animals allowed on water, so this is the only blocker
/// that can occur — but the check lives in rules.rs, not here).
pub fn jump_landings(idx: u8, kind: JumpKind) -> Vec<u8> {
    let x = col_of(idx) as i32;
    let y = row_of(idx) as i32;
    let mut out = Vec::new();
    if is_water_idx(idx) {
        return out; // Jumps start from land.
    }
    let allowed: &[usize] = match kind {
        JumpKind::Lion => &[2, 3],
        JumpKind::Tiger => &[2],
    };
    for (dx, dy) in [(0i32, 1i32), (0, -1), (1, 0), (-1, 0)] {
        let (mut nx, mut ny) = (x + dx, y + dy);
        let mut run = 0usize;
        loop {
            if !in_bounds(nx, ny) {
                break;
            }
            let sq_ = sq(nx as u8, ny as u8);
            if is_water_idx(sq_) {
                run += 1;
                if run > 3 {
                    break; // Longer than any allowed jump.
                }
                nx += dx;
                ny += dy;
                continue;
            }
            if allowed.contains(&run) {
                out.push(sq_);
            }
            break;
        }
    }
    out
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum JumpKind {
    Lion,
    Tiger,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn water_matches_profile() {
        for cell in WATER {
            assert!(is_water_idx(cell), "cell {cell} should be water");
        }
        assert_eq!(WATER.len(), 12);
        // No overlap with dens or traps.
        for cell in WATER {
            assert_ne!(cell, RED_DEN);
            assert_ne!(cell, BLUE_DEN);
            assert!(owner_of_trap(cell).is_none());
        }
    }

    #[test]
    fn lion_jumps_two_and_three_water() {
        // Horizontal across the left pond (row 4): 21 -> 24 is a 2-water jump.
        let l = jump_landings(21, JumpKind::Lion);
        assert!(l.contains(&24), "lion 21 -> 24, got {l:?}");
        // Vertical over the left river (col 1..=2): 15 -> 43 is a 3-water jump.
        let l = jump_landings(15, JumpKind::Lion);
        assert!(l.contains(&43), "lion 15 -> 43, got {l:?}");
        // 21 -> 24 the other direction and from the other side.
        let l = jump_landings(24, JumpKind::Lion);
        assert!(l.contains(&21));
    }

    #[test]
    fn tiger_jumps_only_two_water() {
        let t = jump_landings(21, JumpKind::Tiger);
        assert!(t.contains(&24));
        let t = jump_landings(15, JumpKind::Tiger);
        assert!(
            t.is_empty(),
            "tiger may not jump the 3-water river, got {t:?}"
        );
    }

    #[test]
    fn lion_jump_over_four_water_is_rejected() {
        // No 4-water jump exists on this board; verify no landing across
        // anything wider than 3.
        // Cell 14 (row 2) straight down: 14 -> (not 42, that's 4 water).
        let l = jump_landings(14, JumpKind::Lion);
        assert!(!l.contains(&42), "lion may not jump 4 water squares");
    }
}
