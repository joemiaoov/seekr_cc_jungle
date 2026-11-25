//! Native side of the cross-build parity check (Milestone 4).
//!
//! Prints a deterministic JSON report covering:
//!   * strategy choices: for a fixed list of positions, the `(src, dst)` move
//!     the engine picks under an exact (seed, budget);
//!   * the 23 portable rules vectors: legal booleans from the native rules;
//!   * a sanity check that the den capture leaves the den occupied;
//!   * the settled board bytes for both orientations (render_frame), so the
//!     Node driver can compare against the release component.
//!
//! The Node driver (tools/parity.mjs) runs the SAME positions through the
//! release component (via jco) and diffs. Any disagreement means the native
//! build and the Arena component disagree.
//!
//! Usage:  cargo run --release --example parity
//!
//! Determinism notes: the search is node-budgeted and clock-free
//! (`search_best_move`), and hash-map iteration is never part of the result
//! path, so this output is stable across runs and platforms.

use jungle_engine::engine::search_best_move;
use jungle_engine::game::{Game, Reason, Status};
use jungle_engine::piece::{initial_board, Animal, Piece, Side};
use jungle_engine::render::{render_frame, HEIGHT, WIDTH};
use jungle_engine::rules;
use std::collections::HashMap;

const BUDGET: u32 = 20_000;
const SEED: u32 = 20_261_120;

fn board_from_pairs(pairs: &[(usize, &str, &str)]) -> [Option<Piece>; 63] {
    let mut board = [None; 63];
    for (idx, owner, kind) in pairs {
        let side = match *owner {
            "red" => Side::Red,
            "blue" => Side::Blue,
            other => panic!("bad owner {other}"),
        };
        let kind = match *kind {
            "rat" => Animal::Rat,
            "cat" => Animal::Cat,
            "dog" => Animal::Dog,
            "wolf" => Animal::Wolf,
            "leopard" => Animal::Leopard,
            "tiger" => Animal::Tiger,
            "lion" => Animal::Lion,
            "elephant" => Animal::Elephant,
            other => panic!("bad kind {other}"),
        };
        board[*idx] = Some(Piece::new(side, kind));
    }
    board
}

