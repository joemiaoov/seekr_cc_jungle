# Jungle (Dou Shou Qi) — Architecture

## Tech Stack

| Concern | Choice | Reason |
|---|---|---|
| Language | Python 3.11+ | Existing codebase, fast iteration, rich ecosystem |
| GUI | PyQt6 | Native Windows look, mature, PyInstaller-friendly, DPI-aware |
| AI | Alpha-beta + iterative deepening + aspiration windows | Proven, deterministic, tunable difficulty |
| Packaging | PyInstaller (onefile `--windowed`) | Single EXE, no install |
| Testing | pytest | Integrated, fast |

## Module Map

```
src/
  main.py                 # Entry: QApplication + MainWindow; `python -m src.main`;
                          # also `--smoke` and the frozen-path/`__main__` sys.path bootstrap
  game/
    piece.py              # PieceType, Player, Piece, create_initial_pieces
    board.py              # Terrain, dens, traps, river jump geometry
    move.py               # Move dataclass, MoveValidator
    rules.py              # Legal moves, capture legality, Rules.result(), Rules.position_key()
    game_state.py         # Game controller (turns, win + draw detection, repetition tracking)
  ai/
    engine.py             # AIEngine: IDDFS + aspiration windows + alpha-beta + TT +
                          # LMR/null-move + SEE ordering + den-threat extension
    evaluation.py         # Material + position + mobility + tactics
    worker.py             # AIWorker (QThread) — search off the UI thread
  ui/
    board_widget.py       # Board rendering, mouse input, flip rendering, move animation
    game_panel.py         # Side panel cards: turn/captured trays, controls, move history
    main_window.py        # Toolbar, layout, orchestration, AI wiring, sounds
    pieces.py             # Piece rendering (radial gradients, drop shadows)
    sounds.py             # Synthesized sound effects (stdlib wave + QSoundEffect)
    theme.py              # Lacquer & Jade palette + all stylesheets (single source)
  utils/
    config.py             # Config dataclass; load/save next to exe (frozen) or repo root
build.py                  # Clean → PyInstaller onefile → release/
tests/                    # pytest suite (rules, board, ai, game state, config)
```

## Key Design Decisions

### One source of truth for the game result
`Rules.result(pieces, side_to_move) -> Optional[Player]` decides the game:
1. A piece on any den square ⇒ that piece's owner wins.
2. One side has no pieces ⇒ the other side wins.
3. The side to move has no legal moves ⇒ that side loses.

Draws are decided by the game controller, not `Rules.result` (they need history,
which `Rules` is stateless about):
- Threefold repetition of `Rules.position_key(pieces, side_to_move)` ⇒ draw.
- 200 half-moves played ⇒ draw (`Game(max_plies=...)`, default
  `Rules.DEFAULT_PLY_LIMIT`). The outcome is stored on the state as
  `draw_reason` (`"repetition"` / `"ply_limit"`) with `winner=None`.

`Game.make_move` switches the turn first, then asks `result()` — so "the move
I just made wins the game" is detected correctly — and then checks the draw
conditions. `AIEngine` uses the same `result()` for terminal detection, so
search and game never disagree (the engine's transposition key is the same
`Rules.position_key`).

### Standard (Wikipedia) rules
- Lion jumps horizontally and vertically across a river; tiger vertically only.
  A jump starts on a bank, crosses ≥1 contiguous water squares, and lands on
  the first non-water square. A rat on any intervening water square blocks it.
- Only the rat may enter water. A rat in water can only be captured by another
  rat in the water. A rat in water cannot capture the elephant.
- A piece on one of the **opponent's** trap squares is reduced to effective
  rank 0 and may be captured by any piece. A piece on its own trap is unaffected.
- Equal rank: the attacker wins. No mutual destruction.
- Elephant never captures the rat; the rat (on land) captures the elephant.

### Trap evaluation mirrors trap rules
`Evaluation._is_on_enemy_trap` uses the same side-of-trap logic as
`Rules.effective_rank`; both are cross-checked by tests.

### AI architecture
- Iterative deepening with aspiration windows (fail-high/low re-search with
  widening bounds); depth limited by difficulty: 2 / 4 / 7, with time limits
  0.6 / 1.0 / 3.0 s.
- Alpha-beta pruning with a transposition table keyed by
  `Rules.position_key(pieces, side_to_move)`; entries store depth, score, flag
  (exact / lower / upper) and best move.
- Move ordering: TT move → captures (MVV-LVA, tie-broken by SEE) → killer moves
  → history heuristic → den-ward progression. Captures are never pruned by
  heuristics.
- Quiescence search (captures only, SEE-pruned) at the leaves.
- Late-move reductions on quiet, non-killer late moves; null-move pruning when
  not in check; a den-threat extension deepens the search when a capture of
  the enemy den is one move away.
- Immediate-win check at the root before searching.
- Search runs on a `QThread` (`src/ai/worker.py`); the UI stays responsive and
  input is ignored while the AI is thinking.

### UI / interaction
- Lacquer & Jade theme: all colours/stylesheets live in `src/ui/theme.py`;
  the board background, pieces and panel chrome are rendered with gradients and
  drop shadows (no image assets).
- Move animation: `board_widget` drives a `QVariantAnimation`
  (~200 ms OutCubic) that slides the moving piece from origin to destination;
  the resting board underneath already reflects the new state.
- Sounds are synthesized at startup with the stdlib `wave` module and played
  via `QSoundEffect` (`src/ui/sounds.py`); nothing ships as an audio asset.
  The Sound toggle persists in `jungle_config.json`.
- The side panel (`game_panel.py`) shows captured-piece trays diffed from the
  initial setup plus a material-balance readout, and a move-history list that
  is rebuilt by replaying the game from the initial setup (Move carries no
  piece type).
- Flip is a pure view transform (`board_widget.board_flipped`); it never touches
  game state, sides, or turn order.
- "First move" (Human / AI) is chosen in the side panel and persisted in
  `jungle_config.json` together with difficulty, flip state, window size and
  AI-vs-AI mode.
- AI-vs-AI: both sides are driven by engines; the human cannot move pieces.
- High-DPI: `Qt.HighDpiScaleFactorRoundingPolicy.PassThrough`; layout uses
  expanding policies and a minimum window size; the board scales uniformly
  (square cells, letterboxed).

## Packaging

`python build.py` → cleans `build/` and `release/`, runs PyInstaller onefile
(`--windowed`, repo root on `pathex`, no bundled sources), smoke-checks that
`release/seekr_jungle.exe` exists, and refreshes `release/` with
`seekr_jungle.exe`, `README.md` (the release-specific variant) and `prompt.md`.
The release folder is intentionally just those three files.

## Test Strategy

`tests/` covers rules (trap/rat/jump geometry/result detection), board geometry,
AI (legality fuzzing across random playouts, node counts, strength smoke-tests),
game state (full games, den wins, no-legal-moves loss, threefold-repetition draw,
ply-limit draw, AI-vs-AI termination), config round-trip, and standard-rules
regressions. Run: `python -m pytest -q`.
