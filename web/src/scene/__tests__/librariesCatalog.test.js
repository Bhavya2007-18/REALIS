// Frontend unit tests for REALIS Libraries API service and filtering.
// Run with: cd web && node --test src/scene/__tests__/librariesCatalog.test.js

import test from 'node:test';
import assert from 'node:assert/strict';

import {
  FALLBACK_COMPONENTS,
  FALLBACK_PHYSICS_LABS,
  fetchLibrariesCatalog,
  filterLibraryItems,
  isDemoLoadLab,
} from '../../services/librariesApi.js';

test('fallback libraries catalog exposes all physics labs and 3D components', () => {
  assert.ok(FALLBACK_PHYSICS_LABS.length >= 10);
  assert.ok(FALLBACK_COMPONENTS.length >= 5);

  const ids = new Set(FALLBACK_PHYSICS_LABS.map((l) => l.id));
  assert.ok(ids.has('v6_engine_simulation'));
  assert.ok(ids.has('revolute_crank_slider'));
  assert.ok(ids.has('elastic_inelastic_collision'));
});

test('filterLibraryItems matches across name, category, and material', () => {
  const pendulums = filterLibraryItems(FALLBACK_PHYSICS_LABS, 'pendulum');
  assert.deepEqual(
    pendulums.map((l) => l.id),
    ['single_pendulum', 'double_pendulum'],
  );

  const steelParts = filterLibraryItems(FALLBACK_COMPONENTS, 'steel');
  assert.ok(steelParts.length >= 2);
});

test('isDemoLoadLab distinguishes 3D demo labs from standalone preset labs', () => {
  assert.equal(isDemoLoadLab({ id: 'v6_engine_simulation', load_mode: 'demo' }), true);
  assert.equal(isDemoLoadLab({ id: 'revolute_crank_slider', load_mode: 'demo' }), true);
  assert.equal(isDemoLoadLab({ id: 'free_fall', load_mode: 'preset' }), false);
  assert.equal(isDemoLoadLab({ id: 'elastic_inelastic_collision', load_mode: 'preset' }), false);
});

test('fetchLibrariesCatalog uses backend payload when online and falls back honestly when offline', async () => {
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => ({
      ok: true,
      json: async () => ({
        group: 'libraries',
        physics_labs: [{ id: 'custom_lab', name: 'Custom Lab', load_mode: 'preset' }],
        components: [{ id: 'custom_part', name: 'Custom Part', material: 'titanium' }],
      }),
    });

    const online = await fetchLibrariesCatalog({ baseUrl: 'http://localhost:8000' });
    assert.equal(online.source, 'backend');
    assert.equal(online.physicsLabs[0].id, 'custom_lab');
    assert.equal(online.components[0].id, 'custom_part');

    globalThis.fetch = async () => {
      throw new Error('ECONNREFUSED');
    };

    const offline = await fetchLibrariesCatalog({ baseUrl: 'http://localhost:8000' });
    assert.equal(offline.source, 'offline_fallback');
    assert.equal(offline.physicsLabs.length, FALLBACK_PHYSICS_LABS.length);
    assert.equal(offline.components.length, FALLBACK_COMPONENTS.length);
    assert.match(offline.error, /ECONNREFUSED/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
