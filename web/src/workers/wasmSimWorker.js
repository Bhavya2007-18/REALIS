// Double-Precision WASM Multibody Simulation Worker & Shared Marshaler (Stage 2 Task 6).
//
// Consumes the Emscripten build of `engine/simulation/simulation_c_api.cpp`
// (`realis_sim.js` / `realis_sim.wasm`, Hybrid C ABI v2, precision_bits = 64).
// Also exports `runWasmSimulationOnModule` so Node parity tests reuse the exact
// same wasm32 struct marshaling.

const WASM32_SIZEOF_SIM_CONFIG = 56;
const WASM32_SIZEOF_BODY_DEF = 96;
const WASM32_SIZEOF_CONSTRAINT_DEF = 160;
const WASM32_SIZEOF_BODY_STATE = 88;
const WASM32_SIZEOF_BODY_STATE_D = 168;
const WASM32_SIZEOF_CONTACT_INFO = 44;
const WASM32_SIZEOF_FRAME_OUTPUT = 48;
const WASM32_SIZEOF_JOINT_REACTION = 72;
const WASM32_SIZEOF_API_INFO = 12;

function allocCString(mod, str, allocs) {
  const s = String(str ?? '');
  const bytes = new TextEncoder().encode(s);
  const ptr = mod._malloc(bytes.length + 1);
  allocs.push(ptr);
  mod.HEAPU8.set(bytes, ptr);
  mod.HEAPU8[ptr + bytes.length] = 0;
  return ptr;
}

function readCString(mod, ptr) {
  if (!ptr) return '';
  const u8 = mod.HEAPU8;
  let end = ptr;
  while (u8[end] !== 0) end++;
  return new TextDecoder('utf-8').decode(u8.subarray(ptr, end));
}

function eulerXyzToQuat(rx, ry, rz) {
  const cx = Math.cos(rx * 0.5), sx = Math.sin(rx * 0.5);
  const cy = Math.cos(ry * 0.5), sy = Math.sin(ry * 0.5);
  const cz = Math.cos(rz * 0.5), sz = Math.sin(rz * 0.5);
  return {
    x: sx * cy * cz - cx * sy * sz,
    y: cx * sy * cz + sx * cy * sz,
    z: cx * cy * sz - sx * sy * cz,
    w: cx * cy * cz + sx * sy * sz
  };
}

function quatToEulerXyz(qx, qy, qz, qw) {
  const sinrCosp = 2.0 * (qw * qx + qy * qz);
  const cosrCosp = 1.0 - 2.0 * (qx * qx + qy * qy);
  const rx = Math.atan2(sinrCosp, cosrCosp);

  const sinp = 2.0 * (qw * qy - qz * qx);
  const ry = Math.abs(sinp) >= 1.0 ? Math.sign(sinp) * Math.PI * 0.5 : Math.asin(sinp);

  const sinyCosp = 2.0 * (qw * qz + qx * qy);
  const cosyCosp = 1.0 - 2.0 * (qy * qy + qz * qz);
  const rz = Math.atan2(sinyCosp, cosyCosp);
  return { x: rx, y: ry, z: rz };
}

/**
 * Execute a full fixed-timestep simulation on an instantiated Emscripten REALIS module.
 * Validates C ABI v2 version, 64-bit internal precision, and wasm32 struct sizes.
 */
