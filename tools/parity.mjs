#!/usr/bin/env node
// Cross-build parity check (Milestone 4).
//
// Verifies that the release Arena component (the exact bytes in release/) and
// the native engine agree on:
//
//   1. Strategy choices  — for a fixed list of positions, the (src, dst) move
//      picked under the same (seed, budget). Native picks come from
//      `cargo run --release --example parity` (build/parity/native.json).
//   2. Portable rules vectors — all 23 vectors from jungle_prompt.md are
//      evaluated by the native rules engine AND by the JS referee; both must
//      match the expected legality. The component itself is exercised on the
//      same vectors through the full legal-move list in the conformance suite;
//      here the focus is native vs referee agreement.
//   3. Settled frames — the component's render() output, captured through the
//      jungle:arena/display import, must be byte-identical to the native
//      renderer's frame (RGBA bytes) for both orientations.
//   4. Determinism / instance isolation — covered by tools/conformance-host
//      (sections 5), not repeated here.
//
// Usage: node tools/parity.mjs
// Exit code 0 = full parity; 1 = any mismatch.
import { execFileSync } from 'node:child_process';
import { readFileSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
// @ts-expect-error — no type declarations shipped; see package.json devDependencies
import { transpileBytes } from '@bytecodealliance/jco-transpile';
import { Referee, CONFORMANCE_CASES, boardFromMap } from './arena-lib.mjs';

const ROOT = join(fileURLToPath(new URL('.', import.meta.url)), '..');
const RELEASE_WASM = join(ROOT, 'release', 'seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm');
const OUT = join(ROOT, 'build', 'parity'); // native.json + *.rgba (written by the cargo example)
const JCO_OUT = join(OUT, 'jco'); // jco transpile output (wiped each run)
const NATIVE_JSON = join(OUT, 'native.json');
const REL_NAME = 'seekr-inkling-2-small-claudecode-seekr-1.0.0';

const SEED = 20261120;
const BUDGET = 20000;
const WIDTH = 448;
const HEIGHT = 576;

let failures = 0;
const ok = (cond, label, detail = '') => {
  const mark = cond ? 'PASS' : 'FAIL';
  console.log(`${mark}  ${label}${detail && !cond ? `  (${detail})` : ''}`);
  if (!cond) failures += 1;
};

// ── 0. Native report (run the example) ─────────────────────────────────────
console.log('Running native parity example (cargo run --release --example parity)…');
execFileSync(
  'cargo',
  ['run', '--release', '--example', 'parity'],
  { cwd: join(ROOT, 'web', 'engine'), stdio: ['ignore', 'ignore', 'inherit'] },
);
const native = JSON.parse(readFileSync(NATIVE_JSON, 'utf8'));

// ── 1. Transpile the release component ─────────────────────────────────────
console.log('Transpiling release component with jco…');
{
  const { mkdirSync, rmSync, writeFileSync } = await import('node:fs');
  rmSync(JCO_OUT, { recursive: true, force: true });
  mkdirSync(JCO_OUT, { recursive: true });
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
    const target = join(JCO_OUT, rel);
    mkdirSync(dirname(target), { recursive: true });
    writeFileSync(target, contents);
  }
}
const moduleCache = new Map();
const getCoreModule = (name) => {
  if (!moduleCache.has(name)) {
    moduleCache.set(name, new WebAssembly.Module(readFileSync(join(JCO_OUT, name))));
  }
  return moduleCache.get(name);
};
const mod = await import(pathToFileURL(join(JCO_OUT, `${REL_NAME}.js`)).href);

const frames = [];
const instantiate = () => {
  const root = mod.instantiate(getCoreModule, {
    'jungle:arena/display': {
      present(width, height, rgba) {
        const bytes = rgba instanceof Uint8Array ? rgba : new Uint8Array(rgba);
        frames.push({ w: width, h: height, rgba: bytes });
      },
    },
  });
  return root.game ?? root['jungle:arena/game@1.0.0'];
};
const freshApi = () => {
  const inst = instantiate();
  inst.init({ seat: 'red', difficulty: 'medium', seed: SEED });
  return inst;
};
const api = freshApi();

// ── 2. Strategy parity ─────────────────────────────────────────────────────
// Rebuild every strategy position in JS, in the same order the Rust example
// emitted them, and compare (src, dst).
const openingRef = new Referee('red');

// Replay the same legal mid-game line used by the Rust example.
const MID_LINE = [[42, 35], [20, 27], [50, 43], [12, 19], [54, 47], [8, 15]];
const midRef = new Referee('red');
for (const [src, dst] of MID_LINE) {
  const moved = midRef.commit(src, dst);
  if (!moved) throw new Error(`scripted mid-game ply ${src}→${dst} is illegal in the JS referee`);
}

const sparse = (map) => {
  const ref = new Referee('red');
  ref.resetFrom(boardFromMap(map), 'red', 'red');
  return ref;
};
const ratEndgameRef = new Referee('red');
ratEndgameRef.resetFrom(
  (() => {
    const b = new Array(63).fill(null);
    b[58] = { owner: 'red', kind: 'rat' };
    b[0] = { owner: 'blue', kind: 'elephant' };
    b[6] = { owner: 'blue', kind: 'dog' };
    return b;
  })(),
  'red',
  'red',
);
const strategyRefs = new Map([
  ['opening-red', openingRef],
  ['after-six-plies', midRef],
  ['tiger-jump-capture', sparse({ 21: 'red:tiger', 0: 'blue:rat' })],
  ['rat-takes-elephant', sparse({ 42: 'red:rat', 43: 'blue:elephant' })],
  ['den-attack', sparse({ 9: 'red:lion', 2: 'red:rat', 0: 'blue:cat', 7: 'blue:dog' })],
  ['rat-endgame', ratEndgameRef],
]);

