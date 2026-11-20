# Seekr Jungle (Dou Shou Qi)

Jungle — the classic Chinese animal board game — playable in any modern browser
against a strong built-in AI. The game engine is written in Rust and compiled
to WebAssembly; the interface is plain HTML/CSS/JavaScript with no frameworks
and no runtime dependencies. The whole app is a fully static site: it runs from
`file://`, from any static web server, and is ready to deploy to Cloudflare
Pages (or any static host) as-is.

## Quick Start

### Play it now (no build needed)

- Open `release/jungle-standalone.html` directly in a browser, **or**
- Serve the `release/` folder and open `index.html`:

  ```bash
  npm run serve          # http://localhost:8080/
  ```

  (any static file server pointed at `release/` works)

### Build from source

Prerequisites:

- [Rust](https://rustup.rs/) with the `wasm32-unknown-unknown` target:
  ```bash
  rustup target add wasm32-unknown-unknown
  ```
- `wasm-bindgen-cli` matching the `wasm-bindgen` version in
  `web/engine/Cargo.toml`:
  ```bash
  cargo install wasm-bindgen-cli
  ```
- Node.js 18+ (only for the build/serve/test scripts — the game itself has no
  JavaScript dependencies)

Build:

```bash
npm run build
```

This compiles the engine to `web/pkg/`, assembles `release/` (static site +
`jungle-standalone.html`), and checks that the artifacts are self-contained.

Run the tests:

```bash
npm test                 # cargo test on the engine
cargo test --manifest-path web/engine/Cargo.toml --release
node tools/smoke.mjs     # headless-Chrome smoke test of the built release
```

## Deploying to Cloudflare Pages

`release/` is the deploy root. Upload it as-is:

- **Direct upload**: Cloudflare Pages → Create project → Upload assets → drag
  the `release/` folder in. No build command, no output directory settings.
- **Git integration**: set the build command to `npm run build` and the output
  directory to `release`, and make sure the Rust toolchain with the
  `wasm32-unknown-unknown` target and `wasm-bindgen-cli` are available in the
  build image.

Everything in `release/` is static and self-contained — no server-side code,
no CDN dependencies, and no network access is required once the page loads.

## Game Rules

### Objective
- Reach the enemy's den (opposite side of the board), OR
- Capture all enemy pieces

### Piece Rankings (highest to lowest)
| Rank | Piece | Symbol | Chinese |
|------|-------|--------|---------|
| 8 | Elephant | 🐘 | 象 |
| 7 | Lion | 🦁 | 獅 |
| 6 | Tiger | 🐯 | 虎 |
| 5 | Leopard | 🐆 | 豹 |
| 4 | Wolf | 🐺 | 狼 |
| 3 | Dog | 🐕 | 狗 |
| 2 | Cat | 🐱 | 貓 |
| 1 | Rat | 🐭 | 鼠 |

### Movement
- All pieces move 1 square orthogonally (up, down, left, right)
- **Lion** jumps across a river in either straight line — the 4-row gap or the
  3-column pond gap — and lands on the first square past the river
- **Tiger** jumps only the 3-column pond gap (cols 1–4 or 7–4), never the 4-row
  gap; same landing rule
- Any rat on a river square blocks the jump
- Only the **Rat** can enter water/river squares

### Capture Rules
- Higher rank captures lower rank
- Equal rank: the attacker wins (no mutual destruction)
- **Special**: Rat (rank 1) can capture Elephant (rank 8) from land
- Rat in water cannot be captured by land pieces — only by another rat in the water
- Rat in water cannot capture the Elephant
- A piece standing on one of the opponent's traps loses all rank (effective
  rank 0) — anything may capture it

### Board Features
- **River (~)**: Water squares, only Rat can enter
- **Trap (X)**: A piece standing on one of the **opponent's** traps loses all
  rank and can be captured by anything. Your own traps do not affect your pieces.
