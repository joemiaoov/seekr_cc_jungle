use jungle_engine::engine::search_best_move_with_deadline;
use jungle_engine::piece::{initial_board, Side};
use jungle_engine::rules;
use std::time::{Instant, SystemTime, UNIX_EPOCH};

fn now_ms() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_secs_f64()
        * 1000.0
}

fn main() {
    let board = initial_board();
    let mut counts = std::collections::HashMap::new();
    counts.insert(rules::position_key(&board, Side::Red), 1u32);
    for budget in [600_000u32] {
        let t0 = now_ms();
        let mv = search_best_move_with_deadline(
            &board,
            Side::Red,
            &counts,
            0x5EED_CAFE,
            budget,
            Some(now_ms() + 900.0),
        );
        let dt = now_ms() - t0;
        println!(
            "budget {:>7} +900ms deadline -> {:?} in {:.0} ms",
            budget,
            mv.map(|m| m.wire()),
            dt
        );
    }
}
