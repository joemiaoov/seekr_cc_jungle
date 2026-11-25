let engine = null;

function reply(reqId, msg) {
  const out = { ...msg };
  if (reqId !== undefined) out.reqId = reqId;
  self.postMessage(out);
}

self.onmessage = async (event) => {
  const msg = event.data || {};
  const reqId = msg.reqId;
  try {
    switch (msg.type) {
      case 'init': {
        const module = await import('../pkg/jungle_engine.js');
        if (msg.wasmBytes) {
          await module.default({ module_or_path: new Uint8Array(msg.wasmBytes) });
        } else {
          await module.default();
        }
        engine = new module.JungleEngine(msg.humanFirst !== false);
        reply(reqId, { type: 'ready' });
        return;
      }
      case 'newGame': {
        requireEngine();
        engine.reset(!!msg.humanFirst);
        reply(reqId, { type: 'state', state: JSON.parse(engine.state()) });
        return;
      }
      case 'apply': {
        requireEngine();
        const m = msg.move;
        const raw = engine.makeMove(m.from.col, m.from.row, m.to.col, m.to.row);
        if (raw == null) {
          reply(reqId, { type: 'error', message: 'Illegal move rejected by the engine.' });
          return;
        }
        reply(reqId, { type: 'state', state: JSON.parse(raw) });
        return;
      }
      case 'aiMove': {
        requireEngine();
        const result = JSON.parse(engine.aiMove(msg.difficulty || 'medium'));
        reply(reqId, { type: 'moved', move: result.move, state: result.state });
        return;
      }
      case 'undo': {
        requireEngine();
        const mode = msg.mode === 'one' ? 'ai' : 'human';
        const raw = engine.undo(mode);
        if (raw == null) {
          reply(reqId, { type: 'undo', undone: false });
          return;
        }
        reply(reqId, { type: 'undo', undone: true, state: JSON.parse(raw) });
        return;
      }
      default:
        reply(reqId, { type: 'error', message: `Unknown worker message: ${msg.type}` });
    }
  } catch (err) {
    reply(reqId, { type: 'error', message: String((err && err.message) || err) });
  }
};

function requireEngine() {
  if (!engine) throw new Error('Engine not initialized yet.');
}
