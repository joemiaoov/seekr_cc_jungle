# Seekr Jungle (Dou Shou Qi)

A Windows desktop Jungle board game application with a built-in AI opponent.

![Jungle Board Game](https://upload.wikimedia.org/wikipedia/commons/thumb/6/6f/Jungle_board.svg/320px-Jungle_board.svg.png)

## Quick Start

### Launch the Application

1. Open the `release` folder
2. Double-click `seekr_jungle.exe`

Or run from a command line:
```bash
release\seekr_jungle.exe
```

### Development Mode

To run from source (Python 3.11+):
```bash
# Install dependencies
pip install -r requirements.txt

# Run the application
python -m src.main

# Run tests
pytest tests/ -v
```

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
- **Lion** jumps across a river horizontally or vertically; it lands on the first square past the river
- **Tiger** jumps across a river vertically only, same landing rule
- Any rat on a river square blocks the jump
- Only the **Rat** can enter water/river squares

### Capture Rules
- Higher rank captures lower rank
- Equal rank: the attacker wins (no mutual destruction)
- **Special**: Rat (rank 1) can capture Elephant (rank 8) from land
- Rat in water cannot be captured by land pieces — only by another rat in the water
- Rat in water cannot capture the Elephant
- A piece standing on one of the opponent's traps loses all rank (effective rank 0) — anything may capture it

### Board Features
- **River (~)**: Water squares, only Rat can enter
- **Trap (X)**: A piece standing on one of the **opponent's** traps loses all rank and can be captured by anything. Your own traps do not affect your pieces.
- **Den (@)**: Your goal is to reach the enemy den
- Cannot enter your own den
- If you have no legal moves, you lose
- A position repeated three times is a draw, and a game reaching 200 half-moves is a draw

## Controls

### Gameplay
- **Left-click** on your piece (bottom player) to select
- **Gold dots** show legal move destinations
- **Click a gold dot** to move
- **Right-click** to deselect a piece

### Menu Options
- **Game > New Game** (Ctrl+N): Start a new game
- **View > Flip Board** (Ctrl+F): Rotate the board view
- **Help > Rules**: View game rules
- **Help > About**: Application information

### Game Panel
- **Difficulty**: Easy, Medium, Hard (affects AI search depth)
- **First Move**: Choose whether Human or AI moves first
- **AI vs AI**: Let the computer play both sides
- **Flip Board**: Toggle board orientation (visual only — game state is unchanged)
- **New Game**: Start a new game with current settings

## AI Difficulty

| Level | Search Depth | Time Limit |
|-------|--------------|------------|
| Easy | 2 | 0.6 s |
| Medium | 4 | 1.0 s |
| Hard | 7 | 3.0 s |

The engine uses iterative deepening with aspiration windows, alpha-beta pruning
with a transposition table, move ordering (MVV-LVA + SEE + killer moves +
history heuristic), quiescence search, late-move reductions, null-move pruning
and a den-threat extension (the search deepens when a capture of the enemy den
is one move away). Hard searches to depth 7 within a 3-second budget.

## UI

The interface uses a **Lacquer & Jade** dark theme: deep charcoal-jade panels,
warm cream text, gold trim, a rubbed-jade board, cinnabar (AI, top) and
jade-green (human, bottom) pieces with radial gradients and drop shadows.

- **Animated moves** — pieces glide to their destination (~200 ms cubic ease-out),
  including AI moves
- **Sound effects** — move, capture and game-over cues, synthesized at
  runtime (no asset files); toggle with the **Sound** button, persisted in config
- **Toolbar** — quick access to New Game, Flip, Rules and About
- **Side panel cards** — turn indicator with side disc, captured-piece trays for
  both sides with a material balance readout, difficulty pills, first-move
  selector, AI-vs-AI / flip / sound toggles and a running move count
- **Move history** — numbered list, one row per half-move, rebuilt by replaying
  the game; captures are marked with ×
- **Responsive, DPI-aware layout** — high-DPI scaling is passed through from the OS

## Features

- ✅ Complete Jungle (Dou Shou Qi) rules (standard rules set)
- ✅ AI opponent with configurable difficulty (alpha-beta + iterative deepening + aspiration windows)
- ✅ AI vs AI mode
- ✅ Lacquer & Jade dark UI with animated moves and sound effects
- ✅ Captured-pieces trays with live material balance
- ✅ Move history list
- ✅ Visual board with terrain (river, trap, den)
- ✅ Pieces rendered with gradients and drop shadows
- ✅ Legal move indicators (last-move highlight, selection ring, capture ring)
- ✅ Board flip option (visual rotation; game state is untouched)
- ✅ Choose who moves first (Human first or AI first)
- ✅ Win/loss/draw detection (den capture, elimination, no legal moves, threefold repetition, 200-ply cap)
- ✅ DPI-aware scaling for different screen resolutions
- ✅ AI runs on a background thread — the UI stays responsive while it thinks

## System Requirements

- Windows 10 or later
- No additional software required (standalone executable)
- Minimum screen resolution: 800x600

## Build from Source

### Prerequisites
- Python 3.11 or later
- pip package manager

### Installation

```bash
# Clone or navigate to the project directory
cd c:\GitHub\seekr_cc_jungle

# Create virtual environment (optional)
python -m venv venv
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=src --cov-report=html
```

### Configuration

Settings (window size, difficulty, first move, board orientation, AI vs AI)
are stored in `jungle_config.json`. In a packaged build the file sits next to
`seekr_jungle.exe`; from source it is written to the repository root.

### Building the Executable

```bash
# Build the release package
python build.py

# Output will be in the 'release' folder
```

## Project Structure

```
seekr_cc_jungle/
├── src/
│   ├── main.py              # Application entry point
│   ├── game/
│   │   ├── piece.py         # Piece types and rules
│   │   ├── board.py         # Board layout and terrain
│   │   ├── move.py          # Move representation
│   │   ├── rules.py         # Game rules engine
│   │   └── game_state.py    # Game state management
│   ├── ai/
│   │   ├── engine.py        # AI engine (minimax + alpha-beta + IDDFS)
│   │   ├── evaluation.py    # Position evaluation
│   │   └── worker.py        # Background AI search thread
│   ├── ui/
│   │   ├── main_window.py   # Main window (toolbar, layout, AI wiring)
│   │   ├── board_widget.py  # Board rendering and animation
│   │   ├── game_panel.py    # Side panel (turn, controls, move list)
│   │   ├── pieces.py        # Piece rendering (gradients, shadows)
│   │   ├── sounds.py        # Synthesized sound effects
│   │   └── theme.py         # Lacquer & Jade palette and stylesheets
│   └── utils/
│       └── config.py        # Configuration
├── tests/
│   ├── test_piece.py
│   ├── test_board.py
│   ├── test_rules.py
│   ├── test_standard_rules.py
│   ├── test_ai.py
│   ├── test_config.py
│   └── test_game_state.py
├── release/                  # Built executable
├── requirements.txt
├── build.py
├── prompt.md
└── README.md
```

## Credits

- **Model**: seekr-inkling-2-small
- **Code Agent**: Claude Code
- **Framework**: PyQt6
- **Game**: Jungle (Dou Shou Qi) - Traditional Chinese board game

## References

- [Jungle (board game) - Wikipedia](https://en.wikipedia.org/wiki/Jungle_(board_game))
- [SeekrFlow Documentation](https://docs.seekr.com/flow/what-is-seekrflow)

## License

© 2024 Seekr. All rights reserved.
