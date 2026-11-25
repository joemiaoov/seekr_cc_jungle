// Browser conformance host for the Arena entrant.
//
// Loads the exact release component (transpiled in-tree by jco, served from
// build/conformance/), the bundled fixture opponent, and the shared referee
// (tools/arena-lib.mjs). Runs:
//   1. admission metadata + smoke checks (size/SHA/contract run Node-side),
//   2. the opening handshake,
//   3. the 23 portable rules vectors,
//   4. the adjudication table from jungle_prompt.md,
//   5. determinism / instance-isolation / flip tests,
//   6. full matches: release-as-red vs fixture, release-as-blue vs fixture,
//      and release vs itself — medium difficulty, seed 20261120, 20,000 nodes.
//
// Results land in window.__conformance; the Node driver (tools/conformance.mjs)
// reads them and sets the exit code.

import {
  Referee,
  CONFORMANCE_CASES,
  boardFromMap,
} from '../arena-lib.mjs';

const RELEASE_BASE = '/build/conformance/release';
const FIXTURE_BASE = '/build/conformance/fixture';

const logEl = document.getElementById('log');
const lines = [];
function log(line) {
  lines.push(line);
  logEl.textContent = lines.join('\n');
  // eslint-disable-next-line no-console
  console.log(line);
}

const passes = [];
const failures = [];
function check(name, condition, detail = '') {
  if (condition) {
    passes.push(name);
    log(`PASS  ${name}`);
  } else {
    failures.push(detail ? `${name} — ${detail}` : name);
    log(`FAIL  ${name}${detail ? ` — ${detail}` : ''}`);
  }
}
const section = (name) => log(`\n=== ${name} ===`);

const shaInfo = { release: '', fixture: '' };
try {
  const res = await fetch('/build/conformance/meta.json');
  if (res.ok) Object.assign(shaInfo, await res.json());
} catch { /* informational only */ }

// Written by tools/conformance.mjs: the exact set of files transpiled for each
// component. Reading it avoids guessing at jco's internal file naming.
const MANIFEST = await fetch('/build/conformance/manifest.json').then((r) => {
  if (!r.ok) throw new Error(`manifest.json → HTTP ${r.status}`);
  return r.json();
});

// ── Component loading ────────────────────────────────────────────────────────

function fnv1a(bytes) {
  let h = 0x811c9dc5 >>> 0;
  for (let i = 0; i < bytes.length; i += 1) {
    h ^= bytes[i];
    h = Math.imul(h, 0x01000193);
  }
  return (h >>> 0).toString(16).padStart(8, '0');
}

function frameOk(frame) {
  return frame.w === 448 && frame.h === 576 && frame.len === 448 * 576 * 4 && frame.alphaOk;
}

async function loadComponent(base, key) {
  const entry = MANIFEST[key];
  if (!entry) throw new Error(`manifest has no entry for ${key}`);
  const modules = {};
  await Promise.all(entry.cores.map(async (file) => {
    const res = await fetch(`${base}/${file}`);
    if (!res.ok) throw new Error(`fetch ${base}/${file} → HTTP ${res.status}`);
    modules[file] = await WebAssembly.compile(await res.arrayBuffer());
  }));
  const mod = await import(`${base}/${entry.js}`);

  const frames = [];
  const seat = {
    frames,
    api: null,
    renderCalls: 0,
    frameFaults: [],
    init(config) { seat.api.init(config); },
    info() { return seat.api.info(); },
    chooseMove(snapshot, legal, budget) { return seat.api.chooseMove(snapshot, legal, budget); },
    render(snapshot, flipped, progress) {
      const before = frames.length;
      seat.api.render(snapshot, flipped, progress);
      const produced = frames.length - before;
      seat.renderCalls += 1;
      if (produced !== 1) {
        seat.frameFaults.push(`render produced ${produced} frames (expected exactly 1)`);
        return null;
      }
      const frame = frames[frames.length - 1];
      if (!frameOk(frame)) {
        seat.frameFaults.push(
          `bad frame ${frame.w}x${frame.h} len=${frame.len} alphaOk=${frame.alphaOk}`);
      }
      return frame;
    },
    lastFrame() { return frames[frames.length - 1] ?? null; },
  };

  const imports = {
    'jungle:arena/display': {
      present(width, height, rgba) {
        const bytes = rgba instanceof Uint8Array ? rgba : new Uint8Array(rgba);
        let alphaOk = true;
        for (let i = 3; i < bytes.length; i += 4 * 997) {
          if (bytes[i] !== 255) { alphaOk = false; break; }
        }
        frames.push({ w: width, h: height, len: bytes.length, alphaOk, hash: fnv1a(bytes) });
      },
    },
  };

  const root = await mod.instantiate((file) => {
    const m = modules[file];
    if (!m) throw new Error(`no core module compiled for ${file}`);
    return m;
  }, imports);

  seat.api = root.game ?? root['jungle:arena/game@1.0.0'];
  if (!seat.api) throw new Error('component exports no jungle:arena/game interface');
  return seat;
}

