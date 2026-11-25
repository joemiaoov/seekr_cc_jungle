//! Fixture opponent for the browser conformance host.
//!
//! This is NOT a credible player and must never be uploaded to the Arena.
//! It exists so the conformance host can play the release component against a
//! dead-simple opponent over the real `jungle:arena/game@1.0.0` contract:
//!
//!   * `choose-move` always returns index 0 of the caller-provided legal list
//!     (or 0 when the list is empty, mirroring the release component);
//!   * `render` paints a deliberately distinguishable frame — dark slate
//!     field, geometric piece markers, a progress strip — with fully opaque
//!     pixels, so a frame from this component can never be mistaken for a
//!     frame from the release component.
//!
//! The rules it needs (reading the board out of a snapshot) are duplicated
//! minimally from the shared WIT types; no chess strength of any kind.

mod bindings {
    // WIT lives at <repo>/wit/jungle.wit; this crate is at
    // <repo>/tools/fixture-opponent.
    wit_bindgen::generate!({ path: "../../wit", world: "competitor" });
}

use bindings::exports::jungle::arena::game::{
    Animal, Guest, Metadata, PlyMove, Settings, Side, Snapshot,
};

struct Fixture;

const WATER: [usize; 12] = [22, 23, 25, 26, 29, 30, 32, 33, 36, 37, 39, 40];
const RED_DEN: usize = 59;
const BLUE_DEN: usize = 3;
const RED_TRAPS: [usize; 3] = [52, 58, 60];
const BLUE_TRAPS: [usize; 3] = [2, 4, 10];
const WIDTH: u32 = 448;
const HEIGHT: u32 = 576;
const CELL: u32 = 64;
const BOARD_CELLS: usize = 63;

fn piece_fill(kind: Animal) -> [u8; 3] {
    // Bright, saturated, deliberately unlike the release renderer.
    match kind {
        Animal::Rat => [255, 214, 0],
        Animal::Cat => [255, 128, 0],
        Animal::Dog => [0, 230, 118],
        Animal::Wolf => [156, 39, 176],
        Animal::Leopard => [255, 64, 129],
        Animal::Tiger => [255, 87, 34],
        Animal::Lion => [255, 235, 59],
        Animal::Elephant => [38, 166, 154],
    }
}

fn put(frame: &mut [u8], x: i32, y: i32, rgb: [u8; 3]) {
    if x < 0 || y < 0 || x as u32 >= WIDTH || y as u32 >= HEIGHT {
        return;
    }
    let i = (y as u32 * WIDTH + x as u32) as usize * 4;
    frame[i] = rgb[0];
    frame[i + 1] = rgb[1];
    frame[i + 2] = rgb[2];
    frame[i + 3] = 255;
}

fn fill_rect(frame: &mut [u8], x0: i32, y0: i32, w: u32, h: u32, rgb: [u8; 3]) {
    for y in y0..y0 + h as i32 {
        for x in x0..x0 + w as i32 {
            put(frame, x, y, rgb);
        }
    }
}

fn fill_circle(frame: &mut [u8], cx: i32, cy: i32, r: i32, rgb: [u8; 3]) {
    let r2 = r * r;
    for dy in -r..=r {
        let dx = ((r2 - dy * dy) as f64).sqrt() as i32;
        for x in (cx - dx)..=(cx + dx) {
            put(frame, x, cy + dy, rgb);
        }
    }
}

impl Guest for Fixture {
    fn info() -> Metadata {
        Metadata {
            title: "seekr-fixture-opponent (test double)".into(),
            game_version: env!("CARGO_PKG_VERSION").into(),
            model: "fixture-opponent".into(),
            code_agent: "hand-written".into(),
            model_platform: "".into(),
            github_url: "https://github.com/joemiaoov/seekr_cc_jungle".into(),
            engine_version: concat!("fixture-opponent/", env!("CARGO_PKG_VERSION")).into(),
            runtime: "wasm32-unknown-unknown+component-model".into(),
            rules_id: "desktop-jungle-v2".into(),
            rules_digest: "a457bbc009e975a9eafe5ff1f8fa40ca2548f2a689b121c8c4ed99dd0f3fdc57".into(),
        }
    }

