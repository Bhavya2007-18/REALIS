// Frontend facade for the REALIS double-precision WASM simulation worker.
// Provides interactive 60 FPS preview runs without blocking the UI thread.
// Never fabricates results: if `public/wasm/realis_sim.js` is not built, rejects cleanly.

let _worker = null;
let _reqId = 1;
const _pending = new Map();

function ensureWorker() {
  if (_worker) return _worker;
  if (typeof Worker === 'undefined') {
    throw new Error('Web Workers are not supported in this runtime.');
  }
  _worker = new Worker(new URL('../workers/wasmSimWorker.js', import.meta.url), {
    type: 'module'
  });
  _worker.onmessage = (event) => {
    const { id, ok, result, error } = event.data || {};
    const entry = _pending.get(id);
    if (!entry) return;
    _pending.delete(id);
    if (ok) entry.resolve(result);
    else entry.reject(new Error(error || 'WASM simulation worker failed'));
  };
  _worker.onerror = (err) => {
    for (const [, entry] of _pending) {
      entry.reject(new Error(err?.message || 'WASM worker crashed'));
    }
    _pending.clear();
    _worker = null;
  };
  return _worker;
}

function sendWorkerMessage(type, payload, wasmJsUrl = '/wasm/realis_sim.js') {
  return new Promise((resolve, reject) => {
    try {
      const worker = ensureWorker();
      const id = _reqId++;
      _pending.set(id, { resolve, reject });
      worker.postMessage({ id, type, payload, wasmJsUrl });
    } catch (err) {
      reject(err);
    }
  });
}

export async function probeWasmEngine(wasmJsUrl = '/wasm/realis_sim.js') {
  try {
    return await sendWorkerMessage('probe', null, wasmJsUrl);
  } catch (err) {
    return { available: false, reason: err?.message || String(err) };
  }
}

export async function runWasmSimulation(request, wasmJsUrl = '/wasm/realis_sim.js') {
  return sendWorkerMessage('simulate', request, wasmJsUrl);
}
