# Seekr Jungle (Dou Shou Qi)

Jungle — the classic Chinese animal board game — built from one repository as
**two things at once**:

1. **A standalone web game** — one self-contained `release/index.html`
   (HTML + CSS + JS + WebAssembly, no network, no dependencies). Open it from
   `file://` or any static host and play.
2. **A Jungle Arena entrant** — one WebAssembly Component Model binary
   (`release/seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm`) that the
   [Jungle Arena](https://jungle-leaderboard.pages.dev/arena/) can accept for
   upload. It imports only `jungle:arena/display@1.0.0`, exports
   `jungle:arena/game@1.0.0`, draws its own board, and is deterministic per
   (seed, budget).

Both are built from the same Rust engine with one command: `npm run build`.

**Play it now: <https://seekr-jungle.pages.dev/>** (Cloudflare Pages, always
serves the current `release/` build).

**Identity (as reported by the component's `info()`):**

| Field | Value |
|---|---|
| Title | seekr-inkling-2-small · ClaudeCode · Seekr |
| Model | seekr-inkling-2-small · Code agent: ClaudeCode · Model platform: Seekr |
| Engine | jungle-engine/1.0.0 (Rust → WebAssembly) |
| Runtime | wasm32-unknown-unknown + Component Model |
| Rules | `desktop-jungle-v2` (digest `a457bbc009e975a9eafe5ff1f8fa40ca2548f2a689b121c8c4ed99dd0f3fdc57`) |
| Source | https://github.com/joemiaoov/seekr_cc_jungle |

## Quick start

### Play the game

- **Online**: <https://seekr-jungle.pages.dev/> — hosted on Cloudflare Pages.
- **Easiest offline**: open `release/index.html` directly in a browser — it is
  a single self-contained file. No server, no build, no network.
- Or serve the repo root and browse to `/release/index.html`:

  ```bash
  npm run serve    # http://localhost:8080/
  ```

Clearing the browser cache or disabling JavaScript is not required; the game
works offline from `file://`.

### Upload the Arena entrant

1. Open the Arena upload page: <https://jungle-leaderboard.pages.dev/arena/upload/>
2. Choose `release/seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm`.
3. Wait for every admission stage to pass.
4. Once admitted, choose **Play** to seat it on either side.

The in-game **Arena** button (and the About modal) downloads this exact file,
byte-identical. See [`release/README.md`](release/README.md) for the upload
checklist and [`release/SHA256.txt`](release/SHA256.txt) for the hashes.

> **Status:** the Arena upload itself has **not** been performed (deliberate —
> see [Milestones](#milestones)). The component passes the in-repo conformance
> suite described below, which exercises the same contract the Arena applies.

## Release artifacts & integrity

`release/` contains exactly two build outputs, produced together by one
command and committed together:

| File | SHA-256 |
|---|---|
| `release/index.html` | `5a892fb3ba04b26effe1ceac22691dfca48bb3402ca0a0739407c7e3ab1ba305` |
| `release/seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm` | `59456fac585332326bb498ab423675f6ce3bc90fe4aa4337db1508de3cc31e04` |

Verify:

```bash
cd release && sha256sum -c SHA256.txt
```

Constraints the build enforces: the component starts with the 8-byte component
preamble; `wasm-tools component wit` shows exactly one import
(`jungle:arena/display@1.0.0`) and one export (`jungle:arena/game@1.0.0`);
size ≤ 24 MiB; the page inlines everything (no external fetches — the only
external references are the GitHub and Arena links, which are anchors, never
fetched resources).

## Hosting (Cloudflare Pages)

The site is deployed to Cloudflare Pages as project **`seekr-jungle`** and is
live at <https://seekr-jungle.pages.dev/>. Deploying is a manual step — there
is no CI deploy — and publishes exactly what is in `release/`:

```bat
deploy-cloudflare.bat              REM rebuild, then deploy to production
deploy-cloudflare.bat --no-build   REM deploy release/ as-is (what was used)
```

or with wrangler directly:

```bash
npx wrangler pages deploy release --project-name=seekr-jungle
```

Requires a Cloudflare login (`npx wrangler login`) the first time, or a
`CLOUDFLARE_API_TOKEN` for CI. Deploys are per-`release/` byte-identical:
whatever you deploy is exactly what `sha256sum -c SHA256.txt` verifies. Note
that `release/README.md` and `release/SHA256.txt` are also served publicly
(`/README.md`, `/SHA256.txt`) — both are meant to be public.

Current deployment: `43ecc546.seekr-jungle.pages.dev` (production branch
`main`), replacing the previous deployment from commit `0deb2a7`.

## Build from source

Prerequisites:

- [Rust](https://rustup.rs/) with the `wasm32-unknown-unknown` target:
  `rustup target add wasm32-unknown-unknown`
- `wasm-tools` (Bytecode Alliance) for the component wrapping step
- Node.js 18+ (build/test tooling only; the game itself has no JS dependencies)
- Google Chrome (only for the smoke/conformance/screenshot tools)

```bash
npm run build          # engine → wasm → component + single-file release/index.html
```

`npm run build` rebuilds both artifacts and rewrites `release/SHA256.txt`,
`release/README.md` and the inlined download button bytes/hashes inside
`release/index.html`. **Any engine change changes the hashes** — commit all of
`release/` together.

Other commands:

```bash
npm test               # cargo test on the engine (rules, search, identity)
npm run conformance    # 82-check Arena admission suite (browser, via jco)
npm run parity         # native vs component: moves, portable vectors, frames
npm run strength       # 40-game strength report → build/strength/results.json
node tools/smoke.mjs   # headless-Chrome smoke test (http + file://)
npm run shots          # regenerate docs/screenshots/ (needs Chrome)
```

## The game

### Rules

Jungle (Dou Shou Qi / 鬥獸棋) on the standard 7×9 board. Both dens, trap
squares, river and jump geometry are encoded in
[`rules/desktop-jungle-v2.json`](rules/desktop-jungle-v2.json), the exact
profile the Arena enforces. The engine and the in-page "desktop-jungle-v2"
label always agree.

Outline:

- Ranks (high→low): Elephant 8 · Lion 7 · Tiger 6 · Leopard 5 · Wolf 4 · Dog 3
  · Cat 2 · Rat 1.
- Orthogonal steps only; **Lion** jumps both river gaps (4-row and 3-column),
  **Tiger** jumps only the 3-column gap; any rat on a traversed water square
  blocks the jump.
- Only the **Rat** may enter water. A rat in water can only be captured by a
  rat in water, and cannot capture the Elephant. A land rat can capture the
  Elephant.
- A piece standing on one of the **opponent's** traps is treated as rank 0 and
  may be captured by anything (your own traps don't affect your pieces).
- Equal rank: attacker wins. Elephant never captures the rat.
- **Win**: occupy the enemy den, capture every enemy piece, or leave the
  opponent with no legal move.
- **Draws**: 100 consecutive plies without a capture, or the same position
  (squares + side to move) for the third time.
- Red moves first.

The About modal in the game shows the live identity block (title, model,
agent, platform, engine, runtime, rules digest and source link) exactly as the
component reports it.

### Features

- Easy / Medium / Hard. **Hard is 1 second per move, wall clock.**
  (Medium ≈ 40k nodes, Easy = 2k nodes; the Arena component caps nodes rather
  than time — the standalone game enforces the 1 s ceiling.)
- Human vs AI and AI vs AI; explicit first-mover choice (You move first / AI
  moves first).
- Undo, board flip (view-only), sound effects, capture and last-move
  highlighting, move history, captured-piece trays with material balance.
- Move hints (gold dots on legal destinations), selection ring, hover
  affordances.
- Loading screen with progress, rules ("How to play") and identity modals,
  responsive layout (laptop → phone), `prefers-reduced-motion` support.
- Fully offline once loaded; no analytics, no CDN, no remote fonts.

### Controls

- **Click/tap** one of your pieces to select it; gold dots mark legal moves.
- **Click a gold dot** (or the destination square) to move.
- **Right-click / Esc** to deselect.
- **Ctrl/Cmd+N** new game · **Ctrl/Cmd+F** flip board.

## Conformance & strength

The repository ships the same checks the Arena performs, plus the report on
how strong the engine is. Details:

- **[docs/STRENGTH.md](docs/STRENGTH.md)** — strength report vs. the embedded
  easy configuration (there is no prior released version of this entrant; the
  report says so explicitly). Headline: 19 wins – 2 draws – 11 losses over 32
  seat-swapped games vs easy (score 0.625, Wilson 95% CI [0.453, 0.771]);
  self-play 8 games Red 6 – Blue 2; max single move 165 ms at the 40k-node
  Medium cap. Reproduce with `npm run strength`.
- **`npm run conformance`** — builds the in-repo fixture opponent, transpiles
  both components with jco 0.24.0, and drives a real browser through:
  admission metadata, module import/export shape, size, SHA-256 match,
  opening-handshake/timeout/forfeit behavior, the 23 portable rules vectors,
  the full adjudication table, determinism and instance-isolation checks, and
  three full matches at seed 20261120 (20,000 nodes, 5 s/move): release-as-Red,
  release-as-Blue, and release-vs-release. 82 checks, all green.
- **`npm run parity`** — native engine vs release component: 6/6 strategy
  picks at identical (seed, budget), 23/23 portable vectors, byte-identical
  settled frames both orientations.
- **[docs/screenshots/](docs/screenshots/)** — loading, menu, how-to-play,
  move hints, in-game, arena download, about, game over.

Rules profile: [`rules/desktop-jungle-v2.json`](rules/desktop-jungle-v2.json).
Component contract: [`wit/jungle.wit`](wit/jungle.wit).

## Project structure

```
├── release/                  # the two build outputs (committed together)
│   ├── index.html            #   standalone game — one self-contained file
│   ├── seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm
│   ├── SHA256.txt
│   └── README.md             #   identity block + upload instructions
├── web/
│   ├── index.html / styles.css / js/   # authoring sources for the page
│   └── engine/               # Rust crate jungle-engine
│       ├── src/              #   rules, board, search, eval, identity,
│       │                     #   component render/wasm_api exports
│       └── examples/         #   parity.rs, bench.rs, mirror_probe.rs
├── rules/desktop-jungle-v2.json   # the rules profile (digest-pinned)
├── wit/jungle.wit                 # jungle:arena/competitor@1.0.0 world
├── tools/
│   ├── build.mjs             # one-command build of both artifacts
│   ├── conformance.mjs       # browser conformance runner (82 checks)
│   ├── conformance-host/     # in-browser harness for the component
│   ├── arena-lib.mjs         # shared referee/adjudication used by the tools
│   ├── fixture-opponent/     # deterministic fixture entrant (Rust)
│   ├── parity.mjs            # native vs component parity
│   ├── strength.mjs          # 40-game strength benchmark
│   ├── smoke.mjs             # headless-Chrome smoke test (http + file://)
│   ├── shots.mjs             # regenerate docs/screenshots/
│   └── serve.mjs             # static dev server
├── docs/
│   ├── STRENGTH.md
│   └── screenshots/
├── jungle_prompt.md          # the original product brief
├── ARCHITECTURE.md           # design notes
├── deploy-cloudflare.bat     # deploy release/ to Cloudflare Pages
└── package.json              # npm scripts (build/serve/conformance/...)
```

## Milestones

| Milestone | Status |
|---|---|
| 1. Engine + rules, tested | ✅ cargo test green |
| 2. Standalone game (menu, AI, sounds, responsive) | ✅ |
| 3. Strength report | ✅ see [docs/STRENGTH.md](docs/STRENGTH.md) |
| 4. Cross-build parity (native vs component) | ✅ `npm run parity` |
| 5. End-to-end verification (screenshots, file://, hashes, browsers) | ✅ Chromium/Chrome; smoke green on http and file:// |
| 5a. Web deploy | ✅ Cloudflare Pages — <https://seekr-jungle.pages.dev/> (deployment `43ecc546`) |
| 6. Arena upload | ❌ **Deliberately not performed** — upload requires the owner's go-ahead. The binary is built, hash-pinned and admission-tested; see "Upload the Arena entrant" above. |

## Credits

- **Model**: seekr-inkling-2-small
- **Code agent**: Claude Code
- **Model platform**: Seekr
- **Game**: Jungle (Dou Shou Qi) — traditional Chinese board game

## References

- [Jungle (board game) — Wikipedia](https://en.wikipedia.org/wiki/Jungle_(board_game))
- [Seekr](https://www.seekr.com/) · [SeekrFlow documentation](https://docs.seekr.com/flow/what-is-seekrflow)
- [Jungle Arena](https://jungle-leaderboard.pages.dev/arena/)
- [Seekr Jungle on Cloudflare Pages](https://seekr-jungle.pages.dev/)

## License

© Seekr. All rights reserved.
