# Seekr Jungle (Dou Shou Qi)

A Windows desktop Jungle board game application with a built-in AI opponent.

![Jungle Board Game](https://upload.wikimedia.org/wikipedia/commons/thumb/6/6f/Jungle_board.svg/320px-Jungle_board.svg.png)

## Quick Start

### Launch the Application

1. Navigate to the `release` folder
2. Open the `seekr_jungle` subfolder
3. Double-click `seekr_jungle.exe`

Or run from command line:
```bash
cd release\seekr_jungle
seekr_jungle.exe
```

### Development Mode

To run from source:
```bash
# Install dependencies
pip install -r requirements.txt

# Run the application
python src/main.py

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
- **Lion** can jump across rivers both horizontally (4 columns) and vertically (3 rows)
- **Tiger** can jump across rivers vertically only (3 rows)
- Only the **Rat** can enter water/river squares

### Capture Rules
- Higher rank captures lower rank
- Same rank: both pieces are removed (mutual capture)
- **Special**: Rat (rank 1) can capture Elephant (rank 8)
- Rat in water cannot be captured by land pieces (except by another rat)
- Rat in water cannot capture Elephant

### Board Features
- **River (~)**: Water squares, only Rat can enter
- **Trap (X)**: Surround each den
- **Den (@)**: Your goal is to reach the enemy den
- Cannot enter your own den

## Controls

### Gameplay
- **Left-click** on your piece (bottom player) to select
- **Green dots** show legal move destinations
- **Click a green dot** to move
- **Right-click** to deselect a piece

### Menu Options
- **Game > New Game** (Ctrl+N): Start a new game
- **View > Flip Board** (Ctrl+F): Rotate the board view
- **Help > Rules**: View game rules
- **Help > About**: Application information

### Game Panel
- **Difficulty**: Easy, Medium, Hard (affects AI search depth)
- **First Move**: Choose whether Human or AI moves first
- **Flip Board**: Toggle board orientation (visual only)
- **New Game**: Start a new game with current settings

## AI Difficulty

| Level | Search Depth | Response Time |
|-------|--------------|---------------|
| Easy | 2 | < 0.5 seconds |
| Medium | 4 | < 1 second |
| Hard | 6 | < 2 seconds |

## Features

- ✅ Complete Jungle (Dou Shou Qi) rules implementation
- ✅ AI opponent with configurable difficulty
- ✅ Visual board with terrain (river, trap, den)
- ✅ Animal graphics for each piece
- ✅ Legal move indicators
- ✅ Board flip option (visual rotation)
- ✅ Choose who moves first
- ✅ Move history and game status
- ✅ Win/loss detection
- ✅ DPI-aware scaling for different screen resolutions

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
│   │   ├── engine.py        # AI engine (minimax)
│   │   └── evaluation.py    # Position evaluation
│   ├── ui/
│   │   ├── main_window.py   # Main application window
│   │   ├── board_widget.py  # Board rendering
│   │   └── game_panel.py    # Control panel
│   └── utils/
│       └── config.py        # Configuration
├── tests/
│   ├── test_piece.py
│   ├── test_board.py
│   ├── test_rules.py
│   ├── test_ai.py
│   └── test_game_state.py
├── release/                  # Built executable
├── requirements.txt
├── build.py
├── prompt.md
└── README.md
```

## Credits

- **Model**: seekr-laguna-s-2.1 (Claude Code)
- **Code Agent**: Claude Code (Anthropic)
- **Framework**: PyQt6
- **Game**: Jungle (Dou Shou Qi) - Traditional Chinese board game

## References

- [Jungle (board game) - Wikipedia](https://en.wikipedia.org/wiki/Jungle_(board_game))
- [SeekrFlow Documentation](https://docs.seekr.com/flow/what-is-seekrflow)

## License

© 2024 Seekr. All rights reserved.
