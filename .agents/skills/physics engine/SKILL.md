---
name: realis-physics-engine
description: Develops and maintains the REALIS physics engine (engine/ in C++17 and tools/physics/ Python reference). Covers rigid body dynamics, inertia tensors, forces, torques, sequential-impulse constraints and motors, collision detection and contact response, numerical integration, energy/momentum conservation, C ABI stability, and one-way Python-to-C++ verification. Use when implementing, debugging, extending, or optimizing physical behavior, solvers, integrators, constraints, collisions, or the simulation C API.
---

# REALIS Physics Engine Skill

## 1. Purpose & One-Way Flow
This skill governs the native C++17 physics engine (`engine/`) and Python reference/discovery layer (`physics_lab/`, `tools/physics/`).

**One-Way Engineering Truth:**
```
physics_lab/ (Python derivation & analytical proof)
        ↓
3-Tier V&V (Math → Numerical convergence → Physical benchmark)
        ↓
engine/ (Deterministic C++17 enforcement + C ABI / WASM)
        ↓
tests/ (CTest regression & analytical assertions)
        ↓
tools/cpp_bridge.py & web/ (Orchestration & 3D Visualization)
```

The physics engine is strictly independent of React UI, Three.js rendering, HTTP transport, OpenCV, and LLM logic.

## 2. Coordinate, Unit, and Precision Conventions
- **Units**: SI only (`m`, `kg`, `s`, `rad`, `N`, `N·m`, `J`).
- **Frame**: Right-handed Y-up; standard gravity `(0, -9.81, 0) m/s²`.
- **Timestep**: Fixed timestep (`dt = 0.01 s` default) with sub-stepping for determinism in the real-time multibody core.
- **Precision**: Currently `float` in `engine/` (target: internal `double` in Stage 2, downcast to `float32` only at render/WASM buffers). Guard all divisions (`d > 1e-6`, `|det| > 1e-10`) against NaN/Inf.
- **Static Bodies**: Must set BOTH `inv_mass = 0` AND `inv_inertia_tensor = 0` (zero 3×3 matrix). Never call `Mat3::inverse()` on a zero inertia tensor.

## 3. Solver & Integration Invariants

### Step Order (Mandatory)
Inside each fixed sub-step (`World::step()` / `RigidBodySimulation::step_substeps()`):
1. Clear forces/torques and evaluate force fields (gravity, springs, external loads).
2. Integrate velocities and poses (`SemiImplicitEuler` default; never run velocity-mutating PGS constraint impulses inside `compute_derivatives()` where state is discarded!).
3. Detect collisions (`BroadPhase` using real shape bounding radii, never hardcoded `0.5f` → `NarrowPhase` per shape pair).
4. Solve velocity-level constraints & contacts (sequential impulse PGS with clamped accumulated impulses) + bounded positional stabilization.
5. Validate finite states (check all 3 components `x, y, z` + quaternion normalization) and advance simulation clock.

### Constraint & Motor Rules
- **Sign consistency**: Ensure `C_val` and Jacobian `J` satisfy `dC/dt = J v` (e.g., if `linearA = -n, linearB = +n`, then `C_val = (pB - pA) · n`).
- **Baumgarte stabilization**: Use bounded `beta / dt` with `beta ∈ [0.05, 0.3]` (never `kp = 400 / dt`). Do not overwrite a constraint's custom bias unless it uses the default `C_val` path.
- **Motor impulse units**: Velocity-level motor impulses must clamp `lambda` to `[-maxForce * dt, +maxForce * dt]` (N·s), never raw `maxForce` (N).
- **Quaternions**: Rotate vectors with `Quat::rotate(v)` and normalize after integration (`q += 0.5 * dt * q * w_pure`).
- **Energy accounting**: Include translational KE `½ m |v|²`, rotational KE `½ ωᵀ I ω`, and signed potential energy `-m (g · p)` for dynamic bodies only (`inv_mass > 0`).

### C ABI & Memory Safety (`engine/simulation/simulation_c_api.*`)
- Export all C API symbols via `REALIS_API` (`__declspec(dllexport)` when building `realis_sim_shared` on Windows).
- Every heap-returning C API call (`realis_sim_get_frame`, `realis_sim_get_state`) must have a matching `realis_sim_free_*` function and use portable string duplication (never MSVC-incompatible bare `strdup` without `#ifdef _WIN32`).
- `RigidBodySimulation` owns all allocated `RigidBody*` and `Constraint*` instances and must free them cleanly in `clear()`, `reset()`, and `~RigidBodySimulation()`.

## 4. Mandatory Verification
Before considering any physics change complete, activate `realis-physics-validation` and run CTest (`ctest --output-on-failure`) plus Python verification tests (`python -m unittest discover -s tests/python -v`).
