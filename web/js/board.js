// Canvas renderer for the Jungle (Dou Shou Qi) board.
// Port of src/ui/board_widget.py + src/ui/pieces.py — same "Lacquer & Jade"
// look, drawn with the Canvas 2D API. Terrain is cached on an offscreen
// canvas and only rebuilt on resize/flip.

const BOARD_COLS = 7;
const BOARD_ROWS = 9;
const MARGIN = 34;

const TOP_TRAPS = [[3, 9], [5, 9], [4, 8]];
const BOTTOM_TRAPS = [[3, 1], [5, 1], [4, 2]];
const TOP_DEN = [4, 9];
const BOTTOM_DEN = [4, 1];

const COLORS = {
  ink: '#0d1512',
  panelRaised: '#22332e',
  gold: '#d4af37',
  goldBright: '#f0d060',
  goldDim: '#8a7330',
  goldDeep: '#5e4f1e',
  landLight: '#3a5a4f',
  landLightDeep: '#314c43',
  landDark: '#314f45',
  landDarkDeep: '#29433a',
  denFill: '#5e1f14',
  denHi: '#8a2f1d',
  riverDeep: '#10333a',
  riverMid: '#1b4a52',
  trapFill: '#241a12',
  trapRing: '#c9a437',
  lastMove: '#e0a63c',
  select: '#ffd866',
  legalDot: '#e7c65a',
  legalDotEdge: '#7a6420',
  captureRing: '#e2574c',
  pieceText: '#f6efdd',
  topFace: '#8f2b1e',
  topFaceHi: '#b8483a',
  topRim: '#5d1a12',
  topGoldRim: '#d8c26a',
  bottomFace: '#1f6b46',
  bottomFaceHi: '#338a5d',
  bottomRim: '#123b26',
  bottomGoldRim: '#d4af37',
};

const EMOJI = { r: '🐭', c: '🐱', d: '🐶', w: '🐺', p: '🐆', t: '🐯', l: '🦁', e: '🐘' };
const NAME = { r: 'RAT', c: 'CAT', d: 'DOG', w: 'WOLF', p: 'LEOPARD', t: 'TIGER', l: 'LION', e: 'ELEPHANT' };
const RANK_NUMERAL = { r: '1', c: '2', d: '3', w: '4', p: '5', t: '6', l: '7', e: '8' };
const CJK_FONT = '"Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif';
const EMOJI_FONT = '"Segoe UI Emoji","Apple Color Emoji","Noto Color Emoji",sans-serif';
const ANIM_DURATION_MS = 200;

function outCubic(t) {
  return 1 - Math.pow(1 - t, 3);
}

function roundedRect(ctx, x, y, w, h, r) {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.arcTo(x + w, y, x + w, y + h, radius);
  ctx.arcTo(x + w, y + h, x, y + h, radius);
  ctx.arcTo(x, y + h, x, y, radius);
  ctx.arcTo(x, y, x + w, y, radius);
  ctx.closePath();
}

function darker(hex, factor) {
  const n = parseInt(hex.slice(1), 16);
  const r = Math.floor(((n >> 16) & 0xff) / factor);
  const g = Math.floor(((n >> 8) & 0xff) / factor);
  const b = Math.floor((n & 0xff) / factor);
  return `rgb(${r}, ${g}, ${b})`;
}
const terrain = (col, row) => {
  if (row >= 4 && row <= 6 && ((col >= 2 && col <= 3) || (col >= 5 && col <= 6))) return 'river';
  if ((col === 4 && (row === 9 || row === 1))) return 'den';
  if (
    (col === 3 && row === 9) || (col === 5 && row === 9) || (col === 4 && row === 8) ||
    (col === 3 && row === 1) || (col === 5 && row === 1) || (col === 4 && row === 2)
  ) return 'trap';
  return 'land';
};

