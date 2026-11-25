//! Jungle (Dou Shou Qi) — Arena competitor component.
//!
//! This crate compiles to a `wasm32-unknown-unknown` core module that is
//! wrapped into a WebAssembly Component implementing the `jungle:arena` WIT
//! world (`wit/jungle.wit` at the repository root):
//!
//!   * imports: `jungle:arena/display.present` (the only import),
//!   * exports: `jungle:arena/game` — `info`, `init`, `choose-move`, `render`.
//!
//! Everything else — board representation, rules (`desktop-jungle-v2`), the
//! search, the evaluation, the software rasteriser — is ordinary Rust and
//! is exercised by host-side `cargo test`.

pub mod board;
pub mod engine;
pub mod eval;
pub mod game;
pub mod identity;
pub mod moves;
pub mod piece;
pub mod render;
pub mod rules;
#[cfg(feature = "standalone")]
pub mod wasm_api;

#[cfg(not(feature = "standalone"))]
mod bindings {
    // WIT lives at <repo>/wit/jungle.wit; the crate is at <repo>/web/engine.
    // The standalone browser build has no use for the component bindings;
    // without this gate the WIT import leaks into the wasm-bindgen module.
    wit_bindgen::generate!({ path: "../../wit", world: "competitor" });
}

#[cfg(not(feature = "standalone"))]
mod component {
    use std::cell::RefCell;

    use crate::bindings::exports::jungle::arena::game::{
        Animal as WitAnimal, Guest, Level, Metadata, Phase, PlyMove, Side as WitSide, Snapshot,
    };
    use crate::board::SQUARE_COUNT;
    use crate::game::{Game, Reason, Status};
    use crate::piece::{Animal, Piece, Side};

    struct Component;

    #[derive(Clone, Copy)]
    struct InitState {
        difficulty: Level,
        seed: u32,
    }

    thread_local! {
        /// Written exactly once per `init` call (per match); read by `choose-move`
        /// and `render`. Absent when the host calls us without `init` — handled
        /// with sensible defaults so `info`/`render` never trap.
        static INIT: RefCell<Option<InitState>> = const { RefCell::new(None) };
    }

    fn init_state() -> Option<InitState> {
        INIT.with(|s| *s.borrow())
    }

    fn piece_from_wit(p: &crate::bindings::exports::jungle::arena::game::Piece) -> Option<Piece> {
        let owner = match p.owner {
            WitSide::Red => Side::Red,
            WitSide::Blue => Side::Blue,
        };
        let kind = match p.kind {
            WitAnimal::Rat => Animal::Rat,
            WitAnimal::Cat => Animal::Cat,
            WitAnimal::Dog => Animal::Dog,
            WitAnimal::Wolf => Animal::Wolf,
            WitAnimal::Leopard => Animal::Leopard,
            WitAnimal::Tiger => Animal::Tiger,
            WitAnimal::Lion => Animal::Lion,
            WitAnimal::Elephant => Animal::Elephant,
        };
        Some(Piece::new(owner, kind))
    }

    fn side_from_wit(s: WitSide) -> Side {
        match s {
            WitSide::Red => Side::Red,
            WitSide::Blue => Side::Blue,
        }
    }

    fn status_from_wit(s: Phase) -> Status {
        match s {
            Phase::Playing => Status::Playing,
            Phase::Won => Status::Won,
            Phase::Drawn => Status::Drawn,
            Phase::Forfeited => Status::Forfeited,
        }
    }

    /// Best-effort reverse mapping for the `reason` string the host gives us.
    /// Unknown values degrade to `Reason::None`, which only affects nothing the
    /// rules engine consumes — the Arena re-derives terminal state from its own
    /// snapshot, we only use `reason` for reporting symmetry.
    fn reason_from_str(s: &str) -> Reason {
        match s {
            "den" => Reason::Den,
            "elimination" => Reason::Elimination,
            "immobilization" => Reason::Immobilization,
            "repetition" => Reason::Repetition,
            "no-capture" => Reason::NoCapture,
            "timeout" => Reason::Timeout,
            "trap" => Reason::Trap,
            "invalid-move" => Reason::InvalidMove,
            _ => Reason::None,
        }
    }

