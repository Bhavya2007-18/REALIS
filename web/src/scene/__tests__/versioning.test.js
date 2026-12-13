// Dependency-Graph SHA-256 Versioning & Selective Staleness Tests (Stage 1 Task 1).
// Run with: cd web && node --test src/scene/__tests__/versioning.test.js

import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { sha256Hex } from '../sha256.js';
import {
  canonicalJson,
  normalizeNumber,
  computeDependencyHashes,
  computeResultHash,
  computeStaleDomains
} from '../versioning.js';
import { buildCanonicalScene } from '../buildCanonicalScene.js';
import { MATERIAL_LIBRARY } from '../materials.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FIXTURE_PATH = path.resolve(__dirname, '../../../../tests/fixtures/canonical_crank_slider_scene.json');

function loadFixture() {
  return JSON.parse(fs.readFileSync(FIXTURE_PATH, 'utf8'));
}

// ── Pure SHA-256 NIST FIPS 180-4 vectors ──────────────────────────────

test('sha256Hex matches NIST FIPS 180-4 test vectors and node:crypto', () => {
  assert.equal(
    sha256Hex(''),
    'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
  );
  assert.equal(
    sha256Hex('abc'),
    'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
  );
  const longMsg = 'abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq';
  assert.equal(
    sha256Hex(longMsg),
    '248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1'
  );
  const utf8Sample = 'REALIS crank–slider σ_vonMises ≤ 310 MPa';
  assert.equal(
    sha256Hex(utf8Sample),
    crypto.createHash('sha256').update(utf8Sample, 'utf8').digest('hex')
  );
});

test('normalizeNumber & canonicalJson produce deterministic canonical output', () => {
  assert.equal(normalizeNumber(-0), '0');
  assert.equal(normalizeNumber(0), '0');
  assert.equal(normalizeNumber(7850), '7850');
  assert.equal(normalizeNumber(205e9), '205000000000');
  assert.equal(normalizeNumber(-9.81), '-9.81');
  assert.equal(normalizeNumber(0.016), '1.6e-2');
  assert.equal(canonicalJson({ b: 1, a: -0, c: undefined }), '{"a":0,"b":1}');
});

// ── Review Focus #1: Selective Dependency-Graph Invalidation ──────────

test('changing rod dimension invalidates mesh, multibody, and fem', () => {
  const base = loadFixture();
  const baseHashes = computeDependencyHashes(base);

  const edited = loadFixture();
  edited.objects.find((o) => o.id === 'conrod').geometry.dimensions.y = 0.008;
  edited.objects.find((o) => o.id === 'conrod').geometry.parameters.height = 0.008;
  const nextHashes = computeDependencyHashes(edited);

  assert.notEqual(nextHashes.geometry_hash, baseHashes.geometry_hash);
  assert.notEqual(nextHashes.mesh_hash, baseHashes.mesh_hash);
  assert.equal(nextHashes.material_structural_hash, baseHashes.material_structural_hash);

  const stale = computeStaleDomains(nextHashes, { dependency_hashes: baseHashes });
  assert.equal(stale.mesh, true);
  assert.equal(stale.multibody, true);
  assert.equal(stale.fem, true);
});

test('changing material density invalidates multibody and fem, keeping mesh valid', () => {
  const base = loadFixture();
  const baseHashes = computeDependencyHashes(base);

  const edited = loadFixture();
  edited.materials[0].density = 2700;
  const nextHashes = computeDependencyHashes(edited);

  assert.notEqual(nextHashes.material_mass_hash, baseHashes.material_mass_hash);
  assert.equal(nextHashes.geometry_hash, baseHashes.geometry_hash);
  assert.equal(nextHashes.material_structural_hash, baseHashes.material_structural_hash);

  const stale = computeStaleDomains(nextHashes, { dependency_hashes: baseHashes });
  assert.equal(stale.mesh, false);
  assert.equal(stale.multibody, true);
  assert.equal(stale.fem, true);
});

