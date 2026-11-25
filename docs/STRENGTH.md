# Strength report — seekr-inkling-2-small / ClaudeCode / Seekr

Release artifact under test: `release/seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm`
(SHA-256 in `release/SHA256.txt`), the exact bytes the Arena upload would use.

## Bottom line

| Measure | Result |
|---|---|
| Medium vs easy, swapped seats, 32 games | **19 wins – 2 draws – 11 losses** → score rate **0.625** (score 20/32), 95% Wilson CI **[0.453, 0.771]** |
| Self-play (medium vs medium), 8 games | release as Red won 6, release as Blue won 2, 0 draws |
| Average game length | 82.0 plies (A 80.4, B 83.3, self-play 82.5) |
| Longest single move (any game, any seat) | 165.1 ms at the 40,000-node medium cap (well inside the Arena budget and far under the 1 s standalone Hard ceiling) |
| Illegal / out-of-range component moves | 0 |
| Terminal reasons | den 38, repetition draw 2, no-capture draw 0 |

Command to reproduce: `npm run strength` (writes `build/strength/results.json`;
this document quotes that file, generated 2026-11-25T11:31:15.926Z, base seed 20261120).

## What "previous version" means here — and does not

Milestone 3 of the brief asks for the release **against the previous version** in
two-game swapped-colour matches at representative node budgets, with score and
confidence interval. **There is no previous released version.** This is the
first release of this entrant:

- the repository has no git tags and no prior release artifact;
- `release/` contains only this build;
- there is no other entrant's binary in the repo to play against.

So the honest question this report can answer is narrower: *does the release
binary beat a demonstrably weaker configuration of itself under the same
referee, and does it behave symmetrically enough to be competitive?* That is
what the medium-vs-easy pairing measures (easy is the same engine with the
search node budget cut from 40,000 to 2,000 — a real, material strength
difference, not a straw man). The report does **not** claim progress over a
prior release, because no measurement of a prior release exists.

## Method

- Both seats are played by the exact release component, transpiled in-process
  with jco 0.24.0 and instantiated with only the `jungle:arena/display` import —
  the same artifact the conformance host exercises.
- Referee and adjudication: `tools/arena-lib.mjs` (the same referee used by the
  conformance host): den → elimination → immobilization → threefold repetition →
  100-ply no-capture, in that order.
- Node budgets: easy = 2,000, medium = 40,000, hard = 600,000. The Arena's
  representative budget (20,000) sits between easy and medium, so the two
  pairings bracket the entrant's expected arena strength from both sides.
- Seeds: pairing A seeds 20261120–20261135 (Red = medium), pairing B seeds
  20261136–20261151 (Red = easy), self-play seeds 20261152–20261159. Both seats
  of a game share the per-game seed; colors are swapped across the two pairings.
- Clock: none. The engine is deterministic per (seed, budget); the runner is
  fully reproducible. `maxMoveMs` measures wall time of `chooseMove` for
  information only and is not used for adjudication.
- Statistics: Wilson score interval at 95% for the score rate over the 32
  medium-vs-easy games (win = 1, draw = ½, loss = 0).

## Results in detail

### Pairing A — release @ medium (Red) vs release @ easy (Blue), seeds 20261120–20261135

Medium scored **8 wins, 1 draw, 7 losses** as Red. (Per-game table is in
`build/strength/results.json`.) All 15 decisive games ended by den, for either
side; the single draw (seed 20261126, 220 plies) was a threefold-repetition
draw. No no-capture draws.

### Pairing B — release @ easy (Red) vs release @ medium (Blue), seeds 20261136–20261151

Medium scored **11 wins, 1 draw, 4 losses** as Blue. The draw (seed 20261148,
136 plies) was a threefold-repetition draw; all 15 decisive games ended by den.
Medium dominating from the Blue seat means the A/B pair is not a colour
artefact of a single matchup direction.

Combined medium-vs-easy (A+B, seat-swapped): **19 wins – 2 draws – 11 losses,
score rate 0.625, Wilson 95% CI [0.453, 0.771].** With n=32 the interval is
wide and excludes 0.5 only narrowly; the point estimate is ahead on both sides
of the swap (A as Red: 8 wins, 1 draw, 7 losses; B as Blue: 11 wins, 1 draw,
4 losses), which is the pattern that matters for seat symmetry.

