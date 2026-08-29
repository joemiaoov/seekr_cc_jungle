# Enhance Jungle Chess Engine

## Goal
Make the AI play significantly stronger. Changes to `src/ai/engine.py` and `src/ai/evaluation.py`.

## Problems identified
1. Win detection flaw: `check_win_condition` only fires at start of opponent's turn.
   AI never recognizes "I just reached the den" or "I just captured the last piece"
   as an immediate win during its own search.
2. `is_winning_position` helper exists in evaluation.py but is never used.
3. Evaluation is too material-heavy; ignores traps, rat-in-den safety, elephant-vs-rat
   vulnerability, piece coordination / mobility in water.
4. No transposition table (big loss with iterative deepening).
5. No killer-move / history heuristic ordering.
6. Root fallback on timeout returns worst ordered first move instead of best found.

## Changes

### engine.py
A. **Immediate-win detection in `_minimax`**: after applying a move, before recursing,
   check if the result is a terminal win (den reached OR opponent has no legal moves).
   Hoist win scores to the top of the search.
B. **Iterative deepening** with move buffer: do iterative deepening (depth 1..max_depth)
   reusing the transposition table; store best move from completed depth as
   `_best_move`, so a timeout at deeper depth returns a valid high-quality move.
C. **Transposition table**: dict keyed by a compact board hash → (depth, value, flag).
   Use with-replace; store exact/lower/upper bounds from alpha-beta.
D. **Killer moves + history heuristic**: a small killer list per ply + history
   butterfly table to order captures/quiets before alpha-beta.
E. **Fix root timeout fallback**: keep best move from last *completed* depth, and
   the root probe already started before time limit.
F. Keep existing quiescence search; order with MVV-LVA better (victim - attacker*0.3).

### evaluation.py
A. `_evaluate_material`: keep, but reduce elephant value slightly in water/rat-danger
   zones and give rat a small bonus for being near the enemy elephant.
B. `_evaluate_position`: add
   - den-adjacency threat: a piece that can reach the enemy den next move bonus.
   - trap danger: pieces (that are not the rat) on a friendly trap square get a penalty.
   - rat-in-enemy-den is a known trap; if own rat is on enemy den, big bonus.
   - king-ish safety: own den should have a defender (when lion/tiger near own den,
     bonus), because a lonely king gets trapped by rat-in-den.
C. `_evaluate_mobility`: weight jump-capable lions/tigers higher; rat mobility in
   water counts more (rat is the only water-contested piece). Cap to avoid cheap
   shuffle loops.
D. New helper `evaluate_quick` used by move ordering — lightweight material+position.

## Verification
- `python -m pytest tests/ -q` → still 82 passed.
- `python build.py` → EXE rebuilds, launches alive.
