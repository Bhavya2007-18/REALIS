// Pure canonical payload builder for POST /simulate (no React, store, or Vite env imports).
// Projects authoritative shapes3D[], 2D objects[], constraints[], and simulationSettings
// into SI-unit, right-handed Y-up payloads expected by tools/server.py.

import { geometryFromShape3D, transformFromShape3D } from './geometry.js';
import { gravityFromLegacyStore } from './units.js';
import { normalizeDraftToSimObject } from '../utils/draftEntityAdapter.js';

/**
 * Build a validated /simulate request payload from editor state.
 * @param {object} params
 * @returns {object}
 */
export function buildSimulationPayload({
  shapes3D = [],
  objects = [],
  constraints = [],
  simulationSettings = {},
  duration = 3.0,
  backend = 'auto',
} = {}) {
  const activeShapes = (shapes3D || []).filter(s => s && s.id);
  const converted2DObjects = (objects || [])
    .filter(o => o && !['ruler', 'dimension'].includes(o.type))
    .map(o => normalizeDraftToSimObject(o))
    .filter(Boolean);

  const formatted3DObjects = activeShapes.map(shape => {
    const canonGeo = geometryFromShape3D(shape);
    const canonTx = transformFromShape3D(shape);
    const pos = Array.isArray(shape.position)
      ? canonTx.position
      : (shape.position && typeof shape.position === 'object'
          ? { x: Number(shape.position.x ?? 0), y: Number(shape.position.y ?? 0), z: Number(shape.position.z ?? 0) }
          : canonTx.position);
    const rot = Array.isArray(shape.rotation)
      ? canonTx.rotation
      : (shape.rotation && typeof shape.rotation === 'object'
          ? { x: Number(shape.rotation.x ?? 0), y: Number(shape.rotation.y ?? 0), z: Number(shape.rotation.z ?? 0) }
          : canonTx.rotation);
    const dims = Array.isArray(shape.dimensions)
      ? { x: shape.dimensions[0] ?? 1, y: shape.dimensions[1] ?? 1, z: shape.dimensions[2] ?? 1 }
      : canonGeo.dimensions;

    const initVel = Array.isArray(shape.physics?.initialVelocity)
      ? { x: shape.physics.initialVelocity[0] ?? 0, y: shape.physics.initialVelocity[1] ?? 0, z: shape.physics.initialVelocity[2] ?? 0 }
      : (shape.initialVelocity || shape.velocity || { x: 0, y: 0, z: 0 });
    const initAngVel = Array.isArray(shape.physics?.initialAngularVelocity)
      ? { x: shape.physics.initialAngularVelocity[0] ?? 0, y: shape.physics.initialAngularVelocity[1] ?? 0, z: shape.physics.initialAngularVelocity[2] ?? 0 }
      : (shape.initialAngularVelocity || { x: 0, y: 0, z: 0 });

    return {
      id: shape.id,
      geometry: {
        id: shape.id,
        type: canonGeo.kind === 'sphere' ? 'sphere' : canonGeo.kind === 'cylinder' ? 'cylinder' : canonGeo.kind === 'plane' ? 'plane' : 'box',
        position: pos,
        rotation: rot,
        dimensions: dims,
      },
      physics: {
        mass: shape.physics?.mass ?? shape.mass ?? 1.0,
        restitution: shape.physics?.restitution ?? shape.restitution ?? 0.5,
        friction: shape.physics?.friction ?? shape.friction ?? 0.3,
        is_static: Boolean(shape.physics?.isStatic ?? shape.isStatic ?? false),
        initial_velocity: initVel,
        initial_angular_velocity: initAngVel,
      },
    };
  });

  const formatted2DObjects = converted2DObjects.map(obj => ({
    id: obj.id,
    geometry: {
      id: obj.id,
      type: obj.type === 'circle' ? 'sphere' : 'box',
      position: obj.position,
      rotation: obj.rotation || { x: 0, y: 0, z: 0 },
      dimensions: obj.dimensions,
    },
    physics: {
      mass: obj.physics.mass,
      restitution: obj.physics.restitution,
      friction: obj.physics.friction,
      is_static: Boolean(obj.physics.isStatic),
      initial_velocity: obj.physics.velocity || { x: 0, y: 0, z: 0 },
      initial_angular_velocity: { x: 0, y: 0, z: 0 },
    },
  }));

  const canonicalGravity = gravityFromLegacyStore(simulationSettings.gravity);

  const formattedConstraints = (constraints || []).map((con, idx) => ({
    id: con.id || `con_${idx}`,
    type: con.type ?? 'distance',
    target_a: con.targetA ?? con.objectA ?? con.bodyA ?? '',
    target_b: con.targetB ?? con.objectB ?? con.bodyB ?? null,
    distance: con.distance ?? 2.0,
    pivot_a: con.pivotA ?? con.anchorA ?? { x: 0, y: 0, z: 0 },
    pivot_b: con.pivotB ?? con.anchorB ?? { x: 0, y: 0, z: 0 },
    axis: con.axis ?? { x: 0, y: 0, z: 1 },
    angle_limit: con.angleLimit ?? null,
    min_limit: con.minLimit ?? null,
    max_limit: con.maxLimit ?? null,
    motor_enabled: Boolean(con.motorEnabled ?? false),
    target_velocity: Number(con.targetVelocity ?? 0),
    max_force: Number(con.maxForce ?? 1000),
    ...(con.targetLinearVelocityMps != null || con.target_linear_velocity_mps != null
      ? { target_linear_velocity_mps: Number(con.targetLinearVelocityMps ?? con.target_linear_velocity_mps) }
      : {}),
    ...(con.maxForceN != null || con.max_force_N != null
      ? { max_force_N: Number(con.maxForceN ?? con.max_force_N) }
      : {}),
    ...(con.targetAngularVelocityRadS != null || con.target_angular_velocity_rad_s != null
      ? { target_angular_velocity_rad_s: Number(con.targetAngularVelocityRadS ?? con.target_angular_velocity_rad_s) }
      : {}),
    ...(con.maxTorqueNm != null || con.max_torque_Nm != null
      ? { max_torque_Nm: Number(con.maxTorqueNm ?? con.max_torque_Nm) }
      : {}),
  })).filter(c => c.target_a);

  return {
    gravity: canonicalGravity,
    time_step: simulationSettings.timeStep ?? 0.01,
    duration,
    sub_steps: Math.max(1, simulationSettings.subSteps ?? 4),
    air_resistance: simulationSettings.airResistance ?? 0.0,
    backend,
    objects: [...formatted3DObjects, ...formatted2DObjects],
    constraints: formattedConstraints,
  };
}
