// Crank-Slider Joint Authoring & Selective Staleness Tests (Stage 3 Task 8).
// Run with: cd web && node --test src/scene/__tests__/jointAuthoring.test.js

import test from 'node:test';
import assert from 'node:assert/strict';

import { createCrankSliderAssembly } from '../crankSliderAssembly.js';
import { buildSimulationPayload } from '../buildSimulationPayload.js';
import { buildCanonicalScene } from '../buildCanonicalScene.js';
import { computeDependencyHashes, computeStaleDomains } from '../versioning.js';
import { MATERIAL_LIBRARY } from '../materials.js';

test('crank-slider canonical assembly builds valid 4-body/4-joint /simulate payload with separated units', () => {
  const asm = createCrankSliderAssembly({
    crankRadiusM: 0.05,
    rodLengthM: 0.15,
    rodThicknessM: 0.012,
    crankSpeedRadS: 10.0,
    maxTorqueNm: 50.0,
    pistonGuideMaxForceN: 4000.0,
  });

  assert.equal(asm.shapes3D.length, 4);
  assert.equal(asm.constraints.length, 4);

  const payload = buildSimulationPayload({
    shapes3D: asm.shapes3D,
    objects: [],
    constraints: asm.constraints,
    simulationSettings: asm.simulationSettings,
    duration: 1.5,
  });

  assert.equal(payload.objects.length, 4);
  assert.equal(payload.constraints.length, 4);

  const motorJoint = payload.constraints.find((c) => c.id === 'j_crank_ground');
  assert.equal(motorJoint.type, 'revolute');
  assert.equal(motorJoint.motor_enabled, true);
  assert.equal(motorJoint.target_angular_velocity_rad_s, 10.0);
  assert.equal(motorJoint.max_torque_Nm, 50.0);

  const pistonJoint = payload.constraints.find((c) => c.id === 'j_piston_ground');
  assert.equal(pistonJoint.type, 'prismatic');
  assert.equal(pistonJoint.max_force_N, 4000.0);
});

test('editing connecting-rod thickness invalidates mesh/multibody/fem while editing color invalidates nothing', () => {
  const asm = createCrankSliderAssembly({ rodThicknessM: 0.012 });
  const baseState = {
    objects: [],
    shapes3D: asm.shapes3D,
    constraints: asm.constraints,
    boundaryConditions: asm.boundaryConditions,
    materials: { ...MATERIAL_LIBRARY },
    simulationSettings: asm.simulationSettings,
  };
  const baseHashes = computeDependencyHashes(buildCanonicalScene(baseState));

  // Color edit -> nothing stale
  const colorEdited = {
    ...baseState,
    shapes3D: baseState.shapes3D.map((s) => (s.id === 'conrod' ? { ...s, color: '#ef4444' } : s)),
  };
  const colorHashes = computeDependencyHashes(buildCanonicalScene(colorEdited));
  const colorStale = computeStaleDomains(colorHashes, { dependency_hashes: baseHashes });
  assert.equal(colorStale.mesh, false);
  assert.equal(colorStale.multibody, false);
  assert.equal(colorStale.fem, false);

  // Thickness edit -> mesh, multibody, fem ALL stale
  const thickEdited = {
    ...baseState,
    shapes3D: baseState.shapes3D.map((s) =>
      s.id === 'conrod' ? { ...s, params: { ...s.params, depth: 0.008 } } : s
    ),
  };
  const thickHashes = computeDependencyHashes(buildCanonicalScene(thickEdited));
  const thickStale = computeStaleDomains(thickHashes, { dependency_hashes: baseHashes });
  assert.equal(thickStale.mesh, true);
  assert.equal(thickStale.multibody, true);
  assert.equal(thickStale.fem, true);

  // Structural modulus edit -> FEM ONLY stale
  const modEdited = {
    ...baseState,
    materials: {
      ...baseState.materials,
      steel: { ...baseState.materials.steel, youngs_modulus_pa: 69e9 },
    },
  };
  const modHashes = computeDependencyHashes(buildCanonicalScene(modEdited));
  const modStale = computeStaleDomains(modHashes, { dependency_hashes: baseHashes });
  assert.equal(modStale.mesh, false);
  assert.equal(modStale.multibody, false);
  assert.equal(modStale.fem, true);
});
