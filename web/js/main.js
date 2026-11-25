// Jungle (Dou Shou Qi) — main entry point.
// Owns the WASM engine (in a Web Worker when possible), the board renderer,
// the DOM side panel, sound, and persistence. No frameworks, no network.

import { Board } from './board.js';
import { play, setSoundEnabled, unlockAudio } from './audio.js';
import { loadSettings, saveSetting } from './storage.js';

const AI_MOVE_DELAY_MS = 400;

// ---------------------------------------------------------------- settings
const settings = loadSettings();
setSoundEnabled(settings.soundEnabled);

// ------------------------------------------------------------ DOM handles
const $ = (id) => document.getElementById(id);
const canvas = $('board');
const sideDisc = $('sideDisc');
const turnLabel = $('turnLabel');
const statusLine = $('statusLine');
const trayYou = $('trayYou');
const trayAi = $('trayAi');
const materialLine = $('materialLine');
const statusText = $('statusText');
const statusbar = $('statusbar');
const moveCount = $('moveCount');
const moveList = $('moveList');
const toggleSound = $('toggleSound');
const toggleFlip = $('toggleFlip');
const toggleAiVsAi = $('toggleAiVsAi');
const firstYou = $('firstYou');
const firstAi = $('firstAi');
const difficultyPills = Array.from(document.querySelectorAll('.difficulty-pill'));
const statusDot = statusbar.querySelector('.dot');
const loadingOverlay = $('loadingOverlay');
const loadingStatus = $('loadingStatus');

// ------------------------------------------------------------- game state
let engine = null;           // direct engine (fallback when worker unavailable)
let worker = null;           // Worker instance, or null when fallback is active
let state = null;            // latest state JSON object from the engine
let humanFirst = settings.humanFirst;
let aiVsAi = settings.aiVsAi;
let difficulty = settings.difficulty;
let flipped = settings.boardFlipped;
let thinking = false;        // AI move in flight
let aiTimer = 0;             // pending setTimeout id for AI scheduling

