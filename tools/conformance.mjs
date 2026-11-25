#!/usr/bin/env node
// Browser conformance runner for the Arena entrant — the independent
// acceptance path required by jungle_prompt.md.
//
// It does NOT reimplement the rules in this file. Instead it:
//
//   1. Runs the Node-side admission checks against release/ seekr-…wasm
//      (size, component preamble, SHA-256 vs release/SHA256.txt, exactly one
//      jungle:arena/display@1.0.0 import / jungle:arena/game@1.0.0 export via
//      `wasm-tools component wit`, and a ≤ 30 s timed jco transpile).
//   2. Builds the bundled fixture opponent (tools/fixture-opponent) if its
//      component is missing, then transpiles BOTH components with jco 0.24.0
//      into build/conformance/{release,fixture}/.
//   3. Serves the repository root over http://127.0.0.1 and drives Chrome
//      (via puppeteer-core) to tools/conformance-host/index.html, which opens
//      both components in isolated instances, supplies `display.present`
//      itself, and runs the full contract: admission metadata, smoke test,
//      opening handshake, the portable vectors, the adjudication table,
//      determinism / instance-isolation / flip checks, and three full
//      matches (release-as-red vs fixture, fixture-as-red vs release,
//      release vs release) at medium difficulty, seed 20261120, 20,000 nodes.
//   4. Fails (exit 1) if any in-browser check fails.
//
// Usage: node tools/conformance.mjs   (requires Google Chrome installed)
import { execFileSync } from 'node:child_process';
import { createServer } from 'node:http';
import {
  existsSync, mkdirSync, readFileSync, rmSync, writeFileSync, readdirSync,
} from 'node:fs';
import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { join, extname, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { homedir } from 'node:os';
import puppeteer from 'puppeteer-core';
// @ts-expect-error — no type declarations shipped; see package.json devDependencies
import { transpileBytes } from '@bytecodealliance/jco-transpile';

const ROOT = join(fileURLToPath(new URL('.', import.meta.url)), '..');
const RELEASE = join(ROOT, 'release');
const REL_WASM_NAME = 'seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm';
const RELEASE_WASM = join(RELEASE, REL_WASM_NAME);
const OUT = join(ROOT, 'build', 'conformance');
const FIXTURE_DIR = join(ROOT, 'tools', 'fixture-opponent');
const FIXTURE_CRATE_WASM = join(
  FIXTURE_DIR, 'target', 'wasm32-unknown-unknown', 'release', 'jungle_fixture_opponent.wasm');
const FIXTURE_COMPONENT = join(ROOT, 'build', 'fixture-opponent.wasm');
const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const MAX_COMPONENT_BYTES = 24 * 1024 * 1024; // 25,165,824 B — the Arena limit we enforce
const MAX_TRANSPILE_MS = 30_000;
const COMPONENT_PREAMBLE = Buffer.from([0x00, 0x61, 0x73, 0x6d, 0x0d, 0x00, 0x01, 0x00]);

const isWindows = process.platform === 'win32';
const cargoBin = join(homedir(), '.cargo', 'bin', isWindows ? 'cargo.exe' : 'cargo');
const wasmToolsBin = join(homedir(), '.cargo', 'bin', isWindows ? 'wasm-tools.exe' : 'wasm-tools');
const cargo = existsSync(cargoBin) ? cargoBin : 'cargo';
const wasmTools = existsSync(wasmToolsBin) ? wasmToolsBin : 'wasm-tools';

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.wasm': 'application/wasm',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.md': 'text/markdown; charset=utf-8',
};

let failures = 0;
function check(label, condition, detail = '') {
  if (condition) {
    console.log(`  PASS  ${label}`);
  } else {
    failures += 1;
    console.error(`  FAIL  ${label}${detail ? ` — ${detail}` : ''}`);
  }
}
const section = (name) => console.log(`\n=== ${name} ===`);
const sha256 = (buf) => createHash('sha256').update(buf).digest('hex');
const run = (cmd, args, opts = {}) =>
  execFileSync(cmd, args, { encoding: 'utf8', cwd: ROOT, stdio: ['ignore', 'pipe', 'pipe'], ...opts });

