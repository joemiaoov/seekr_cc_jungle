#!/usr/bin/env node
/**
 * Build the two release artifacts from one command:
 *
 *   1. release/seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm
 *      The Arena competitor: the Rust engine compiled for wasm32 with the
 *      default (component) feature set, wrapped into a WebAssembly Component
 *      with `wasm-tools component new`. Verified: 8-byte component preamble,
 *      `wasm-tools component wit` shows exactly one import
 *      (jungle:arena/display@1.0.0) and one export (jungle:arena/game@1.0.0),
 *      and size <= 24 MiB.
 *
 *   2. release/index.html
 *      The standalone game as ONE self-contained file (HTML + CSS + JS +
 *      base64 wasm). Works from file:// with no server. It embeds the exact
 *      Arena component bytes from step 1 (as base64) together with the
 *      filename, size and SHA-256, so the in-page "Download the Arena
 *      entrant" button saves byte-identical releases without a network.
 *
 * Also writes release/SHA256.txt (SHA-256 of both artifacts) and
 * release/README.md (identity block, upload instructions, both hashes).
 *
 * No network access is used. Everything runs against the local checkout.
 */
import { execFileSync } from 'node:child_process';
import {
  createHash,
} from 'node:crypto';
import {
  mkdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
  existsSync,
  readdirSync,
  statSync,
  copyFileSync,
} from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { homedir } from 'node:os';

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)));
const WEB = join(ROOT, 'web');
const ENGINE = join(WEB, 'engine');
const PKG = join(WEB, 'pkg');
const RELEASE = join(ROOT, 'release');

// Release identity — must match web/engine/src/identity.rs (which is covered
// by cargo unit tests) and wit/jungle.wit. The Arena admission checklist is
// the arbiter; the conformance suite re-verifies the metadata byte-exactly.
const ARENA_FILENAME = 'seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm';
const MAX_COMPONENT_BYTES = 24 * 1024 * 1024; // 24 MiB admission limit
const COMPONENT_PREAMBLE = Buffer.from([0x00, 0x61, 0x73, 0x6d, 0x0d, 0x00, 0x01, 0x00]);

// External origins the built page is allowed to reference (links only, never
// fetched resources). Anything else fails the build.
const ALLOWED_EXTERNAL = [
  'https://github.com/joemiaoov/seekr_cc_jungle',
  'https://jungle-leaderboard.pages.dev/arena',
  'http://www.w3.org/2000/svg', // SVG xmlns attribute value, never fetched
];

const isWindows = process.platform === 'win32';
const cargoBin = join(homedir(), '.cargo', 'bin', isWindows ? 'cargo.exe' : 'cargo');
const wasmBindgenBin = join(homedir(), '.cargo', 'bin', isWindows ? 'wasm-bindgen.exe' : 'wasm-bindgen');
const wasmToolsBin = join(homedir(), '.cargo', 'bin', isWindows ? 'wasm-tools.exe' : 'wasm-tools');
const cargo = existsSync(cargoBin) ? cargoBin : 'cargo';
const wasmBindgen = existsSync(wasmBindgenBin) ? wasmBindgenBin : 'wasm-bindgen';
const wasmTools = existsSync(wasmToolsBin) ? wasmToolsBin : 'wasm-tools';

function run(cmd, args, opts = {}) {
  console.log(`$ ${cmd} ${args.join(' ')}`);
  return execFileSync(cmd, args, { encoding: 'utf8', cwd: ROOT, ...opts });
}

function runInherit(cmd, args, opts = {}) {
  console.log(`$ ${cmd} ${args.join(' ')}`);
  execFileSync(cmd, args, { stdio: 'inherit', cwd: ROOT, ...opts });
}

function sha256File(path) {
  return createHash('sha256').update(readFileSync(path)).digest('hex');
}

// Wraps a classic-script body in an isolated scope factory. The standalone
// build concatenates many scripts into one <script>, so each body gets its
// own function scope to avoid identifier collisions between modules and the
// wasm-bindgen glue (which reuses names like `wasm`, `exports`, ...). The
// factory is NOT invoked here — the bottom of the bundle calls it.
function iife(name, params, body) {
  return `const ${name} = (${params.join(', ')}) => {\n${body}\n};`;
}