export function runWasmSimulationOnModule(mod, request) {
  const allocs = [];
  const freeAll = () => {
    while (allocs.length > 0) {
      mod._free(allocs.pop());
    }
  };

  // 1. Validate Hybrid C ABI v2 & struct sizes
  const infoPtr = mod._malloc(WASM32_SIZEOF_API_INFO);
  allocs.push(infoPtr);
  mod._realis_sim_get_api_info_out(infoPtr);
  const abiVersion = mod.HEAPU32[infoPtr >> 2];
  const infoStructSize = mod.HEAPU32[(infoPtr + 4) >> 2];
  const precisionBits = mod.HEAPU32[(infoPtr + 8) >> 2];

  if (abiVersion !== 2 || precisionBits !== 64) {
    freeAll();
    throw new Error(
      `REALIS WASM ABI mismatch: expected v2/64-bit, got v${abiVersion}/${precisionBits}-bit`
    );
  }
  const cdefSize = mod._realis_sim_sizeof_constraint_def();
  const bsdSize = mod._realis_sim_sizeof_body_state_d();
  if (cdefSize !== WASM32_SIZEOF_CONSTRAINT_DEF || bsdSize !== WASM32_SIZEOF_BODY_STATE_D) {
    freeAll();
    throw new Error(
      `REALIS WASM struct layout mismatch: cdef=${cdefSize} (expected ${WASM32_SIZEOF_CONSTRAINT_DEF}), bsd=${bsdSize} (expected ${WASM32_SIZEOF_BODY_STATE_D})`
    );
  }

  const sim = mod._realis_sim_create();
  if (!sim) {
    freeAll();
    throw new Error('WASM realis_sim_create() returned NULL');
  }

  try {
    const dt = Number(request.time_step ?? 0.01);
    const duration = Number(request.duration ?? 2.0);
    const subSteps = Math.max(1, Number(request.sub_steps ?? 4));
    const constraintIters = Math.max(1, Number(request.constraint_iterations ?? 20));
    const gravity = request.gravity || { x: 0, y: -9.81, z: 0 };
    const steps = Math.max(0, Math.round(duration / dt));

    // 2. Initialize config
    const cfgPtr = mod._malloc(WASM32_SIZEOF_SIM_CONFIG);
    allocs.push(cfgPtr);
    const integPtr = allocCString(mod, request.integrator || 'semi_implicit_euler', allocs);
    mod.HEAPF32[cfgPtr >> 2] = dt;
    mod.HEAP32[(cfgPtr + 4) >> 2] = subSteps;
    mod.HEAP32[(cfgPtr + 8) >> 2] = 1; // fixed_timestep
    mod.HEAPF32[(cfgPtr + 12) >> 2] = Math.max(0.1, dt * 4.0);
    mod.HEAPU32[(cfgPtr + 16) >> 2] = integPtr;
    mod.HEAPF32[(cfgPtr + 20) >> 2] = Number(gravity.x ?? 0);
    mod.HEAPF32[(cfgPtr + 24) >> 2] = Number(gravity.y ?? -9.81);
    mod.HEAPF32[(cfgPtr + 28) >> 2] = Number(gravity.z ?? 0);
    mod.HEAP32[(cfgPtr + 32) >> 2] = request.enable_collision === false ? 0 : 1;
    mod.HEAP32[(cfgPtr + 36) >> 2] = 1; // enable_constraints
    mod.HEAP32[(cfgPtr + 40) >> 2] = constraintIters;
    mod.HEAPF32[(cfgPtr + 44) >> 2] = Number(request.baumgarte_beta ?? 0.2);
    mod.HEAPF32[(cfgPtr + 48) >> 2] = 0.005;
    mod.HEAPF32[(cfgPtr + 52) >> 2] = 0.1;

    if (!mod._realis_sim_initialize(sim, cfgPtr)) {
      throw new Error('WASM realis_sim_initialize() failed');
    }

    // 3. Add bodies
    const bodyPtr = mod._malloc(WASM32_SIZEOF_BODY_DEF);
    allocs.push(bodyPtr);
    for (const obj of request.objects || []) {
      const geo = obj.geometry || {};
      const phys = obj.physics || {};
      const gtype = String(geo.type || 'box').toLowerCase();
      const shapeType = gtype === 'sphere' ? 'sphere' : (gtype === 'plane' ? 'plane' : 'box');
      const dim = geo.dimensions || { x: 1, y: 1, z: 1 };
      const pos = geo.position || { x: 0, y: 0, z: 0 };
      const rot = geo.rotation || { x: 0, y: 0, z: 0 };
      const vel = phys.initial_velocity || { x: 0, y: 0, z: 0 };
      const avel = phys.initial_angular_velocity || { x: 0, y: 0, z: 0 };
      const q = eulerXyzToQuat(Number(rot.x ?? 0), Number(rot.y ?? 0), Number(rot.z ?? 0));

      mod.HEAPU32[bodyPtr >> 2] = allocCString(mod, obj.id || '', allocs);
      mod.HEAPF32[(bodyPtr + 4) >> 2] = Number(pos.x ?? 0);
      mod.HEAPF32[(bodyPtr + 8) >> 2] = Number(pos.y ?? 0);
      mod.HEAPF32[(bodyPtr + 12) >> 2] = Number(pos.z ?? 0);
      mod.HEAPF32[(bodyPtr + 16) >> 2] = Number(vel.x ?? 0);
      mod.HEAPF32[(bodyPtr + 20) >> 2] = Number(vel.y ?? 0);
      mod.HEAPF32[(bodyPtr + 24) >> 2] = Number(vel.z ?? 0);
      mod.HEAPF32[(bodyPtr + 28) >> 2] = Number(avel.x ?? 0);
      mod.HEAPF32[(bodyPtr + 32) >> 2] = Number(avel.y ?? 0);
      mod.HEAPF32[(bodyPtr + 36) >> 2] = Number(avel.z ?? 0);
      mod.HEAPF32[(bodyPtr + 40) >> 2] = q.x;
      mod.HEAPF32[(bodyPtr + 44) >> 2] = q.y;
      mod.HEAPF32[(bodyPtr + 48) >> 2] = q.z;
      mod.HEAPF32[(bodyPtr + 52) >> 2] = q.w;
      mod.HEAPF32[(bodyPtr + 56) >> 2] = Number(phys.mass ?? 1.0);
      mod.HEAPF32[(bodyPtr + 60) >> 2] = Number(phys.restitution ?? 0.5);
      mod.HEAPF32[(bodyPtr + 64) >> 2] = Number(phys.friction ?? 0.3);
      mod.HEAP32[(bodyPtr + 68) >> 2] = phys.is_static ? 1 : 0;
      mod.HEAPU32[(bodyPtr + 72) >> 2] = allocCString(mod, shapeType, allocs);
      mod.HEAPF32[(bodyPtr + 76) >> 2] = Number(dim.x ?? 1) * 0.5;
      mod.HEAPF32[(bodyPtr + 80) >> 2] = Number(dim.y ?? 1) * 0.5;
      mod.HEAPF32[(bodyPtr + 84) >> 2] = Number(dim.z ?? 1) * 0.5;
      mod.HEAPF32[(bodyPtr + 88) >> 2] = Number(dim.x ?? 1) > 0 ? Number(dim.x) * 0.5 : 0.5;
      mod.HEAPU32[(bodyPtr + 92) >> 2] = allocCString(mod, '', allocs);

      mod._realis_sim_add_body(sim, bodyPtr);
    }

    // 4. Add constraints (C ABI v2 with separated force/torque units)
    const cdefPtr = mod._malloc(WASM32_SIZEOF_CONSTRAINT_DEF);
    allocs.push(cdefPtr);
    for (let idx = 0; idx < (request.constraints || []).length; idx++) {
      const con = request.constraints[idx];
      const cid = String(con.id || `con_${idx}`);
      const ctype = String(con.type || 'distance').toLowerCase();
      const isRot = ctype === 'hinge' || ctype === 'revolute';
      const pa = con.pivot_a || { x: 0, y: 0, z: 0 };
      const pb = con.pivot_b || { x: 0, y: 0, z: 0 };
      const ax = con.axis || { x: 0, y: 0, z: 1 };

      const targetLin = Number(con.target_linear_velocity_mps ?? (!isRot ? con.target_velocity : 0) ?? 0);
      const maxForceN = Number(con.max_force_N ?? (!isRot ? con.max_force : 1000) ?? 1000);
      const targetAng = Number(con.target_angular_velocity_rad_s ?? (isRot ? con.target_velocity : 0) ?? 0);
      const maxTorqueNm = Number(con.max_torque_Nm ?? (isRot ? con.max_force : 100) ?? 100);
      let minLim = con.min_limit != null ? Number(con.min_limit) : -1e20;
      let maxLim = con.max_limit != null ? Number(con.max_limit) : 1e20;
      if (con.angle_limit != null && minLim < -1e10 && maxLim > 1e10) {
        const ang = Math.abs(Number(con.angle_limit));
        minLim = -ang;
        maxLim = ang;
      }

      mod.HEAPU32[cdefPtr >> 2] = WASM32_SIZEOF_CONSTRAINT_DEF;
      mod.HEAPU32[(cdefPtr + 4) >> 2] = allocCString(mod, cid, allocs);
      mod.HEAPU32[(cdefPtr + 8) >> 2] = allocCString(mod, ctype, allocs);
      mod.HEAPU32[(cdefPtr + 12) >> 2] = allocCString(mod, con.target_a || '', allocs);
      mod.HEAPU32[(cdefPtr + 16) >> 2] = allocCString(mod, con.target_b || '', allocs);
      mod.HEAPF64[(cdefPtr + 24) >> 3] = Number(pa.x ?? 0);
      mod.HEAPF64[(cdefPtr + 32) >> 3] = Number(pa.y ?? 0);
      mod.HEAPF64[(cdefPtr + 40) >> 3] = Number(pa.z ?? 0);
      mod.HEAPF64[(cdefPtr + 48) >> 3] = Number(pb.x ?? 0);
      mod.HEAPF64[(cdefPtr + 56) >> 3] = Number(pb.y ?? 0);
      mod.HEAPF64[(cdefPtr + 64) >> 3] = Number(pb.z ?? 0);
      mod.HEAPF64[(cdefPtr + 72) >> 3] = Number(ax.x ?? 0);
      mod.HEAPF64[(cdefPtr + 80) >> 3] = Number(ax.y ?? 0);
      mod.HEAPF64[(cdefPtr + 88) >> 3] = Number(ax.z ?? 1);
      mod.HEAPF64[(cdefPtr + 96) >> 3] = Number(con.distance ?? 0);
      mod.HEAP32[(cdefPtr + 104) >> 2] = con.motor_enabled ? 1 : 0;
      mod.HEAPF64[(cdefPtr + 112) >> 3] = targetLin;
      mod.HEAPF64[(cdefPtr + 120) >> 3] = maxForceN;
      mod.HEAPF64[(cdefPtr + 128) >> 3] = targetAng;
      mod.HEAPF64[(cdefPtr + 136) >> 3] = maxTorqueNm;
      mod.HEAPF64[(cdefPtr + 144) >> 3] = minLim;
      mod.HEAPF64[(cdefPtr + 152) >> 3] = maxLim;

      const st = mod._realis_sim_add_constraint(sim, cdefPtr);
      if (st !== 0) {
        throw new Error(`WASM realis_sim_add_constraint('${cid}') failed with status ${st}`);
      }
    }

    // 5. Frame & reaction readers
    const framePtr = mod._malloc(WASM32_SIZEOF_FRAME_OUTPUT);
    const reactPtrPtr = mod._malloc(4);
    const reactCountPtr = mod._malloc(4);
    const bsdPtr = mod._malloc(WASM32_SIZEOF_BODY_STATE_D);
    allocs.push(framePtr, reactPtrPtr, reactCountPtr, bsdPtr);

    const readReactions = () => {
      mod.HEAPU32[reactPtrPtr >> 2] = 0;
      mod.HEAPU32[reactCountPtr >> 2] = 0;
      const st = mod._realis_sim_get_reactions(sim, reactPtrPtr, reactCountPtr);
      const arrPtr = mod.HEAPU32[reactPtrPtr >> 2];
      const count = mod.HEAPU32[reactCountPtr >> 2];
      if (st !== 0 || !arrPtr || count === 0) return [];
      try {
        const out = [];
        for (let i = 0; i < count; i++) {
          const base = arrPtr + i * WASM32_SIZEOF_JOINT_REACTION;
          const jointIdLo = mod.HEAPU32[base >> 2];
          const jointIdHi = mod.HEAPU32[(base + 4) >> 2];
          const idPtr = mod.HEAPU32[(base + 8) >> 2];
          out.push({
            joint_id: jointIdHi * 0x100000000 + jointIdLo,
            id: readCString(mod, idPtr),
            force_N: {
              x: mod.HEAPF64[(base + 16) >> 3],
              y: mod.HEAPF64[(base + 24) >> 3],
              z: mod.HEAPF64[(base + 32) >> 3]
            },
            torque_Nm: {
              x: mod.HEAPF64[(base + 40) >> 3],
              y: mod.HEAPF64[(base + 48) >> 3],
              z: mod.HEAPF64[(base + 56) >> 3]
            },
            constraint_error: mod.HEAPF64[(base + 64) >> 3]
          });
        }
        return out;
      } finally {
        mod._realis_sim_free_reactions(arrPtr, count);
      }
    };

    const readFrame = () => {
      const frameStatus = mod._realis_sim_get_frame_out(sim, framePtr);
      if (frameStatus !== 0) {
        throw new Error(`WASM realis_sim_get_frame_out failed with status ${frameStatus}`);
      }
      try {
        const time = mod.HEAPF64[framePtr >> 3];
        const bodiesPtr = mod.HEAPU32[(framePtr + 8) >> 2];
        const bodyCount = mod.HEAPU32[(framePtr + 12) >> 2];
        const contactsPtr = mod.HEAPU32[(framePtr + 16) >> 2];
        const contactCount = mod.HEAPU32[(framePtr + 20) >> 2];
        const energy = mod.HEAPF64[(framePtr + 24) >> 3];
        const ke = mod.HEAPF64[(framePtr + 32) >> 3];
        const pe = mod.HEAPF64[(framePtr + 40) >> 3];

        const states = [];
        for (let i = 0; i < bodyCount; i++) {
          const b = bodiesPtr + i * WASM32_SIZEOF_BODY_STATE;
          const id = readCString(mod, mod.HEAPU32[b >> 2]);
          const qx = mod.HEAPF32[(b + 16) >> 2];
          const qy = mod.HEAPF32[(b + 20) >> 2];
          const qz = mod.HEAPF32[(b + 24) >> 2];
          const qw = mod.HEAPF32[(b + 28) >> 2];
          states.push({
            id,
            position: {
              x: mod.HEAPF32[(b + 4) >> 2],
              y: mod.HEAPF32[(b + 8) >> 2],
              z: mod.HEAPF32[(b + 12) >> 2]
            },
            rotation: quatToEulerXyz(qx, qy, qz, qw),
            linear_velocity: {
              x: mod.HEAPF32[(b + 32) >> 2],
              y: mod.HEAPF32[(b + 36) >> 2],
              z: mod.HEAPF32[(b + 40) >> 2]
            },
            angular_velocity: {
              x: mod.HEAPF32[(b + 44) >> 2],
              y: mod.HEAPF32[(b + 48) >> 2],
              z: mod.HEAPF32[(b + 52) >> 2]
            },
            force: {
              x: mod.HEAPF32[(b + 56) >> 2],
              y: mod.HEAPF32[(b + 60) >> 2],
              z: mod.HEAPF32[(b + 64) >> 2]
            }
          });
        }

        const contacts = [];
        for (let i = 0; i < contactCount; i++) {
          const c = contactsPtr + i * WASM32_SIZEOF_CONTACT_INFO;
          contacts.push({
            id_a: readCString(mod, mod.HEAPU32[c >> 2]),
            id_b: readCString(mod, mod.HEAPU32[(c + 4) >> 2]),
            point: {
              x: mod.HEAPF32[(c + 8) >> 2],
              y: mod.HEAPF32[(c + 12) >> 2],
              z: mod.HEAPF32[(c + 16) >> 2]
            }
          });
        }

        return {
          time: Number(time.toFixed(6)),
          states,
          contacts,
          reactions: readReactions(),
          energy: { kinetic: ke, potential: pe, total: energy }
        };
      } finally {
        mod._realis_sim_free_frame_ptr(framePtr);
      }
    };

    const readBodyStateD = (id) => {
      const idPtr = allocCString(mod, id, allocs);
      mod.HEAPU32[bsdPtr >> 2] = WASM32_SIZEOF_BODY_STATE_D;
      const st = mod._realis_sim_get_body_state_d(sim, idPtr, bsdPtr);
      if (st !== 0) return null;
      return {
        position: {
          x: mod.HEAPF64[(bsdPtr + 8) >> 3],
          y: mod.HEAPF64[(bsdPtr + 16) >> 3],
          z: mod.HEAPF64[(bsdPtr + 24) >> 3]
        },
        orientation: {
          x: mod.HEAPF64[(bsdPtr + 32) >> 3],
          y: mod.HEAPF64[(bsdPtr + 40) >> 3],
          z: mod.HEAPF64[(bsdPtr + 48) >> 3],
          w: mod.HEAPF64[(bsdPtr + 56) >> 3]
        },
        linear_velocity: {
          x: mod.HEAPF64[(bsdPtr + 64) >> 3],
          y: mod.HEAPF64[(bsdPtr + 72) >> 3],
          z: mod.HEAPF64[(bsdPtr + 80) >> 3]
        },
        angular_velocity: {
          x: mod.HEAPF64[(bsdPtr + 88) >> 3],
          y: mod.HEAPF64[(bsdPtr + 96) >> 3],
          z: mod.HEAPF64[(bsdPtr + 104) >> 3]
        }
      };
    };

    const frames = [];
    const warnings = [];
    const f0 = readFrame();
    frames.push(f0);
    const initialEnergy = f0.energy.total;
    let divergedWarned = false;

    for (let s = 0; s < steps; s++) {
      const st = mod._realis_sim_step_checked(sim);
      if (st === 4 && !divergedWarned) {
        warnings.push(`WASM engine detected diverged state at step ${s + 1}.`);
        divergedWarned = true;
      }
      frames.push(readFrame());
    }

    const finalBodiesD = {};
    for (const obj of request.objects || []) {
      const d = readBodyStateD(obj.id);
      if (d) finalBodiesD[obj.id] = d;
    }

    const last = frames[frames.length - 1];
    const driftPercent = Math.abs(initialEnergy) > 1e-9
      ? (Math.abs(last.energy.total - initialEnergy) / Math.abs(initialEnergy)) * 100.0
      : 0.0;

    return {
      frames,
      final_bodies_d: finalBodiesD,
      energy_drift: Number(driftPercent.toFixed(4)),
      energy: {
        kinetic: last.energy.kinetic,
        potential: last.energy.potential,
        total: last.energy.total,
        drift_percent: Number(driftPercent.toFixed(4))
      },
      abi_info: {
        abi_version: abiVersion,
        struct_size: infoStructSize,
        precision_bits: precisionBits
      },
      engine_used: 'cpp_realis_wasm_f64',
      warnings: [
        'Interactive browser WASM preview (f64) — use Native C++ backend for authoritative FEM load extraction.',
        ...warnings
      ]
    };
  } finally {
    mod._realis_sim_destroy(sim);
    freeAll();
  }
}

