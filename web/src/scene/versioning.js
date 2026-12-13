// Dependency-Graph SHA-256 Engineering Versioning.
//
// Guarantees byte-for-byte parity with Python (`tools/ir/versioning.py`) so the
// frontend and backend agree on every domain hash (`geometry_hash` .. `result_hash`)
// and selectively invalidate only affected downstream artifacts (mesh / multibody / FEM).
//
// Pure module: no THREE.js, React, or store imports.

import { sha256Hex } from './sha256.js';

/** UI / render-only keys excluded from all physical dependency hashes. */
const RENDER_ONLY_KEYS = new Set([
  'color', 'fill', 'stroke', 'roughness', 'metalness', 'appearance',
  'visible', 'selected', 'camera', 'updatedAt', 'createdAt', 'name',
  'layerId', 'activeLayerId', 'layers'
]);

/**
 * Dependency DAG mapping each engineering artifact domain to the upstream hashes
 * that invalidate it.
 *
 * - geometry/topology change  -> mesh, multibody, fem
 * - density / mass change     -> multibody, fem (mesh stays valid)
 * - Young's modulus / yield   -> fem ONLY (mesh & multibody stay valid)
 * - motor speed / joint edit  -> multibody, fem (mesh stays valid)
 * - render color / camera     -> NOTHING
 */
export const DOMAIN_DEPENDENCIES = Object.freeze({
  mesh: Object.freeze(['geometry_hash', 'topology_hash', 'mesh_hash']),
  multibody: Object.freeze([
    'geometry_hash',
    'material_mass_hash',
    'assembly_hash',
    'constraints_hash',
    'loads_hash',
    'solver_hash'
  ]),
  fem: Object.freeze([
    'geometry_hash',
    'topology_hash',
    'material_mass_hash',
    'material_structural_hash',
    'assembly_hash',
    'constraints_hash',
    'loads_hash',
    'boundary_conditions_hash',
    'mesh_hash',
    'solver_hash'
  ])
});

/**
 * Normalize a finite number identically in JS and Python:
 * - -0 / 0 -> "0"
 * - Exact safe integer -> decimal integer string ("7850", "200000000000")
 * - Non-integer finite float -> 12-significant-digit normalized scientific notation
 *   matching Python `f"{val:.11e}"` after stripping trailing mantissa zeros and
 *   normalizing exponent sign/leading zeros.
 */
export function normalizeNumber(n) {
  if (typeof n !== 'number' || !Number.isFinite(n)) return 'null';
  if (n === 0) return '0';
  if (Number.isInteger(n) && Math.abs(n) <= 9007199254740991) {
    return String(n);
  }
  const [rawMantissa, rawExp] = n.toExponential(11).split('e');
  const exp = parseInt(rawExp, 10);
  let mantissa = rawMantissa;
  if (mantissa.includes('.')) {
    mantissa = mantissa.replace(/0+$/, '').replace(/\.$/, '');
  }
  if (exp === 0) return mantissa;
  return `${mantissa}e${exp >= 0 ? '+' : ''}${exp}`;
}

/**
 * Deterministic canonical JSON string matching `tools/ir/versioning.py::canonical_json`.
 * Keys are sorted lexicographically, numbers normalized, `undefined` object properties omitted.
 * @param {any} value
 * @returns {string}
 */
export function canonicalJson(value) {
  if (value === null || value === undefined) return 'null';
  const t = typeof value;
  if (t === 'boolean') return value ? 'true' : 'false';
  if (t === 'number') return normalizeNumber(value);
  if (t === 'string') return JSON.stringify(value);
  if (Array.isArray(value)) {
    return `[${value.map((item) => canonicalJson(item)).join(',')}]`;
  }
  if (t === 'object') {
    const keys = Object.keys(value)
      .filter((k) => value[k] !== undefined)
      .sort();
    const parts = keys.map((k) => `${JSON.stringify(k)}:${canonicalJson(value[k])}`);
    return `{${parts.join(',')}}`;
  }
  return 'null';
}

function stripRenderFields(val) {
  if (val === null || val === undefined || typeof val !== 'object') return val;
  if (Array.isArray(val)) return val.map(stripRenderFields);
  const out = {};
  for (const k of Object.keys(val)) {
    if (RENDER_ONLY_KEYS.has(k) || val[k] === undefined) continue;
    out[k] = stripRenderFields(val[k]);
  }
  return out;
}