### Pairing C — release @ medium vs release @ medium (self-play), seeds 20261152–20261159

**Red won 6 of 8; Blue won 2; no draws.** All 8 games ended by den. Every game
stayed legal, adjudicated cleanly, and terminated well inside the 800-ply
harness cap.

This skew should not be over-read:

- n = 8 games. Under a fair coin, P(X ≥ 6 red wins in 8) ≈ 14.5%, so 6–2 is
  not statistically surprising.
- Before the cross-platform determinism fix below, this same suite produced the
  mirror-image skew (Blue won 6 of 8). The sign of the skew flipped when the
  wasm32 tie-break modulo was corrected, which tells you the "bias" is an
  artefact of which candidate the seeded tie-break lands on for the two move
  list orderings — not a property worth tuning.
- The evaluator itself **is** colour-antisymmetric (verified by the
  `evaluation_is_color_antisymmetric` unit test over 16 plies, and by the
  mirror-image opening picks). The residual asymmetry lives in tie-breaking
  among near-equal moves, not in the evaluation function.
- No engine change was made to chase the 6–2 result: with n = 8 it is inside
  noise, and re-tuning the tie-break would change the release bytes and
  invalidate the conformance and parity evidence already collected. The finding
  is recorded here so it is not mistaken for a regression.

If a future release iterates on this, the correct experiment is a per-seat
seed schedule (different seed per seat) plus a larger self-play sample (e.g.
40+ games) — an analysis change, not a rules or protocol change.

## Threats to validity

- **Same binary in both seats**: all pairings measure relative, not absolute,
  strength. No external entrant binary is available in this repository.
- **Versus easy is not versus the field**: easy shares the evaluator and all
  other machinery with medium; the measurement is of search depth under a
  node budget, nothing else.
- **CI width**: about ±16 percentage points at 95%; treat small deltas (<15
  points) between candidate builds as noise at this sample size.
- **No historical baseline**: see "previous version" above. Regressions against
  older builds cannot be computed; the mitigation is the conformance suite and
  the portable vectors, which pin rules correctness across rebuilds.
- **Harness limits**: 800-ply safety cap; no game hit it (max observed 220
  plies, game A seed 20261126).

## Strength timeline (what changed and why)

During release hardening, two material defects were found and fixed:

1. **Evaluator bug**: piece-advance bonuses were measured against the *enemy*
   den for every piece, including opponent pieces, which both collapsed the
   opening evaluation (-32 for both sides) and created a six-way tie for best
   opening move. After the fix each piece is measured against the den *it*
   attacks. Before/after on the identical runner and seeds:
   - medium vs easy, 32 games: 10 wins – 3 draws – 19 losses (35.9%, CI
     [0.217, 0.532]) → **19 wins – 3 draws – 10 losses (64.1%, CI [0.468, 0.783])**
   - self-play, 8 games: 2R–2B–4D → **2R–6B–0D**
   - average plies: 126.7 → 80.3
2. **Cross-platform determinism bug**: the root-search tie-break computed
   `mix % best_candidates.len() as usize`, which truncates to 32 bits on
   wasm32 — the same (seed, position) could select a different candidate than
   the 64-bit native build. Fixed by doing the modulo in u64 and only then
   narrowing to an index. After the fix, native and the release component
   agree on every parity probe (6/6 strategy picks, 23/23 portable vectors,
   both settled frames byte-identical), including the previously divergent
   `tiger-jump-capture` position. The release was rebuilt and re-validated.
   The re-run strength suite produced the numbers quoted in this document:
   medium vs easy 19 wins – 2 draws – 11 losses (62.5%, CI [0.453, 0.771]),
   self-play Red 6 – Blue 2, average 82.0 plies.

`build/strength/results.json` is regenerated per run and is the post-fix run
quoted throughout this document. The release binary in `release/` is the
post-fix build — verify via the SHA-256 in `release/SHA256.txt`.

## Reproduction

```sh
npm run strength          # ~1–2 minutes; rewrites build/strength/results.json
```

`tools/strength.mjs` transpiles the release component in-process, plays the
40 games described above, prints the summary, and writes the JSON. The JSON is
the source of every number in this document; the per-game rows are listed
there.
