//! Procedural board renderer for the Arena's `display` import.
//!
//! Draws the full Pixso-style board with zero external assets:
//!   * 7x9 grid of 64px cells (448x576) on a deep-green felt,
//!   * water squares with wavy dashes,
//!   * trap diamonds and den rings in the owning side's colour,
//!   * pieces as filled discs with a two-letter code (5x7 font),
//!   * last-move highlight and an optional progress bar (thinking time),
//!   * alpha is always 255 (opaque), rows are top-to-bottom.
//!
//! `flipped = true` renders the board rotated 180 degrees (the opponent's
//! perspective), which is just a horizontal+vertical mirror of the above.

use crate::board;
use crate::piece::{Piece, Side};

pub const CELL: usize = 64;
pub const WIDTH: usize = board::BOARD_WIDTH * CELL; // 448
pub const HEIGHT: usize = board::BOARD_HEIGHT * CELL; // 576
const SQUARES: usize = board::SQUARE_COUNT;

// Palette --------------------------------------------------------------
const FELT_A: [u8; 3] = [46, 108, 62];
const FELT_B: [u8; 3] = [41, 98, 55];
const GRID: [u8; 3] = [28, 66, 39];
const FRAME: [u8; 3] = [18, 40, 25];
const WATER: [u8; 3] = [30, 82, 138];
const WATER_WAVE: [u8; 3] = [78, 138, 196];
const RED_DEEP: [u8; 3] = [169, 52, 42];
const RED_LIGHT: [u8; 3] = [224, 96, 76];
const BLUE_DEEP: [u8; 3] = [35, 76, 148];
const BLUE_LIGHT: [u8; 3] = [96, 152, 224];
const TEXT: [u8; 3] = [248, 247, 240];
const TEXT_SHADOW: [u8; 3] = [20, 22, 20];
const TRACK: [u8; 3] = [16, 24, 19];
const BAR: [u8; 3] = [255, 209, 102];

#[inline]
fn idx(x: usize, y: usize) -> usize {
    (y * WIDTH + x) * 4
}

#[inline]
fn set_px(buf: &mut [u8], x: usize, y: usize, rgb: [u8; 3]) {
    let i = idx(x, y);
    buf[i] = rgb[0];
    buf[i + 1] = rgb[1];
    buf[i + 2] = rgb[2];
    buf[i + 3] = 255;
}

#[inline]
fn blend_px(buf: &mut [u8], x: usize, y: usize, rgb: [u8; 3], alpha: f32) {
    let i = idx(x, y);
    let inv = 1.0 - alpha;
    buf[i] = (rgb[0] as f32 * alpha + buf[i] as f32 * inv) as u8;
    buf[i + 1] = (rgb[1] as f32 * alpha + buf[i + 1] as f32 * inv) as u8;
    buf[i + 2] = (rgb[2] as f32 * alpha + buf[i + 2] as f32 * inv) as u8;
    buf[i + 3] = 255;
}

fn fill_rect(buf: &mut [u8], x0: usize, y0: usize, w: usize, h: usize, rgb: [u8; 3]) {
    for y in y0..(y0 + h).min(HEIGHT) {
        for x in x0..(x0 + w).min(WIDTH) {
            set_px(buf, x, y, rgb);
        }
    }
}

fn fill_disc(buf: &mut [u8], cx: i32, cy: i32, r: i32, rgb: [u8; 3]) {
    let r2 = r * r;
    for dy in -r..=r {
        let y = cy + dy;
        if y < 0 || y >= HEIGHT as i32 {
            continue;
        }
        let dx = ((r2 - dy * dy) as f64).sqrt() as i32;
        let x0 = (cx - dx).max(0);
        let x1 = (cx + dx).min(WIDTH as i32 - 1);
        for x in x0..=x1 {
            set_px(buf, x as usize, y as usize, rgb);
        }
    }
}