function sortById(items) {
  return [...items].sort((a, b) => {
    const sa = String(a?.id ?? '');
    const sb = String(b?.id ?? '');
    return sa < sb ? -1 : sa > sb ? 1 : 0;
  });
}

function simulableObjects(scene) {
  const list = Array.isArray(scene?.objects) ? scene.objects : [];
  return sortById(list.filter((o) => o && o.physical?.simulable !== false));
}

function numOrNull(v) {
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}

function hashSlice(domainTag, payload) {
  return sha256Hex(`${domainTag}:${canonicalJson(payload)}`);
}

/**
 * Compute all SHA-256 dependency-graph hashes for a canonical engineering scene.
 *
 * @param {object} canonicalScene - Output of `buildCanonicalScene(state)`.
 * @param {object} [opts] - Optional overrides `{ meshSettings, femSettings, boundaryConditions }`.
 * @returns {{
 *   geometry_hash: string,
 *   topology_hash: string,
 *   material_mass_hash: string,
 *   material_structural_hash: string,
 *   assembly_hash: string,
 *   constraints_hash: string,
 *   loads_hash: string,
 *   boundary_conditions_hash: string,
 *   mesh_hash: string,
 *   solver_hash: string
 * }}
 */
export function computeDependencyHashes(canonicalScene, opts = {}) {
  const scene = canonicalScene || {};
  const objects = simulableObjects(scene);
  const materials = sortById(Array.isArray(scene.materials) ? scene.materials : []);
  const constraints = sortById(Array.isArray(scene.constraints) ? scene.constraints : []);
  const forces = Array.isArray(scene.forces) ? scene.forces : [];
  const boundaryConditions = Array.isArray(opts.boundaryConditions)
    ? opts.boundaryConditions
    : (Array.isArray(scene.boundaryConditions) ? scene.boundaryConditions : []);
  const meshSettings = opts.meshSettings ?? scene.meshSettings ?? null;
  const femSettings = opts.femSettings ?? scene.femSettings ?? null;

  // 1. Geometry: exact solid/primitive dimensions & parameters (no pose, no color, no material).
  const geometryPayload = objects.map((o) => ({
    id: o.id ?? null,
    type: o.type ?? null,
    origin: o.origin ?? null,
    geometry: stripRenderFields(o.geometry || {})
  }));
  const geometry_hash = hashSlice('geometry', geometryPayload);

  // 2. Topology: B-Rep face/bore/STEP identifiers & geometry kind.
  const topologyPayload = objects.map((o) => ({
    id: o.id ?? null,
    kind: o.geometry?.kind ?? null,
    bores: stripRenderFields(o.geometry?.parameters?.bores ?? null),
    faces: stripRenderFields(o.geometry?.parameters?.faces ?? null),
    stepHash: o.geometry?.parameters?.stepHash ?? o.geometry?.stepHash ?? null
  }));
  const topology_hash = hashSlice('topology', topologyPayload);

  // 3. Material (mass & contact dynamics): density, restitution, friction, per-body mass/static flags.
  const materialMassPayload = {
    materials: materials.map((m) => ({
      id: m.id ?? null,
      density: numOrNull(m.density),
      restitution: numOrNull(m.restitution),
      staticFriction: numOrNull(m.staticFriction ?? m.static_friction),
      dynamicFriction: numOrNull(m.dynamicFriction ?? m.dynamic_friction)
    })),
    bodies: objects.map((o) => ({
      id: o.id ?? null,
      materialId: o.materialId ?? null,
      mass: numOrNull(o.physical?.mass),
      restitution: numOrNull(o.physical?.restitution),
      friction: numOrNull(o.physical?.friction),
      isStatic: Boolean(o.physical?.isStatic)
    }))
  };
  const material_mass_hash = hashSlice('material_mass', materialMassPayload);

  // 4. Material (structural FEM): Young's modulus, Poisson's ratio, yield strength & part bindings.
  const materialStructuralPayload = {
    materials: materials.map((m) => ({
      id: m.id ?? null,
      youngsModulusPa: numOrNull(m.youngsModulusPa ?? m.youngs_modulus_pa ?? m.youngsModulus),
      poissonsRatio: numOrNull(m.poissonsRatio ?? m.poissons_ratio),
      yieldStrengthPa: numOrNull(m.yieldStrengthPa ?? m.yield_strength_pa ?? m.yieldStrength)
    })),
    bindings: objects.map((o) => ({
      id: o.id ?? null,
      materialId: o.materialId ?? null
    }))
  };
  const material_structural_hash = hashSlice('material_structural', materialStructuralPayload);

  // 5. Assembly: spatial placement (position, rotation, scale) of parts.
  const assemblyPayload = objects.map((o) => ({
    id: o.id ?? null,
    transform: stripRenderFields(o.transform || {})
  }));
  const assembly_hash = hashSlice('assembly', assemblyPayload);

  // 6. Constraints & actuators: joint topology, anchors, axes, motor speeds & force/torque limits.
  const constraintsPayload = constraints.map((c) => ({
    id: c.id ?? null,
    type: c.type ?? null,
    objectA: c.objectA ?? null,
    objectB: c.objectB ?? null,
    parameters: stripRenderFields(c.parameters || {})
  }));
  const constraints_hash = hashSlice('constraints', constraintsPayload);

  // 7. Loads: gravity environment & external applied forces/torques.
  const loadsPayload = {
    environment: stripRenderFields(scene.environment || {}),
    forces: stripRenderFields(forces)
  };
  const loads_hash = hashSlice('loads', loadsPayload);

  // 8. Boundary conditions: FEM fixture/load-transfer mode & constrained surfaces.
  const boundary_conditions_hash = hashSlice(
    'boundary_conditions',
    stripRenderFields(boundaryConditions)
  );

  // 9. Mesh settings + geometry/topology inputs.
  const mesh_hash = hashSlice('mesh', {
    geometry_hash,
    topology_hash,
    settings: stripRenderFields(meshSettings)
  });

  // 10. Solver settings: fixed dt, subSteps, iterations, integrator, air resistance, FEM solver opts.
  const solver_hash = hashSlice('solver', {
    simulationSettings: stripRenderFields(scene.simulationSettings || {}),
    femSettings: stripRenderFields(femSettings)
  });

  return {
    geometry_hash,
    topology_hash,
    material_mass_hash,
    material_structural_hash,
    assembly_hash,
    constraints_hash,
    loads_hash,
    boundary_conditions_hash,
    mesh_hash,
    solver_hash
  };
}

