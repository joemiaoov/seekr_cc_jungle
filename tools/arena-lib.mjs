// Shared library for the conformance host (tools/conformance.mjs):
//   * the complete `desktop-jungle-v2` rules engine in JS (mirror of
//     web/engine/src/rules.rs / game.rs),
//   * the 23 portable conformance vectors from jungle_prompt.md,
//   * snapshot <-> wire helpers, and
//   * (see conformance.mjs) the jco transpile + instantiate loader.
//
// The release component is the source of truth under test; this file is the
// independent acceptance referee. Any divergence between the two is a finding.

export const SQUARE_COUNT = 63;
export const RED_DEN = 59;
export const BLUE_DEN = 3;
export const RED_TRAPS = [52, 58, 60];
export const BLUE_TRAPS = [2, 4, 10];
export const WATER = new Set([22, 23, 25, 26, 29, 30, 32, 33, 36, 37, 39, 40]);

export const RANKS = { rat: 1, cat: 2, dog: 3, wolf: 4, leopard: 5, tiger: 6, lion: 7, elephant: 8 };
export const RED_OPENING = [48, 50, 54, 44, 46, 56, 62, 42];
export const BLUE_OPENING = [14, 12, 8, 18, 16, 6, 0, 20];
export const ANIMALS_ASC = ['rat', 'cat', 'dog', 'wolf', 'leopard', 'tiger', 'lion', 'elephant'];

export const colOf = (i) => i % 7;
export const rowOf = (i) => Math.floor(i / 7);
const inBounds = (x, y) => x >= 0 && x < 7 && y >= 0 && y < 9;
const sq = (x, y) => y * 7 + x;
export const isWater = (i) => WATER.has(i);

export function ownerOfTrap(i) {
  if (RED_TRAPS.includes(i)) return 'red';
  if (BLUE_TRAPS.includes(i)) return 'blue';
  return null;
}

export const ownDen = (side) => (side === 'red' ? RED_DEN : BLUE_DEN);
export const enemyDen = (side) => (side === 'red' ? BLUE_DEN : RED_DEN);
export const opponent = (side) => (side === 'red' ? 'blue' : 'red');

export function adjacent(i) {
  const x = colOf(i), y = rowOf(i);
  const out = [];
  for (const [dx, dy] of [[0, -1], [0, 1], [-1, 0], [1, 0]]) {
    const nx = x + dx, ny = y + dy;
    if (inBounds(nx, ny)) out.push(sq(nx, ny));
  }
  return out;
}

function squaresBetween(from, to) {
  const x0 = colOf(from), y0 = rowOf(from), x1 = colOf(to), y1 = rowOf(to);
  const dx = Math.sign(x1 - x0), dy = Math.sign(y1 - y0);
  const out = [];
  let x = x0 + dx, y = y0 + dy;
  while (x !== x1 || y !== y1) { out.push(sq(x, y)); x += dx; y += dy; }
  return out;
}

/** Jump landing squares for lions and tigers, mirroring board.rs. */
export function jumpLandings(idx, kind) {
  if (isWater(idx)) return [];
  const x = colOf(idx), y = rowOf(idx);
  const allowed = kind === 'lion' ? [2, 3] : [2];
  const out = [];
  for (const [dx, dy] of [[0, 1], [0, -1], [1, 0], [-1, 0]]) {
    let nx = x + dx, ny = y + dy, run = 0;
    for (;;) {
      if (!inBounds(nx, ny)) break;
      const s = sq(nx, ny);
      if (isWater(s)) {
        run += 1;
        if (run > 3) break;
        nx += dx; ny += dy;
        continue;
      }
      if (allowed.includes(run)) out.push(s);
      break;
    }
  }
  return out;
}

/** Effective rank: a piece on an enemy trap fights at rank 0. */
export function effectiveRank(piece, square) {
  const owner = ownerOfTrap(square);
  if (owner && owner !== piece.owner) return 0;
  return RANKS[piece.kind];
}

export function canCapture(attacker, from, defender, to) {
  const atkWater = isWater(from), defWater = isWater(to);
  if (atkWater !== defWater) return false;
  if (defWater) return attacker.kind === 'rat';
  const atkRank = effectiveRank(attacker, from);
  const defRank = effectiveRank(defender, to);
  if (defRank === 0) return true;
  if (atkRank === 0) return false;
  if (attacker.kind === 'rat' && defender.kind === 'elephant') return true;
  if (attacker.kind === 'elephant' && defender.kind === 'rat') return false;
  return atkRank >= defRank;
}

