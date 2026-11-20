#!/usr/bin/env node
// Headless-Chrome smoke test for the built release.
//
// Phase A: serves ./release over http://127.0.0.1 and checks the full game flow.
// Phase B: loads release/jungle-standalone.html via file:// and checks boot/render.
//
// Usage: node tools/smoke.mjs   (requires Google Chrome installed)
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { join, extname, normalize } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import puppeteer from 'puppeteer-core';

const ROOT = join(fileURLToPath(new URL('.', import.meta.url)), '..');
const RELEASE = join(ROOT, 'release');
const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.wasm': 'application/wasm',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
};

const failures = [];
const notes = [];
function check(label, condition, detail = '') {
  if (condition) {
    console.log(`  PASS  ${label}`);
  } else {
    failures.push(`${label}${detail ? ` — ${detail}` : ''}`);
    console.error(`  FAIL  ${label}${detail ? ` — ${detail}` : ''}`);
  }
}

function serveStatic() {
  const server = createServer(async (req, res) => {
    try {
      let path = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
      if (path === '/') path = '/index.html';
      const file = normalize(join(RELEASE, path));
      if (!file.startsWith(RELEASE)) { res.writeHead(403); res.end(); return; }
      const body = await readFile(file);
      res.writeHead(200, { 'content-type': MIME[extname(file).toLowerCase()] || 'application/octet-stream' });
      res.end(body);
    } catch {
      res.writeHead(404);
      res.end('not found');
    }
  });
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => resolve({ server, port: server.address().port }));
  });
}

function canvasStats(page) {
  return page.evaluate(() => {
    const canvas = document.getElementById('board');
    if (!canvas) return { ok: false, reason: 'no canvas' };
    const ctx = canvas.getContext('2d');
    const { width, height } = canvas;
    if (!width || !height) return { ok: false, reason: 'zero-size canvas' };
    const data = ctx.getImageData(0, 0, width, height).data;
    const seen = new Set();
    let dark = 0;
    const total = Math.floor(data.length / 4);
    for (let i = 0; i < data.length; i += 4 * 97) {
      seen.add(((data[i] >> 4) << 8) | ((data[i + 1] >> 4) << 4) | (data[i + 2] >> 4));
      if (data[i] + data[i + 1] + data[i + 2] < 90) dark += 1;
    }
    return { ok: true, width, height, uniqueColors: seen.size, samples: Math.ceil(total / 97), dark };
  });
}

async function newPage(browser, tag, errors) {
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 800, deviceScaleFactor: 1 });
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(`[${tag}] console.error: ${msg.text()}`);
  });
  page.on('pageerror', (err) => errors.push(`[${tag}] pageerror: ${err.message}`));
  page.on('requestfailed', (req) => errors.push(`[${tag}] requestfailed: ${req.url()} (${req.failure()?.errorText})`));
  return page;
}

async function waitReady(page, timeout = 30000) {
  await page.waitForFunction(() => document.body && document.body.dataset.ready === '1', { timeout });
}

async function state(page) {
  return page.evaluate(() => window.__jungleDebug.getState());
}

async function stats(page) {
  return page.evaluate(() => window.__jungleDebug.getState().history.length);
}

async function clickCell(page, col, row) {
  const pt = await page.evaluate(({ col: c, row: r }) => window.__jungleDebug.cellCenter(c, r), { col, row });
  await page.mouse.click(pt.x, pt.y);
}

