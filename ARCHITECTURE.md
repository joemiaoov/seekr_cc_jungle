# Jungle (Dou Shou Qi) — Architecture & Development Plan

## Tech Stack & Justification
| Concern | Choice | Reason |
|---|---|---|
| Language | Python 3.13 | Existing codebase, fast iteration, rich ecosystem |
| GUI | PyQt6 | Native Windows look, mature, PyInstaller-friendly |
| AI | Minimax + alpha-beta pruning + iterative deepening | Proven, deterministic, tunable difficulty |
| Packaging | PyInstaller (onedir → onefile `--windowed`) | Single EXE, no install, releases in `release/` |
| Testing | pytest | Integrated, fast, fixtures |

## Module Breakdown
```
src/
  main.py                  # Entry: QApplication, MainWindow, event loop
  utils/config.py          # Config dataclass (colors, sizes, ANIMAL_LABELS)
  game/
    piece.py               # PieceType, Player, Piece, create_initial_pieces
    board.py               # Board terrain, rivers, dens, traps, jump geometry
    move.py                # Move dataclass, MoveValidator
    rules.py               # Rules engine: legal moves, captures, win checks
    game_state.py          # Game controller + GameState snapshot
  ai/
    evaluation.py          # Material + positional + mobility scoring
    engine.py              # AIEngine: minimax/alpha-beta/iterative deepening
  ui/
    board_widget.py        # BoardWidget: paints terrain, pieces, highlights
    game_panel.py          # GamePanel: status, controls, legend, instructions
    main_window.py         # MainWindow: QMainWindow layout, menubar, menus
build.py                   # Package EXE into release/
tests/                     # pytest suite
```

## Phased Roadmap
- **Phase 1 (done)** — Working GUI + AI play, basic board. Human vs AI, New Game, Flip Board.
- **Phase 2 (current)** — Polish visuals (animal-named pieces, prettier board), ensure EXE stability, docstrings, README with model/agent statement.
- **Phase 3 (desired)** — AI-vs-AI mode, sound effects, PNG animal icons.

## Rule Clarifications (fixed)
- Lion jumps horizontally (4 cols) AND vertically (3 rows).
- Tiger jumps vertically (3 rows) only — NOT horizontal.
- Rat blocks tiger jumps (checked); rat-in-water rules respected.

## Test Plan
- Unit: piece capture, board terrain, move validation, rules, win conditions (existing 77 tests).
- Integration: full game sequence (initial → some moves → game still in progress).
- Packaging: run EXE, confirm it launches and window stays alive ≥ 3 s.

## AI Strategy
Minimax with alpha-beta, iterative deepening to `max_depth` (2/4/6 by difficulty), quiescence search on captures, time-limited (`time_limit` s) with best-move fallback.

## Build / Run / Test Workflow
```bash
python build.py            # builds release/seekr_jungle.exe
python -m pytest tests/ -q # run all tests
cd release && ./seekr_jungle.exe   # test packaged EXE
```

## Packaging Plan
PyInstaller `build.py`: onedir → onefile, `--windowed`, add-data `src;.`, hidden-imports for game/ai/ui/utils/config, output `release/seekr_jungle.exe`.

## Release Validation
1. `python build.py` → produces healthy EXE.
2. Run EXE → window launches, event loop alive ≥ 5 s.
3. Play a full game (or verify via AI-vs-AI trial).

## Expected release/ contents
- `seekr_jungle.exe`
- `README.md`
- `prompt.md`

## Where prompt.md lives
Project root (`prompt.md`) — already present.
