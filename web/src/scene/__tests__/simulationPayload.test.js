// Regression tests for canonical /simulate request payload generation.
// Run via: cd web && npm test

import test from 'node:test';
import assert from 'node:assert/strict';
import { buildSimulationPayload } from '../buildSimulationPayload.js';

test('buildSimulationPayload includes required geometry.id, params dimensions, rotation, and negated gravity', () => {
  const payload = buildSimulationPayload({
    shapes3D: [
      {
        id: 'crank_1',
        type: 'cube',
        position: [1, 2, 3],
        rotation: [0, 0, Math.PI / 4],
        scale: [1, 1, 1],
        params: { width: 4, height: 0.5, depth: 0.5 },
        mass: 2.5,
        restitution: 0.2,
        friction: 0.4,
        isStatic: false,
      },
    ],
    simulationSettings: { gravity: { x: 0, y: 9.81, z: 0 }, timeStep: 0.01, subSteps: 4 },
    duration: 2.0,
  });

  assert.equal(payload.gravity.y, -9.81);
  assert.equal(payload.objects.length, 1);
  const body = payload.objects[0];
  assert.equal(body.id, 'crank_1');
  assert.equal(body.geometry.id, 'crank_1');
  assert.deepEqual(body.geometry.dimensions, { x: 4, y: 0.5, z: 0.5 });
  assert.ok(Math.abs(body.geometry.rotation.z - Math.PI / 4) < 1e-6);
  assert.equal(body.physics.mass, 2.5);
});

test('buildSimulationPayload emits constraint.id and motor parameters and skips ruler/dimension annotations', () => {
  const payload = buildSimulationPayload({
    objects: [
      { id: 'r1', type: 'ruler', x1: 0, y1: 0, x2: 100, y2: 0 },
      { id: 'b1', type: 'rect', x: 0, y: 0, width: 20, height: 10, mass: 1 },
    ],
    constraints: [
      {
        type: 'hinge',
        objectA: 'b1',
        objectB: null,
        axis: { x: 0, y: 0, z: 1 },
        motorEnabled: true,
        targetVelocity: 5.0,
        maxForce: 250,
      },
    ],
  });

  assert.equal(payload.objects.length, 1);
  assert.equal(payload.objects[0].id, 'b1');
  assert.equal(payload.constraints.length, 1);
  const c = payload.constraints[0];
  assert.equal(c.id, 'con_0');
  assert.equal(c.target_a, 'b1');
  assert.equal(c.motor_enabled, true);
  assert.equal(c.target_velocity, 5.0);
  assert.equal(c.max_force, 250);
});