// Browser Web Worker entrypoint
if (typeof self !== 'undefined' && typeof self.postMessage === 'function' && typeof window === 'undefined') {
  let wasmModulePromise = null;

  const loadWasmModule = async (wasmJsUrl = '/wasm/realis_sim.js') => {
    if (!wasmModulePromise) {
      wasmModulePromise = import(/* @vite-ignore */ wasmJsUrl).then(async (m) => {
        const factory = m.default || m.createRealisSim;
        if (typeof factory !== 'function') {
          throw new Error('realis_sim.js did not export createRealisSim factory');
        }
        return factory();
      });
    }
    return wasmModulePromise;
  };

  self.onmessage = async (event) => {
    const { id, type, payload, wasmJsUrl } = event.data || {};
    try {
      if (type === 'probe') {
        const mod = await loadWasmModule(wasmJsUrl);
        const infoPtr = mod._malloc(WASM32_SIZEOF_API_INFO);
        mod._realis_sim_get_api_info_out(infoPtr);
        const info = {
          abi_version: mod.HEAPU32[infoPtr >> 2],
          struct_size: mod.HEAPU32[(infoPtr + 4) >> 2],
          precision_bits: mod.HEAPU32[(infoPtr + 8) >> 2]
        };
        mod._free(infoPtr);
        self.postMessage({ id, ok: true, result: { available: true, abi_info: info } });
        return;
      }
      if (type === 'simulate') {
        const mod = await loadWasmModule(wasmJsUrl);
        const result = runWasmSimulationOnModule(mod, payload);
        self.postMessage({ id, ok: true, result });
        return;
      }
      self.postMessage({ id, ok: false, error: `Unknown WASM worker message type: ${type}` });
    } catch (err) {
      self.postMessage({ id, ok: false, error: err?.message || String(err) });
    }
  };
}
