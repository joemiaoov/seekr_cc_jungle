# Seekr Jungle (Dou Shou Qi)

A Jungle board game that runs entirely in the browser — no installation, no
server, no network access needed once the page is loaded. The AI engine is
compiled from Rust to WebAssembly.

## Quick Start

### Open the game directly

Double-click **`jungle-standalone.html`** — it is a single self-contained
file (HTML + CSS + JavaScript + WebAssembly inlined) and works from
`file://` in Chrome, Edge, Firefox and Safari.

### Or serve this folder

Any static file server works. For example:

```bash
npx serve .
# or
python -m http.server 8080
```

Then open <http://localhost:8080/>. No build step is required.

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
  Hard (depth 7 / 3.0 s)
- **First move**: choose whether You or the AI moves first
- **AI vs AI**: let the computer play both sides
- **Flip / Sound**: toggle board orientation and sound effects
- Captured-piece trays with a live material balance and a numbered move list

## Notes

- Settings (difficulty, first move, flip, sound, AI-vs-AI) are stored in the
  browser's local storage.
- No internet connection is required. No data leaves the machine.
- `jungle-standalone.html` is the same game as `index.html` with everything
  inlined for maximum portability.

## Deploying to Cloudflare Pages

This folder is a complete static site. In the Cloudflare Pages dashboard
choose **Upload assets** and drop this folder in — no build command, no output
directory, no environment variables. Alternatively point a Git integration at
the repository with build command `npm run build` and output directory
`release`.

## Credits

- **Model**: seekr-inkling-2-small
- **Code Agent**: Claude Code
- **Game**: Jungle (Dou Shou Qi) — traditional Chinese board game

## References

- [Jungle (board game) - Wikipedia](https://en.wikipedia.org/wiki/Jungle_(board_game))
- [SeekrFlow Documentation](https://docs.seekr.com/flow/what-is-seekrflow)

## License

© Seekr. All rights reserved.