export class Board {
  /**
   * @param {HTMLCanvasElement} canvas
   * @param {{ onSelect?: (col:number,row:number)=>void,
   *           onMove?:   (fromCol:number,fromRow:number,toCol:number,toRow:number)=>void,
   *           onClearSelection?: () => void }} callbacks
   */
  constructor(canvas, callbacks = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.callbacks = callbacks;

    this.pieces = new Map(); // "col,row" -> { type, player, rank }
    this.legalMoves = [];
    this.selected = null; // { col, row }
    this.hover = null;
    this.lastMove = null; // { fromCol, fromRow, toCol, toRow }
    this.flipped = false;

    this.anim = null; // { fromCol, fromRow, toCol, toRow, piece, captured, progress, start }
    this._rafId = 0;

    this._spriteCache = new Map();
    this._terrainCache = null;
    this._terrainKey = '';

    this._cssWidth = 0;
    this._cssHeight = 0;

    this._onPointerMove = (event) => this._handleHover(event);
    this._onPointerLeave = () => { this.hover = null; this.draw(); };
    this._onPointerDown = (event) => this._handlePointerDown(event);
    this._onContextMenu = (event) => { event.preventDefault(); this.clearSelection(); };

    canvas.addEventListener('pointermove', this._onPointerMove);
    canvas.addEventListener('pointerleave', this._onPointerLeave);
    canvas.addEventListener('pointerdown', this._onPointerDown);
    canvas.addEventListener('contextmenu', this._onContextMenu);

    const wrap = canvas.parentElement;
    if (typeof ResizeObserver !== 'undefined' && wrap) {
      this._resizeObserver = new ResizeObserver(() => this._resizeToFit());
      this._resizeObserver.observe(wrap);
    }
    this._resizeToFit();
  }

  destroy() {
    if (this._resizeObserver) this._resizeObserver.disconnect();
    if (this._rafId) cancelAnimationFrame(this._rafId);
    const c = this.canvas;
    c.removeEventListener('pointermove', this._onPointerMove);
    c.removeEventListener('pointerleave', this._onPointerLeave);
    c.removeEventListener('pointerdown', this._onPointerDown);
    c.removeEventListener('contextmenu', this._onContextMenu);
  }

  // ---------------------------------------------------------------- state
  setPieces(piecesArray) {
    this.pieces = new Map();
    for (const p of piecesArray) {
      this.pieces.set(`${p.col},${p.row}`, p);
    }
    this.draw();
  }

  setLegalMoves(moves) { this.legalMoves = moves || []; this.draw(); }

  setSelected(col, row) {
    this.selected = col === null || col === undefined ? null : { col, row };
    this.draw();
  }

  clearSelection() {
    this.selected = null;
    this.legalMoves = [];
    if (!this.anim) this.draw(); // don't blank a frame mid-animation
    if (this.callbacks.onClearSelection) this.callbacks.onClearSelection();
  }

  setLastMove(move) {
    this.lastMove = move
      ? { fromCol: move.from.col, fromRow: move.from.row, toCol: move.to.col, toRow: move.to.row }
      : null;
    this.draw();
  }

  setFlipped(flipped) {
    const next = !!flipped;
    if (next !== this.flipped) {
      this.flipped = next;
      this._terrainKey = '';
      this.draw();
    }
  }

  isAnimating() {
    return this.anim !== null;
  }

  /**
   * Update pieces to `piecesArray` and animate the moving piece.
   * `captured` is the captured piece object or null.
   */
  animateMove(fromCol, fromRow, toCol, toRow, piecesArray, captured) {
    const moving = piecesArray.find((p) => p.col === toCol && p.row === toRow) || null;
    this.setPieces(piecesArray);
    if (!moving) {
      this.draw();
      return;
    }
    this.anim = {
      fromCol, fromRow, toCol, toRow,
      piece: moving,
      captured: captured || null,
      capturedPos: captured ? { col: toCol, row: toRow } : null,
      start: performance.now(),
      progress: 0,
    };
    if (this._rafId) cancelAnimationFrame(this._rafId);
    const step = (now) => {
      if (!this.anim) return;
      const t = Math.min(1, (now - this.anim.start) / ANIM_DURATION_MS);
      this.anim.progress = outCubic(t);
      this.draw();
      if (t < 1) {
        this._rafId = requestAnimationFrame(step);
      } else {
        this.anim = null;
        this._rafId = 0;
        this.draw();
      }
    };
    this._rafId = requestAnimationFrame(step);
  }