// ──────────────────────────────────────────────────────────────────────────
// A. Node-side admission checks against the exact release file
// ──────────────────────────────────────────────────────────────────────────
section('A · Admission checklist (release component, Node side)');
if (!existsSync(RELEASE_WASM)) {
  console.error(`\n${RELEASE_WASM} not found — run \`npm run build\` first.`);
  process.exit(1);
}
const releaseBytes = readFileSync(RELEASE_WASM);
const releaseSha = sha256(releaseBytes);

check('A1 · component is ≤ 25,165,824 bytes',
  releaseBytes.length <= MAX_COMPONENT_BYTES, `${releaseBytes.length} bytes`);
check('A2 · 8-byte component preamble (00 61 73 6d 0d 00 01 00)',
  releaseBytes.subarray(0, 8).equals(COMPONENT_PREAMBLE));
console.log(`      size ${releaseBytes.length} bytes · sha256 ${releaseSha}`);

// SHA-256 must match the committed release/SHA256.txt entry.
try {
  const shaTxt = readFileSync(join(RELEASE, 'SHA256.txt'), 'utf8');
  const line = shaTxt.split(/\r?\n/).find((l) => l.trim().endsWith(REL_WASM_NAME));
  const recorded = line ? line.trim().split(/\s+/)[0] : null;
  check('A3 · SHA-256 matches release/SHA256.txt', recorded === releaseSha,
    recorded ? `recorded ${recorded}` : 'no entry for the release component in SHA256.txt');
} catch (err) {
  check('A3 · SHA-256 matches release/SHA256.txt', false, String(err));
}

// Exactly one import / one export, via wasm-tools.
try {
  const witDump = run(wasmTools, ['component', 'wit', RELEASE_WASM]);
  const imports = [...witDump.matchAll(/^\s*import\s+(\S+);?/gm)].map((m) => m[1]);
  const exports_ = [...witDump.matchAll(/^\s*export\s+(\S+);?/gm)].map((m) => m[1]);
  check('A4 · exactly one import: jungle:arena/display@1.0.0',
    imports.length === 1 && imports[0] === 'jungle:arena/display@1.0.0;', JSON.stringify(imports));
  check('A5 · exactly one export: jungle:arena/game@1.0.0',
    exports_.length === 1 && exports_[0] === 'jungle:arena/game@1.0.0;', JSON.stringify(exports_));
} catch (err) {
  check('A4 · wasm-tools component wit runs', false, String(err.stderr || err.message || err));
}

// ──────────────────────────────────────────────────────────────────────────
// B. Fixture opponent: build if missing, then make sure it is a real component
// ──────────────────────────────────────────────────────────────────────────
section('B · Fixture opponent');
if (!existsSync(FIXTURE_COMPONENT)) {
  console.log('  fixture component missing — building it (cargo + wasm-tools)…');
  execFileSync(cargo, ['build', '--release', '--target', 'wasm32-unknown-unknown', '--manifest-path', join(FIXTURE_DIR, 'Cargo.toml')], { stdio: 'inherit', cwd: ROOT });
  mkdirSync(dirname(FIXTURE_COMPONENT), { recursive: true });
  execFileSync(wasmTools, ['component', 'new', FIXTURE_CRATE_WASM, '-o', FIXTURE_COMPONENT], { stdio: 'inherit', cwd: ROOT });
}
const fixtureBytes = readFileSync(FIXTURE_COMPONENT);
const fixtureSha = sha256(fixtureBytes);
check('B1 · fixture component exists and has the component preamble',
  fixtureBytes.subarray(0, 8).equals(COMPONENT_PREAMBLE));
console.log(`      size ${fixtureBytes.length} bytes · sha256 ${fixtureSha}`);

