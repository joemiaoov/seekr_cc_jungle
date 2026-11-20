# Jungle (Dou Shou Qi) — Architecture

## Tech Stack

| Concern | Choice | Reason |
|---|---|---|
| Engine language | Rust → WebAssembly (`wasm32-unknown-unknown`) | Native-speed search in the browser, memory-safe, no plugins |
| JS↔WASM bridge | `wasm-bindgen` (`--target web`) | Standard, minimal glue |
| UI | Vanilla HTML/CSS/JS, canvas rendering | No frameworks, no build tooling at runtime, fully static |
| AI host | Web Worker (module worker), main-thread fallback | UI stays responsive while the engine searches |
| Packaging | Static files + single-file `jungle-standalone.html` | `file://`-safe and directly deployable to static hosts |
| Testing | `cargo test` (engine) + headless-Chrome smoke test (`tools/smoke.mjs`) | Logic and end-to-end coverage |

## Module Map

```
web/
  index.html            # page shell: toolbar, board canvas, side panel
  styles.css            # Lacquer & Jade theme (single source of truth)
  js/
    main.js             # entry point: worker lifecycle, game state, UI wiring
    board.js            # canvas board renderer, input handling, animations
    worker.js           # module worker owning the WASM engine instance
    audio.js            # synthesized SFX (Web Audio), no asset files
    storage.js          # localStorage persistence (keys prefixed `jungle.`)
  engine/               # Rust crate `jungle-engine`
    src/
      piece.rs          # PieceType, Player, ranks, movement tables
      board.rs          # terrain layout, dens, traps, river geometry, jump rules
      moves.rs          # Move representation
      rules.rs          # legal moves, capture legality, result detection,
                        # repetition key
      game.rs           # game controller: turns, win/draw detection,
                        # repetition tracking, ply cap
      eval.rs           # evaluation function (material + position + mobility)
      engine.rs         # search: IDDFS + aspiration windows + alpha-beta + TT
                        # + LMR/null-move + killer/history + SEE + quiescence
      lib.rs            # wasm-bindgen surface: JungleEngine class
    tests/integration.rs
tools/
  build.mjs             # cargo → wasm-bindgen → release/ assembly (+ standalone)
  serve.mjs             # static dev server for release/
  smoke.mjs             # headless-Chrome end-to-end test (http and file://)
```

## Data Flow

```
user click → main.js → worker.js (postMessage)
                          │
                          ▼
                    jungle_engine.wasm   (rules + search, authoritative)
                          │
                          ▼
                 state JSON (serde) → main.js → board.js re-render + panel
```

The engine is the single source of truth for rules and game state. The UI
never decides legality; it asks the engine for legal moves and renders what
comes back. All communication across the worker boundary is plain JSON.

Engine state JSON (abridged):

```json
{
  "pieces": [{ "type": "lion", "rank": 7, "player": "top|bottom",
               "symbol": "🦁", "col": 0, "row": 0 }],
  "currentSide": "bottom",
  "humanPlayer": "bottom",
  "isGameOver": false,
  "winner": null,
  "drawReason": null,
  "legalMoves": [{ "from": {"col": 0, "row": 0}, "to": {"col": 0, "row": 1} }],
  "history": [{ "from": {...}, "to": {...}, "isJump": false, "isCapture": false }]
}
```

## Key Design Decisions

### One source of truth for rules
`rules.rs` decides legality and game result; `game.rs` adds turn order,
repetition tracking (via `PositionKey`) and the 200-ply draw cap. The search
uses the same `result()` and repetition key, so search and game can never
disagree about the outcome.

### Standard (Wikipedia) rules
- Lion jumps the 4-row gap and the 3-column pond gap across the river; the
  tiger jumps only the 3-column gap. A jump starts on a bank, crosses ≥1
  contiguous water squares and lands on the first non-water square. A rat on
  any intervening water square blocks the jump.
- Only the rat may enter water. A rat in water can only be captured by a rat
  in water, and cannot capture the elephant.
- A piece on one of the **opponent's** trap squares is reduced to effective
  rank 0 and may be captured by anything; own traps don't affect a piece.
- Equal rank: attacker wins. Elephant never captures the rat; the land rat
  captures the elephant.

### AI architecture
- Iterative deepening with aspiration windows (fail-high/low re-search with
  widening bounds); depth limited by difficulty: 2 / 4 / 7, with time limits
  0.6 / 1.0 / 3.0 s.
- Alpha-beta with a transposition table keyed by position; entries store
  depth, score, flag (exact/lower/upper) and best move.
- Move ordering: TT move → captures (MVV-LVA tie-broken by SEE) → killer
  moves → history heuristic → den-ward progression.
- Capture-only quiescence search (SEE-pruned) at the leaves; late-move
  reductions on quiet moves; null-move pruning when not in check; a den-threat
  extension (search deepens when an enemy-den capture is one move away).
- Immediate-win check at the root.
- The search runs in a dedicated worker; the main thread renders and handles
  input. Input is ignored while the AI is thinking.

### file:// and Cloudflare Pages compatibility
- No CDN, fonts, or images — everything is local or inlined (the favicon is a
  data URI; sounds are synthesized; piece glyphs are system emoji).
- The wasm binary is loaded from bytes, never via `fetch` of a `file://` URL:
  `main.js` reads `window.__JUNGLE_WASM_BASE64` when present (standalone
  build) or fetches `pkg/jungle_engine_bg.wasm` over http(s).
- `release/jungle-standalone.html` inlines CSS + JS + base64 wasm + the worker
  source (as a Blob URL). The worker cannot see main-thread globals, so the
  engine factory is inlined into the worker source by `tools/build.mjs`.
- `tools/build.mjs` verifies the concatenated classic script parses
  (`new Function`) and warns on external references (only the SVG namespace
  identifier is expected).

### UI / interaction
- Lacquer & Jade theme: single stylesheet, gradients and shadows, no assets.
- Flip is a pure view transform in `board.js` (`_displayPos`); game state,
  sides and turn order are untouched.
- First move (human/AI) is a panel toggle persisted in localStorage together
  with difficulty, flip state, sound and AI-vs-AI mode.
- The side panel shows captured-piece trays (diffed from the initial setup)
  with a material balance readout and a numbered move list.

## Build and Release

`npm run build` (`tools/build.mjs`):

1. `cargo build --release --target wasm32-unknown-unknown`
2. `wasm-bindgen --target web` → `web/pkg/`
3. Copies `web/{index.html,styles.css,js,pkg}` into `release/`
4. Emits `release/jungle-standalone.html` (CSS + JS + base64 wasm inlined)
5. Self-check: the concatenated script parses; external references warn

`release/` is the deploy root for Cloudflare Pages (static, no build command
when uploaded directly). `tools/serve.mjs` serves it at
`http://localhost:8080/` for local verification; `tools/smoke.mjs` runs the
headless end-to-end test against both the served site and the standalone
`file://` build.

## Test Strategy

- `cargo test --manifest-path web/engine/Cargo.toml` — rules (trap/rat/jump
  geometry), result detection, repetition and ply-cap draws, AI legality
  fuzzing, strength smoke tests.
- `node tools/smoke.mjs` — boots `release/` in headless Chrome over http and
  via `file://`: ready state, canvas rendering, a full human move + AI reply,
  toggles, AI-vs-AI, new-game reset, console-error gate.