console.log('\n── Strategy picks (native vs component, seed 20261120, 20k nodes) ──');
for (const pick of native.strategy) {
  const ref = strategyRefs.get(pick.name);
  if (!ref) {
    ok(false, `strategy ${pick.name}`, 'no matching JS referee position');
    continue;
  }
  const legal = ref.legal().map((m) => ({ src: m.src, dst: m.dst }));
  const snap = ref.snapshot();
  // Fresh instance per position so no per-instance state can leak between picks.
  const inst = freshApi();
  const idx = inst.chooseMove(snap, legal, BUDGET);
  const chosen = legal[idx];
  const match = chosen && chosen.src === pick.src && chosen.dst === pick.dst;
  ok(match, `strategy ${pick.name}: native ${pick.src}→${pick.dst} vs component ${chosen ? `${chosen.src}→${chosen.dst}` : `index ${idx}`}`);
}

// ── 3. Rules vectors (native vs referee vs expected) ───────────────────────
console.log('\n── Portable rules vectors (native vs referee, 23 cases) ──');
const expectedByName = new Map(CONFORMANCE_CASES.map(([name, , , legal]) => [name, legal]));
const mapByName = new Map(CONFORMANCE_CASES.map(([name, sparseBoard, move]) => [name, [sparseBoard, move]]));
for (const vec of native.vectors) {
  const entry = mapByName.get(vec.name);
  if (!entry) {
    ok(false, `vector ${vec.name}`, 'no JS referee counterpart');
    continue;
  }
  const [sparseBoard, [src, dst]] = entry;
  const ref = new Referee('red');
  ref.resetFrom(boardFromMap(sparseBoard), 'red', 'red');
  const jsLegal = ref.legal().some((m) => m.src === src && m.dst === dst);
  const jsExpected = expectedByName.get(vec.name);
  const nativeOk = vec.native === vec.expected;
  const jsOk = jsLegal === jsExpected;
  const agree = vec.native === jsLegal;
  ok(nativeOk && jsOk && agree,
    `vector ${vec.name}: native=${vec.native} referee=${jsLegal} expected=${vec.expected}`);
}

// ── 4. Den capture adjacency (native adjudication sanity) ──────────────────
ok(native.adjudication.den_capture_lands_on_den === true,
  'den capture lands on the den square');

// ── 5. Settled frames: component render() vs native renderer ───────────────
console.log('\n── Settled frames (component render() vs native RGBA) ──');
const snap = new Referee('red').snapshot();

frames.length = 0;
api.render(snap, false, 1000);
const compUnflipped = frames.at(-1);
frames.length = 0;
api.render(snap, true, 1000);
const compFlipped = frames.at(-1);

const nativeUnflipped = readFileSync(join(OUT, 'native-unflipped.rgba'));
const nativeFlipped = readFileSync(join(OUT, 'native-flipped.rgba'));

ok(compUnflipped && compUnflipped.w === WIDTH && compUnflipped.h === HEIGHT,
  `component unflipped frame is ${WIDTH}×${HEIGHT}`,
  compUnflipped ? `${compUnflipped.w}×${compUnflipped.h}` : 'no frame presented');
ok(compFlipped && compFlipped.w === WIDTH && compFlipped.h === HEIGHT,
  `component flipped frame is ${WIDTH}×${HEIGHT}`,
  compFlipped ? `${compFlipped.w}×${compFlipped.h}` : 'no frame presented');

if (compUnflipped) {
  ok(compUnflipped.rgba.length === nativeUnflipped.length,
    'unflipped frame byte length matches native',
    `${compUnflipped.rgba.length} vs ${nativeUnflipped.length}`);
  ok(Buffer.compare(Buffer.from(compUnflipped.rgba), nativeUnflipped) === 0,
    'unflipped frame is byte-identical to native render');
}
if (compFlipped) {
  ok(compFlipped.rgba.length === nativeFlipped.length,
    'flipped frame byte length matches native',
    `${compFlipped.rgba.length} vs ${nativeFlipped.length}`);
  ok(Buffer.compare(Buffer.from(compFlipped.rgba), nativeFlipped) === 0,
    'flipped frame is byte-identical to native render');
}

// ── 6. Determinism across instances (component-level) ─────────────────────
const detA = instantiate();
const detB = instantiate();
detA.init({ seat: 'red', difficulty: 'medium', seed: SEED });
detB.init({ seat: 'red', difficulty: 'medium', seed: SEED });
const detRef = new Referee('red');
const detLegal = detRef.legal().map((m) => ({ src: m.src, dst: m.dst }));
const detSnap = detRef.snapshot();
const detPickA = detA.chooseMove(detSnap, detLegal, BUDGET);
const detPickB = detB.chooseMove(detSnap, detLegal, BUDGET);
ok(detPickA === detPickB, `two fresh instances pick the same move (${detPickA} vs ${detPickB})`);

console.log(`\n${failures === 0 ? 'PARITY OK — component and native engine agree' : `PARITY FAILED — ${failures} mismatch(es)`}`);
process.exit(failures === 0 ? 0 : 1);