/// Ring (annulus) between `inner` and `outer` radius.
fn stroke_ring(buf: &mut [u8], cx: i32, cy: i32, outer: i32, thickness: i32, rgb: [u8; 3]) {
    let inner = (outer - thickness).max(0);
    let lo = (inner as i64) * (inner as i64);
    let hi = (outer as i64) * (outer as i64);
    for dy in -(outer as i64)..=(outer as i64) {
        let y = cy as i64 + dy;
        if y < 0 || y >= HEIGHT as i64 {
            continue;
        }
        for dx in -(outer as i64)..=(outer as i64) {
            let d2 = dx * dx + dy * dy;
            if d2 < lo || d2 > hi {
                continue;
            }
            let x = cx as i64 + dx;
            if x >= 0 && x < WIDTH as i64 {
                set_px(buf, x as usize, y as usize, rgb);
            }
        }
    }
}

/// Diamond outline used for traps: |dx| + |dy| == r.
fn stroke_diamond(buf: &mut [u8], cx: i32, cy: i32, r: i32, thickness: i32, rgb: [u8; 3]) {
    for dy in -(r + thickness)..=(r + thickness) {
        let ad = dy.abs();
        for dx in 0..=(r + thickness) {
            let manhattan = dx + ad;
            if manhattan >= r - thickness / 2 && manhattan <= r + (thickness + 1) / 2 {
                for sx in [-1i32, 1] {
                    let x = cx + sx * dx;
                    let y = cy + dy;
                    if x >= 0 && y >= 0 && x < WIDTH as i32 && y < HEIGHT as i32 {
                        set_px(buf, x as usize, y as usize, rgb);
                    }
                }
            }
        }
    }
}

// 5x7 font, MSB = leftmost column. Covers the two-letter piece codes.
fn glyph(c: u8) -> [u8; 7] {
    match c {
        b'A' => [
            0b01110, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001,
        ],
        b'C' => [
            0b01110, 0b10001, 0b10000, 0b10000, 0b10000, 0b10001, 0b01110,
        ],
        b'D' => [
            0b11100, 0b10010, 0b10001, 0b10001, 0b10001, 0b10010, 0b11100,
        ],
        b'E' => [
            0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b11111,
        ],
        b'I' => [
            0b01110, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110,
        ],
        b'L' => [
            0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b11111,
        ],
        b'O' => [
            0b01110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110,
        ],
        b'R' => [
            0b11110, 0b10001, 0b10001, 0b11110, 0b10100, 0b10010, 0b10001,
        ],
        b'T' => [
            0b11111, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100,
        ],
        b'W' => [
            0b10001, 0b10001, 0b10001, 0b10101, 0b10101, 0b10101, 0b01010,
        ],
        _ => [0; 7],
    }
}

fn draw_code(buf: &mut [u8], cx: i32, cy: i32, code: &[u8; 2], scale: i32) {
    let glyph_w = 5 * scale;
    let gap = scale;
    let total_w = glyph_w * 2 + gap;
    let x0 = cx - total_w / 2;
    let y0 = cy - (7 * scale) / 2;
    for (gi, &ch) in code.iter().enumerate() {
        let rows = glyph(ch);
        let gx = x0 + gi as i32 * (glyph_w + gap);
        for (row, bits) in rows.iter().enumerate() {
            for col in 0..5i32 {
                if bits & (0b10000 >> col) == 0 {
                    continue;
                }
                let px = gx + col * scale;
                let py = y0 + row as i32 * scale;
                // shadow pass then main pass
                for dy in -1..scale + 1 {
                    for dx in -1..scale + 1 {
                        let (sx, sy) = (px + dx + 1, py + dy + 1);
                        if sx >= 0 && sy >= 0 && sx < WIDTH as i32 && sy < HEIGHT as i32 {
                            set_px(buf, sx as usize, sy as usize, TEXT_SHADOW);
                        }
                    }
                }
                for dy in 0..scale {
                    for dx in 0..scale {
                        set_px(buf, (px + dx) as usize, (py + dy) as usize, TEXT);
                    }
                }
            }
        }
    }
}

const CODES: [[u8; 2]; 8] = [
    *b"RA", *b"CA", *b"DO", *b"WO", *b"LE", *b"TI", *b"LI", *b"EL",
];

