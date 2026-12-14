// Frontend service for REALIS Libraries (Physics Labs + 3D Component Library).
// Fetches the canonical catalog from GET /api/libraries with an explicit offline fallback.

import componentLibrary from '../models/componentLibrary.js';

const API_BASE =
  (typeof import.meta !== 'undefined' && import.meta.env && (import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL)) ||
  'http://localhost:8000';

export const THREE_D_LAB_IDS = new Set([
  'v6_engine_simulation',
  'revolute_crank_slider',
  'crank_slider',
]);

export const FALLBACK_PHYSICS_LABS = [
  {
    id: 'v6_engine_simulation',
    name: 'V6 Engine',
    category: 'Mechanisms',
    mode: '3d',
    load_mode: 'demo',
    accent: '#ef4444',
    description: '6-cylinder 60-degree V6 crank-rod-piston multibody assembly in 3D.',
    workspace: 'simulate',
  },
  {
    id: 'revolute_crank_slider',
    name: 'Crank-Slider',
    category: 'Mechanisms',
    mode: '3d',
    load_mode: 'demo',
    accent: '#ec4899',
    description: 'Motor-driven crank, connecting rod, and reciprocating piston mechanism.',
    workspace: 'simulate',
  },
  {
    id: 'free_fall',
    name: 'Free Fall',
    category: 'Kinematics',
    mode: 'lab',
    load_mode: 'preset',
    accent: '#38bdf8',
    description: 'Gravity drop experiment comparing numerical integration against analytical trajectory.',
    workspace: 'simulate',
  },
  {
    id: 'projectile_motion',
    name: 'Projectile Motion',
    category: 'Kinematics',
    mode: 'lab',
    load_mode: 'preset',
    accent: '#f59e0b',
    description: 'Ballistic launch lab with adjustable velocity, angle, gravity, and drag.',
    workspace: 'simulate',
  },
  {
    id: 'single_pendulum',
    name: 'Single Pendulum',
    category: 'Oscillations',
    mode: 'lab',
    load_mode: 'preset',
    accent: '#34d399',
    description: 'Nonlinear pendulum dynamics with period verification and energy tracking.',
    workspace: 'simulate',
  },
  {
    id: 'double_pendulum',
    name: 'Double Pendulum',
    category: 'Oscillations',
    mode: 'lab',
    load_mode: 'preset',
    accent: '#a78bfa',
    description: 'Coupled chaotic two-link pendulum dynamics and total energy monitor.',
    workspace: 'simulate',
  },
  {
    id: 'spring_oscillator',
    name: 'Spring Oscillator',
    category: 'Oscillations',
    mode: 'lab',
    load_mode: 'preset',
    accent: '#fbbf24',
    description: 'Damped harmonic mass-spring system with stiffness and damping sweeps.',
    workspace: 'simulate',
  },
  {
    id: 'orbital_mechanics',
    name: 'Orbital Mechanics',
    category: 'Astrodynamics',
    mode: 'lab',
    load_mode: 'preset',
    accent: '#22d3ee',
    description: 'Central inverse-square gravity orbit with angular momentum conservation.',
    workspace: 'simulate',
  },
  {
    id: 'inclined_friction_ramp',
    name: 'Inclined Friction Ramp',
    category: 'Dynamics',
    mode: 'lab',
    load_mode: 'preset',
    accent: '#fb7185',
    description: 'Static vs kinetic Coulomb friction threshold and sliding acceleration lab.',
    workspace: 'simulate',
  },
  {
    id: 'elastic_inelastic_collision',
    name: 'Elastic & Inelastic Collision',
    category: 'Collisions',
    mode: 'lab',
    load_mode: 'preset',
    accent: '#10b981',
    description: '1D/2D momentum conservation and coefficient of restitution impact lab.',
    workspace: 'simulate',
  },
];

export const FALLBACK_COMPONENTS = componentLibrary;

export function filterLibraryItems(items = [], query = '') {
  const q = String(query || '').trim().toLowerCase();
  if (!q) return items;
  return items.filter((item) => {
    const hay = [
      item.id,
      item.name,
      item.category,
      item.description,
      item.material,
      item.mode,
    ]
      .filter(Boolean)
      .join(' ')
      .toLowerCase();
    return hay.includes(q);
  });
}

export function isDemoLoadLab(lab) {
  if (!lab) return false;
  return lab.load_mode === 'demo' || THREE_D_LAB_IDS.has(lab.id);
}

export async function fetchLibrariesCatalog({ signal, baseUrl = API_BASE } = {}) {
  try {
    const res = await fetch(`${baseUrl}/api/libraries`, { signal });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const data = await res.json();
    const physicsLabs = Array.isArray(data.physics_labs) ? data.physics_labs : FALLBACK_PHYSICS_LABS;
    const components = Array.isArray(data.components) ? data.components : FALLBACK_COMPONENTS;
    return {
      source: 'backend',
      physicsLabs,
      components,
      error: null,
    };
  } catch (err) {
    if (err?.name === 'AbortError') throw err;
    return {
      source: 'offline_fallback',
      physicsLabs: FALLBACK_PHYSICS_LABS,
      components: FALLBACK_COMPONENTS,
      error: err?.message || 'Backend unavailable',
    };
  }
}
