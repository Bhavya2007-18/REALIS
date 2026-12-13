// Node.js WASM parity runner invoked by `tests/python/test_native_wasm_parity.py`.
// Reads a JSON simulation request from stdin, executes `realis_sim.js` (Emscripten WASM f64)
// via the exact shared marshaler in `web/src/workers/wasmSimWorker.js`, and prints JSON to stdout.

import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { runWasmSimulationOnModule } from '../../web/src/workers/wasmSimWorker.js';

const wasmJsPath = process.argv[2];
if (!wasmJsPath || !fs.existsSync(wasmJsPath)) {
  console.error(`WASM artifact not found: ${wasmJsPath || '(missing arg)'}`);
  process.exit(2);
}

const rawInput = fs.readFileSync(0, 'utf8');
const request = JSON.parse(rawInput);

const modFactoryExport = await import(pathToFileURL(path.resolve(wasmJsPath)).href);
const factory = modFactoryExport.default || modFactoryExport.createRealisSim;
if (typeof factory !== 'function') {
  console.error('realis_sim.js did not export createRealisSim');
  process.exit(3);
}

const mod = await factory();
const result = runWasmSimulationOnModule(mod, request);
process.stdout.write(JSON.stringify(result));