async function run() {
  const { server, port } = await serveStatic();
  const browser = await puppeteer.launch({
    executablePath: CHROME,
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'],
  });
  const errors = [];

  try {
    // ── Phase A: http:// served build ─────────────────────────────────────
    console.log('\nPhase A — http://127.0.0.1:<port>/ (release/ static site)');
    {
      const page = await newPage(browser, 'http', errors);
      await page.goto(`http://127.0.0.1:${port}/index.html`, { waitUntil: 'load', timeout: 30000 });
      await waitReady(page);
      check('app reaches ready state', true);

      const canvas = await canvasStats(page);
      check('canvas renders non-trivially', canvas.ok && canvas.uniqueColors > 24,
        JSON.stringify(canvas));

      const before = await state(page);
      check('initial state: 16 pieces', before.pieces.length === 16, `got ${before.pieces.length}`);
      check('human to move first (default)', before.currentSide === 'bottom');
      check('legal moves offered', Array.isArray(before.legalMoves) && before.legalMoves.length > 0);

      // Make the first legal human move by clicking its cells.
      const mv = before.legalMoves[0];
      await clickCell(page, mv.from.col, mv.from.row);
      await clickCell(page, mv.to.col, mv.to.row);

      // Human move + AI reply => history length 2 (unless game ended, which is impossible on ply 1-2).
      await page.waitForFunction(
        (n) => window.__jungleDebug.getState().history.length >= 2,
        { timeout: 20000 }, before.history.length + 2,
      );
      const after = await state(page);
      check('AI replied to the human move', after.history.length >= 2, `history=${after.history.length}`);
      check('move counter updated', (await page.$eval('#moveCount', (el) => el.textContent)).trim() === 'Move 2');

      const moveListItems = await page.$$eval('#moveList li', (els) => els.length);
      check('move list rendered entries', moveListItems >= 2, `rows=${moveListItems}`);

      // Toggles.
      const flipBefore = await page.$eval('#toggleFlip', (el) => el.getAttribute('aria-pressed'));
      await page.click('#toggleFlip');
      const flipAfter = await page.$eval('#toggleFlip', (el) => el.getAttribute('aria-pressed'));
      check('flip toggle flips aria-pressed', flipBefore !== flipAfter);
      await page.click('#toggleFlip');

      const soundBefore = await page.$eval('#toggleSound', (el) => el.getAttribute('aria-pressed'));
      await page.click('#toggleSound');
      const soundAfter = await page.$eval('#toggleSound', (el) => el.getAttribute('aria-pressed'));
      check('sound toggle flips aria-pressed', soundBefore !== soundAfter);
      await page.click('#toggleSound');

      // AI vs AI: both sides should start moving on their own.
      await page.click('#toggleAiVsAi');
      const lenBeforeAiVsAi = (await state(page)).history.length;
      await page.waitForFunction(
        (n) => window.__jungleDebug.getState().history.length >= n + 2,
        { timeout: 20000 }, lenBeforeAiVsAi,
      );
      const aiVsAiOn = await page.$eval('#toggleAiVsAi', (el) => el.getAttribute('aria-pressed'));
      check('AI vs AI plays moves and stays toggled on', aiVsAiOn === 'true');
      await page.click('#toggleAiVsAi'); // back to human vs AI
      await page.waitForFunction(
        () => {
          const s = window.__jungleDebug.getState();
          return s.isGameOver || s.currentSide === 'bottom';
        },
        { timeout: 30000 },
      );

      // New game resets the board.
      await page.click('#btnNewGame');
      await page.waitForFunction(
        () => window.__jungleDebug.getState().history.length === 0,
        { timeout: 10000 },
      );
      check('New Game resets history', true);

      await page.close();
    }

    // ── Phase B: file:// standalone build ─────────────────────────────────
    console.log('\nPhase B — file:// jungle-standalone.html');
    {
      const page = await newPage(browser, 'file', errors);
      const url = pathToFileURL(join(RELEASE, 'jungle-standalone.html')).href;
      await page.goto(url, { waitUntil: 'load', timeout: 30000 });
      await waitReady(page);
      check('standalone reaches ready state', true);

      const canvas = await canvasStats(page);
      check('standalone canvas renders non-trivially', canvas.ok && canvas.uniqueColors > 24,
        JSON.stringify(canvas));

      const before = await state(page);
      check('standalone initial state: 16 pieces', before.pieces.length === 16);

      // One full human move + AI reply through the inlined worker path.
      const mv = before.legalMoves[0];
      await clickCell(page, mv.from.col, mv.from.row);
      await clickCell(page, mv.to.col, mv.to.row);
      await page.waitForFunction(
        () => window.__jungleDebug.getState().history.length >= 2,
        { timeout: 20000 },
      );
      check('standalone AI replied to a human move', true);

      await page.close();
    }
  } finally {
    await browser.close();
    server.close();
  }

  console.log('');
  if (errors.length) {
    console.log('Console/page errors seen:');
    for (const e of errors) console.log('  - ' + e);
  } else {
    console.log('No console/page errors.');
  }
  const fatal = errors.filter((e) => !/favicon/i.test(e));
  if (failures.length || fatal.length) {
    console.error(`\nSMOKE FAILED: ${failures.length} check(s) failed, ${fatal.length} console error(s)`);
    process.exit(1);
  }
  console.log('\nSMOKE OK');
}

run().catch((err) => {
  console.error('SMOKE CRASHED:', err);
  process.exit(1);
});