test('changing Young modulus invalidates FEM ONLY, keeping mesh and multibody valid', () => {
  const base = loadFixture();
  const baseHashes = computeDependencyHashes(base);

  const edited = loadFixture();
  edited.materials[0].youngsModulusPa = 69e9;
  const nextHashes = computeDependencyHashes(edited);

  assert.notEqual(nextHashes.material_structural_hash, baseHashes.material_structural_hash);
  assert.equal(nextHashes.material_mass_hash, baseHashes.material_mass_hash);
  assert.equal(nextHashes.geometry_hash, baseHashes.geometry_hash);
  assert.equal(nextHashes.mesh_hash, baseHashes.mesh_hash);

  const stale = computeStaleDomains(nextHashes, { dependency_hashes: baseHashes });
  assert.equal(stale.mesh, false);
  assert.equal(stale.multibody, false);
  assert.equal(stale.fem, true);
});

test('changing motor speed invalidates multibody and fem, keeping mesh valid', () => {
  const base = loadFixture();
  const baseHashes = computeDependencyHashes(base);

  const edited = loadFixture();
  edited.constraints[0].parameters.target_angular_velocity_rad_s = 25.0;
  const nextHashes = computeDependencyHashes(edited);

  assert.notEqual(nextHashes.constraints_hash, baseHashes.constraints_hash);
  assert.equal(nextHashes.geometry_hash, baseHashes.geometry_hash);

  const stale = computeStaleDomains(nextHashes, { dependency_hashes: baseHashes });
  assert.equal(stale.mesh, false);
  assert.equal(stale.multibody, true);
  assert.equal(stale.fem, true);
});

test('changing render color, visibility, name, or updatedAt invalidates NOTHING', () => {
  const base = loadFixture();
  const baseHashes = computeDependencyHashes(base);

  const edited = loadFixture();
  edited.objects[0].appearance.color = '#ff00aa';
  edited.objects[0].visible = false;
  edited.objects[0].name = 'Renamed Crank';
  edited.metadata.updatedAt = '2026-12-13T12:00:00.000Z';
  const nextHashes = computeDependencyHashes(edited);

  assert.deepEqual(nextHashes, baseHashes);

  const stale = computeStaleDomains(nextHashes, { dependency_hashes: baseHashes });
  assert.equal(stale.mesh, false);
  assert.equal(stale.multibody, false);
  assert.equal(stale.fem, false);
  assert.deepEqual(stale.reasons, []);
});

test('buildCanonicalScene integrates cleanly with computeDependencyHashes & computeResultHash', () => {
  const state = {
    objects: [],
    shapes3D: [
      {
        id: 'rod1',
        type: 'cube',
        position: [0, 0, 0],
        rotation: [0, 0, 0],
        scale: [1, 1, 1],
        params: { width: 0.15, height: 0.012, depth: 0.012 },
        material_id: 'steel',
        color: '#9ca3af',
        mass: 0.17
      }
    ],
    constraints: [],
    materials: { steel: { ...MATERIAL_LIBRARY.steel } },
    simulationSettings: { gravity: { x: 0, y: 9.81, z: 0 }, timeStep: 0.001, solverIterations: 20 }
  };

  const hashesA = computeDependencyHashes(buildCanonicalScene(state));
  state.shapes3D[0].color = '#123456';
  const hashesB = computeDependencyHashes(buildCanonicalScene(state));

  assert.deepEqual(hashesA, hashesB);
  for (const val of Object.values(hashesA)) {
    assert.match(val, /^[0-9a-f]{64}$/);
  }
  assert.match(computeResultHash('mesh', hashesA), /^[0-9a-f]{64}$/);
  assert.match(computeResultHash('multibody', hashesA), /^[0-9a-f]{64}$/);
  assert.match(computeResultHash('fem', hashesA), /^[0-9a-f]{64}$/);
});