fn main() {
    // ── 1. Strategy positions ──────────────────────────────────────────────
    let opening = initial_board();

    // A mid-game position reached by a fixed line from the opening. Replayed
    // through the native rules so piece placement is always legal. Every ply
    // is a quiet single-square move onto an empty dry square (no dens, no
    // water), so the line is legal by construction; the replay below asserts it.
    let line: &[(u8, u8)] = &[
        (42, 35), // red elephant forward (col 0)
        (20, 27), // blue elephant forward (col 6)
        (50, 43), // red cat forward (col 1)
        (12, 19), // blue cat forward (col 5)
        (54, 47), // red dog forward (col 5)
        (8, 15),  // blue dog forward (col 1)
    ];
    // Build the mid-game position exactly the way the Arena hands it to the
    // component: a snapshot whose history is replayed to rebuild repetition
    // counts. Using Game::from_snapshot keeps the two paths identical.
    let mut probe = Game::new(Side::Red);
    for &(src, dst) in line {
        let mv = rules::legal_moves(probe.board(), probe.to_play())
            .into_iter()
            .find(|m| m.from == src && m.to == dst)
            .expect("scripted line must stay legal");
        assert!(probe.make_move(&mv).is_some(), "scripted ply must apply");
    }
    let mid_board = *probe.board();
    let side = probe.to_play();
    let mid_game = Game::from_snapshot(
        mid_board,
        Side::Red,
        side,
        line.len() as u64,
        0, // no captures on this line
        line,
        Status::Playing,
        None,
        Reason::None,
    );
    let mid_counts = mid_game.position_counts();

    let sparse_tiger_jump = board_from_pairs(&[(21, "red", "tiger"), (0, "blue", "rat")]);
    let sparse_rat_elephant = board_from_pairs(&[(42, "red", "rat"), (43, "blue", "elephant")]);
    let sparse_den_attack = board_from_pairs(&[
        (9, "red", "lion"),
        (2, "red", "rat"),
        (0, "blue", "cat"),
        (7, "blue", "dog"),
    ]);
    let mut endgame = [None; 63];
    endgame[58] = Some(Piece::new(Side::Red, Animal::Rat)); // red rat next to own den
    endgame[0] = Some(Piece::new(Side::Blue, Animal::Elephant));
    endgame[6] = Some(Piece::new(Side::Blue, Animal::Dog));

    let mut strategy: Vec<String> = Vec::new();
    let singleton = |board: &[Option<Piece>; 63], side: Side| {
        let mut m = HashMap::new();
        m.insert(rules::position_key(board, side), 1u32);
        m
    };

    let opening_counts = singleton(&opening, Side::Red);
    let mv = search_best_move(&opening, Side::Red, &opening_counts, SEED, BUDGET)
        .expect("opening has legal moves");
    strategy.push(format!(
        "{{\"name\":\"opening-red\",\"src\":{},\"dst\":{}}}",
        mv.from, mv.to
    ));

    let mv = search_best_move(mid_game.board(), side, &mid_counts, SEED, BUDGET)
        .expect("mid-game has legal moves");
    strategy.push(format!(
        "{{\"name\":\"after-six-plies\",\"src\":{},\"dst\":{}}}",
        mv.from, mv.to
    ));

    for (name, board) in [
        ("tiger-jump-capture", &sparse_tiger_jump),
        ("rat-takes-elephant", &sparse_rat_elephant),
        ("den-attack", &sparse_den_attack),
        ("rat-endgame", &endgame),
    ] {
        let counts = singleton(board, Side::Red);
        let mv = search_best_move(board, Side::Red, &counts, SEED, BUDGET)
            .expect("sparse position has legal moves");
        strategy.push(format!(
            "{{\"name\":\"{name}\",\"src\":{},\"dst\":{}}}",
            mv.from, mv.to
        ));
    }

    // ── 2. Portable rules vectors ──────────────────────────────────────────
    // Mirrors tools/arena-lib.mjs CONFORMANCE_CASES, but through the native
    // rules engine. Keep this table in sync with the JS one.
    let vectors: &[(&str, &[(usize, &str, &str)], (u8, u8), bool)] = &[
        ("lion-short", &[(21, "red", "lion"), (0, "blue", "rat")], (21, 24), true),
        ("lion-long", &[(15, "red", "lion"), (0, "blue", "rat")], (15, 43), true),
        ("tiger-short", &[(21, "red", "tiger"), (0, "blue", "rat")], (21, 24), true),
        ("tiger-long", &[(15, "red", "tiger"), (0, "blue", "rat")], (15, 43), false),
        ("jump-own-rat", &[(15, "red", "lion"), (29, "red", "rat"), (0, "blue", "cat")], (15, 43), false),
        ("jump-enemy-rat", &[(21, "red", "tiger"), (23, "blue", "rat")], (21, 24), false),
        ("jump-capture", &[(21, "red", "tiger"), (24, "blue", "dog")], (21, 24), true),
        ("jump-stronger", &[(21, "red", "tiger"), (24, "blue", "elephant")], (21, 24), false),
        ("rat-swims", &[(21, "red", "rat"), (0, "blue", "cat")], (21, 22), true),
        ("cat-cannot-swim", &[(21, "red", "cat"), (0, "blue", "rat")], (21, 22), false),
        ("water-to-land", &[(22, "red", "rat"), (21, "blue", "elephant")], (22, 21), false),
        ("land-to-water", &[(21, "red", "rat"), (22, "blue", "rat")], (21, 22), false),
        ("water-capture", &[(22, "red", "rat"), (23, "blue", "rat")], (22, 23), true),
        ("rat-elephant", &[(42, "red", "rat"), (43, "blue", "elephant")], (42, 43), true),
        ("elephant-rat", &[(42, "red", "elephant"), (43, "blue", "rat")], (42, 43), false),
        ("equal-rank", &[(42, "red", "dog"), (43, "blue", "dog")], (42, 43), true),
        ("trapped-elephant", &[(51, "red", "cat"), (52, "blue", "elephant")], (51, 52), true),
        ("trapped-rat", &[(51, "red", "elephant"), (52, "blue", "rat")], (51, 52), true),
        ("trapped-attacker", &[(10, "red", "tiger"), (11, "blue", "cat")], (10, 11), false),
        ("leave-trap-empty", &[(10, "red", "tiger"), (0, "blue", "cat")], (10, 11), true),
        ("own-den", &[(58, "red", "cat"), (0, "blue", "rat")], (58, 59), false),
        ("enemy-den", &[(2, "red", "cat"), (0, "blue", "rat")], (2, 3), true),
        ("friendly-occupied", &[(42, "red", "cat"), (43, "red", "elephant"), (0, "blue", "rat")], (42, 43), false),
    ];
    let mut vectors_out = Vec::new();
    for (name, layout, (src, dst), expected) in vectors {
        let board = board_from_pairs(layout);
        let moves = rules::legal_moves(&board, Side::Red);
        let found = moves.iter().any(|m| m.from == *src && m.to == *dst);
        vectors_out.push(format!(
            "{{\"name\":\"{name}\",\"expected\":{expected},\"native\":{found}}}"
        ));
    }

    // ── 3. Den capture leaves the den occupied ────────────────────────────
    let den_board = board_from_pairs(&[(2, "red", "cat"), (0, "blue", "rat")]);
    let den_mv = rules::legal_moves(&den_board, Side::Red)
        .into_iter()
        .find(|m| m.from == 2 && m.to == 3)
        .expect("den move must be legal");
    let after = rules::apply_move(&den_board, &den_mv);
    let den_ok = matches!(after[3], Some(p) if p.owner == Side::Red && p.kind == Animal::Cat)
        && after[2].is_none();

    // ── 4. Settled frames ──────────────────────────────────────────────────
    let frame_unflipped = render_frame(&initial_board(), false, 1000, None);
    let frame_flipped = render_frame(&initial_board(), true, 1000, None);

    // Write the raw frames next to the JSON report; the Node driver compares
    // them byte-for-byte against the component's present() output.
    let out_dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("..")
        .join("..")
        .join("build")
        .join("parity");
    std::fs::create_dir_all(&out_dir).expect("create build/parity");
    std::fs::write(out_dir.join("native-unflipped.rgba"), &frame_unflipped)
        .expect("write unflipped frame");
    std::fs::write(out_dir.join("native-flipped.rgba"), &frame_flipped)
        .expect("write flipped frame");

    // ── 5. Emit JSON ──────────────────────────────────────────────────────────
    let mut out = String::new();
    out.push_str("{\n  \"seed\": ");
    out.push_str(&SEED.to_string());
    out.push_str(",\n  \"budget\": ");
    out.push_str(&BUDGET.to_string());
    out.push_str(",\n  \"strategy\": [\n");
    out.push_str(&strategy.join(",\n"));
    out.push_str("\n  ],\n  \"vectors\": [\n");
    out.push_str(&vectors_out.join(",\n"));
    out.push_str("\n  ],\n  \"adjudication\": {\n");
    out.push_str(&format!("    \"den_capture_lands_on_den\": {den_ok}\n"));
    out.push_str("  },\n");
    out.push_str("  \"frames\": {\n");
    out.push_str(&format!("    \"width\": {WIDTH},\n    \"height\": {HEIGHT},\n"));
    out.push_str(&format!("    \"unflipped_len\": {},\n", frame_unflipped.len()));
    out.push_str(&format!("    \"flipped_len\": {}\n", frame_flipped.len()));
    out.push_str("  }\n}\n");
    let report_path = out_dir.join("native.json");
    std::fs::write(&report_path, &out).expect("write native parity report");

    print!("{out}");
    eprintln!("parity: wrote {}", report_path.display());
}