    fn init(_config: Settings) {}

    fn choose_move(_state: Snapshot, legal: Vec<PlyMove>, _node_budget: u32) -> u32 {
        let _ = legal;
        0
    }

    fn render(state: Snapshot, flipped: bool, progress: u16) {
        let mut frame = vec![0u8; (WIDTH * HEIGHT * 4) as usize];

        // Dark slate field with a subtle two-tone checkerboard.
        for y in 0..9u32 {
            for x in 0..7u32 {
                let dark = (x + y) % 2 == 0;
                fill_rect(
                    &mut frame,
                    (x * CELL) as i32,
                    (y * CELL) as i32,
                    CELL,
                    CELL,
                    if dark { [30, 33, 44] } else { [38, 42, 56] },
                );
            }
        }

        for sq in WATER {
            let (x, y) = cell_origin(sq, flipped);
            fill_rect(&mut frame, x + 4, y + 4, CELL - 8, CELL - 8, [26, 84, 142]);
        }
        for den in [RED_DEN, BLUE_DEN] {
            let (x, y) = cell_origin(den, flipped);
            let rgb = if den == RED_DEN { [140, 40, 38] } else { [30, 60, 130] };
            fill_rect(&mut frame, x + 4, y + 4, CELL - 8, CELL - 8, rgb);
        }
        for trap in RED_TRAPS {
            let (x, y) = cell_origin(trap, flipped);
            fill_rect(&mut frame, x + 8, y + 8, CELL - 16, CELL - 16, [84, 40, 40]);
        }
        for trap in BLUE_TRAPS {
            let (x, y) = cell_origin(trap, flipped);
            fill_rect(&mut frame, x + 8, y + 8, CELL - 16, CELL - 16, [40, 50, 84]);
        }

        for idx in 0..BOARD_CELLS {
            let Some(Some(piece)) = state.board.get(idx) else { continue };
            let square = if flipped { BOARD_CELLS - 1 - idx } else { idx };
            let cx = (square % 7) as i32 * CELL as i32 + (CELL / 2) as i32;
            let cy = (square / 7) as i32 * CELL as i32 + (CELL / 2) as i32;
            let side_ring = if piece.owner == Side::Red { [255, 200, 200] } else { [200, 220, 255] };
            fill_circle(&mut frame, cx, cy, 26, side_ring);
            fill_circle(&mut frame, cx, cy, 21, piece_fill(piece.kind));
            // Inner mark: filled circle for red, ring (hollow) for blue.
            match piece.owner {
                Side::Red => fill_circle(&mut frame, cx, cy, 8, [20, 20, 20]),
                Side::Blue => {
                    fill_circle(&mut frame, cx, cy, 9, [20, 20, 20]);
                    fill_circle(&mut frame, cx, cy, 5, piece_fill(piece.kind));
                }
            }
        }

        // Progress strip along the bottom edge (progress is 0..=1000).
        let p = progress.min(1000) as u32;
        let bar_w = WIDTH * p / 1000;
        fill_rect(&mut frame, 0, (HEIGHT - 6) as i32, bar_w, 6, [250, 250, 250]);

        crate::bindings::jungle::arena::display::present(WIDTH as u16, HEIGHT as u16, &frame);
    }
}

/// Cell origin (top-left) for a board index, honoring the flip.
fn cell_origin(idx: usize, flipped: bool) -> (i32, i32) {
    let square = if flipped { BOARD_CELLS - 1 - idx } else { idx };
    (((square % 7) as i32) * CELL as i32, ((square / 7) as i32) * CELL as i32)
}

bindings::export!(Fixture with_types_in bindings);