/**
 * Compute the composite result hash for a specific solver domain ('mesh' | 'multibody' | 'fem').
 * @param {'mesh'|'multibody'|'fem'} domain
 * @param {Record<string, string>} depHashes
 * @returns {string}
 */
export function computeResultHash(domain, depHashes) {
  const keys = DOMAIN_DEPENDENCIES[domain];
  if (!keys) {
    throw new Error(`Unknown engineering domain "${domain}"`);
  }
  const subset = {};
  for (const k of keys) {
    subset[k] = depHashes?.[k] ?? null;
  }
  return hashSlice(`result:${domain}`, subset);
}

/**
 * Determine which engineering domains are stale compared to cached provenance hashes.
 *
 * Accepts either:
 *   - a flat hash map `{ geometry_hash, ... }` (representing the baseline snapshot), OR
 *   - a provenance object `{ dependency_hashes: {...} }`, OR
 *   - per-domain provenance `{ domains: { mesh: {...}, multibody: {...}, fem: {...} } }`.
 *
 * @param {Record<string, string>} currentHashes
 * @param {object|null|undefined} cachedProvenance
 * @returns {{ mesh: boolean, multibody: boolean, fem: boolean, reasons: string[] }}
 */
export function computeStaleDomains(currentHashes, cachedProvenance) {
  if (!cachedProvenance) {
    return {
      mesh: false,
      multibody: false,
      fem: false,
      reasons: []
    };
  }

  const reasons = [];
  const stale = { mesh: false, multibody: false, fem: false };

  for (const domain of ['mesh', 'multibody', 'fem']) {
    const baseline =
      cachedProvenance.domains?.[domain]?.dependency_hashes ??
      cachedProvenance.domains?.[domain] ??
      cachedProvenance.dependency_hashes ??
      cachedProvenance;

    if (!baseline || typeof baseline !== 'object') continue;

    const changedKeys = [];
    for (const key of DOMAIN_DEPENDENCIES[domain]) {
      if (baseline[key] !== undefined && currentHashes[key] !== baseline[key]) {
        changedKeys.push(key);
      }
    }
    if (changedKeys.length > 0) {
      stale[domain] = true;
      reasons.push(`${domain} invalidated by ${changedKeys.join(', ')}`);
    }
  }

  return { ...stale, reasons };
}