// ──────────────────────────────────────────────────────────────────────────
// C. jco transpile (timed) into build/conformance/{release,fixture}
// ──────────────────────────────────────────────────────────────────────────
section('C · jco 0.24.0 transpile (timed, ≤ 30 s)');
rmSync(OUT, { recursive: true, force: true });
const manifest = {};
for (const [key, name, bytes] of [
  ['release', 'seekr-inkling-2-small-claudecode-seekr-1.0.0', releaseBytes],
  ['fixture', 'fixture-opponent', fixtureBytes],
]) {
  const t0 = Date.now();
  const out = await transpileBytes(new Uint8Array(bytes), {
    name,
    instantiation: 'sync',
    optimize: false,
    minify: false,
    tlaCompat: false,
    base64Cutoff: 0,
  });
  const ms = Date.now() - t0;
  const outDir = join(OUT, key);
  mkdirSync(outDir, { recursive: true });
  for (const [relPath, contents] of Object.entries(out.files)) {
    const target = join(outDir, relPath);
    mkdirSync(dirname(target), { recursive: true });
    writeFileSync(target, contents);
  }
  const cores = readdirSync(outDir).filter((f) => /\.core(\d*)\.wasm$/.test(f)).sort();
  const js = `${name}.js`;
  manifest[key] = { cores, js };
  check(`C · ${key} transpiled in ${ms} ms (≤ 30000)`, ms <= MAX_TRANSPILE_MS, `${ms} ms`);
  check(`C · ${key} produced core modules + ${js}`, cores.length > 0 && existsSync(join(outDir, js)),
    `cores=${JSON.stringify(cores)}`);
}
writeFileSync(join(OUT, 'manifest.json'), JSON.stringify(manifest, null, 2));
writeFileSync(join(OUT, 'meta.json'), JSON.stringify({ release: releaseSha, fixture: fixtureSha }, null, 2));

// ──────────────────────────────────────────────────────────────────────────
// D. Serve the repo and run the in-browser conformance host
// ──────────────────────────────────────────────────────────────────────────
section('D · Browser conformance host (Chrome)');
const server = createServer(async (req, res) => {
  try {
    let path = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    if (path === '/favicon.ico') { res.writeHead(204); res.end(); return; }
    if (path === '/') path = '/tools/conformance-host/index.html';
    const file = normalize(join(ROOT, path));
    if (!file.startsWith(ROOT)) { res.writeHead(403); res.end('forbidden'); return; }
    const body = await readFile(file);
    res.writeHead(200, { 'content-type': MIME[extname(file).toLowerCase()] || 'application/octet-stream' });
    res.end(body);
  } catch {
    res.writeHead(404);
    res.end('not found');
  }
});
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const port = server.address().port;
console.log(`  serving ${ROOT}`);
console.log(`  → http://127.0.0.1:${port}/tools/conformance-host/index.html`);

let browser;
try {
  browser = await puppeteer.launch({
    executablePath: CHROME,
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'],
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1400, height: 900, deviceScaleFactor: 1 });
  const pageErrors = [];
  page.on('console', (msg) => {
    const text = msg.text();
    if (msg.type() === 'error') { pageErrors.push(text); console.error(`  [page console.error] ${text}`); }
  });
  page.on('pageerror', (err) => { pageErrors.push(String(err)); console.error(`  [pageerror] ${err}`); });
  page.on('requestfailed', (req) => {
    pageErrors.push(`requestfailed: ${req.url()} ${req.failure()?.errorText}`);
    console.error(`  [requestfailed] ${req.url()} — ${req.failure()?.errorText}`);
  });
  page.on('response', (res) => {
    if (res.status() >= 400) {
      pageErrors.push(`HTTP ${res.status()} ${res.url()}`);
      console.error(`  [http ${res.status()}] ${res.url()}`);
    }
  });

  await page.goto(`http://127.0.0.1:${port}/tools/conformance-host/index.html`, {
    waitUntil: 'load',
    timeout: 30_000,
  });
  await page.waitForFunction('window.__conformanceDone === true', {
    timeout: 10 * 60 * 1000,
    polling: 500,
  });
  const result = await page.evaluate(() => window.__conformance);
  const logText = await page.evaluate(() => document.getElementById('log')?.textContent ?? '');
  console.log('\n──────── conformance host log ────────');
  console.log(logText);
  console.log('──────────────────────────────────────');
  check('D · conformance host reported zero failures',
    result && Array.isArray(result.failures) && result.failures.length === 0,
    result ? `${result.failures.length} failure(s): ${result.failures.slice(0, 5).join(' | ')}` : 'no result object');
  check('D · no page errors / failed requests', pageErrors.length === 0, pageErrors.slice(0, 5).join(' | '));
  console.log(`  in-browser checks passed: ${result?.passes ?? 0}`);
} catch (err) {
  failures += 1;
  console.error(`  FAIL  conformance host did not complete — ${err && err.message ? err.message : err}`);
} finally {
  if (browser) await browser.close();
  server.close();
}

console.log('');
if (failures > 0) {
  console.error(`conformance: ${failures} check(s) failed`);
  process.exit(1);
}
console.log('conformance: all checks passed');
