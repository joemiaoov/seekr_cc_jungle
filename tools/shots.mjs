import { createServer } from 'node:http';
import { readFile, mkdir } from 'node:fs/promises';
import { join, extname, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer-core';

const ROOT = join(fileURLToPath(new URL('.', import.meta.url)), '..');
const RELEASE = join(ROOT, 'release');
const OUT = join(ROOT, 'docs', 'screenshots');
// Chrome path: override with CHROME_PATH env var if Chrome lives elsewhere.
const CHROME = process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.wasm': 'application/wasm',
  '.png': 'image/png',
};

await mkdir(OUT, { recursive: true });

const server = createServer(async (req, res) => {
  try {
    let p = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    if (p === '/') p = '/index.html';
    const file = normalize(join(RELEASE, p));
    if (!file.startsWith(RELEASE)) { res.writeHead(403); res.end(); return; }
    const body = await readFile(file);
    res.writeHead(200, { 'content-type': MIME[extname(file).toLowerCase()] || 'application/octet-stream' });
    res.end(body);
  } catch {
    res.writeHead(404);
    res.end();
  }
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const port = server.address().port;
const base = `http://127.0.0.1:${port}/index.html`;

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: true,
  args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu', '--hide-scrollbars'],
});

const errors = [];
const page = await browser.newPage();
await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 2 });
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
page.on('requestfailed', (r) => errors.push('reqfail: ' + r.url()));

// 1) Loading screen — capture with JavaScript disabled so the overlay (visible
// by default in the markup) never gets hidden; release/index.html is fully
// self-contained, so there is nothing to block at the network layer instead.
const loadingPage = await browser.newPage();
await loadingPage.setViewport({ width: 1440, height: 900, deviceScaleFactor: 2 });
await loadingPage.setJavaScriptEnabled(false);
await loadingPage.goto(base, { waitUntil: 'load', timeout: 30000 });
await new Promise((r) => setTimeout(r, 150));
await loadingPage.screenshot({ path: join(OUT, 'loading.png') });
await loadingPage.close();

// Main flow
await page.goto(base, { waitUntil: 'load', timeout: 30000 });
// Wait for the loading overlay to start fading out, then capture the main menu
// before the fade completes (it would otherwise be mid-fade or gone).
await page.waitForFunction(() => document.body.dataset.ready === '1', { timeout: 30000 });
// Remove the fading overlay outright so the menu shot is unobstructed.
await page.evaluate(() => document.getElementById('loadingOverlay')?.remove());
// 2) Menu / initial position
await page.screenshot({ path: join(OUT, 'menu.png') });

// 3) How to play (rules modal)
await page.click('#btnRules');
await page.waitForFunction(() => document.getElementById('rulesModal').classList.contains('open'), { timeout: 5000 });
await new Promise((r) => setTimeout(r, 350));
await page.screenshot({ path: join(OUT, 'how-to-play.png') });
await page.click('#closeRules');
await page.waitForFunction(() => !document.getElementById('rulesModal').classList.contains('open'), { timeout: 5000 });

// 4) In-game: human moves, AI replies
const mv = await page.evaluate(() => window.__jungleDebug.getState().legalMoves[0]);
const clickCell = async (col, row) => {
  const pt = await page.evaluate(({ c, r }) => window.__jungleDebug.cellCenter(c, r), { c: col, r: row });
  await page.mouse.click(pt.x, pt.y);
};
await clickCell(mv.from.col, mv.from.row);
await new Promise((r) => setTimeout(r, 150));
await page.screenshot({ path: join(OUT, 'move-hints.png') });
await clickCell(mv.to.col, mv.to.row);
await page.waitForFunction(() => window.__jungleDebug.getState().history.length >= 2, { timeout: 20000 });
for (let i = 0; i < 2; i++) {
  const s = await page.evaluate(() => window.__jungleDebug.getState());
  if (s.currentSide !== 'bottom' || s.isGameOver) break;
  const m = s.legalMoves[Math.floor(s.legalMoves.length / 2)];
  await clickCell(m.from.col, m.from.row);
  await clickCell(m.to.col, m.to.row);
  try {
    await page.waitForFunction((n) => window.__jungleDebug.getState().history.length >= n + 2, { timeout: 15000 }, s.history.length);
  } catch { /* game may have ended */ }
}
await new Promise((r) => setTimeout(r, 600));
await page.screenshot({ path: join(OUT, 'in-game.png') });

// 5) Arena download modal
await page.click('#btnArena');
await page.waitForFunction(() => document.getElementById('arenaModal').classList.contains('open'), { timeout: 5000 });
await new Promise((r) => setTimeout(r, 350));
await page.screenshot({ path: join(OUT, 'arena-download.png') });
await page.click('#closeArena');
await page.waitForFunction(() => !document.getElementById('arenaModal').classList.contains('open'), { timeout: 5000 });

// 6) About modal (identity block)
await page.click('#btnAbout');
await page.waitForFunction(() => document.getElementById('aboutModal').classList.contains('open'), { timeout: 5000 });
await new Promise((r) => setTimeout(r, 350));
await page.screenshot({ path: join(OUT, 'about.png') });
await page.click('#closeAbout');

// 7) Game over modal: switch to easy AI vs AI and let it run to the end
await page.click('[data-difficulty="easy"]');
await page.click('#toggleAiVsAi');
try {
  await page.waitForFunction(
    () => document.getElementById('gameOverModal').classList.contains('open'),
    { timeout: 150000, polling: 500 },
  );
  await new Promise((r) => setTimeout(r, 400));
  await page.screenshot({ path: join(OUT, 'game-over.png') });
  console.log('game-over captured');
} catch {
  console.log('WARN: game-over modal did not appear within 150s; skipping game-over.png');
}
await page.click('#gameOverClose').catch(() => {});

await browser.close();
server.close();

console.log('page errors:', errors.length ? errors : 'none');
console.log('screenshots written to', OUT);