#[inline]
fn phys_index(cell: usize, flipped: bool) -> usize {
    if flipped {
        SQUARES - 1 - cell
    } else {
        cell
    }
}

#[inline]
fn cell_origin(phys: usize) -> (usize, usize) {
    (
        (phys % board::BOARD_WIDTH) * CELL,
        (phys / board::BOARD_WIDTH) * CELL,
    )
}

fn cell_base(phys: usize) -> [u8; 3] {
    let row = phys / board::BOARD_WIDTH;
    let col = phys % board::BOARD_WIDTH;
    if (row + col) % 2 == 0 {
        FELT_A
    } else {
        FELT_B
    }
}

/// Render a frame. `progress` in 0..=1000; values below 1000 draw a thinking
/// bar along the bottom edge.
pub fn render_frame(
    board_cells: &[Option<Piece>; SQUARES],
    flipped: bool,
    progress: u16,
    last_move: Option<(u8, u8)>,
) -> Vec<u8> {
    let mut buf = vec![0u8; WIDTH * HEIGHT * 4];

    // 1. Cell backgrounds + water.
    for cell in 0..SQUARES {
        let phys = phys_index(cell, flipped);
        let (x0, y0) = cell_origin(phys);
        if board::is_water_idx(cell as u8) {
            fill_rect(&mut buf, x0, y0, CELL, CELL, WATER);
            // Three centered dash lines, symmetric about the cell center so a
            // 180-degree rotated (flipped) view renders identically.
            for dy in [8usize, 30, 52] {
                fill_rect(&mut buf, x0 + 18, y0 + dy, 28, 4, WATER_WAVE);
            }
        } else {
            let base = cell_base(phys);
            fill_rect(&mut buf, x0, y0, CELL, CELL, base);
        }
    }

    // 2. Grid lines.
    for x in (0..=WIDTH).step_by(CELL) {
        let x0 = x.saturating_sub(1).min(WIDTH - 1);
        fill_rect(&mut buf, x0, 0, 2, HEIGHT, GRID);
    }
    for y in (0..=HEIGHT).step_by(CELL) {
        let y0 = y.saturating_sub(1).min(HEIGHT - 1);
        fill_rect(&mut buf, 0, y0, WIDTH, 2, GRID);
    }

    // 3. Traps (diamond outline in the owner's colour).
    for t in board::RED_TRAPS {
        draw_trap(&mut buf, t as usize, flipped, RED_LIGHT);
    }
    for t in board::BLUE_TRAPS {
        draw_trap(&mut buf, t as usize, flipped, BLUE_LIGHT);
    }

    // 4. Dens (ring + dot).
    draw_den(&mut buf, board::RED_DEN as usize, flipped, RED_LIGHT);
    draw_den(&mut buf, board::BLUE_DEN as usize, flipped, BLUE_LIGHT);

    // 5. Last-move highlight.
    if let Some((from, to)) = last_move {
        for (sq, alpha) in [(from, 0.18f32), (to, 0.34f32)] {
            let sq = sq as usize;
            if sq >= SQUARES {
                continue;
            }
            let (x0, y0) = cell_origin(phys_index(sq, flipped));
            for y in y0..y0 + CELL {
                for x in x0..x0 + CELL {
                    blend_px(&mut buf, x, y, BAR, alpha);
                }
            }
        }
    }

    // 6. Pieces.
    for cell in 0..SQUARES {
        let Some(piece) = &board_cells[cell] else {
            continue;
        };
        let phys = phys_index(cell, flipped);
        let (x0, y0) = cell_origin(phys);
        let cx = x0 as i32 + CELL as i32 / 2;
        let cy = y0 as i32 + CELL as i32 / 2;
        let (fill, edge) = match piece.owner {
            Side::Red => (RED_DEEP, RED_LIGHT),
            Side::Blue => (BLUE_DEEP, BLUE_LIGHT),
        };
        fill_disc(&mut buf, cx, cy, 22, edge);
        fill_disc(&mut buf, cx, cy, 18, fill);
        let code = CODES[(piece.kind.rank() - 1) as usize];
        draw_code(&mut buf, cx, cy, &code, 2);
    }

    // 7. Outer frame.
    fill_rect(&mut buf, 0, 0, WIDTH, 3, FRAME);
    fill_rect(&mut buf, 0, HEIGHT - 3, WIDTH, 3, FRAME);
    fill_rect(&mut buf, 0, 0, 3, HEIGHT, FRAME);
    fill_rect(&mut buf, WIDTH - 3, 0, 3, HEIGHT, FRAME);

    // 8. Progress bar (thinking indicator).
    if progress < 1000 {
        let bar_h = 8usize;
        let y0 = HEIGHT - bar_h;
        let track = (WIDTH as f32 * 1.0) as usize;
        for y in y0..HEIGHT {
            for x in 0..track {
                blend_px(&mut buf, x, y, TRACK, 0.72);
            }
        }
        let fill_w = (progress.min(1000) as usize * WIDTH) / 1000;
        for y in y0 + 2..HEIGHT - 2 {
            for x in 0..fill_w {
                set_px(&mut buf, x, y, BAR);
            }
        }
    }

    buf
}