// ────────────────────────────────────────────────────────────────────────
// 1. Arena component (default feature set — no wasm-bindgen, no clock)
// ────────────────────────────────────────────────────────────────────────
console.log('==> Building the Arena component (wasm32-unknown-unknown)');
runInherit(cargo, ['build', '--release', '--target', 'wasm32-unknown-unknown', '--manifest-path', join(ENGINE, 'Cargo.toml')]);

const coreWasm = join(ENGINE, 'target', 'wasm32-unknown-unknown', 'release', 'jungle_engine.wasm');
const arenaPath = join(RELEASE, ARENA_FILENAME);
mkdirSync(RELEASE, { recursive: true });
runInherit(wasmTools, ['component', 'new', coreWasm, '-o', arenaPath]);

// Verify the component contract before anything else is built around it.
const componentBytes = readFileSync(arenaPath);
if (!componentBytes.subarray(0, 8).equals(COMPONENT_PREAMBLE)) {
  throw new Error(`${ARENA_FILENAME} does not start with the component preamble 00 61 73 6d 0d 00 01 00`);
}
if (componentBytes.length > MAX_COMPONENT_BYTES) {
  throw new Error(`${ARENA_FILENAME} is ${componentBytes.length} bytes; the Arena limit is ${MAX_COMPONENT_BYTES}`);
}
const witDump = run(wasmTools, ['component', 'wit', arenaPath]);
const importLines = [...witDump.matchAll(/^\s*import\s+(\S+);?/gm)].map((m) => m[1]);
const exportLines = [...witDump.matchAll(/^\s*export\s+(\S+);?/gm)].map((m) => m[1]);
if (importLines.length !== 1 || importLines[0] !== 'jungle:arena/display@1.0.0;') {
  throw new Error(`unexpected component imports: ${JSON.stringify(importLines)}`);
}
if (exportLines.length !== 1 || exportLines[0] !== 'jungle:arena/game@1.0.0;') {
  throw new Error(`unexpected component exports: ${JSON.stringify(exportLines)}`);
}
console.log(`    contract OK — imports: [${importLines}], exports: [${exportLines}]`);
const ARENA_SHA256 = sha256File(arenaPath);
console.log(`    ${ARENA_FILENAME}  ${componentBytes.length} bytes  sha256=${ARENA_SHA256}`);

// ────────────────────────────────────────────────────────────────────────
// 2. Standalone engine (wasm-bindgen) for the browser build
// ────────────────────────────────────────────────────────────────────────
console.log('==> Building the standalone engine (standalone feature)');
runInherit(cargo, ['build', '--release', '--target', 'wasm32-unknown-unknown', '--no-default-features', '--features', 'standalone', '--manifest-path', join(ENGINE, 'Cargo.toml')]);

rmSync(PKG, { recursive: true, force: true });
mkdirSync(PKG, { recursive: true });
runInherit(wasmBindgen, [
  '--target', 'web',
  '--out-dir', PKG,
  '--out-name', 'jungle_engine',
  join(ENGINE, 'target', 'wasm32-unknown-unknown', 'release', 'jungle_engine.wasm'),
]);

// ────────────────────────────────────────────────────────────────────────
// 3. Assemble release/ — exactly two artifacts plus README/SHA256.txt
// ────────────────────────────────────────────────────────────────────────
for (const stale of ['js', 'pkg', 'styles.css', 'jungle-standalone.html']) {
  rmSync(join(RELEASE, stale), { recursive: true, force: true });
}

// Normalize CRLF -> LF so line-anchored regexes work regardless of checkout.
const read = (p) => readFileSync(p, 'utf8').replace(/\r\n/g, '\n');
const html = read(join(WEB, 'index.html'));
const css = read(join(WEB, 'styles.css'));
const wasm = readFileSync(join(PKG, 'jungle_engine_bg.wasm'));

// Turn the wasm-bindgen ES module glue into a classic-script factory. The
// factory is invoked on the main thread and again inside the worker.
const glue = read(join(PKG, 'jungle_engine.js'))
  .replace(/^export\s*\{[^}]*\};?\s*$/gm, '')
  .replace(/^export\s+default\s+__wbg_init;?\s*$/gm, '')
  .replace(/^export class JungleEngine/gm, 'class JungleEngine')
  // import.meta is a syntax error in classic scripts.
  .replace(/import\.meta\.url/g, "'jungle_engine_bg.wasm'");