// ------------------------------------------------------- wasm/worker boot
async function loadWasmBytes() {
  // file:// pages cannot fetch() — fall back to the base64 payload embedded
  // by the standalone build when present.
  if (window.__JUNGLE_WASM_BASE64) {
    const bin = atob(window.__JUNGLE_WASM_BASE64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
    return bytes.buffer;
  }
  const response = await fetch(new URL('../pkg/jungle_engine_bg.wasm', import.meta.url));
  if (!response.ok) throw new Error(`Failed to load wasm (${response.status})`);
  return response.arrayBuffer();
}

function startMainThreadEngine(bytes) {
  return import('../pkg/jungle_engine.js').then(async (module) => {
    await module.default({ module_or_path: new Uint8Array(bytes) });
    return new module.JungleEngine(humanFirst);
  });
}

function startWorker(bytes) {
  return new Promise((resolve, reject) => {
    let settled = false;
    let w;
    try {
      w = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' });
    } catch (err) {
      reject(err);
      return;
    }
    const onMessage = (event) => {
      const msg = event.data || {};
      if (msg.type === 'ready') {
        settled = true;
        w.removeEventListener('message', onMessage);
        w.removeEventListener('error', onError);
        resolve(w);
      } else if (msg.type === 'error') {
        if (!settled) {
          settled = true;
          w.removeEventListener('message', onMessage);
          reject(new Error(msg.message || 'Worker failed to initialize'));
        }
      }
    };
    const onError = (event) => {
      if (settled) return;
      settled = true;
      reject(new Error(event.message || 'Worker failed to load'));
    };
    w.addEventListener('message', onMessage);
    w.addEventListener('error', onError);
    // Hand over a *copy* of the bytes; the main-thread fallback keeps its own.
    w.postMessage({ type: 'init', wasmBytes: bytes.slice(0), humanFirst }, [bytes.slice(0)]);
  });
}

// ------------------------------------------------------- engine plumbing
// Thin RPC layer. Whichever path is active (worker or direct), callers use
// the same promise API.
let reqSeq = 0;
const inflight = [];               // FIFO of in-flight reqIds
const inflightKinds = new Map();   // reqId -> message type

function sendWorker(msg) {
  const reqId = ++reqSeq;
  inflight.push(reqId);
  inflightKinds.set(reqId, msg.type);
  worker.postMessage({ ...msg, reqId });
}

function takePending(reqId) {
  if (typeof reqId !== 'number') return null;
  const idx = inflight.indexOf(reqId);
  if (idx === -1) return null; // stale: superseded by a newer request
  inflight.splice(idx, 1);
  const kind = inflightKinds.get(reqId);
  inflightKinds.delete(reqId);
  return kind || null;
}

// Drop every outstanding request (new game / undo invalidates them). Any
// late response then finds no matching reqId and is ignored.
function invalidatePending() {
  inflight.length = 0;
  inflightKinds.clear();
  pendingPreMove = null;
  thinking = false;
}

const rpc = {
  async newGame(first) {
    if (worker) {
      sendWorker({ type: 'newGame', humanFirst: first });
      return; // response arrives via handleWorkerMessage
    }
    engine.reset(first);
    applyEngineState(JSON.parse(engine.state()), { animate: false });
  },
  async applyMove(move) {
    if (worker) {
      sendWorker({ type: 'apply', move });
      return;
    }
    const raw = engine.makeMove(move.from.col, move.from.row, move.to.col, move.to.row);
    if (raw == null) {
      play('invalid');
      setStatus('That move is not legal.', 'over');
      return;
    }
    applyEngineState(JSON.parse(raw), { prev: state });
  },
  async aiMove(diff) {
    if (worker) {
      sendWorker({ type: 'aiMove', difficulty: diff });
      return;
    }
    const result = JSON.parse(engine.aiMove(diff));
    handleAiResult(result);
  },
  async undo() {
    if (worker) {
      sendWorker({ type: 'undo', mode: 'human' });
      return;
    }
    applyUndoResult(engine.undo('human'));
  },
};

// ────────────────────────────────────────────────────────────── rendering
const GLYPH = { r: '🐭', c: '🐱', d: '🐶', w: '🐺', p: '🐆', t: '🐯', l: '🦁', e: '🐘' };
const MATERIAL_VALUES = { r: 6, c: 20, d: 30, w: 40, p: 50, t: 60, l: 70, e: 90 };
const TYPE_ORDER = ['e', 'l', 't', 'p', 'w', 'd', 'c', 'r']; // elephant first, as in the old UI
const INITIAL_SETUP = [
  // top (rows 7–9)
  [1, 9, 'l', 'top'], [7, 9, 't', 'top'], [2, 8, 'd', 'top'], [6, 8, 'c', 'top'],
  [1, 7, 'r', 'top'], [3, 7, 'p', 'top'], [5, 7, 'w', 'top'], [7, 7, 'e', 'top'],
  // bottom (rows 1–3)
  [1, 3, 'e', 'bottom'], [3, 3, 'w', 'bottom'], [5, 3, 'p', 'bottom'], [7, 3, 'r', 'bottom'],
  [2, 2, 'c', 'bottom'], [6, 2, 'd', 'bottom'], [1, 1, 't', 'bottom'], [7, 1, 'l', 'bottom'],
];

const board = new Board(canvas, {
  onSelect: handleSquareSelected,
  onMove: handleHumanMove,
  onClearSelection: () => { /* selection already cleared in board */ },
});
board.setFlipped(flipped);

function setStatus(text, mode) {
  statusText.textContent = text;
  statusbar.classList.toggle('busy', mode === 'busy');
  statusbar.classList.toggle('over', mode === 'over');
  void statusDot;
}

function setTurnUI() {
  if (!state) return;
  const side = state.currentSide; // 'top' | 'bottom'
  const humanTurn = !state.isGameOver && !aiVsAi && side === 'bottom';
  sideDisc.classList.toggle('top', side === 'top');

  if (state.isGameOver) {
    turnLabel.textContent = 'Game over';
    statusLine.textContent = 'See the result';
  } else if (aiVsAi) {
    turnLabel.textContent = side === 'top' ? 'Top AI to move' : 'Bottom AI to move';
    statusLine.textContent = 'Watching AI vs AI';
  } else if (humanTurn) {
    turnLabel.textContent = 'Your turn';
    statusLine.textContent = 'Select a piece to move';
  } else {
    turnLabel.textContent = 'AI is thinking';
    statusLine.textContent = 'Calculating the best move…';
  }
}

function trays() {
  const initial = { top: {}, bottom: {} };
  for (const [, , type, player] of INITIAL_SETUP) {
    initial[player][type] = (initial[player][type] || 0) + 1;
  }
  const now = { top: {}, bottom: {} };
  for (const p of state.pieces) now[p.player][p.type] = (now[p.player][p.type] || 0) + 1;

  const missing = (from, to, side) => {
    const out = {};
    for (const type of Object.keys(from)) {
      const gone = from[type] - (to[type] || 0);
      if (gone > 0) out[type] = gone;
    }
    return out;
  };
  return {
    byBottom: missing(initial.top, now.top),       // top pieces the bottom side captured
    byTop: missing(initial.bottom, now.bottom),    // bottom pieces the top side captured
  };
}

function renderTray(el, captured) {
  const parts = [];
  for (const type of TYPE_ORDER) {
    const n = captured[type] || 0;
    if (n > 0) parts.push(n > 1 ? `${GLYPH[type]}×${n}` : GLYPH[type]);
  }
  el.innerHTML = parts.length ? parts.join(' ') : '<span class="none">—</span>';
}

function materialScore(byBottom, byTop) {
  const sum = (m) => Object.entries(m).reduce((acc, [t, n]) => acc + (MATERIAL_VALUES[t] || 0) * n, 0);
  return sum(byBottom) - sum(byTop); // bottom's perspective
}

function refreshCaptures() {
  const { byBottom, byTop } = trays();
  renderTray(trayYou, byBottom);
  renderTray(trayAi, byTop);
  const score = materialScore(byBottom, byTop);
  if (score > 0) {
    materialLine.textContent = `Material: you +${score}`;
    materialLine.className = 'material-line ahead';
  } else if (score < 0) {
    materialLine.textContent = `Material: AI +${-score}`;
    materialLine.className = 'material-line behind';
  } else {
    materialLine.textContent = 'Material: level';
    materialLine.className = 'material-line';
  }
}

function replayHistory() {
  // Reconstruct piece movements by replaying the opening setup, so the move
  // list can show which piece moved and whether the move was a capture.
  const grid = new Map();
  for (const [col, row, type, player] of INITIAL_SETUP) {
    grid.set(`${col},${row}`, { type, player });
  }
  const rows = [];
  const history = state.history || [];
  for (let i = 0; i < history.length; i += 1) {
    const m = history[i];
    const key = `${m.from.col},${m.from.row}`;
    const piece = grid.get(key);
    const glyph = piece ? (GLYPH[piece.type] || '●') : '●';
    const sep = m.isCapture ? '×' : '→';
    rows.push({ n: i + 1, glyph, from: m.from, to: m.to, sep, isCapture: !!m.isCapture, isJump: !!m.isJump });
    grid.delete(key);
    grid.set(`${m.to.col},${m.to.row}`, piece || { type: '?', player: '?' });
  }
  return rows;
}

function refreshMoveList() {
  const rows = replayHistory();
  if (!rows.length) {
    moveList.innerHTML = '<li class="move-empty">No moves yet.</li>';
    return;
  }
  const frag = document.createDocumentFragment();
  for (const r of rows) {
    const li = document.createElement('li');
    const ply = document.createElement('span');
    ply.className = 'ply';
    ply.textContent = `${r.n}.`;
    li.appendChild(ply);
    const body = document.createElement('span');
    body.textContent = `${r.glyph} (${r.from.col},${r.from.row}) `;
    const sep = document.createElement('span');
    sep.className = r.isCapture ? 'cap' : (r.isJump ? 'jump' : '');
    sep.textContent = r.sep;
    body.appendChild(sep);
    body.appendChild(document.createTextNode(` (${r.to.col},${r.to.row})`));
    li.appendChild(body);
    frag.appendChild(li);
  }
  moveList.innerHTML = '';
  moveList.appendChild(frag);
  moveList.scrollTop = moveList.scrollHeight;
}

// ───────────────────────────────────────────── state application / render
function applyMoveToUI(prevState, nextState, move) {
  const captured = move && move.isCapture;
  // Board: animate from → to using the post-move piece layout.
  board.setLastMove(move ? { from: move.from, to: move.to } : null);
  const capturedPiece = captured
    ? (prevState && prevState.pieces.find((p) => p.col === move.to.col && p.row === move.to.row)) || null
    : null;
  board.animateMove(move.from.col, move.from.row, move.to.col, move.to.row, nextState.pieces, capturedPiece);
  // Legal moves are shown only while a piece is selected; never leave a full
  // move list on the board after a move.
  board.setLegalMoves([]);
}

function handleGameOver() {
  const winner = state.winner; // 'top' | 'bottom' | null
  if (winner === null) play('draw'); else play('win');

  let title;
  let sub;
  if (aiVsAi) {
    title = winner === 'top' ? 'Top AI wins' : winner === 'bottom' ? 'Bottom AI wins' : 'Draw';
  } else if (winner === 'bottom') {
    title = 'You win!';
  } else if (winner === 'top') {
    title = 'AI wins';
  } else {
    title = 'Draw';
  }
  if (winner === null) {
    const reason = state.drawReason === 'ply_limit' ? 'the move limit was reached' : 'threefold repetition';
    sub = `The game ended in a draw — ${reason}.`;
  } else if (aiVsAi) {
    sub = `The ${winner} AI takes the game.`;
  } else if (winner === 'bottom') {
    sub = 'Congratulations! You defeated the AI!';
  } else {
    sub = 'The AI has won this game. Try again!';
  }
  $('gameOverTitle').textContent = title;
  $('gameOverSub').textContent = sub;
  openModal($('gameOverModal'));
  setStatus(`Game Over - ${title.replace(/!$/, '')}`, 'over');
  board.setLegalMoves([]);
}

// ──────────────────────────────────────────────────────── AI scheduling
function isAiTurn() {
  if (!state || state.isGameOver) return false;
  if (aiVsAi) return true;
  return state.currentSide !== 'bottom';
}

function maybeScheduleAi() {
  if (!isAiTurn() || thinking) return;
  if (aiTimer) clearTimeout(aiTimer);
  aiTimer = setTimeout(() => {
    aiTimer = 0;
    void requestAiMove();
  }, AI_MOVE_DELAY_MS);
}

async function requestAiMove() {
  if (thinking || !isAiTurn()) return;
  thinking = true;
  setTurnUI();
  try {
    await rpc.aiMove(difficulty);
    // response handled by handleAiResult / handleWorkerMessage
  } catch (err) {
    thinking = false;
    setStatus(`AI error: ${err.message || err}`, 'over');
  }
}

function handleAiResult(result) {
  thinking = false;
  applyEngineState(result.state, { prev: state });
}

// Shared post-state-change UI refresh (captures, move list, move counter, turn UI)
function finishAfterStateChange() {
  if (!state) return;
  refreshCaptures();
  refreshMoveList();
  moveCount.textContent = `Move ${state.history.length}`;
  setTurnUI();
  if (state.isGameOver) {
    handleGameOver();
    return;
  }
  maybeScheduleAi();
  if (isAiTurn()) {
    setStatus(aiVsAi ? `AI vs AI — ${state.currentSide === 'top' ? 'Top' : 'Bottom'} to move.` : 'AI is thinking...', 'busy');
  } else {
    play('turn');
    setStatus('Your turn - select a piece to move', null);
  }
}

// ─────────────────────────────────────────── input: board interaction
function handleSquareSelected(col, row) {
  if (!state || state.isGameOver) return;
  if (isAiTurn() || thinking) {
    setStatus(aiVsAi ? 'AI vs AI is playing...' : "Wait for AI's turn...", 'busy');
    return;
  }
  const piece = state.pieces.find((p) => p.col === col && p.row === row);
  if (!piece) {
    board.clearSelection();
    return;
  }
  if (piece.player !== 'bottom') {
    setStatus('Select your own pieces (bottom player)', null);
    play('invalid');
    return;
  }
  board.setSelected(col, row);
  const moves = state.legalMoves.filter((m) => m.from.col === col && m.from.row === row);
  board.setLegalMoves(moves);
  play('select');
  setStatus(moves.length
    ? `Selected (${col}, ${row}). Click a gold dot to move.`
    : 'No legal moves for this piece.', null);
}

// Single path for applying a fresh engine state to the UI. Used by the worker
// message handler, the direct (non-worker) engine path, and new games.
// When `prev` is provided and exactly one new history entry appeared, the move
// is animated; otherwise the board is re-rendered from scratch.
function applyEngineState(nextState, opts = {}) {
  const prev = opts.prev || null;
  const prevLen = prev && Array.isArray(prev.history) ? prev.history.length : 0;
  const nextHist = Array.isArray(nextState.history) ? nextState.history : [];
  state = nextState;
  board.clearSelection();
  const annotated = nextHist.length > prevLen ? nextHist[nextHist.length - 1] : null;
  if (opts.animate !== false && prev && annotated) {
    const move = {
      from: annotated.from,
      to: annotated.to,
      isCapture: !!annotated.isCapture,
      isJump: !!annotated.isJump,
    };
    applyMoveToUI(prev, state, move);
    play(move.isCapture ? 'capture' : 'move');
  } else {
    board.setPieces(state.pieces);
    const last = nextHist.length ? nextHist[nextHist.length - 1] : null;
    board.setLastMove(last ? { from: last.from, to: last.to } : null);
    board.setLegalMoves([]);
  }
  finishAfterStateChange();
  // Signal that the app has rendered its first engine state (used by smoke tests).
  if (!document.body.dataset.ready) {
    document.body.dataset.ready = '1';
    finishLoading();
  }
}

function handleWorkerMessage(event) {
  const msg = event.data || {};
  const kind = takePending(msg.reqId);
  // No reqId match -> the request was superseded by a newer one (e.g. a new
  // game started while the AI was thinking). Drop the stale reply silently.
  if (kind === null) return;
  if (msg.type === 'state') {
    const prev = kind === 'apply' ? (pendingPreMove || state) : null;
    pendingPreMove = null;
    applyEngineState(msg.state, { prev });
    return;
  }
  if (msg.type === 'moved') {
    thinking = false;
    applyEngineState(msg.state, { prev: state });
    return;
  }
  if (msg.type === 'undo') {
    applyUndoResult(msg.undone ? msg.state : null);
    return;
  }
  if (msg.type === 'error') {
    thinking = false;
    pendingPreMove = null;
    setTurnUI();
    setStatus(msg.message || 'Engine error', 'over');
  }
}

// Shared undo path for worker and direct engine. `raw` is a state JSON
// string, an already-parsed object, or null when there is nothing to undo.
function applyUndoResult(raw) {
  thinking = false;
  pendingPreMove = null;
  if (!raw) {
    setStatus('Nothing to undo yet.', null);
    return;
  }
  const restored = typeof raw === 'string' ? JSON.parse(raw) : raw;
  if (aiVsAi) {
    aiVsAi = false;
    saveSetting('aiVsAi', false);
    syncSettingsUI();
  }
  applyEngineState(restored, { prev: null });
  setStatus('Undone. Your move.', null);
}

async function handleHumanMove(fromCol, fromRow, toCol, toRow) {
  if (!state || state.isGameOver || isAiTurn() || thinking) return;
  const move = { from: { col: fromCol, row: fromRow }, to: { col: toCol, row: toRow } };
  const prev = state;
  if (worker) {
    pendingPreMove = prev;
    sendWorker({ type: 'apply', move });
    return;
  }
  const raw = engine.makeMove(fromCol, fromRow, toCol, toRow);
  if (raw == null) {
    play('invalid');
    setStatus('Invalid move!', null);
    return;
  }
  applyEngineState(JSON.parse(raw), { prev });
}

let pendingPreMove = null;

// Undo: restore the last full round (human + AI reply). In AI-vs-AI mode
// this also drops back to human-vs-AI so the human can take over.
function undoFromUi() {
  if (thinking) return; // an AI reply is in flight; it will be invalidated
  void rpc.undo();
}

// ──────────────────────────────────────────────────────────────── modal
function openModal(el) {
  el.classList.add('open');
  el.setAttribute('aria-hidden', 'false');
}
function closeModal(el) {
  el.classList.remove('open');
  el.setAttribute('aria-hidden', 'true');
}
for (const overlay of document.querySelectorAll('.modal-overlay')) {
  overlay.addEventListener('pointerdown', (event) => {
    if (event.target === overlay) closeModal(overlay);
  });
}
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') {
    document.querySelectorAll('.modal-overlay.open').forEach(closeModal);
  }
});
$('btnRules').addEventListener('click', () => openModal($('rulesModal')));
$('btnAbout').addEventListener('click', () => openModal($('aboutModal')));
$('btnArena').addEventListener('click', () => openModal($('arenaModal')));
$('btnArenaFromAbout').addEventListener('click', () => {
  closeModal($('aboutModal'));
  openModal($('arenaModal'));
});
$('closeRules').addEventListener('click', () => closeModal($('rulesModal')));
$('closeAbout').addEventListener('click', () => closeModal($('aboutModal')));
$('closeArena').addEventListener('click', () => closeModal($('arenaModal')));
$('gameOverClose').addEventListener('click', () => closeModal($('gameOverModal')));
$('gameOverNewGame').addEventListener('click', () => {
  closeModal($('gameOverModal'));
  startNewGame();
});