  // ------------------------------------------------------------- geometry
  _resizeToFit() {
    const parent = this.canvas.parentElement;
    if (!parent) return;
    const rect = parent.getBoundingClientRect();
    const w = Math.max(120, Math.floor(rect.width));
    const h = Math.max(120, Math.floor(rect.height));
    const dpr = Math.max(1, Math.min(3, window.devicePixelRatio || 1));
    this._cssWidth = w;
    this._cssHeight = h;
    this.canvas.style.width = `${w}px`;
    this.canvas.style.height = `${h}px`;
    this.canvas.width = Math.round(w * dpr);
    this.canvas.height = Math.round(h * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this._terrainKey = '';
    this._spriteCache.clear();
    this.draw();
  }

  _geometry() {
    const availableW = Math.max(1, this._cssWidth - 2 * MARGIN);
    const availableH = Math.max(1, this._cssHeight - 2 * MARGIN);
    const cell = Math.min(availableW / BOARD_COLS, availableH / BOARD_ROWS);
    const boardX = MARGIN + (availableW - cell * BOARD_COLS) / 2;
    const boardY = MARGIN + (availableH - cell * BOARD_ROWS) / 2;
    return { boardX, boardY, cell };
  }

  _displayPos(col, row) {
    return this.flipped ? { col: BOARD_COLS + 1 - col, row: BOARD_ROWS + 1 - row }
                        : { col, row };
  }

  _boardPos(displayCol, displayRow) {
    return this.flipped ? { col: BOARD_COLS + 1 - displayCol, row: BOARD_ROWS + 1 - displayRow }
                        : { col: displayCol, row: displayRow };
  }

  posToPixel(col, row) {
    const { boardX, boardY, cell } = this._geometry();
    const d = this._displayPos(col, row);
    return { x: boardX + (d.col - 0.5) * cell, y: boardY + (BOARD_ROWS - d.row + 0.5) * cell };
  }

  pixelToPos(x, y) {
    const { boardX, boardY, cell } = this._geometry();
    let displayCol = Math.floor((x - boardX) / cell) + 1;
    let displayRow = BOARD_ROWS - Math.floor((y - boardY) / cell);
    displayCol = Math.max(1, Math.min(BOARD_COLS, displayCol));
    displayRow = Math.max(1, Math.min(BOARD_ROWS, displayRow));
    return this._boardPos(displayCol, displayRow);
  }

  _cellRect(col, row) {
    const { boardX, boardY, cell } = this._geometry();
    const d = this._displayPos(col, row);
    return {
      x: boardX + (d.col - 1) * cell,
      y: boardY + (BOARD_ROWS - d.row) * cell,
      size: cell,
    };
  }
  cellAtClientPoint(event) {
    const rect = this.canvas.getBoundingClientRect();
    return this.pixelToPos(event.clientX - rect.left, event.clientY - rect.top);
  }

  // ------------------------------------------------------------ rendering
  draw() {
    const ctx = this.ctx;
    if (!ctx || this._cssWidth <= 0) return;

    const w = this._cssWidth;
    const h = this._cssHeight;

    // Background: dark radial wash.
    const bg = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.75);
    bg.addColorStop(0, COLORS.panelRaised);
    bg.addColorStop(1, COLORS.ink);
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    const terrain = this._terrainCanvas();
    ctx.drawImage(terrain, 0, 0, w, h);

    this._drawHighlights(ctx);
    this._drawPieces(ctx);
    this._drawCoordinates(ctx);
  }

  _terrainCanvas() {
    const key = `${this._cssWidth}x${this._cssHeight}:${this.flipped ? 'f' : 'n'}`;
    if (this._terrainCache && this._terrainKey === key) return this._terrainCache;

    const canvas = document.createElement('canvas');
    const dpr = Math.max(1, Math.min(3, window.devicePixelRatio || 1));
    canvas.width = Math.round(this._cssWidth * dpr);
    canvas.height = Math.round(this._cssHeight * dpr);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const { boardX, boardY, cell } = this._geometry();
    const gridW = cell * BOARD_COLS;
    const gridH = cell * BOARD_ROWS;

    this._drawCarvedFrame(ctx, boardX, boardY, gridW, gridH, cell);

    for (let row = 1; row <= BOARD_ROWS; row += 1) {
      for (let col = 1; col <= BOARD_COLS; col += 1) {
        this._paintCell(ctx, col, row);
      }
    }
    this._paintRiver(ctx, cell);
    for (const [col, row] of TOP_TRAPS) this._paintTrap(ctx, col, row);
    for (const [col, row] of BOTTOM_TRAPS) this._paintTrap(ctx, col, row);
    this._paintDen(ctx, TOP_DEN[0], TOP_DEN[1]);
    this._paintDen(ctx, BOTTOM_DEN[0], BOTTOM_DEN[1]);

    // Gold grid border.
    ctx.strokeStyle = COLORS.gold;
    ctx.lineWidth = Math.max(1.5, cell * 0.018);
    ctx.strokeRect(boardX, boardY, gridW, gridH);

    this._terrainCache = canvas;
    this._terrainKey = key;
    return canvas;
  }