if (/^export\s/m.test(glue)) {
  throw new Error('unhandled export statement remains in wasm-bindgen glue');
}

const makeEngineFactory = (indent = '') => [
  `${indent}const createJungleEngineModule = () => {`,
  glue,
  `${indent}return { default: __wbg_init, initSync, JungleEngine };`,
  `${indent}};`,
].join('\n');
const engineFactory = makeEngineFactory();

const boardJs = iife('createBoardModule', [],
  read(join(WEB, 'js', 'board.js')).replace(/^export class Board/m, 'class Board') +
  '\nreturn { Board };');
const audioJs = iife('createAudioModule', [],
  read(join(WEB, 'js', 'audio.js')).replace(/^export function /gm, 'function ') +
  '\nreturn { play, setSoundEnabled, unlockAudio };');
const storageJs = iife('createStorageModule', [],
  read(join(WEB, 'js', 'storage.js'))
    .replace(/^export function /gm, 'function ')
    .replace(/^export \{[^}]*\};?\s*$/gm, '') +
  '\nreturn { loadSettings, saveSetting };');

// main.js: drop the static imports, take the module namespaces as parameters.
const mainBody = read(join(WEB, 'js', 'main.js'))
  .replace(/^import \{ Board \} from '\.\/board\.js';\n/m, '')
  .replace(/^import \{ play, setSoundEnabled, unlockAudio \} from '\.\/audio\.js';\n/m, '')
  .replace(/^import \{ loadSettings, saveSetting \} from '\.\/storage\.js';\n/m, '')
  .replace(/import\('\.\.\/pkg\/jungle_engine\.js'\)/g, 'Promise.resolve(jungleEngine)')
  .replace(/new URL\('\.\.\/pkg\/jungle_engine_bg\.wasm', import\.meta\.url\)/g, "'jungle_engine_bg.wasm'")
  .replace(/new URL\('\.\/worker\.js', import\.meta\.url\)/g, '__JUNGLE_WORKER_URL');
const mainJs = [
  'const startApp = ({ Board }, { play, setSoundEnabled, unlockAudio }, { loadSettings, saveSetting }, jungleEngine) => {',
  mainBody,
  '};',
].join('\n');

// worker.js: the engine factory is inlined; the worker cannot see globals.
const workerBody = read(join(WEB, 'js', 'worker.js'))
  .replace(/import\('\.\.\/pkg\/jungle_engine\.js'\)/g, 'Promise.resolve(jungleEngine)');
const workerSource = [
  engineFactory,
  'const jungleEngine = createJungleEngineModule();',
  workerBody,
].join('\n\n');

const standaloneJs = [
  '"use strict";',
  `const __JUNGLE_WASM_BASE64 = ${JSON.stringify(wasm.toString('base64'))};`,
  'window.__JUNGLE_WASM_BASE64 = __JUNGLE_WASM_BASE64;',
  // Arena component payload + identity, consumed by web/js/main.js.
  `const __JUNGLE_ARENA_WASM_BASE64 = ${JSON.stringify(componentBytes.toString('base64'))};`,
  `const __JUNGLE_ARENA_FILENAME = ${JSON.stringify(ARENA_FILENAME)};`,
  `const __JUNGLE_ARENA_SHA256 = ${JSON.stringify(ARENA_SHA256)};`,
  `const __JUNGLE_ARENA_SIZE = ${componentBytes.length};`,
  'window.__JUNGLE_ARENA_WASM_BASE64 = __JUNGLE_ARENA_WASM_BASE64;',
  'window.__JUNGLE_ARENA_FILENAME = __JUNGLE_ARENA_FILENAME;',
  'window.__JUNGLE_ARENA_SHA256 = __JUNGLE_ARENA_SHA256;',
  'window.__JUNGLE_ARENA_SIZE = __JUNGLE_ARENA_SIZE;',
  `const __JUNGLE_WORKER_SOURCE = ${JSON.stringify(workerSource)};`,
  "const __JUNGLE_WORKER_URL = URL.createObjectURL(new Blob([__JUNGLE_WORKER_SOURCE], { type: 'text/javascript' }));",
  boardJs,
  audioJs,
  storageJs,
  engineFactory,
  'const jungleEngine = createJungleEngineModule();',
  mainJs,
  'startApp(createBoardModule(), createAudioModule(), createStorageModule(), jungleEngine);',
].join('\n\n');