// ───────────────────────────────────────────────── Arena .wasm download
// The standalone build embeds the exact release Arena component (base64) plus
// its filename, size and SHA-256, injected by tools/build.mjs. On the plain
// web/ tree (no injection) the button explains that the file ships with the
// release instead of failing silently.
const ARENA_FILE_NAME = window.__JUNGLE_ARENA_FILENAME || 'seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm';
const ARENA_SHA256 = window.__JUNGLE_ARENA_SHA256 || '';
const ARENA_SIZE = Number(window.__JUNGLE_ARENA_SIZE || 0);
const ARENA_BASE64 = window.__JUNGLE_ARENA_WASM_BASE64 || '';

function formatBytes(n) {
  if (!Number.isFinite(n) || n <= 0) return 'size unavailable';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MiB (${n.toLocaleString('en-US')} bytes)`;
}

function renderArenaMeta() {
  const nameEl = $('arenaFileName');
  const sizeEl = $('arenaFileSize');
  const hashEl = $('arenaSha256');
  if (nameEl) nameEl.textContent = ARENA_FILE_NAME;
  if (sizeEl) sizeEl.textContent = formatBytes(ARENA_SIZE);
  if (hashEl) hashEl.textContent = ARENA_SHA256 || 'SHA-256 shown inside the release build';
}
renderArenaMeta();

function base64ToBytes(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) out[i] = bin.charCodeAt(i);
  return out;
}

function downloadArenaWasm() {
  if (!ARENA_BASE64) {
    setStatus('The release build embeds the Arena .wasm; run tools/build.mjs to produce it.', 'over');
    return;
  }
  const bytes = base64ToBytes(ARENA_BASE64);
  const blob = new Blob([bytes], { type: 'application/wasm' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = ARENA_FILE_NAME;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
  setStatus(`Downloading ${ARENA_FILE_NAME} (${formatBytes(bytes.length)})`, null);
}
$('btnArenaDownload').addEventListener('click', downloadArenaWasm);

// ──────────────────────────────────────────────────────── new game / boot
function syncSettingsUI() {
  toggleSound.setAttribute('aria-pressed', String(settings.soundEnabled));
  toggleFlip.setAttribute('aria-pressed', String(flipped));
  toggleAiVsAi.setAttribute('aria-pressed', String(aiVsAi));
  firstYou.setAttribute('aria-pressed', String(humanFirst));
  firstAi.setAttribute('aria-pressed', String(!humanFirst));
  for (const pill of difficultyPills) {
    pill.setAttribute('aria-pressed', String(pill.dataset.difficulty === difficulty));
  }
}

function cancelPendingAi() {
  if (aiTimer) {
    clearTimeout(aiTimer);
    aiTimer = 0;
  }
  invalidatePending();
}

async function startNewGame() {
  cancelPendingAi(); // clears timers + in-flight worker request tracking
  board.setLastMove(null);
  board.clearSelection();
  try {
    await rpc.newGame(humanFirst);
  } catch (err) {
    setStatus(`Failed to start a new game: ${err && err.message ? err.message : err}`, 'over');
  }
}

function setDifficulty(next) {
  if (!['easy', 'medium', 'hard'].includes(next) || next === difficulty) return;
  difficulty = next;
  saveSetting('difficulty', difficulty);
  syncSettingsUI();
}

function setHumanFirst(next) {
  if (humanFirst === next) return;
  humanFirst = next;
  saveSetting('humanFirst', humanFirst);
  syncSettingsUI();
  startNewGame();
}

function setFlipped(next) {
  flipped = !!next;
  saveSetting('boardFlipped', flipped);
  board.setFlipped(flipped);
  syncSettingsUI();
}

function setAiVsAi(next) {
  aiVsAi = !!next;
  saveSetting('aiVsAi', aiVsAi);
  syncSettingsUI();
  cancelPendingAi();
  board.clearSelection();
  setTurnUI();
  finishAfterStateChange();
}

function isTypingTarget(el) {
  if (!el) return false;
  const tag = el.tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el.isContentEditable;
}

// ── toolbar + controls wiring
$('btnNewGame').addEventListener('click', () => startNewGame());
$('btnNewGame2').addEventListener('click', () => startNewGame());
$('btnUndo').addEventListener('click', () => undoFromUi());
$('btnUndo2').addEventListener('click', () => undoFromUi());
$('btnFlip').addEventListener('click', () => setFlipped(!flipped));

for (const pill of difficultyPills) {
  pill.addEventListener('click', () => setDifficulty(pill.dataset.difficulty));
}
firstYou.addEventListener('click', () => setHumanFirst(true));
firstAi.addEventListener('click', () => setHumanFirst(false));

toggleSound.addEventListener('click', () => {
  settings.soundEnabled = !settings.soundEnabled;
  setSoundEnabled(settings.soundEnabled);
  saveSetting('soundEnabled', settings.soundEnabled);
  syncSettingsUI();
  if (settings.soundEnabled) play('select');
});
toggleFlip.addEventListener('click', () => setFlipped(!flipped));
toggleAiVsAi.addEventListener('click', () => setAiVsAi(!aiVsAi));

document.addEventListener('keydown', (event) => {
  if (isTypingTarget(event.target)) return;
  const mod = event.ctrlKey || event.metaKey;
  if (!mod) return;
  const key = event.key.toLowerCase();
  if (key === 'n') {
    event.preventDefault();
    startNewGame();
  } else if (key === 'f') {
    event.preventDefault();
    setFlipped(!flipped);
  } else if (key === 'z') {
    event.preventDefault();
    undoFromUi();
  }
});

// Unlock the AudioContext on the first user gesture (browser autoplay policy).
document.addEventListener('pointerdown', () => unlockAudio(), { once: true });

// Small read-only debug/test hook (used by the headless smoke test).
window.__jungleDebug = {
  getState: () => state,
  cellCenter: (col, row) => {
    const r = canvas.getBoundingClientRect();
    const p = board.posToPixel(col, row);
    return { x: r.left + p.x, y: r.top + p.y };
  },
};

// ── boot
function setLoading(text) {
  if (loadingStatus) loadingStatus.textContent = text;
}
function finishLoading() {
  if (!loadingOverlay) return;
  loadingOverlay.classList.add('done');
  const node = loadingOverlay;
  setTimeout(() => { if (node.parentNode) node.parentNode.removeChild(node); }, 600);
}

(async function boot() {
  setStatus('Loading engine…', 'busy');
  setLoading('Loading engine…');
  let bytes;
  try {
    bytes = await loadWasmBytes();
  } catch (err) {
    setStatus(`Failed to load the chess engine: ${err && err.message ? err.message : err}`, 'over');
    setLoading('Failed to load the engine.');
    return;
  }
  setLoading('Starting engine…');
  try {
    worker = await startWorker(bytes);
    worker.addEventListener('message', handleWorkerMessage);
    worker.addEventListener('error', (event) => {
      console.error('Worker error:', event);
      setStatus('Engine worker error. See console for details.', 'over');
    });
  } catch (err) {
    console.warn('Web Worker unavailable, falling back to main-thread engine:', err);
    worker = null;
    try {
      engine = await startMainThreadEngine(bytes);
    } catch (fallbackErr) {
      setStatus(`Failed to start the chess engine: ${fallbackErr && fallbackErr.message ? fallbackErr.message : fallbackErr}`, 'over');
      setLoading('Failed to start the engine.');
      return;
    }
  }
  setLoading('Starting a new game…');
  syncSettingsUI();
  await startNewGame();
})();