fn draw_trap(buf: &mut [u8], cell: usize, flipped: bool, rgb: [u8; 3]) {
    let phys = phys_index(cell, flipped);
    let (x0, y0) = cell_origin(phys);
    let cx = x0 as i32 + CELL as i32 / 2;
    let cy = y0 as i32 + CELL as i32 / 2;
    stroke_diamond(buf, cx, cy, 15, 3, rgb);
    // center pip
    fill_disc(buf, cx, cy, 3, rgb);
}

fn draw_den(buf: &mut [u8], cell: usize, flipped: bool, rgb: [u8; 3]) {
    let phys = phys_index(cell, flipped);
    let (x0, y0) = cell_origin(phys);
    let cx = x0 as i32 + CELL as i32 / 2;
    let cy = y0 as i32 + CELL as i32 / 2;
    stroke_ring(buf, cx, cy, 20, 4, rgb);
    fill_disc(buf, cx, cy, 4, rgb);
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::piece::{Animal, Piece};

    #[test]
    fn frame_has_expected_shape_and_opacity() {
        let board = crate::piece::initial_board();
        let img = render_frame(&board, false, 1000, None);
        assert_eq!(img.len(), WIDTH * HEIGHT * 4);
        assert!(img.chunks_exact(4).all(|px| px[3] == 255));
    }

    fn region_diff(a: &[u8], b: &[u8], phys: usize) -> usize {
        let (x0, y0) = cell_origin(phys);
        let mut diff = 0;
        for y in y0..y0 + CELL {
            for x in x0..x0 + CELL {
                if a[idx(x, y)..idx(x, y) + 4] != b[idx(x, y)..idx(x, y) + 4] {
                    diff += 1;
                }
            }
        }
        diff
    }

    #[test]
    fn flip_moves_pieces_to_diagonal_square() {
        let mut board = [None; SQUARES];
        board[0] = Some(Piece::new(Side::Blue, Animal::Lion));
        let empty = render_frame(&[None; SQUARES], true, 1000, None);
        let flipped = render_frame(&board, true, 1000, None);
        let normal_empty = render_frame(&[None; SQUARES], false, 1000, None);
        let normal = render_frame(&board, false, 1000, None);
        // In flipped view, logical square 0 is drawn at physical index 62.
        assert!(
            region_diff(&empty, &flipped, 62) > 100,
            "piece should be drawn at flipped square"
        );
        assert_eq!(
            region_diff(&empty, &flipped, 0),
            0,
            "flipped origin cell stays empty"
        );
        // And in normal view at square 0.
        assert!(region_diff(&normal_empty, &normal, 0) > 100);
        assert_eq!(region_diff(&normal_empty, &normal, 62), 0);
    }

    #[test]
    fn progress_bar_drawn_only_when_thinking() {
        let board = crate::piece::initial_board();
        let done = render_frame(&board, false, 1000, None);
        let thinking = render_frame(&board, false, 250, None);
        let bottom = (HEIGHT - 4) * WIDTH * 4;
        assert_ne!(done[bottom..], thinking[bottom..]);
    }
}
