// Canonical 4-Body / 4-Joint Motor-Driven Crank-Slider Mechanism Builder (Stage 3 Task 8).
// Pure module (no React/Three/store imports) so frontend UI and Node tests share the exact topology.

import { MATERIAL_LIBRARY, getMaterial } from './materials.js';

export function createCrankSliderAssembly({
  crankRadiusM = 0.05,
  rodLengthM = 0.15,
  rodWidthM = 0.022,
  rodThicknessM = 0.012,
  crankSpeedRadS = 10.0,
  maxTorqueNm = 50.0,
  pistonGuideMaxForceN = 5000.0,
  materialId = 'steel',
} = {}) {
  const mat = getMaterial(materialId) || MATERIAL_LIBRARY.steel;
  const rho = mat.density;

  const crankWidth = 0.016;
  const crankThick = 0.016;
  const crankMass = Math.max(0.05, rho * crankRadiusM * crankWidth * crankThick);
  const rodMass = Math.max(0.05, rho * rodLengthM * rodWidthM * rodThicknessM);
  const pistonMat = MATERIAL_LIBRARY.aluminum;
  const pistonSide = 0.03;
  const pistonMass = Math.max(0.05, pistonMat.density * pistonSide * pistonSide * pistonSide);

  const shapes3D = [
    {
      id: 'ground',
      name: 'Ground Frame',
      type: 'cube',
      position: [0.0, 0.0, 0.0],
      rotation: [0.0, 0.0, 0.0],
      scale: [1, 1, 1],
      params: { width: 0.5, height: 0.04, depth: 0.1 },
      material_id: 'cast_iron',
      color: MATERIAL_LIBRARY.cast_iron.color,
      mass: 0,
      restitution: 0.2,
      friction: 0.3,
      isStatic: true,
      visible: true,
    },
    {
      id: 'crank',
      name: 'Crank Arm',
      type: 'cube',
      position: [0.5 * crankRadiusM, 0.0, 0.0],
      rotation: [0.0, 0.0, 0.0],
      scale: [1, 1, 1],
      params: { width: crankRadiusM, height: crankWidth, depth: crankThick },
      material_id: materialId,
      color: mat.color,
      mass: Number(crankMass.toFixed(6)),
      restitution: mat.restitution,
      friction: mat.dynamic_friction,
      isStatic: false,
      visible: true,
    },
    {
      id: 'conrod',
      name: 'Connecting Rod',
      type: 'cube',
      position: [crankRadiusM + 0.5 * rodLengthM, 0.0, 0.0],
      rotation: [0.0, 0.0, 0.0],
      scale: [1, 1, 1],
      params: { width: rodLengthM, height: rodWidthM, depth: rodThicknessM },
      material_id: materialId,
      color: mat.color,
      mass: Number(rodMass.toFixed(6)),
      restitution: mat.restitution,
      friction: mat.dynamic_friction,
      isStatic: false,
      visible: true,
    },
    {
      id: 'piston',
      name: 'Piston',
      type: 'cube',
      position: [crankRadiusM + rodLengthM, 0.0, 0.0],
      rotation: [0.0, 0.0, 0.0],
      scale: [1, 1, 1],
      params: { width: pistonSide, height: pistonSide, depth: pistonSide },
      material_id: 'aluminum',
      color: MATERIAL_LIBRARY.aluminum.color,
      mass: Number(pistonMass.toFixed(6)),
      restitution: MATERIAL_LIBRARY.aluminum.restitution,
      friction: MATERIAL_LIBRARY.aluminum.dynamic_friction,
      isStatic: false,
      visible: true,
    },
  ];

  const constraints = [
    {
      id: 'j_crank_ground',
      type: 'revolute',
      targetA: 'crank',
      targetB: 'ground',
      pivotA: { x: -0.5 * crankRadiusM, y: 0, z: 0 },
      pivotB: { x: 0, y: 0, z: 0 },
      axis: { x: 0, y: 0, z: 1 },
      motorEnabled: true,
      targetAngularVelocityRadS: crankSpeedRadS,
      maxTorqueNm,
    },
    {
      id: 'j_crank_rod',
      type: 'revolute',
      targetA: 'conrod',
      targetB: 'crank',
      pivotA: { x: -0.5 * rodLengthM, y: 0, z: 0 },
      pivotB: { x: 0.5 * crankRadiusM, y: 0, z: 0 },
      axis: { x: 0, y: 0, z: 1 },
      motorEnabled: false,
    },
    {
      id: 'j_rod_piston',
      type: 'revolute',
      targetA: 'piston',
      targetB: 'conrod',
      pivotA: { x: 0, y: 0, z: 0 },
      pivotB: { x: 0.5 * rodLengthM, y: 0, z: 0 },
      axis: { x: 0, y: 0, z: 1 },
      motorEnabled: false,
    },
    {
      id: 'j_piston_ground',
      type: 'prismatic',
      targetA: 'piston',
      targetB: 'ground',
      pivotA: { x: 0, y: 0, z: 0 },
      pivotB: { x: 0, y: 0, z: 0 },
      axis: { x: 1, y: 0, z: 0 },
      motorEnabled: false,
      targetLinearVelocityMps: 0,
      maxForceN: pistonGuideMaxForceN,
    },
  ];

  const boundaryConditions = [
    {
      id: 'bc_conrod_default',
      targetBodyId: 'conrod',
      mode: 'pinned_bore_quasistatic',
      constrainedBore: 'small_end_bore',
      loadedBore: 'big_end_bore',
    },
  ];

  const simulationSettings = {
    gravity: { x: 0, y: 9.81, z: 0 }, // Legacy store convention (down-positive)
    timeStep: 0.001,
    subSteps: 1,
    solverIterations: 40,
    airResistance: 0.0,
    timeScale: 1.0,
  };

  return { shapes3D, constraints, boundaryConditions, simulationSettings };
}