/** Legal moves for `side`, sorted by (src, dst), deduplicated. */
export function legalMoves(board, side) {
  const out = [];
  for (let idx = 0; idx < SQUARE_COUNT; idx++) {
    const piece = board[idx];
    if (!piece || piece.owner !== side) continue;
    const from = idx;
    const tryPush = (to) => {
      if (to === ownDen(side)) return;
      const target = board[to];
      if (target && target.owner === side) return;
      if (isWater(to) && piece.kind !== 'rat') return;
      if (target && !canCapture(piece, from, target, to)) return;
      out.push({ src: from, dst: to });
    };
    for (const next of adjacent(from)) tryPush(next);
    if (piece.kind === 'lion' || piece.kind === 'tiger') {
      for (const landing of jumpLandings(from, piece.kind)) {
        const blocked = squaresBetween(from, landing).some(
          (s) => board[s] && board[s].kind === 'rat');
        if (!blocked) tryPush(landing);
      }
    }
  }
  out.sort((a, b) => a.src - b.src || a.dst - b.dst);
  const seen = new Set();
  return out.filter((m) => {
    const k = m.src * 64 + m.dst;
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}

/** Position key: 63 cells of piece codes (0 empty, 1..8 red, 9..16 blue) + side to move. */
export function positionKey(board, sideToMove) {
  const key = new Array(64);
  for (let i = 0; i < SQUARE_COUNT; i++) {
    const p = board[i];
    key[i] = p ? (p.owner === 'red' ? 0 : 8) + RANKS[p.kind] : 0;
  }
  key[63] = sideToMove === 'red' ? 0 : 1;
  return key.join(',');
}

export function initialBoard() {
  const board = new Array(SQUARE_COUNT).fill(null);
  RED_OPENING.forEach((s, i) => { board[s] = { owner: 'red', kind: ANIMALS_ASC[i] }; });
  BLUE_OPENING.forEach((s, i) => { board[s] = { owner: 'blue', kind: ANIMALS_ASC[i] }; });
  return board;
}

export const NO_CAPTURE_LIMIT = 100;
export const REPETITION_LIMIT = 3;

/** A full game state with repetition tracking, mirroring game.rs. */
export class Referee {
  constructor(firstSide = 'red') {
    this.board = initialBoard();
    this.firstSide = firstSide;
    this.toPlay = firstSide;
    this.rev = 0;
    this.noCapturePlies = 0;
    this.history = [];
    this.positionCounts = new Map([[positionKey(this.board, this.toPlay), 1]]);
    this.status = 'playing';
    this.winner = null;
    this.reason = '';
  }

  resetFrom(board, toPlay, firstSide) {
    this.board = board;
    this.firstSide = firstSide;
    this.toPlay = toPlay;
    this.rev = 0;
    this.noCapturePlies = 0;
    this.history = [];
    this.positionCounts = new Map([[positionKey(this.board, this.toPlay), 1]]);
    this.status = 'playing';
    this.winner = null;
    this.reason = '';
  }

  /** Reconstruct a referee from a wire snapshot (replays history like Game::from_snapshot). */
  static fromSnapshot(snap) {
    const ref = new Referee(snap.firstSide);
    ref.board = snap.board.map((p) => (p ? { owner: p.owner, kind: p.kind } : null));
    ref.toPlay = snap.toPlay;
    ref.rev = snap.rev;
    ref.noCapturePlies = snap.noCapturePlies;
    ref.history = snap.history.map((m) => ({ src: m.src, dst: m.dst }));
    ref.status = snap.status;
    ref.winner = snap.winner ?? null;
    ref.reason = snap.reason ?? '';
    // Rebuild repetition counts by replaying the recorded history from the opening.
    const replay = new Referee(snap.firstSide);
    let ok = true;
    for (const mv of snap.history) {
      if (!replay.commit(mv.src, mv.dst)) { ok = false; break; }
    }
    ref.positionCounts = ok ? replay.positionCounts : new Map([[positionKey(ref.board, ref.toPlay), 1]]);
    return ref;
  }

  snapshot() {
    return {
      rev: this.rev,
      board: this.board.map((p) => (p ? { owner: p.owner, kind: p.kind } : undefined)),
      firstSide: this.firstSide,
      toPlay: this.toPlay,
      history: this.history.map((m) => ({ src: m.src, dst: m.dst })),
      noCapturePlies: this.noCapturePlies,
      status: this.status,
      winner: this.winner === null ? undefined : this.winner,
      reason: this.reason,
    };
  }

  legal() {
    if (this.status !== 'playing') return [];
    return legalMoves(this.board, this.toPlay);
  }

  /** Apply a move (validated against the legal set). Returns the adjudication record. */
  commit(src, dst) {
    if (this.status !== 'playing') return null;
    const legal = legalMoves(this.board, this.toPlay);
    const move = legal.find((m) => m.src === src && m.dst === dst);
    if (!move) return null;

    const mover = this.toPlay;
    const capture = this.board[dst] !== null && this.board[dst] !== undefined;
    const denEntry = dst === enemyDen(mover);

    this.board[dst] = this.board[src];
    this.board[src] = null;
    this.rev += 1;
    this.history.push({ src, dst });
    this.noCapturePlies = capture ? 0 : this.noCapturePlies + 1;
    this.toPlay = opponent(mover);

    // Adjudication order: den, elimination, immobilization, repetition, no-capture.
    if (denEntry) {
      this.status = 'won'; this.winner = mover; this.reason = 'den';
    } else if (!this.board.some((p) => p && p.owner === this.toPlay)) {
      this.status = 'won'; this.winner = mover; this.reason = 'elimination';
    } else if (legalMoves(this.board, this.toPlay).length === 0) {
      this.status = 'won'; this.winner = mover; this.reason = 'immobilization';
    } else {
      const key = positionKey(this.board, this.toPlay);
      const count = (this.positionCounts.get(key) ?? 0) + 1;
      this.positionCounts.set(key, count);
      if (count >= REPETITION_LIMIT) {
        this.status = 'drawn'; this.winner = null; this.reason = 'repetition';
      } else if (this.noCapturePlies >= NO_CAPTURE_LIMIT) {
        this.status = 'drawn'; this.winner = null; this.reason = 'no-capture';
      }
    }
    return { status: this.status, winner: this.winner, reason: this.reason };
  }

  forfeit(loser, reason) {
    if (this.status !== 'playing') return;
    this.status = 'forfeited';
    this.winner = opponent(loser);
    this.reason = reason;
    this.rev += 1;
  }
}

// ── Portable conformance vectors (verbatim from jungle_prompt.md) ──────────
export const CONFORMANCE_CASES = [
  ['lion-short', { 21: 'red:lion', 0: 'blue:rat' }, [21, 24], true],
  ['lion-long', { 15: 'red:lion', 0: 'blue:rat' }, [15, 43], true],
  ['tiger-short', { 21: 'red:tiger', 0: 'blue:rat' }, [21, 24], true],
  ['tiger-long', { 15: 'red:tiger', 0: 'blue:rat' }, [15, 43], false],
  ['jump-own-rat', { 15: 'red:lion', 29: 'red:rat', 0: 'blue:cat' }, [15, 43], false],
  ['jump-enemy-rat', { 21: 'red:tiger', 23: 'blue:rat' }, [21, 24], false],
  ['jump-capture', { 21: 'red:tiger', 24: 'blue:dog' }, [21, 24], true],
  ['jump-stronger', { 21: 'red:tiger', 24: 'blue:elephant' }, [21, 24], false],
  ['rat-swims', { 21: 'red:rat', 0: 'blue:cat' }, [21, 22], true],
  ['cat-cannot-swim', { 21: 'red:cat', 0: 'blue:rat' }, [21, 22], false],
  ['water-to-land', { 22: 'red:rat', 21: 'blue:elephant' }, [22, 21], false],
  ['land-to-water', { 21: 'red:rat', 22: 'blue:rat' }, [21, 22], false],
  ['water-capture', { 22: 'red:rat', 23: 'blue:rat' }, [22, 23], true],
  ['rat-elephant', { 42: 'red:rat', 43: 'blue:elephant' }, [42, 43], true],
  ['elephant-rat', { 42: 'red:elephant', 43: 'blue:rat' }, [42, 43], false],
  ['equal-rank', { 42: 'red:dog', 43: 'blue:dog' }, [42, 43], true],
  ['trapped-elephant', { 51: 'red:cat', 52: 'blue:elephant' }, [51, 52], true],
  ['trapped-rat', { 51: 'red:elephant', 52: 'blue:rat' }, [51, 52], true],
  ['trapped-attacker', { 10: 'red:tiger', 11: 'blue:cat' }, [10, 11], false],
  ['leave-trap-empty', { 10: 'red:tiger', 0: 'blue:cat' }, [10, 11], true],
  ['own-den', { 58: 'red:cat', 0: 'blue:rat' }, [58, 59], false],
  ['enemy-den', { 2: 'red:cat', 0: 'blue:rat' }, [2, 3], true],
  ['friendly-occupied', { 42: 'red:cat', 43: 'red:elephant', 0: 'blue:rat' }, [42, 43], false],
];

/** Parse { "21": "red:lion", ... } into a board array. */
export function boardFromMap(map) {
  const board = new Array(SQUARE_COUNT).fill(null);
  for (const [sqStr, spec] of Object.entries(map)) {
    const [owner, kind] = spec.split(':');
    board[Number(sqStr)] = { owner, kind };
  }
  return board;
}
