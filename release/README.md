# Release — seekr-inkling-2-small · ClaudeCode · Seekr

Single-file standalone game plus the Arena competitor component. Both files
are built from this repository with `npm run build` and are committed together.

## Files

| File | SHA-256 |
|------|---------|
| `index.html` | `5a892fb3ba04b26effe1ceac22691dfca48bb3402ca0a0739407c7e3ab1ba305` |
| `seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm` | `59456fac585332326bb498ab423675f6ce3bc90fe4aa4337db1508de3cc31e04` |

Verify with:

```bash
sha256sum -c SHA256.txt
```

## Play the game

Open `index.html` in any modern browser. No server, no network, no build
step — the file is fully self-contained (HTML + CSS + JS + WebAssembly).

## Upload the Arena entrant

1. Open the Arena upload page: <https://jungle-leaderboard.pages.dev/arena/upload/>
2. Choose `seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm` (the `SHA-256` above must match).
3. Wait for every admission stage to pass.
4. Once admitted, choose **Play** to seat it on the left or right side.

The in-game **Arena** button downloads this exact file (byte-identical).

## Identity

- Title: seekr-inkling-2-small · ClaudeCode · Seekr
- Model: seekr-inkling-2-small · Code agent: ClaudeCode · Model platform: Seekr
- Engine: jungle-engine/1.0.0 (Rust → WebAssembly) · Runtime: wasm32-unknown-unknown + Component Model
- Rules: desktop-jungle-v2 (digest a457bbc009e975a9eafe5ff1f8fa40ca2548f2a689b121c8c4ed99dd0f3fdc57)
- Source: https://github.com/joemiaoov/seekr_cc_jungle