const wireMove = (m) => ({ src: m.src, dst: m.dst });
const wireLegal = (moves) => moves.map(wireMove);

function sparseReferee(sparse, quiet, firstSide = 'red') {
  const ref = new Referee(firstSide);
  ref.resetFrom(boardFromMap(sparse), firstSide, firstSide);
  ref.noCapturePlies = quiet;
  return ref;
}

function freshReference() {
  return new Referee('red');
}

// ───────────────────────────────────────────────────────────────────────────
try {
  section('Load components');
  const release = await loadComponent(RELEASE_BASE, 'release');
  const fixture = await loadComponent(FIXTURE_BASE, 'fixture');
  log(`components loaded — release sha256 ${shaInfo.release || '(see log)'}`);
  check('release component instantiates', !!release.api);
  check('fixture component instantiates', !!fixture.api);

  // ── 1. Metadata + smoke (admission checklist, browser side) ──────────────
  section('1 · Admission metadata (metadata checks run against the release file)');
  const meta = release.info();
  log('info() = ' + JSON.stringify(meta, null, 2));
  check('rules-id is exactly desktop-jungle-v2', meta.rulesId === 'desktop-jungle-v2');
  check('rules-digest matches the canonical value',
    meta.rulesDigest === 'a457bbc009e975a9eafe5ff1f8fa40ca2548f2a689b121c8c4ed99dd0f3fdc57');
  check('title is exactly "seekr-inkling-2-small · ClaudeCode · Seekr"',
    meta.title === 'seekr-inkling-2-small · ClaudeCode · Seekr');
  check('github-url is the repository URL',
    meta.githubUrl === 'https://github.com/joemiaoov/seekr_cc_jungle');
  check('github-url starts with https://github.com/', meta.githubUrl.startsWith('https://github.com/'));
  const requiredNonEmpty = ['title', 'gameVersion', 'model', 'codeAgent', 'modelPlatform',
    'githubUrl', 'runtime', 'rulesId', 'rulesDigest', 'engineVersion'];
  for (const key of requiredNonEmpty) {
    // engine-version may be empty per the admission checklist; everything else may not.
    if (key === 'engineVersion') continue;
    check(`metadata field "${key}" is non-empty`, typeof meta[key] === 'string' && meta[key].length > 0);
  }
  for (const [key, value] of Object.entries(meta)) {
    check(`metadata field "${key}" ≤ 160 chars`, String(value).length <= 160, `${String(value).length} chars`);
  }

  section('1b · Admission smoke test (init / opening choose-move / render)');
  release.init({ seat: 'red', difficulty: 'medium', seed: 1 });
  const openingRef = freshReference();
  const openingLegal = wireLegal(openingRef.legal());
  check('opening has exactly 24 legal moves', openingLegal.length === 24, `got ${openingLegal.length}`);
  const smokeIdx = release.chooseMove(openingRef.snapshot(), openingLegal, 1000);
  check('choose-move on opening with 1000-node budget returns an index in range',
    Number.isInteger(smokeIdx) && smokeIdx >= 0 && smokeIdx < 24, `index ${smokeIdx}`);
  const smokeUnflipped = release.render(openingRef.snapshot(), false, 1000);
  const smokeFlipped = release.render(openingRef.snapshot(), true, 1000);
  check('render(opening, unflipped, 1000) presented exactly one valid frame', !!smokeUnflipped);
  check('render(opening, flipped, 1000) presented exactly one valid frame', !!smokeFlipped);

  // ── 2. Opening handshake ───────────────────────────────────────────────────
  section('2 · Opening handshake (Red first and Blue first)');
  check('Red opening move 0 is 42→35', openingLegal[0].src === 42 && openingLegal[0].dst === 35,
    JSON.stringify(openingLegal[0]));
  check('Red opening move 23 is 62→61', openingLegal[23].src === 62 && openingLegal[23].dst === 61,
    JSON.stringify(openingLegal[23]));

  const redRef = freshReference();
  redRef.commit(42, 35);
  const afterFirst = redRef.snapshot();
  check('after 42→35: revision is 1', afterFirst.rev === 1);
  check('after 42→35: square 42 is empty', afterFirst.board[42] === undefined);
  check('after 42→35: square 35 holds the red elephant',
    afterFirst.board[35]?.owner === 'red' && afterFirst.board[35]?.kind === 'elephant');
  check('after 42→35: no-capture counter is 1', afterFirst.noCapturePlies === 1);
  check('after 42→35: history is [[42,35]]',
    JSON.stringify(afterFirst.history) === JSON.stringify([{ src: 42, dst: 35 }]));
  check('after 42→35: Blue is to move', afterFirst.toPlay === 'blue');

  const blueRef = new Referee('blue');
  const blueLegal = wireLegal(blueRef.legal());
  check('Blue opening has 24 legal moves', blueLegal.length === 24, `got ${blueLegal.length}`);
  check('Blue opening move 0 is 0→1', blueLegal[0].src === 0 && blueLegal[0].dst === 1,
    JSON.stringify(blueLegal[0]));

  // ── 3. Portable vectors ────────────────────────────────────────────────────
  section('3 · Portable conformance vectors (23)');
  let vectorPass = 0;
  for (const [name, sparse, [src, dst], legal] of CONFORMANCE_CASES) {
    const ref = new Referee('red');
    ref.resetFrom(boardFromMap(sparse), 'red', 'red');
    const moves = ref.legal();
    const found = moves.some((m) => m.src === src && m.dst === dst);
    const ok = found === legal;
    if (ok) vectorPass += 1; else failures.push(`vector ${name}: expected legal=${legal}, found=${found}`);
    log(`${ok ? 'PASS' : 'FAIL'}  vector ${name} — legal=${found} (expected ${legal})`);
  }
  check('all 23 portable vectors behave as specified', vectorPass === CONFORMANCE_CASES.length,
    `${vectorPass}/${CONFORMANCE_CASES.length}`);

  // ── 4. Adjudication table ─────────────────────────────────────────────────
  section('4 · Adjudication table (desktop-jungle-v2)');
  const adjudications = [
    { name: 'den win', sparse: { 2: 'red:cat', 0: 'blue:rat' }, quiet: 99, plies: [[2, 3]],
      status: 'won', winner: 'red', reason: 'den', quietAfter: 100 },
    { name: 'elimination (rat takes elephant)', sparse: { 42: 'red:rat', 43: 'blue:elephant' }, quiet: 99, plies: [[42, 43]],
      status: 'won', winner: 'red', reason: 'elimination', quietAfter: 0 },
    { name: 'immobilization', sparse: { 2: 'red:dog', 7: 'red:cat', 0: 'blue:rat' }, quiet: 99, plies: [[2, 1]],
      status: 'won', winner: 'red', reason: 'immobilization', quietAfter: 100 },
    { name: 'quiet move short of the limit', sparse: { 42: 'red:cat', 6: 'blue:dog' }, quiet: 98, plies: [[42, 43]],
      status: 'playing', winner: null, reason: '', quietAfter: 99 },
    { name: 'no-capture draw at 100', sparse: { 42: 'red:cat', 6: 'blue:dog' }, quiet: 99, plies: [[42, 43]],
      status: 'drawn', winner: null, reason: 'no-capture', quietAfter: 100 },
    { name: 'capture resets the counter', sparse: { 42: 'red:wolf', 43: 'blue:cat', 6: 'blue:dog' }, quiet: 99, plies: [[42, 43]],
      status: 'playing', winner: null, reason: '', quietAfter: 0 },
    { name: 'repetition: seven plies stays live', sparse: { 42: 'red:cat', 6: 'blue:dog' }, quiet: 0,
      plies: [[42, 43], [6, 5], [43, 42], [5, 6], [42, 43], [6, 5], [43, 42]],
      status: 'playing', winner: null, reason: '', quietAfter: 7, revAfter: 7 },
    { name: 'repetition: eighth ply draws (checked before no-capture)', sparse: { 42: 'red:cat', 6: 'blue:dog' }, quiet: 0,
      plies: [[42, 43], [6, 5], [43, 42], [5, 6], [42, 43], [6, 5], [43, 42], [5, 6]],
      status: 'drawn', winner: null, reason: 'repetition', quietAfter: 8, revAfter: 8, toPlay: 'red' },
    { name: 'repetition outranks a 100-ply no-capture at the same moment', sparse: { 42: 'red:cat', 6: 'blue:dog' }, quiet: 92,
      plies: [[42, 43], [6, 5], [43, 42], [5, 6], [42, 43], [6, 5], [43, 42], [5, 6]],
      status: 'drawn', winner: null, reason: 'repetition', quietAfter: 100, revAfter: 8, toPlay: 'red' },
  ];
  for (const row of adjudications) {
    const ref = sparseReferee(row.sparse, row.quiet, 'red');
    let failed = null;
    for (const [src, dst] of row.plies) {
      const committed = ref.commit(src, dst);
      if (!committed) { failed = `ply ${src}→${dst} was not legal/committable`; break; }
    }
    if (!failed) {
      const s = ref.snapshot();
      const problems = [];
      if (s.status !== row.status) problems.push(`status=${s.status} want ${row.status}`);
      if ((s.winner ?? null) !== row.winner) problems.push(`winner=${s.winner} want ${row.winner}`);
      if (s.reason !== row.reason) problems.push(`reason=${JSON.stringify(s.reason)} want ${JSON.stringify(row.reason)}`);
      if (s.noCapturePlies !== row.quietAfter) problems.push(`quiet=${s.noCapturePlies} want ${row.quietAfter}`);
      if (s.rev !== row.plies.length) problems.push(`rev=${s.rev} want ${row.plies.length}`);
      if (s.history.length !== row.plies.length) problems.push(`history=${s.history.length} want ${row.plies.length}`);
      if (row.toPlay && s.toPlay !== row.toPlay) problems.push(`toPlay=${s.toPlay} want ${row.toPlay}`);
      if (problems.length) failed = problems.join('; ');
    }
    check(`adjudication: ${row.name}`, !failed, failed ?? '');
  }

  // ── 5. Determinism, isolation, flip ───────────────────────────────────────
  section('5 · Deterministic choices, instance isolation, flip semantics');
  const detSeed = 20261120;
  const snapA = freshReference().snapshot();
  const detLegal = wireLegal(new Referee('red').legal());
  const instA = await loadComponent(RELEASE_BASE, 'release');
  const instB = await loadComponent(RELEASE_BASE, 'release');
  instA.init({ seat: 'red', difficulty: 'medium', seed: detSeed });
  instB.init({ seat: 'red', difficulty: 'medium', seed: detSeed });
  const detA1 = instA.chooseMove(snapA, detLegal, 20000);
  const detB1 = instB.chooseMove(snapA, detLegal, 20000);
  check('two fresh instances agree on the opening choice', detA1 === detB1, `${detA1} vs ${detB1}`);
  instA.render(snapA, false, 1000);
  instA.render(snapA, true, 1000);
  instA.render(snapA, false, 333);
  instA.render(snapA, false, 1000);
  const detA2 = instA.chooseMove(snapA, detLegal, 20000);
  check('rendering between calls does not change the choice', detA2 === detA1, `${detA2} vs ${detA1}`);
  instB.render(snapA, false, 1000);
  instB.chooseMove(snapA, detLegal, 20000);
  const detA3 = instA.chooseMove(snapA, detLegal, 20000);
  check('interleaving a second instance does not change the first', detA3 === detA1, `${detA3} vs ${detA1}`);

  // Mid-game snapshot agreement between two fresh instances.
  const midRef = new Referee('red');
  const scout = await loadComponent(RELEASE_BASE, 'release');
  scout.init({ seat: 'red', difficulty: 'medium', seed: detSeed });
  for (let ply = 0; ply < 6; ply += 1) {
    const s = midRef.snapshot();
    const l = wireLegal(midRef.legal());
    const idx = scout.chooseMove(s, l, 20000);
    midRef.commit(l[idx].src, l[idx].dst);
  }
  const midSnap = midRef.snapshot();
  const midLegal = wireLegal(midRef.legal());
  const detC = await loadComponent(RELEASE_BASE, 'release');
  const detD = await loadComponent(RELEASE_BASE, 'release');
  detC.init({ seat: 'red', difficulty: 'medium', seed: detSeed });
  detD.init({ seat: 'red', difficulty: 'medium', seed: detSeed });
  const detCIdx = detC.chooseMove(midSnap, midLegal, 20000);
  const detDIdx = detD.chooseMove(midSnap, midLegal, 20000);
  check('fresh instances agree on a mid-game snapshot', detCIdx === detDIdx, `${detCIdx} vs ${detDIdx}`);

  // Flip: settled frame unflipped twice is byte-identical; flipped differs.
  const flipRef = freshReference();
  const flipSnap = flipRef.snapshot();
  const flipInst = await loadComponent(RELEASE_BASE, 'release');
  flipInst.init({ seat: 'red', difficulty: 'medium', seed: 1 });
  flipInst.render(flipSnap, false, 1000);
  const unflipped1 = flipInst.lastFrame();
  flipInst.render(flipSnap, false, 1000);
  const unflipped2 = flipInst.lastFrame();
  flipInst.render(flipSnap, true, 1000);
  const flipped1 = flipInst.lastFrame();
  flipInst.render(flipSnap, true, 1000);
  const flipped2 = flipInst.lastFrame();
  check('unflipped settled frame is reproducible byte-for-byte', unflipped1.hash === unflipped2.hash,
    `${unflipped1.hash} vs ${unflipped2.hash}`);
  check('flipped settled frame is reproducible byte-for-byte', flipped1.hash === flipped2.hash,
    `${flipped1.hash} vs ${flipped2.hash}`);
  check('flipped frame differs from unflipped frame', flipped1.hash !== unflipped1.hash);
  check('flipped frame keeps wire values intact (snapshot unchanged)',
    JSON.stringify(flipRef.snapshot()) === JSON.stringify(flipSnap));

  // ── 6. Full matches ────────────────────────────────────────────────────────
  section('6 · Full matches (medium, seed 20261120, 20,000 nodes)');
  const MATCH_SEED = 20261120;
  const NODE_BUDGET = 20000;
  const MAX_PLIES = 800;

  async function playMatch(label, redFactory, blueFactory) {
    const seats = {
      red: await redFactory(),
      blue: await blueFactory(),
    };
    await seats.red.init({ seat: 'red', difficulty: 'medium', seed: MATCH_SEED });
    await seats.blue.init({ seat: 'blue', difficulty: 'medium', seed: MATCH_SEED });
    const ref = new Referee('red');
    const perSeat = { red: { renders: 0 }, blue: { renders: 0 } };
    const stats = { maxMoveMs: 0, totalMoveMs: 0, moves: 0, invalid: 0, truncated: false };

    const renderRevision = () => {
      for (const side of ['red', 'blue']) {
        const seat = seats[side];
        const before = seat.frames.length;
        seat.render(ref.snapshot(), side === 'blue', 1000);
        perSeat[side].renders += 1;
        if (seat.frames.length !== before + 1) stats.invalid += 1;
      }
    };
    renderRevision();

    const t0 = performance.now();
    while (ref.status === 'playing') {
      if (ref.rev >= MAX_PLIES) { stats.truncated = true; break; }
      const side = ref.toPlay;
      const seat = seats[side];
      const legal = ref.legal();
      const wire = wireLegal(legal);
      const t1 = performance.now();
      const picked = seat.chooseMove(ref.snapshot(), wire, NODE_BUDGET);
      const ms = performance.now() - t1;
      stats.maxMoveMs = Math.max(stats.maxMoveMs, ms);
      stats.totalMoveMs += ms;
      stats.moves += 1;
      if (!Number.isInteger(picked) || picked < 0 || picked >= wire.length) {
        stats.invalid += 1;
        ref.forfeit(side, 'invalid-move');
        break;
      }
      const applied = ref.commit(wire[picked].src, wire[picked].dst);
      if (!applied) {
        stats.invalid += 1;
        ref.forfeit(side, 'invalid-move');
        break;
      }
      renderRevision();
    }
    const totalMs = performance.now() - t0;
    const frameFaults = seats.red.frameFaults.concat(seats.blue.frameFaults);
    return { label, status: ref.status, winner: ref.winner ?? null, reason: ref.reason,
      plies: ref.rev, perSeat, frameFaults, stats, totalMs, seats };
  }

  const newRelease = () => loadComponent(RELEASE_BASE, 'release');
  const newFixture = () => loadComponent(FIXTURE_BASE, 'fixture');

  const matches = [];
  for (const spec of [
    { label: 'release (red) vs fixture (blue)', red: newRelease, blue: newFixture },
    { label: 'fixture (red) vs release (blue)', red: newFixture, blue: newRelease },
    { label: 'release vs release (red vs blue)', red: newRelease, blue: newRelease },
  ]) {
    log(`\n--- ${spec.label} ---`);
    try {
      const m = await playMatch(spec.label, spec.red, spec.blue);
      matches.push(m);
      log(`result: ${m.status} winner=${m.winner ?? 'none'} reason=${m.reason || '(none)'} plies=${m.plies} ` +
          `renders(red=${m.perSeat.red.renders}, blue=${m.perSeat.blue.renders}) ` +
          `maxMove=${m.stats.maxMoveMs.toFixed(1)}ms total=${(m.totalMs / 1000).toFixed(1)}s`);
    } catch (err) {
      failures.push(`match ${spec.label} crashed — ${err && err.message ? err.message : err}`);
      log(`FAIL  match crashed — ${err && err.stack ? err.stack : err}`);
    }
  }

  for (const m of matches) {
    const legalTerminal = ['den', 'elimination', 'immobilization', 'repetition', 'no-capture'];
    check(`match “${m.label}” ends in a referee result`,
      m.status === 'won' || m.status === 'drawn', `status=${m.status}`);
    check(`match “${m.label}” has no forfeit`, m.status !== 'forfeited', `reason=${m.reason}`);
    check(`match “${m.label}” ends for an official reason`,
      legalTerminal.includes(m.reason), `reason=${JSON.stringify(m.reason)}`);
    check(`match “${m.label}” rendered every revision on both boards`,
      m.perSeat.red.renders === m.plies + 1 && m.perSeat.blue.renders === m.plies + 1,
      `plies=${m.plies} red=${m.perSeat.red.renders} blue=${m.perSeat.blue.renders}`);
    check(`match “${m.label}” produced no invalid frames`, m.frameFaults.length === 0,
      m.frameFaults.slice(0, 2).join(' | '));
    check(`match “${m.label}” had no illegal/out-of-range moves`, m.stats.invalid === 0);
    check(`match “${m.label}” stayed within the ${MAX_PLIES}-ply safety cap`, !m.stats.truncated);
    check(`match “${m.label}” kept every move under 5 s`, m.stats.maxMoveMs < 5000,
      `max ${m.stats.maxMoveMs.toFixed(1)}ms`);
  }
  // The two fixture-swapping matches must both reach a referee result; log a
  // comparative note (colors are not expected to produce identical winners).
  if (matches.length === 3) {
    log(`\nrelease-as-red result: ${matches[0].status} ${matches[0].reason} (${matches[0].plies} plies)`);
    log(`release-as-blue result: ${matches[1].status} ${matches[1].reason} (${matches[1].plies} plies)`);
    log(`self-play result:       ${matches[2].status} ${matches[2].reason} (${matches[2].plies} plies)`);
  }
} catch (err) {
  failures.push(`harness exception — ${err && err.stack ? err.stack : err}`);
  log(`HARNESS EXCEPTION\n${err && err.stack ? err.stack : err}`);
}

log(`\n${passes.length} checks passed, ${failures.length} failed`);
window.__conformance = { passes: passes.length, failures, matchesLogged: true };
window.__conformanceDone = true;
