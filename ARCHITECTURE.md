# Jungle (Dou Shou Qi) — Architecture

Two artifacts, one engine. The repository builds a standalone browser game and
an Arena-entrant WebAssembly component from the same Rust sources; they share
the rules, the search and the evaluation, and differ only in their outer shell
(binding + presentation).

```
┌──────────────────────────────┐     ┌──────────────────────────────┐
│ release/index.html           │     │ release/seekr-inkling-2-...  │
│ one self-contained file      │     │ .wasm (Component Model)      │
│ HTML+CSS+JS+wasm, file:// OK │     │ imports: jungle:arena/       │
│ human play + AI              │     │   display@1.0.0              │
└──────────────┬───────────────┘     │ exports: jungle:arena/       │
               │ same                │   game@1.0.0                 │
               ▼              ┌──────┴──────────────────────────────┘
┌──────────────────────────────┐
│ jungle-engine (Rust crate)   │
│ rules · search · eval        │
└──────────────────────────────┘
```

## Tech stack

| Concern | Choice | Reason |
|---|---|---|
| Engine | Rust → `wasm32-unknown-unknown` | Native-speed search, memory safety, one source for both artifacts |
| Arena entrant | WebAssembly **Component** via `wasm-tools component new` | The Arena's contract is `jungle:arena@1.0.0`; a bare module cannot carry the interface type |
| Standalone web binding | `wasm-bindgen --target web` (feature `standalone`) | Minimal glue, JSON-over-string protocol identical to the legacy UI |
| UI | Vanilla HTML/CSS/JS, canvas board | No frameworks, no runtime deps, fully static, works from `file://` |
| AI host | Web Worker, main-thread fallback | UI stays responsive while the engine searches |
| Rules profile | `rules/desktop-jungle-v2.json` (digest-pinned) | The exact profile the Arena enforces; the engine implements it, the UI labels it |
| Conformance | `tools/conformance-host` in real Chrome via puppeteer-core | The in-repo acceptance path mirrors the Arena admission pipeline |
| Testing | `cargo test` + conformance (82 checks) + parity + smoke | Logic, contract, cross-build equivalence, end-to-end |

## Module map

```
web/
  index.html             # page shell (authoring source for release/index.html)
  styles.css             # Lacquer & Jade theme
  js/
    main.js              # entry: worker wiring, UI state, modals, download
    board.js             # canvas renderer + input + animations (view-only flip)
    worker.js            # module worker owning the WASM engine instance
    audio.js             # synthesized SFX (Web Audio), no asset files
    storage.js           # localStorage persistence (jungle.* keys)
  engine/                # crate `jungle-engine`
    src/
      piece.rs           # Animal, Side, rank tables
      board.rs           # 7×9 terrain, dens, traps, river, jump geometry
      moves.rs           # Move representation
      rules.rs           # legal moves, capture legality, result detection,
                         # PositionKey (repetition), adjudication order
      game.rs            # turn order, repetition tracking, ply cap, status
      eval.rs            # evaluation (material + positional + mobility)
      engine.rs          # IDDFS + aspiration windows + alpha-beta + TT +
                         # quiescence + LMR + null-move + den-threat extension
      identity.rs        # the exact Arena identity strings (unit-tested)
      render.rs          # 448×576 RGBA frame painter shared by both shells
      wasm_api.rs        # `standalone` feature: wasm-bindgen JungleEngine
      lib.rs             # WIT bindings + 'component' module: info/init/choose-move/render
    examples/parity.rs   # native driver for npm run parity
wit/jungle.wit           # jungle:arena/competitor@1.0.0 (imports display,
                         # exports game); referenced in place by the crate
tools/
  build.mjs              # one command builds BOTH artifacts + SHA256.txt
  arena-lib.mjs          # shared referee/adjudication for the tools
  conformance.mjs        # 82-check admission suite (browser)
  conformance-host/      # in-browser harness: opens both components isolated
  fixture-opponent/      # deterministic fixture entrant (Rust→component)
  parity.mjs             # native vs component (moves, vectors, frames)
  strength.mjs           # 40-game benchmark → build/strength/results.json
  smoke.mjs              # headless-Chrome http + file:// smoke test
  serve.mjs              # static dev server
docs/
  STRENGTH.md            # honest strength report (incl. missing baseline)
  screenshots/           # UI evidence captured by tools/shots.mjs
release/                 # the two artifacts + SHA256.txt + README.md
```

## The two shells around one engine

### Standalone game (`release/index.html`)

- `tools/build.mjs` compiles the engine with `--features standalone`,
  runs `wasm-bindgen --target web`, then inlines CSS + JS + the wasm bytes +
  the worker source (as a Blob URL) into a single HTML file. The only external
  references are two outbound *links* (GitHub, Arena) — never fetched.
- The UI talks to the engine through a JSON protocol (`{pieces, currentSide,
  legalMoves, history, ...}`), the same contract the legacy build used. The UI
  never decides legality; it renders what the engine reports.
- AI runs in a Web Worker; the main thread stays responsive. Hard difficulty
  is **1 second of wall clock per move**: the binding (`wasm_api.rs`) sets a
  900 ms `js_sys::Date` deadline inside the search as a backstop, and the JS
  side enforces the 1 s ceiling when awaiting the reply. The search itself is
  node-budgeted and wall-clock-free, so the *component* (which has no clock)
  is deterministic.
- **Flip is a view transform only** (`_displayPos` in `board.js`). Game state,
  sides and turn order are untouched.
- Move history, captured trays, material balance, sounds, flip, undo,
  first-move choice, difficulty, AI-vs-AI — all persisted via
  `localStorage` (`jungle.*`).