    /// Decode the host snapshot into our own snapshot type.
    ///
    /// The board list in WIT is always 63 entries for a well-formed snapshot; we
    /// tolerate any length by truncating/padding so a buggy host can never drive
    /// us into out-of-bounds memory (the match simply becomes garbage-but-safe).
    fn snapshot_to_game(state: &Snapshot) -> Game {
        let mut board = [None; SQUARE_COUNT];
        for (i, slot) in state.board.iter().take(SQUARE_COUNT).enumerate() {
            board[i] = slot.as_ref().and_then(piece_from_wit);
        }
        let history: Vec<(u8, u8)> = state.history.iter().map(|m| (m.src, m.dst)).collect();
        Game::from_snapshot(
            board,
            side_from_wit(state.first_side),
            side_from_wit(state.to_play),
            state.rev as u64,
            state.no_capture_plies,
            &history,
            status_from_wit(state.status),
            state.winner.map(side_from_wit),
            reason_from_str(&state.reason),
        )
    }

    fn difficulty_cap(level: Level) -> u64 {
        match level {
            Level::Easy => crate::engine::EASY_NODE_BUDGET,
            Level::Medium => crate::engine::MEDIUM_NODE_BUDGET,
            Level::Hard => crate::engine::HARD_NODE_BUDGET,
        }
    }

    impl Guest for Component {
        fn info() -> Metadata {
            Metadata {
                title: crate::identity::title(),
                game_version: crate::identity::VERSION.to_string(),
                model: crate::identity::MODEL.to_string(),
                code_agent: crate::identity::CODE_AGENT.to_string(),
                model_platform: crate::identity::MODEL_PLATFORM.to_string(),
                github_url: crate::identity::GITHUB_URL.to_string(),
                engine_version: crate::identity::ENGINE_VERSION.to_string(),
                runtime: crate::identity::RUNTIME.to_string(),
                rules_id: crate::identity::RULES_ID.to_string(),
                rules_digest: crate::identity::RULES_DIGEST.to_string(),
            }
        }

        fn init(config: crate::bindings::exports::jungle::arena::game::Settings) {
            INIT.with(|cell| {
                let _ = config.seat; // seat is informational; choose-move infers the side from the snapshot.
                *cell.borrow_mut() = Some(InitState {
                    difficulty: config.difficulty,
                    seed: config.seed,
                });
            });
        }

        fn choose_move(state: Snapshot, legal: Vec<PlyMove>, node_budget: u32) -> u32 {
            if legal.is_empty() {
                return 0;
            }
            let init = init_state();
            // Arena guarantees init() ran, but never trap if it didn't.
            let (difficulty, seed) = match init {
                Some(s) => (s.difficulty, s.seed),
                None => (Level::Medium, 0x5EED_5EED),
            };
            let budget = (node_budget as u64).min(difficulty_cap(difficulty)) as u32;

            let game = snapshot_to_game(&state);
            if game.is_terminal() {
                return 0;
            }
            let counts = game.position_counts();
            let chosen =
                crate::engine::search_best_move(game.board(), game.to_play(), &counts, seed, budget);

            // Map the chosen move back onto the *caller-provided* legal list so
            // the returned index is always meaningful to the Arena, even if its
            // move generation ever diverged from ours.
            if let Some(mv) = chosen {
                let (from, to) = (mv.from, mv.to);
                for (i, ply) in legal.iter().enumerate() {
                    if ply.src == from && ply.dst == to {
                        return i as u32;
                    }
                }
            }
            0
        }

        fn render(state: Snapshot, flipped: bool, progress: u16) {
            let mut board = [None; SQUARE_COUNT];
            for (i, slot) in state.board.iter().take(SQUARE_COUNT).enumerate() {
                board[i] = slot.as_ref().and_then(piece_from_wit);
            }
            let last_move = state.history.last().map(|m| (m.src, m.dst));
            let rgba = crate::render::render_frame(&board, flipped, progress.min(1000), last_move);
            crate::bindings::jungle::arena::display::present(
                crate::render::WIDTH as u16,
                crate::render::HEIGHT as u16,
                &rgba,
            );
        }
    }

    crate::bindings::export!(Component with_types_in crate::bindings);
}