const standalone = html
  .replace(/<link rel="stylesheet" href="styles\.css" \/>/, () => `<style>\n${css}\n</style>`)
  .replace(/<script type="module" src="js\/main\.js"><\/script>/, () => `<script>\n${standaloneJs}\n</script>`);

if (standalone.includes('js/main.js') || !standalone.includes('__JUNGLE_WASM_BASE64')) {
  throw new Error('single-file substitution failed — index.html structure changed?');
}
if (!standalone.includes('__JUNGLE_ARENA_WASM_BASE64')) {
  throw new Error('arena component injection missing');
}
// The concatenated classic script must parse as one program.
new Function(standaloneJs);

const indexPath = join(RELEASE, 'index.html');
writeFileSync(indexPath, standalone);

// ────────────────────────────────────────────────────────────────────────
// 4. Enforce self-containment: no external references except allowlisted links
// ────────────────────────────────────────────────────────────────────────
const external = /https?:\/\/[^"'\s)<]+/g;
const disallowed = [];
for (const match of standalone.matchAll(external)) {
  const url = match[0];
  if (!ALLOWED_EXTERNAL.some((ok) => url.startsWith(ok))) {
    disallowed.push(url);
  }
}
if (/src="\/\/|href="\/\//.test(standalone)) {
  disallowed.push('protocol-relative URL');
}
if (disallowed.length) {
  throw new Error(`external references found in release/index.html: ${[...new Set(disallowed)].join(', ')}`);
}

// ────────────────────────────────────────────────────────────────────────
// 5. SHA256.txt + release/README.md
// ────────────────────────────────────────────────────────────────────────
const indexSha256 = sha256File(indexPath);
const sha256Txt =
  `${indexSha256}  index.html\n` +
  `${ARENA_SHA256}  ${ARENA_FILENAME}\n`;
writeFileSync(join(RELEASE, 'SHA256.txt'), sha256Txt);

const kb = (n) => (n / 1024).toFixed(1);
const releaseReadme = `# Release — seekr-inkling-2-small · ClaudeCode · Seekr

Single-file standalone game plus the Arena competitor component. Both files
are built from this repository with \`npm run build\` and are committed together.

## Files

| File | SHA-256 |
|------|---------|
| \`index.html\` | \`${indexSha256}\` |
| \`${ARENA_FILENAME}\` | \`${ARENA_SHA256}\` |

Verify with:

\`\`\`bash
sha256sum -c SHA256.txt
\`\`\`

## Play the game

Open \`index.html\` in any modern browser. No server, no network, no build
step — the file is fully self-contained (HTML + CSS + JS + WebAssembly).

## Upload the Arena entrant

1. Open the Arena upload page: <https://jungle-leaderboard.pages.dev/arena/upload/>
2. Choose \`${ARENA_FILENAME}\` (the \`SHA-256\` above must match).
3. Wait for every admission stage to pass.
4. Once admitted, choose **Play** to seat it on the left or right side.

The in-game **Arena** button downloads this exact file (byte-identical).

## Identity

- Title: seekr-inkling-2-small · ClaudeCode · Seekr
- Model: seekr-inkling-2-small · Code agent: ClaudeCode · Model platform: Seekr
- Engine: jungle-engine/1.0.0 (Rust → WebAssembly) · Runtime: wasm32-unknown-unknown + Component Model
- Rules: desktop-jungle-v2 (digest a457bbc009e975a9eafe5ff1f8fa40ca2548f2a689b121c8c4ed99dd0f3fdc57)
- Source: https://github.com/joemiaoov/seekr_cc_jungle
`;
writeFileSync(join(RELEASE, 'README.md'), releaseReadme);

// ────────────────────────────────────────────────────────────────────────
console.log('\nrelease/ assembled:');
console.log(`  index.html           ${kb(statSync(indexPath).size)} KB (single file, file:// ready)`);
console.log(`  ${ARENA_FILENAME}  ${kb(componentBytes.length)} KB`);
console.log(`  SHA256.txt           index.html ${indexSha256.slice(0, 16)}…  arena ${ARENA_SHA256.slice(0, 16)}…`);
console.log(`  path: ${relative(ROOT, RELEASE)}/`);
