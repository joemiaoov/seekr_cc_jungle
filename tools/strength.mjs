#!/usr/bin/env node
// Strength report for the release entrant (Milestone 3).
//
// There is no previous released version to play against (this is the first
// release; git history contains no prior release artifact), so the report
// measures what CAN be measured honestly against the release binary itself:
//
//   Pairing A — release @ medium (40,000 nodes) as Red  vs release @ easy (2,000 nodes) as Blue
//   Pairing B — release @ easy   (2,000 nodes)  as Red  vs release @ medium (40,000 nodes) as Blue
//   Pairing C — release @ medium vs release @ medium    (self-play, sanity/symmetry check)
//
// Colors alternate within each pairing across seeds. The arena budget the
// visitors use (default 20,000) sits between the two rungs, so the report
// brackets the entrant's strength around the budget that matters.
//
// Every game is played by the exact release component (release/*.wasm),
// transpiled here with jco 0.24.0 and instantiated in this process. The Node
// host only relays snapshots/legal lists; rules, adjudication and the move
// clock all come from the component and from tools/arena-lib.mjs (the same
// referee the conformance host uses). No wall-clock deadline is involved:
// the engine is deterministic per (seed, budget), so this runner is
// reproducible byte-for-byte.
//
// Usage: node tools/strength.mjs
// Output: human summary on stdout; machine-readable build/strength/results.json
import { mkdirSync, rmSync, readFileSync, writeFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
// @ts-expect-error — no type declarations shipped; see package.json devDependencies
import { transpileBytes } from '@bytecodealliance/jco-transpile';
import { Referee } from './arena-lib.mjs';

const ROOT = join(fileURLToPath(new URL('.', import.meta.url)), '..');
const RELEASE_WASM = join(ROOT, 'release', 'seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm');
const OUT = join(ROOT, 'build', 'strength');

const REL_NAME = 'seekr-inkling-2-small-claudecode-seekr-1.0.0';
const BASE_SEED = 20261120;
const MAX_PLIES = 800;

// Pairings: [label, red difficulty, blue difficulty, games]
const PAIRINGS = [
  ['medium(Red) vs easy(Blue)', 'medium', 'easy', 16],
  ['easy(Red) vs medium(Blue)', 'easy', 'medium', 16],
  ['medium(Red) vs medium(Blue)', 'medium', 'medium', 8],
];
const BUDGET = { easy: 2_000, medium: 40_000, hard: 600_000 };

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function transpileRelease() {
  rmSync(OUT, { recursive: true, force: true });
  mkdirSync(OUT, { recursive: true });
  const bytes = readFileSync(RELEASE_WASM);
  const out = await transpileBytes(new Uint8Array(bytes), {
    name: REL_NAME,
    instantiation: 'sync',
    optimize: false,
    minify: false,
    tlaCompat: false,
    base64Cutoff: 0,
  });
  for (const [rel, contents] of Object.entries(out.files)) {
    const target = join(OUT, rel);
    mkdirSync(dirname(target), { recursive: true });
    writeFileSync(target, contents);
  }
}

function makeInstantiator() {
  const moduleCache = new Map();
  const getCoreModule = (name) => {
    if (!moduleCache.has(name)) {
      moduleCache.set(name, new WebAssembly.Module(readFileSync(join(OUT, name))));
    }
    return moduleCache.get(name);
  };
  return async function instantiate() {
    const mod = await import(pathToFileURL(join(OUT, `${REL_NAME}.js`)).href);
    const frames = [];
    const root = mod.instantiate(getCoreModule, {
      'jungle:arena/display': {
        present(width, height, rgba) {
          const bytes = rgba instanceof Uint8Array ? rgba : new Uint8Array(rgba);
          frames.push({ w: width, h: height, len: bytes.length });
        },
      },
    });
    return { api: root.game ?? root['jungle:arena/game@1.0.0'], frames };
  };
}

const wire = (m) => ({ src: m.src, dst: m.dst });
const wireLegal = (ms) => ms.map(wire);

async function playGame(instantiate, redDifficulty, blueDifficulty, seed) {
  const red = await instantiate();
  const blue = await instantiate();
  red.api.init({ seat: 'red', difficulty: redDifficulty, seed });
  blue.api.init({ seat: 'blue', difficulty: blueDifficulty, seed });
  const seats = { red, blue };
  const difficulties = { red: redDifficulty, blue: blueDifficulty };

  const ref = new Referee('red');
  let maxMoveMs = 0;
  let invalid = 0;
  while (ref.status === 'playing' && ref.rev < MAX_PLIES) {
    const side = ref.toPlay;
    const seat = seats[side];
    const legal = ref.legal();
    const legalWire = wireLegal(legal);
    const t0 = performance.now();
    const idx = seat.api.chooseMove(ref.snapshot(), legalWire, BUDGET[difficulties[side]]);
    const ms = performance.now() - t0;
    maxMoveMs = Math.max(maxMoveMs, ms);
    if (!Number.isInteger(idx) || idx < 0 || idx >= legalWire.length) {
      invalid += 1;
      ref.forfeit(side, 'invalid-move');
      break;
    }
    const ok = ref.commit(legalWire[idx].src, legalWire[idx].dst);
    if (!ok) {
      invalid += 1;
      ref.forfeit(side, 'invalid-move');
      break;
    }
  }
  return {
    seed,
    redDifficulty,
    blueDifficulty,
    status: ref.status,
    winner: ref.winner ?? null,
    reason: ref.reason,
    plies: ref.rev,
    invalidMoves: invalid,
    maxMoveMs,
  };
}

function wilson(score, n) {
  const z = 1.96;
  const denom = 1 + (z * z) / n;
  const centre = (score / n + (z * z) / (2 * n)) / denom;
  const half = (z * Math.sqrt((score / n) * (1 - score / n) / n + (z * z) / (4 * n * n))) / denom;
  return { point: score / n, low: Math.max(0, centre - half), high: Math.min(1, centre + half) };
}

async function main() {
  console.log('Transpiling release component with jco…');
  await transpileRelease();
  const instantiate = makeInstantiator();

  const results = [];
  let gameIndex = 0;
  for (const [label, redDiff, blueDiff, count] of PAIRINGS) {
    console.log(`\n=== ${label} — ${count} games ===`);
    for (let i = 0; i < count; i += 1) {
      const seed = BASE_SEED + gameIndex;
      gameIndex += 1;
      const g = await playGame(instantiate, redDiff, blueDiff, seed);
      results.push({ label, ...g });
      const score = g.winner ? g.winner : 'draw';
      console.log(
        `game ${String(results.length).padStart(2)} seed=${g.seed} ${g.redDifficulty}(red) vs ${g.blueDifficulty}(blue)` +
        ` -> ${g.status} ${score} reason=${g.reason || '-'} plies=${g.plies} max=${g.maxMoveMs.toFixed(0)}ms`);
      await sleep(0);
    }
  }

  // Medium-vs-easy aggregate across the two cross pairings: score from medium's perspective.
  const cross = results.filter((g) => g.redDifficulty !== g.blueDifficulty);
  const crossWins = cross.filter((g) =>
    (g.redDifficulty === 'medium' && g.winner === 'red') ||
    (g.blueDifficulty === 'medium' && g.winner === 'blue')).length;
  const crossDraws = cross.filter((g) => g.winner === null).length;
  const crossLosses = cross.length - crossWins - crossDraws;
  const crossScore = crossWins + 0.5 * crossDraws;
  const ci = wilson(crossScore, cross.length);

  // Medium self-play (pairing C): red's score, as a symmetry check.
  const selfPlay = results.filter((g) => g.redDifficulty === g.blueDifficulty);
  const spRedWins = selfPlay.filter((g) => g.winner === 'red').length;
  const spBlueWins = selfPlay.filter((g) => g.winner === 'blue').length;
  const spDraws = selfPlay.length - spRedWins - spBlueWins;

  const reasonCounts = {};
  for (const g of results) reasonCounts[g.reason || '(none)'] = (reasonCounts[g.reason || '(none)'] ?? 0) + 1;
  const avgPlies = results.reduce((a, g) => a + g.plies, 0) / results.length;
  const maxMove = Math.max(...results.map((g) => g.maxMoveMs));
  const invalid = results.reduce((a, g) => a + g.invalidMoves, 0);

  const summary = {
    generated: new Date().toISOString(),
    releaseSha256Note: 'see release/SHA256.txt',
    baseSeed: BASE_SEED,
    pairings: PAIRINGS.map(([label, redDifficulty, blueDifficulty, games]) => ({ label, redDifficulty, blueDifficulty, games })),
    totals: { games: results.length, avgPlies, maxMoveMs: maxMove, invalidMoves: invalid, reasonCounts },
    mediumVsEasy: {
      games: cross.length,
      wins: crossWins,
      draws: crossDraws,
      losses: crossLosses,
      score: crossScore,
      scoreRate: ci.point,
      ci95: [ci.low, ci.high],
    },
    mediumSelfPlay: { games: selfPlay.length, redWins: spRedWins, blueWins: spBlueWins, draws: spDraws },
    games: results,
  };
  mkdirSync(OUT, { recursive: true });
  writeFileSync(join(OUT, 'results.json'), JSON.stringify(summary, null, 2));

  console.log('\n=== Summary ===');
  console.log(`games played        : ${results.length} (avg plies ${avgPlies.toFixed(1)}, max move ${maxMove.toFixed(0)} ms, invalid moves ${invalid})`);
  console.log(`reasons             : ${JSON.stringify(reasonCounts)}`);
  console.log(`medium vs easy      : ${crossWins}W ${crossDraws}D ${crossLosses}L over ${cross.length} games ` +
    `(score ${(100 * ci.point).toFixed(1)}%, 95% Wilson CI ${(100 * ci.low).toFixed(1)}-${(100 * ci.high).toFixed(1)}%)`);
  console.log(`medium self-play    : red ${spRedWins}W, blue ${spBlueWins}W, draws ${spDraws} (of ${selfPlay.length})`);
  console.log(`results written to  : build/strength/results.json`);
}

main().catch((err) => {
  console.error('strength run failed:', err);
  process.exit(1);
});