- **Den (@)**: Your goal is to reach the enemy den
- Cannot enter your own den
- If you have no legal moves, you lose
- A position repeated three times is a draw, and a game reaching 200 half-moves
  is a draw

## Controls

### Gameplay
- **Left-click** on your piece (bottom player) to select
- **Gold dots** show legal move destinations
- **Click a gold dot** to move
- **Right-click** to deselect a piece
- **Ctrl+N** — new game; **Ctrl+F** — flip board

### Toolbar
- **New Game**: start a new game
- **Flip Board**: rotate the board view (visual only — game state is untouched)
- **Rules**: in-game rules summary
- **About**: app information

### Side Panel
- **Difficulty**: Easy (depth 2 / 0.6 s), Medium (depth 4 / 1.0 s),
  Hard (depth 7 / 3.0 s)- **First move**: choose whether You or the AI moves first
- **AI vs AI**: let the computer play both sides
- **Flip / Sound**: toggle board orientation and sound effects
- Captured-piece trays with a live material balance and a numbered move list

## AI

The engine is written in Rust and compiled to WebAssembly. It uses iterative
deepening with aspiration windows, alpha-beta pruning with a transposition
table, move ordering (MVV-LVA + SEE + killer moves + history heuristic),
quiescence search, late-move reductions, null-move pruning and a den-threat
extension (the search deepens when a capture of the enemy den is one move
away). It runs in a Web Worker (with a main-thread fallback) so the UI stays
responsive while it thinks. Difficulty sets both the search depth and the
time budget (0.6 / 1.0 / 3.0 s).

## Features

- Complete Jungle (Dou Shou Qi) rules (standard rules set)
- AI opponent with configurable difficulty
- AI vs AI mode
- Runs entirely offline — no CDN scripts, no remote fonts or images; all
  assets (including the wasm binary) are local or inlined
- Fully static: works from `file://` (see `release/jungle-standalone.html`),
  from any static server, and from Cloudflare Pages
- Lacquer & Jade dark UI with animated moves and synthesized sound effects
- Captured-piece trays with live material balance, numbered move list
- Board flip (view only), first-move selection, persistent settings
  (localStorage)
- Win/loss/draw detection (den capture, elimination, no legal moves,
  threefold repetition, 200-ply cap)
- Responsive layout for laptops, tablets and phones

## Project Structure

```
seekr_cc_jungle/
├── web/                    # the application
│   ├── index.html          # page shell (toolbar, board canvas, side panel)
│   ├── styles.css          # Lacquer & Jade theme
│   ├── js/
│   │   ├── main.js         # entry: worker wiring, UI state, rendering hooks
│   │   ├── board.js        # canvas board renderer + input
│   │   ├── worker.js       # module worker hosting the WASM engine
│   │   ├── audio.js        # synthesized sound effects (Web Audio)
│   │   └── storage.js      # localStorage persistence
│   └── engine/             # Rust → WebAssembly engine
│       ├── src/            # rules, board, search, evaluation
│       └── tests/          # integration tests
├── release/                # build output — the deployable static site
│   ├── index.html, styles.css, js/, pkg/
│   └── jungle-standalone.html   # single-file build (file:// friendly)
├── tools/
│   ├── build.mjs           # cargo → wasm-bindgen → release/ assembly
│   ├── serve.mjs           # static dev server for release/
│   └── smoke.mjs           # headless-Chrome smoke test (http + file://)
├── prompt.md               # the original product brief
└── ARCHITECTURE.md         # design notes
```

## Credits

- **Model**: seekr-inkling-2-small
- **Code Agent**: Claude Code
- **Game**: Jungle (Dou Shou Qi) — traditional Chinese board game

## References

- [Jungle (board game) - Wikipedia](https://en.wikipedia.org/wiki/Jungle_(board_game))
- [SeekrFlow Documentation](https://docs.seekr.com/flow/what-is-seekrflow)

## License

© Seekr. All rights reserved.
