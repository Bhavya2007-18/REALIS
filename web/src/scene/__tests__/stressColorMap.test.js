// Stress Colormap & Static Yield Safety Ratio Tests (Stage 4 Task 11).
// Run with: cd web && node --test src/scene/__tests__/stressColorMap.test.js

import test from 'node:test';
import assert from 'node:assert/strict';

import {
  paToMPa,
  mapStressToRGB,
  evaluateStaticYieldMargin,
} from '../stressColorMap.js';

test('paToMPa converts SI Pascals to Megapascals safely', () => {
  assert.equal(paToMPa(250e6), 250);
  assert.equal(paToMPa(0), 0);
  assert.equal(paToMPa(NaN), 0);
});

test('mapStressToRGB handles normal, degenerate min===max, and NaN inputs safely', () => {
  const low = mapStressToRGB(0, 0, 100);
  const high = mapStressToRGB(100, 0, 100);
  assert.notDeepEqual(low, high);
  for (const ch of [...low, ...high]) {
    assert.ok(ch >= 0 && ch <= 1);
  }

  // Degenerate min == max must never divide by zero or emit NaN
  const flat = mapStressToRGB(50, 50, 50);
  assert.ok(flat.every(Number.isFinite));

  // NaN input emits neutral gray
  assert.deepEqual(mapStressToRGB(NaN, 0, 100), [0.5, 0.5, 0.5]);
});

test('evaluateStaticYieldMargin uses user-configurable target and explicit non-certification scope', () => {
  const mPass = evaluateStaticYieldMargin(100e6, 300e6, 2.5);
  assert.equal(mPass.ratio, 3.0);
  assert.equal(mPass.meetsUserTarget, true);
  assert.match(mPass.label, /Static Yield Safety Ratio/i);
  assert.match(mPass.scopeNotice, /fatigue|buckling/i);

  const mFail = evaluateStaticYieldMargin(200e6, 300e6, 2.5);
  assert.equal(mFail.ratio, 1.5);
  assert.equal(mFail.meetsUserTarget, false);
});