  _drawCarvedFrame(ctx, boardX, boardY, gridW, gridH, cell) {
    const pad = Math.max(10, cell * 0.16);
    const outer = { x: boardX - pad, y: boardY - pad, w: gridW + 2 * pad, h: gridH + 2 * pad };
    const corner = pad * 0.55;

    // Drop shadow.
    ctx.save();
    ctx.fillStyle = 'rgba(0, 0, 0, 0.47)';
    roundedRect(ctx, outer.x, outer.y + Math.max(2, pad * 0.18), outer.w, outer.h, corner);
    ctx.fill();
    ctx.restore();

    // Frame body.
    const frameGrad = ctx.createLinearGradient(0, outer.y, 0, outer.y + outer.h);
    frameGrad.addColorStop(0, '#2a2016');
    frameGrad.addColorStop(0.12, '#3d2f21');
    frameGrad.addColorStop(0.5, '#241a12');
    frameGrad.addColorStop(0.88, '#33271c');
    frameGrad.addColorStop(1, '#1a130d');
    ctx.fillStyle = frameGrad;
    roundedRect(ctx, outer.x, outer.y, outer.w, outer.h, corner);
    ctx.fill();

    // Inset dim stroke.
    const inset = pad * 0.34;
    ctx.strokeStyle = COLORS.goldDim;
    ctx.lineWidth = Math.max(1.0, pad * 0.10);
    roundedRect(ctx, outer.x + inset, outer.y + inset, outer.w - 2 * inset, outer.h - 2 * inset, pad * 0.3);
    ctx.stroke();

    // Brighter highlight just outside it.
    const hInset = inset * 0.45;
    ctx.strokeStyle = COLORS.gold;
    ctx.lineWidth = Math.max(1.2, pad * 0.06);
    roundedRect(ctx, outer.x + hInset, outer.y + hInset, outer.w - 2 * hInset, outer.h - 2 * hInset, pad * 0.4);
    ctx.stroke();

    // Corner diamonds.
    const r = pad * 0.34;
    const corners = [
      [outer.x, outer.y],
      [outer.x + outer.w, outer.y],
      [outer.x, outer.y + outer.h],
      [outer.x + outer.w, outer.y + outer.h],
    ];
    for (const [cx, cy] of corners) {
      const dgrad = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
      dgrad.addColorStop(0, COLORS.goldBright);
      dgrad.addColorStop(0.7, COLORS.gold);
      dgrad.addColorStop(1, COLORS.goldDeep);
      ctx.fillStyle = dgrad;
      ctx.beginPath();
      ctx.moveTo(cx, cy - r);
      ctx.lineTo(cx + r, cy);
      ctx.lineTo(cx, cy + r);
      ctx.lineTo(cx - r, cy);
      ctx.closePath();
      ctx.fill();
      ctx.strokeStyle = '#2a2110';
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillStyle = COLORS.goldDeep;
      ctx.beginPath();
      ctx.arc(cx, cy, r * 0.28, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  _paintCell(ctx, col, row) {
    const kind = terrain(col, row);
    const { x, y, size } = this._cellRect(col, row);
    if (kind === 'river') return; // painted as one piece later
    if (kind === 'den') {
      const grad = ctx.createLinearGradient(x, y, x + size, y + size);
      grad.addColorStop(0, '#2c3a33');
      grad.addColorStop(1, '#22302a');
      ctx.fillStyle = grad;
      ctx.fillRect(x, y, size, size);
      return;
    }
    const light = (col + row) % 2 === 0;
    const top = light ? COLORS.landLight : COLORS.landDark;
    const grad = ctx.createLinearGradient(x, y, x, y + size);
    grad.addColorStop(0, top);
    grad.addColorStop(1, darker(top, 1.18));
    ctx.fillStyle = grad;
    ctx.fillRect(x, y, size, size);
    if (kind === 'trap') {
      ctx.fillStyle = 'rgba(0, 0, 0, 0.176)';
      ctx.fillRect(x + size * 0.06, y + size * 0.06, size * 0.88, size * 0.88);
    }
  }

  _paintRiver(ctx, cell) {
    // River cells: two 2x3 ponds — columns 2..3 and 5..6, rows 4..6.
    // Column 4 is land, so paint the ponds separately.
    const pondCols = [[2, 3], [5, 6]];
    for (const cols of pondCols) {
      const cells = [];
      for (const c of cols) for (const r of [4, 5, 6]) cells.push(this._cellRect(c, r));
      const x0 = Math.min(...cells.map((r) => r.x));
      const x1 = Math.max(...cells.map((r) => r.x + r.size));
      const y0 = Math.min(...cells.map((r) => r.y));
      const y1 = Math.max(...cells.map((r) => r.y + r.size));
      const width = x1 - x0;
      const height = y1 - y0;

      const grad = ctx.createLinearGradient(0, y0, 0, y1);
      grad.addColorStop(0, COLORS.riverMid);
      grad.addColorStop(0.18, COLORS.riverDeep);
      grad.addColorStop(0.38, '#17373f');
      grad.addColorStop(0.5, COLORS.riverMid);
      grad.addColorStop(0.62, '#17373f');
      grad.addColorStop(0.82, COLORS.riverDeep);
      grad.addColorStop(1, COLORS.riverMid);
      ctx.fillStyle = grad;
      ctx.fillRect(x0, y0, width, height);

      // Shimmer waves, clipped to this pond.
      ctx.save();
      ctx.beginPath();
      ctx.rect(x0, y0, width, height);
      ctx.clip();
      for (let k = 0; k < 6; k += 1) {
        const yBase = y0 + height * (0.12 + k * 0.15);
        const amp = cell * 0.045;
        ctx.strokeStyle = 'rgba(47, 111, 122, 0.43)';
        ctx.lineWidth = Math.max(1.0, cell * 0.012);
        ctx.beginPath();
        const steps = 48;
        for (let i = 0; i <= steps; i += 1) {
          const t = i / steps;
          const x = x0 + t * width;
          const y = yBase + Math.sin(t * Math.PI * 4 + k * 1.7) * amp;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.stroke();
      }
      ctx.restore();

      // Gold seam along the top and bottom edges of each pond.
      ctx.strokeStyle = COLORS.goldDeep;
      ctx.lineWidth = Math.max(1.0, cell * 0.015);
      ctx.beginPath();
      ctx.moveTo(x0, y0);
      ctx.lineTo(x1, y0);
      ctx.moveTo(x0, y1);
      ctx.lineTo(x1, y1);
      ctx.stroke();
    }
  }
  _paintTrap(ctx, col, row) {
    const { x, y, size } = this._cellRect(col, row);
    const cx = x + size / 2;
    const cy = y + size / 2;
    const r = size * 0.33;

    const well = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
    well.addColorStop(0, '#05070a');
    well.addColorStop(0.72, COLORS.trapFill);
    well.addColorStop(1, '#3a2c1c');
    ctx.fillStyle = well;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = '#0b0f0d';
    ctx.lineWidth = 1.5;
    ctx.stroke();

    ctx.strokeStyle = COLORS.trapRing;
    ctx.lineWidth = Math.max(1.6, size * 0.028);
    ctx.setLineDash([4.0, 2.6]);
    ctx.beginPath();
    ctx.arc(cx, cy, r * 0.72, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.fillStyle = COLORS.trapRing;
    ctx.beginPath();
    ctx.arc(cx, cy, r * 0.12, 0, Math.PI * 2);
    ctx.fill();
  }

  _paintDen(ctx, col, row) {
    const { x, y, size } = this._cellRect(col, row);
    const cx = x + size / 2;
    const cy = y + size / 2;
    const r = size * 0.36;

    const outer = ctx.createRadialGradient(cx, cy, 0, cx, cy, r * 1.15);
    outer.addColorStop(0, COLORS.denHi);
    outer.addColorStop(0.75, COLORS.denFill);
    outer.addColorStop(1, '#2a0d07');
    ctx.fillStyle = outer;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = '#1a0a06';
    ctx.lineWidth = 1.5;
    ctx.stroke();

    ctx.strokeStyle = COLORS.gold;
    ctx.lineWidth = Math.max(1.8, size * 0.032);
    ctx.beginPath();
    ctx.arc(cx, cy, r * 0.78, 0, Math.PI * 2);
    ctx.stroke();

    ctx.fillStyle = COLORS.goldBright;
    ctx.font = `700 ${Math.floor(size * 0.34)}px ${CJK_FONT}`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('穴', cx, cy + size * 0.02);
  }

  _drawHighlights(ctx) {
    const { boardX, boardY, cell } = this._geometry();

    if (this.lastMove) {
      ctx.strokeStyle = COLORS.lastMove;
      ctx.lineWidth = Math.max(2, cell * 0.035);
      ctx.fillStyle = 'rgba(224, 166, 60, 0.18)';
      for (const [c, r] of [[this.lastMove.fromCol, this.lastMove.fromRow], [this.lastMove.toCol, this.lastMove.toRow]]) {
        const rect = this._cellRect(c, r);
        const inset = cell * 0.07;
        roundedRect(ctx, rect.x + inset, rect.y + inset, rect.size - 2 * inset, rect.size - 2 * inset, cell * 0.12);
        ctx.fill();
        ctx.stroke();
      }
    }

    if (this.hover && !this.isAnimating()) {
      const rect = this._cellRect(this.hover.col, this.hover.row);
      const cx = rect.x + rect.size / 2;
      const cy = rect.y + rect.size / 2;
      const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, cell * 0.62);
      grad.addColorStop(0, 'rgba(212, 175, 55, 0.24)');
      grad.addColorStop(1, 'rgba(212, 175, 55, 0)');
      ctx.fillStyle = grad;
      ctx.fillRect(rect.x, rect.y, rect.size, rect.size);
    }

    if (this.selected) {
      const pos = this.posToPixel(this.selected.col, this.selected.row);
      const r = cell * 0.42;
      const glow = ctx.createRadialGradient(pos.x, pos.y, r * 0.72, pos.x, pos.y, r * 1.35);
      glow.addColorStop(0, 'rgba(255, 216, 102, 0)');
      glow.addColorStop(0.53, 'rgba(255, 216, 102, 0.43)');
      glow.addColorStop(1, 'rgba(255, 216, 102, 0)');
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, r * 1.35, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = COLORS.select;
      ctx.lineWidth = Math.max(2.5, cell * 0.035);
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, r, 0, Math.PI * 2);
      ctx.stroke();
    }

    for (const move of this.legalMoves) {
      const targetCol = move.to.col;
      const targetRow = move.to.row;
      const pos = this.posToPixel(targetCol, targetRow);
      const occupied = this.pieces.has(`${targetCol},${targetRow}`);
      if (occupied) {
        ctx.strokeStyle = COLORS.captureRing;
        ctx.lineWidth = Math.max(2.5, cell * 0.035);
        ctx.fillStyle = 'rgba(226, 87, 76, 0.18)';
        ctx.beginPath();
        ctx.arc(pos.x, pos.y, cell * 0.40, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        continue;
      }
      const r = cell * 0.13;
      const dot = ctx.createRadialGradient(pos.x, pos.y, 0, pos.x, pos.y, r * 1.6);
      dot.addColorStop(0, COLORS.goldBright);
      dot.addColorStop(0.55, COLORS.legalDot);
      dot.addColorStop(1, COLORS.legalDot);
      ctx.fillStyle = dot;
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, r, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = COLORS.legalDotEdge;
      ctx.lineWidth = 1.2;
      ctx.stroke();
    }
  }

  _drawPieces(ctx) {
    const { cell } = this._geometry();
    const size = Math.max(16, Math.floor(cell * 0.86));

    // Fading captured piece beneath the moving one.
    if (this.anim && this.anim.captured && this.anim.capturedPos) {
      const pos = this.posToPixel(this.anim.capturedPos.col, this.anim.capturedPos.row);
      const alpha = Math.max(0, 1 - this.anim.progress * 1.15);
      const scale = 1 + 0.25 * this.anim.progress;
      const sprite = this._pieceSprite(this.anim.captured, size);
      ctx.save();
      ctx.globalAlpha = alpha;
      const scaled = Math.round(size * scale);
      ctx.drawImage(sprite, pos.x - scaled / 2, pos.y - scaled / 2, scaled, scaled);
      ctx.restore();
    }

    for (const piece of this.pieces.values()) {
      if (this.anim && piece.col === this.anim.toCol && piece.row === this.anim.toRow && piece === this.anim.piece) {
        continue; // drawn separately along the arc
      }
      const pos = this.posToPixel(piece.col, piece.row);
      const sprite = this._pieceSprite(piece, size);
      ctx.drawImage(sprite, pos.x - size / 2, pos.y - size / 2, size, size);
    }

    if (this.anim) {
      const start = this.posToPixel(this.anim.fromCol, this.anim.fromRow);
      const end = this.posToPixel(this.anim.toCol, this.anim.toRow);
      const t = this.anim.progress;
      const arc = Math.sin(Math.PI * t) * cell * 0.18;
      const x = start.x + (end.x - start.x) * t;
      const y = start.y + (end.y - start.y) * t - arc;
      const sprite = this._pieceSprite(this.anim.piece, size);
      ctx.drawImage(sprite, x - size / 2, y - size / 2, size, size);
    }
  }

  _drawCoordinates(ctx) {
    if (this._cssWidth < 720) return;
    const { boardX, boardY, cell } = this._geometry();
    ctx.fillStyle = COLORS.gold;
    ctx.font = '700 12px Georgia, "Times New Roman", serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'alphabetic';

    for (let col = 1; col <= BOARD_COLS; col += 1) {
      const d = this._displayPos(col, 1);
      const x = boardX + (d.col - 0.5) * cell;
      ctx.fillText(String(col), x, boardY - 8);
      ctx.fillText(String(col), x, boardY + BOARD_ROWS * cell + cell * 0.30);
    }
    ctx.textAlign = 'left';
    for (let row = 1; row <= BOARD_ROWS; row += 1) {
      const d = this._displayPos(1, row);
      const y = boardY + (BOARD_ROWS - d.row + 0.5) * cell + 4;
      ctx.fillText(String(row), boardX - MARGIN * 0.62, y);
      ctx.fillText(String(row), boardX + BOARD_COLS * cell + MARGIN * 0.30, y);
    }
  }

  // Piece sprite cache ------------------------------------------------------
  _pieceSprite(piece, size) {
    const key = `${piece.type}:${piece.player}:${size}`;
    const cached = this._spriteCache.get(key);
    if (cached) return cached;
    const sprite = this._renderPiece(piece.type, piece.player, size);
    this._spriteCache.set(key, sprite);
    return sprite;
  }

  _renderPiece(type, player, size) {
    const canvas = document.createElement('canvas');
    const dpr = Math.max(1, Math.min(3, window.devicePixelRatio || 1));
    canvas.width = Math.round(size * dpr);
    canvas.height = Math.round(size * dpr);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const s = size;
    const cx = s / 2;
    const cy = s / 2;
    const radius = s * 0.46;
    const isTop = player === 'top';
    const face = isTop ? COLORS.topFace : COLORS.bottomFace;
    const faceHi = isTop ? COLORS.topFaceHi : COLORS.bottomFaceHi;
    const rim = isTop ? COLORS.topRim : COLORS.bottomRim;
    const goldRim = isTop ? COLORS.topGoldRim : COLORS.bottomGoldRim;

    // Outer rim (drop-shadow depth ring).
    let grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, radius);
    grad.addColorStop(0, faceHi);
    grad.addColorStop(0.78, face);
    grad.addColorStop(0.94, rim);
    grad.addColorStop(1, '#050b09');
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fill();

    // Face with offset highlight.
    const faceR = radius * 0.8;
    grad = ctx.createRadialGradient(cx - faceR * 0.35, cy - faceR * 0.4, 0, cx - faceR * 0.35, cy - faceR * 0.4, faceR * 1.35);
    grad.addColorStop(0, faceHi);
    grad.addColorStop(0.55, face);
    grad.addColorStop(1, rim);
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(cx, cy, faceR, 0, Math.PI * 2);
    ctx.fill();

    // Gold ring between rim and face.
    ctx.strokeStyle = goldRim;
    ctx.lineWidth = Math.max(1.5, s * 0.028);
    ctx.beginPath();
    ctx.arc(cx, cy, (radius + faceR) / 2, 0, Math.PI * 2);
    ctx.stroke();

    // Fine inner hairline.
    ctx.strokeStyle = 'rgba(240, 208, 96, 0.75)';
    ctx.lineWidth = Math.max(1, s * 0.008);
    ctx.beginPath();
    ctx.arc(cx, cy, faceR * 0.97, 0, Math.PI * 2);
    ctx.stroke();

    // Specular highlight.
    grad = ctx.createRadialGradient(cx - faceR * 0.35, cy - faceR * 0.45, 0, cx - faceR * 0.35, cy - faceR * 0.45, faceR * 0.75);
    grad.addColorStop(0, 'rgba(255, 255, 255, 0.37)');
    grad.addColorStop(0.6, 'rgba(255, 255, 255, 0.09)');
    grad.addColorStop(1, 'rgba(255, 255, 255, 0)');
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(cx, cy, faceR, 0, Math.PI * 2);
    ctx.fill();

    // Animal glyph with soft shadow, shifted up to make room for the name.
    const glyph = EMOJI[type] || '?';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = `${Math.floor(s * 0.4)}px ${EMOJI_FONT}`;
    ctx.fillStyle = 'rgba(0, 0, 0, 0.59)';
    ctx.fillText(glyph, cx, cy - s * 0.085);
    ctx.fillStyle = COLORS.pieceText;
    ctx.fillText(glyph, cx, cy - s * 0.1);

    // English animal name — readable on both piece colors.
    const name = NAME[type] || '';
    const nameSize = Math.floor(s * (name.length > 5 ? 0.088 : 0.105));
    ctx.font = `700 ${nameSize}px Georgia, "Times New Roman", serif`;
    ctx.fillStyle = 'rgba(0, 0, 0, 0.55)';
    ctx.fillText(name, cx, cy + s * 0.205 + 1);
    ctx.fillStyle = COLORS.pieceText;
    ctx.fillText(name, cx, cy + s * 0.2);

    // Rank badge, top-right.
    const badgeR = s * 0.115;
    const bx = cx + faceR * 0.62;
    const by = cy - faceR * 0.62;
    const badgeGrad = ctx.createRadialGradient(bx, by - badgeR * 0.3, 0, bx, by - badgeR * 0.3, badgeR * 1.2);
    badgeGrad.addColorStop(0, '#2a2118');
    badgeGrad.addColorStop(1, '#120d07');
    ctx.fillStyle = badgeGrad;
    ctx.beginPath();
    ctx.arc(bx, by, badgeR, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = goldRim;
    ctx.lineWidth = Math.max(1, s * 0.012);
    ctx.stroke();

    ctx.fillStyle = COLORS.pieceText;
    ctx.font = `700 ${Math.floor(s * 0.16)}px Georgia, "Times New Roman", serif`;
    ctx.fillText(RANK_NUMERAL[type] || '?', bx, by + s * 0.005);

    return canvas;
  }

  // Input -------------------------------------------------------------------
  _handleHover(event) {
    const rect = this.canvas.getBoundingClientRect();
    const pos = this.pixelToPos(event.clientX - rect.left, event.clientY - rect.top);
    if (!this.hover || this.hover.col !== pos.col || this.hover.row !== pos.row) {
      this.hover = pos;
      this.draw();
    }
  }

  _handlePointerDown(event) {
    if (this.isAnimating()) return;
    if (event.button !== 0) return;
    const rect = this.canvas.getBoundingClientRect();
    const { col, row } = this.pixelToPos(event.clientX - rect.left, event.clientY - rect.top);

    if (this.selected) {
      const { col: selCol, row: selRow } = this.selected;
      const isTarget = this.legalMoves.some((m) => m.to.col === col && m.to.row === row);
      if (isTarget) {
        const callback = this.callbacks.onMove;
        this.selected = null;
        this.draw();
        if (callback) callback(selCol, selRow, col, row);
        return;
      }
      if (this.pieces.has(`${col},${row}`)) {
        if (this.callbacks.onSelect) this.callbacks.onSelect(col, row);
        return;
      }
      this.clearSelection();
      return;
    }
    if (this.callbacks.onSelect) this.callbacks.onSelect(col, row);
  }
}
