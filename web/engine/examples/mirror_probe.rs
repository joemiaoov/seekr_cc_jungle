//! Diagnostic probe: what does the search actually see from the opening?
use jungle_engine::engine::search_best_move;
use jungle_engine::eval;
use jungle_engine::piece::{initial_board, Side};
use jungle_engine::rules;
use std::collections::HashMap;

fn main() {
    let board = initial_board();
    let mut counts = HashMap::new();
    counts.insert(rules::position_key(&board, Side::Red), 1u32);
    let legal = rules::legal_moves(&board, Side::Red);
    println!("legal moves: {}", legal.len());

    let mut scored: Vec<(f64, jungle_engine::moves::Move)> = legal
        .iter()
        .map(|m| {
            let child = rules::apply_move(&board, m);
            (-eval::evaluate(&child, Side::Blue), *m)
        })
        .collect();
    scored.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap());
    println!("\nstatic (1-ply) ranking, best for red first:");
    for (i, (v, m)) in scored.iter().take(10).enumerate() {
        println!("  #{i}: {} -> {} score={v:.2}", m.from, m.to);
    }

    for budget in [2_000u32, 10_000, 40_000, 150_000, 600_000] {
        let t0 = std::time::Instant::now();
        let mv = search_best_move(&board, Side::Red, &counts, 1, budget).unwrap();
        println!(
            "budget {budget:>7}: move {} -> {}  ({:?})",
            mv.from,
            mv.to,
            t0.elapsed()
        );
    }

    println!("\neval(initial, Red) = {}", eval::evaluate(&board, Side::Red));
}
