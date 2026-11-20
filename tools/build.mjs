#!/usr/bin/env node
/**
 * Build the deployable static site into release/.
 *
 * Steps:
 *   1. cargo build the Rust engine for wasm32-unknown-unknown (release)
 *   2. wasm-bindgen --target web into web/pkg/
 *   3. Copy web/{index.html,styles.css,js,pkg} into release/
 *   4. Emit release/jungle-standalone.html — a single file with the JS,
 *      CSS and WASM (base64) inlined; works from file:// with no server.
 *
 * The release/ folder is the Cloudflare Pages deploy root: everything in it
 * is static, and jungle-standalone.html is the file://-friendly entry point.
 */
import { execFileSync } from 'node:child_process';
import {
  cpSync,
  mkdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
  existsSync,
  readdirSync,
  statSync,
} from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { homedir } from 'node:os';

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)));
const WEB = join(ROOT, 'web');
const ENGINE = join(WEB, 'engine');
const PKG = join(WEB, 'pkg');
const RELEASE = join(ROOT, 'release');

const isWindows = process.platform === 'win32';
const cargoBin = join(homedir(), '.cargo', 'bin', isWindows ? 'cargo.exe' : 'cargo');
const wasmBindgenBin = join(homedir(), '.cargo', 'bin', isWindows ? 'wasm-bindgen.exe' : 'wasm-bindgen');
const cargo = existsSync(cargoBin) ? cargoBin : 'cargo';
const wasmBindgen = existsSync(wasmBindgenBin) ? wasmBindgenBin : 'wasm-bindgen';

function run(cmd, args, opts = {}) {
  console.log(`$ ${cmd} ${args.join(' ')}`);
  execFileSync(cmd, args, { stdio: 'inherit', cwd: ROOT, ...opts });
}

// Wraps a classic-script body in an isolated scope factory. The standalone
// build concatenates many scripts into one <script>, so each body gets its
// own function scope to avoid identifier collisions between modules and the
// wasm-bindgen glue (which reuses names like `wasm`, `exports`, ...). The
// factory is NOT invoked here — the bottom of the bundle calls it.
function iife(name, params, body) {
  return `const ${name} = (${params.join(', ')}) => {\n${body}\n};`;
}

function copyDirFiltered(src, dest) {
  mkdirSync(dest, { recursive: true });
  for (const entry of readdirSync(src)) {
    const s = join(src, entry);
    const d = join(dest, entry);
    if (statSync(s).isDirectory()) {
      copyDirFiltered(s, d);
    } else if (!entry.endsWith('.ts')) {
      cpSync(s, d);
    }
  }
}

// ── 1. cargo build
run(cargo, ['build', '--release', '--target', 'wasm32-unknown-unknown', '--manifest-path', join(ENGINE, 'Cargo.toml')]);

// ── 2. wasm-bindgen
rmSync(PKG, { recursive: true, force: true });
mkdirSync(PKG, { recursive: true });
run(wasmBindgen, [
  '--target', 'web',
  '--out-dir', PKG,
  '--out-name', 'jungle_engine',
  join(ENGINE, 'target', 'wasm32-unknown-unknown', 'release', 'jungle_engine.wasm'),
]);

// ── 3. assemble release/
for (const name of ['index.html', 'styles.css', 'js', 'pkg']) {
  const target = join(RELEASE, name);
  rmSync(target, { recursive: true, force: true });
  const src = join(WEB, name);
  if (statSync(src).isDirectory()) {
    copyDirFiltered(src, target);
  } else {
    cpSync(src, target);
  }
}

// ── 4. standalone single-file build
// Normalize CRLF -> LF so line-anchored regexes work regardless of how the
// source files were checked out.
const read = (p) => readFileSync(p, 'utf8').replace(/\r\n/g, '\n');
const html = read(join(WEB, 'index.html'));
const css = read(join(WEB, 'styles.css'));
const wasm = readFileSync(join(PKG, 'jungle_engine_bg.wasm'));

// Turn the wasm-bindgen ES module glue into a classic-script factory. The
// factory is invoked on the main thread and again inside the worker (workers
// cannot see main-thread globals). `export class JungleEngine` -> class decl.
const glue = read(join(PKG, 'jungle_engine.js'))
  // Drop the export lists; the factory returns the bindings itself.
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

// Each module body is wrapped in its own function scope; the pieces wire
// themselves together through the globals installed below, mirroring the ES
// module graph. This avoids identifier collisions between modules and the
// wasm-bindgen glue (which reuses names like `wasm`, `module`, `wasmModule`).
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
// The dynamic import of the engine glue resolves to the main-thread module.
const mainBody = read(join(WEB, 'js', 'main.js'))
  .replace(/^import \{ Board \} from '\.\/board\.js';\n/m, '')
  .replace(/^import \{ play, setSoundEnabled, unlockAudio \} from '\.\/audio\.js';\n/m, '')
  .replace(/^import \{ loadSettings, saveSetting \} from '\.\/storage\.js';\n/m, '')
  .replace(/import\('\.\.\/pkg\/jungle_engine\.js'\)/g, 'Promise.resolve(jungleEngine)')
  .replace(/new URL\('\.\.\/pkg\/jungle_engine_bg\.wasm', import\.meta\.url\)/g, "'jungle_engine_bg.wasm'")
  .replace(/new URL\('\.\/worker\.js', import\.meta\.url\)/g, '__JUNGLE_WORKER_URL');
// main.js becomes a factory (not an IIFE): it is invoked at the bottom of the
// bundle with the module namespaces, mirroring the ES-module imports.
const mainJs = [
  'const startApp = ({ Board }, { play, setSoundEnabled, unlockAudio }, { loadSettings, saveSetting }, jungleEngine) => {',
  mainBody,
  '};',
].join('\n');

// worker.js: workers cannot see main-thread globals, so the factory is inlined
// inside the worker source and invoked there.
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
  throw new Error('standalone substitution failed — index.html structure changed?');
}
// The concatenated classic script must parse as one program.
new Function(standaloneJs);

const standalonePath = join(RELEASE, 'jungle-standalone.html');
writeFileSync(standalonePath, standalone);

// Sanity: no external references in the deployable artifacts.
const external = /https?:\/\/[^"'\s)]+|src="\/\/|href="\/\/|url\(\s*['"]?https?:/i;
const allowed = /veryspecial\.us|en\.wikipedia\.org|docs\.seekr\.com/;
for (const file of ['index.html', 'jungle-standalone.html', 'styles.css',
  ...readdirSync(join(RELEASE, 'js')).map((f) => `js/${f}`)]) {
  const content = read(join(RELEASE, file));
  const match = content.match(external);
  if (match && !allowed.test(match[0])) {
    console.warn(`warning: possible external reference in ${file}: ${match[0]}`);
  }
}

const kb = (n) => (n / 1024).toFixed(1);
console.log('\nrelease/ assembled:');
console.log(`  jungle-standalone.html  ${kb(statSync(standalonePath).size)} KB (single file, file:// ready)`);
console.log(`  index.html + js/ + pkg/ (${kb(wasm.length)} KB wasm) — static site`);
console.log(`  path: ${relative(ROOT, RELEASE)}/`);
