// Module worker that owns a JungleEngine WASM instance.
// Protocol (main thread -> worker):
//   { type: 'init', wasmBytes?: ArrayBuffer }   — load the engine (bytes = file://-safe path)
//   { type: 'newGame', humanFirst: boolean }
//   { type: 'apply', move: { from:{col,row}, to:{col,row} } }
//   { type: 'aiMove', difficulty: 'easy'|'medium'|'hard' }
// Responses (worker -> main thread):
//   { type: 'ready' } | { type: 'state', state } | { type: 'moved', move, state }
//   { type: 'error', message }
//
// When wasmBytes is omitted the worker falls back to a plain dynamic import
// (http(s) with the default fetch-based init). When it is provided — which is
// what the main thread always sends — the wasm module is instantiated
// directly from bytes so file:// works everywhere.

let engine = null;

self.onmessage = async (event) => {
  const msg = event.data || {};
  try {
    switch (msg.type) {
      case 'init': {
        const module = await import('../pkg/jungle_engine.js');
        if (msg.wasmBytes) {
          await module.default({ module_or_path: new Uint8Array(msg.wasmBytes) });
        } else {
          await module.default();
        }
        engine = new module.JungleEngine(true);
        self.postMessage({ type: 'ready' });
        return;
      }
      case 'newGame': {
        requireEngine();
        engine.reset(!!msg.humanFirst);
        self.postMessage({ type: 'state', state: JSON.parse(engine.state()) });
        return;
      }
      case 'apply': {
        requireEngine();
        const m = msg.move;
        const raw = engine.makeMove(m.from.col, m.from.row, m.to.col, m.to.row);
        if (raw == null || raw === undefined) {
          self.postMessage({ type: 'error', message: 'Illegal move rejected by the engine.' });
          return;
        }
        self.postMessage({ type: 'state', state: JSON.parse(raw) });
        return;
      }
      case 'aiMove': {
        requireEngine();
        const result = JSON.parse(engine.aiMove(msg.difficulty || 'medium'));
        self.postMessage({ type: 'moved', move: result.move, state: result.state });
        return;
      }
      default:
        self.postMessage({ type: 'error', message: `Unknown worker message: ${msg.type}` });
    }
  } catch (err) {
    self.postMessage({ type: 'error', message: String((err && err.message) || err) });
  }
};

function requireEngine() {
  if (!engine) throw new Error('Engine not initialized yet.');
}