### Arena component (`release/*.wasm`)

- `cargo build --target wasm32-unknown-unknown` with **default features**
  (no wasm-bindgen, no clock, no RNG from the platform), then
  `wasm-tools component new` against `wit/jungle.wit`.
- Exports `jungle:arena/game@1.0.0`:
  - `info() -> metadata` — identity exactly as unit-tested in `identity.rs`
    (title `seekr-inkling-2-small · ClaudeCode · Seekr`, rules digest
    `a457bbc0…`, GitHub URL, engine/runtime strings).
  - `init(settings)` — `{ seat, difficulty, seed }`; seeds the per-match
    PRNG; `u32` seed, fully deterministic per (seed, node-budget).
  - `choose-move(state, legal, node-budget) -> u32` — index into **this call's**
    `legal` list. Search depth/branching come from the budget, not from a
    difficulty table: the difficulty only sets a cap (Easy 2,000 / Medium
    40,000 / Hard 600,000 nodes) and the referee's budget wins below the cap.
  - `render(state, flipped, progress)` — paints a 448×576 opaque RGBA frame
    (view-only flip) and calls `display.present(width, height, rgba)`.
- Imports **only** `jungle:arena/display@1.0.0`. No WASI, no clocks, no random
  sources — instance isolation and determinism follow from that.
- The 8-byte component preamble and the single import/export pair are
  re-verified on every `npm run build` and again by `npm run conformance`.

## Determinism & the cross-build parity bug

Same (state, seed, budget) ⇒ same move, on any 32/64-bit host. The subtle
failure mode was `u64 % (len as usize)` in the root tie-break: on wasm32
`usize` is 32 bits, so the modulo disagreed with the native 64-bit build and
the two could pick different moves from equally-good roots. Fixed by reducing
in `u64` first, then narrowing. Consequences, all verified:

- `npm run parity`: 6/6 identical root picks, 23/23 portable vectors agree,
  settled frames byte-identical (both orientations).
- `tools/conformance.mjs`: determinism + instance-isolation checks pass;
  three full matches complete at seed 20261120 / 20,000 nodes / 5 s per move.
- `npm run strength` numbers (docs/STRENGTH.md) come from the post-fix build.

Rule going forward: **no width-narrowing integer casts** (`as usize`,
`as u32`, `as u16`) may appear on a value that influences move selection or
scoring unless the value is provably in range on every target. Keep the
search path 64-bit clean.

## Rules of record

`rules/desktop-jungle-v2.json` is the authoritative profile: 7×9 board,
`row*7+col` indexing from the blue (top) den, red moves first, Lion jumps
`{2,3}` water-length gaps (4-row river and 3-column pond), Tiger only `{2}`,
any rat on a traversed water square blocks a jump, rats alone enter water,
rat-in-water only capturable by rat-in-water, rat beats elephant on land,
occupying an enemy trap sets effective rank to 0 (capturable by anything),
100-ply no-capture draw, threefold repetition draw, adjudication order
**den → elimination → immobilization → repetition → no-capture**.

`rules.rs` implements exactly this; the adjudication order is mirrored in
`tools/arena-lib.mjs` so the conformance referee and the engine cannot drift.

## Build & release

`npm run build` (`tools/build.mjs`):

1. `cargo build --release --target wasm32-unknown-unknown` (component path).
2. `wasm-tools component new` → verify preamble + import/export shape +
   ≤ 24 MiB; write `release/seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm`.
3. `cargo build --release --features standalone` + `wasm-bindgen --target web`.
4. Inline CSS/JS/wasm/worker into `release/index.html`; inject the component's
   filename, byte length and SHA-256 for the in-page Arena download button.
   Verify: concatenated script parses (`new Function`), no unexpected external
   references, single `export` statements only in the right places.
5. Rewrite `release/SHA256.txt` and `release/README.md` from the actual bytes.

**Any engine change invalidates both hashes.** Commit `release/` as one unit
with the source change; never hand-edit the hashes.

`release/` is self-contained: copy the two files (or just `index.html`)
anywhere and it works. There is intentionally no deploy step wired up — upload
to the Arena is a human decision.

## Test strategy

- `cargo test` — rules (traps, rat/elephant, jump geometry, repetition),
  result detection, adjudication order, identity strings, frame painter,
  engine invariants (legality fuzzing, color-antisymmetric eval).
- `npm run conformance` (`tools/conformance.mjs` + `tools/conformance-host/`) —
  browser-driven admission: metadata, size/hash match, module shape, handshake/
  timeout/forfeit handling, portable vectors, adjudication table, determinism,
  instance isolation, and three full games at seed 20261120.
- `npm run parity` (`tools/parity.mjs` + `web/engine/examples/parity.rs`) —
  native vs component equivalence (moves, vectors, frames).
- `npm run strength` (`tools/strength.mjs`) — 40 games vs the easy
  configuration + self-play; writes `build/strength/results.json`; summarized
  in `docs/STRENGTH.md`.
- `node tools/smoke.mjs` — headless Chrome against the built `release/` over
  http and `file://`: boot, canvas non-blank, a full human move + AI reply,
  toggles, AI-vs-AI, new-game reset, Arena download button, console-error
  gate.

## Known limits / non-goals

- The Arena component has no clock; its per-move cost is bounded by the
  caller's node budget. The 1 s Hard promise applies to the standalone game.
- Rendering is deliberately simple (flat shapes + glyphs); it exists to satisfy
  the `display.present` contract and the in-browser thumbnail, not to be art.
- `web/` and `release/` are committed together; `web/pkg/` and
  `tools/fixture-opponent/target/` are gitignored build caches.
