# REALIS v1.0 Development Plan — Option A (Rev 2: Verified Crank–Slider Vertical Slice)

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver **REALIS v1.0** — a unified mechanical design and verification environment for articulated mechanisms, proven end-to-end on a **motor-driven crank–connecting-rod–piston assembly** with dependency-graph SHA-256 versioning, double-precision native+WASM C ABI v2 multibody dynamics, physical reaction-load-to-FEM transfer, Gmsh `C3D10` meshing, CalculiX structural FEM, multi-QoI mesh convergence, Three.js visualization, and reproducible ASME V&V engineering reports.

**Architecture:** Modular web/hybrid platform (`web/` React 19 + R3F, `tools/` FastAPI + async job queue/workers, `engine/` C++17 `realis_core` exposed via formal C ABI v2 to native `ctypes` and double-precision WASM, plus OpenCASCADE `OCP`, Gmsh, and CalculiX workers). Sequence prioritizes the **engineering data/ABI foundation and verified multibody engine BEFORE full CAD expansion** to eliminate integration risk, and defers multiphysics (CFD, thermal, Warp), expanded AI, WebXR, and public SDK to Post-v1 (Stage 6).

**Tech Stack:** Local workstation runtime (`localhost` FastAPI + SQLite job/provenance store + local `data/` artifact storage), C++17 (`double` internal solver, Hybrid C ABI v2, CMake 3.15+, CTest, Emscripten/WASM `f64`), Python 3.10+ (`pip`-installable `build123d` / `cadquery-ocp`, `pip gmsh`, local CalculiX `ccx.exe`, FastAPI, Pydantic, `ctypes`, `hashlib` SHA-256, `unittest`), Frontend (React 19, Vite 7, Three.js, React Three Fiber, Drei, Zustand/Zundo, Tailwind v4, `node --test`).

**Spec:** [docs/superpowers/specs/2026-12-13-realis-option-a-architecture.md](../specs/2026-12-13-realis-option-a-architecture.md)

---

## Global Constraints

- **SI Units & Frame:** SI (`m`, `kg`, `s`, `rad`, `N`, `N·m`, `J`, `Pa`), right-handed Y-up, Earth gravity `(0, -9.81, 0) m/s²`. Legacy `web/` down-positive gravity (`+9.81`) and 2D pixel drafts convert exclusively via `web/src/scene/units.js` and `web/src/scene/buildSimulationPayload.js`.
- **Actuator Unit Separation:** Linear motors use `max_force_N` (impulse limit `J_max = max_force_N * dt` `[N·s]`); rotational motors use `max_torque_Nm` (angular impulse limit `L_max = max_torque_Nm * dt` `[N·m·s]`). Never conflate force and torque under one untyped `max_force` field.
- **Precision & Hybrid C ABI v2:** Internal solver state, `RealisJointReaction`, energy, time, `RealisSimState`, and single-body `realis_sim_get_body_state_d` V&V queries use `double`; per-body pose arrays in `RealisFrameOutput` remain `float32` for compact streaming. Explicit `RealisApiInfo`, `RealisStatus`, pointer ownership & `realis_sim_free_*` pairs, and automated native (`ctypes`) vs. WASM (`f64`) parity (`≤ 1e-8` double reactions/energy; `≤ 1e-5` float32 poses).
- **Authoritative Solver Policy:** `realis_sim_wasm` (`f64`) drives 60 FPS interactive browser preview; native C++ `realis_sim` via `localhost` FastAPI is the **sole authoritative engine** for reaction-load extraction, FEM handoff, and V&V reports (FEM/V&V fail explicitly with HTTP `503` if native C++ is unavailable; Python fallback is preview-only with an explicit unverified banner).
- **2D + 3D v1 CAD Parity:** 2D canvas uses explicit engineering units (`mm`/`m` display, configurable `pixelsPerMetre` defaulting to `1000 px/m = 1 mm/px` with v2 migration compatibility), auto-extrudes closed 2D profiles into `build123d` (`OCP`) B-Rep solids, and automatically subtracts interior circles as tagged through-hole/pin bores.
- **Dependency-Graph Versioning:** Use SHA-256 content hashes per engineering concern (`geometry_hash`, `topology_hash`, `material_mass_hash`, `material_structural_hash`, `assembly_hash`, `constraints_hash`, `loads_hash`, `boundary_conditions_hash`, `mesh_hash`, `solver_hash`, `result_hash`) + monotonic `project_revision`. Render-only changes (`color`, `camera`) invalidate nothing physical.
- **Async Local CAE Execution:** External CAD/meshing/FEM workers (`build123d`, `gmsh`, `ccx.exe`) execute asynchronously via a local SQLite-backed `JobQueue` + isolated per-job subprocess workspaces with timeouts, resource bounds, and cancellation—never inline inside FastAPI HTTP handlers.
- **Mandatory v1.0 Physical Validation Policy (ASME V&V 10-2019 (R2025)):** Separate Code Verification, Solution Verification (multi-QoI convergence, scale-normalized residuals `R_F`/`R_M`), and Experimental Validation. v1.0 release requires an **instrumented physical crank-slider test rig** (measured crank position, piston displacement, motor torque, connecting-rod strain, direct reaction loads where feasible; calibrated sensors, repeatability testing, `u_D`, independent validation runs, documented acceptance criteria), with the comparison harness built in parallel using published datasets. Tie validation strictly to exact geometry/material/operating-condition/solver SHA-256 hashes; mark user designs outside the validated envelope as **unvalidated**. Label FEM margin explicitly as **Static Yield Safety Ratio** (`σ_yield / σ_vonMises`) with user-configurable criteria and non-certification notice.

## Review Focus (Mandatory P0/P1 Pins)

1. **Selective Dependency-Graph Invalidation (P0):** Changing connecting-rod thickness invalidates geometry/mesh/dynamics/FEM; changing Young's modulus invalidates FEM ONLY (keeping Gmsh mesh & multibody intact); changing render color invalidates NOTHING (pinned in **Task 1** & **Task 9**).
2. **C ABI v2 Precision, Units & Memory Safety (P0):** Passing wrong `struct_size` returns `REALIS_ERR_INVALID_ARG`; rotational motor clamps angular impulse to `max_torque_Nm * dt` (not linear force); native `ctypes` and WASM `f64` agree within documented tolerance on crank-slider & pendulum (pinned in **Task 2**, **Task 4**, **Task 6**).
3. **Numerical Conditioning & Scale-Normalized Equilibrium (P1):** Sweeping mass ratios (`1:1`, `1:10`, `1:50`, `1:100`) and spring/joint stiffness ratios keeps state finite, drift bounded, and scale-normalized force/moment residuals `R_F`, `R_M` below threshold across mechanism scales (`0.05 m` to `5.0 m`) (pinned in **Task 3**, **Task 5**).
4. **Physically Meaningful Reaction-to-FEM Load Transfer (P0):** Transforming crankpin/wristpin reaction time history into connecting-rod local frame and applying half-bore bearing pressure + moment + optional quasi-static inertial load satisfies static/dynamic equilibrium `R_F < 1e-2`, `R_M < 1e-2` and logs all quasi-static assumptions (pinned in **Task 10** & **Task 11**).
5. **Singularity-Aware Multi-QoI Mesh Convergence & Bad CAD Rejection (P1):** Non-manifold/zero-thickness STEP is rejected cleanly before Gmsh; mesh refinement checks displacement `‖u‖_max`, strain energy `U`, named fillet/mid-shank probe stress, and `σ_max / σ_p99` singularity divergence flag rather than trusting raw peak stress alone (pinned in **Task 7**, **Task 10**, **Task 11**).

---

## Stage 1 — Engineering Data Foundation & Formal C ABI v2 (P0)

### File Map (Stage 1)
- Create: `web/src/scene/sha256.js` — pure synchronous SHA-256 (zero external deps, identical in Node & browser).
- Create: `web/src/scene/versioning.js` — dependency-graph hashes (`geometry_hash` … `result_hash`), `project_revision`, and selective invalidation rules.
- Create: `tools/ir/__init__.py`, `tools/ir/versioning.py` — matching Python SHA-256 dependency graph (`hashlib.sha256`) guaranteeing identical hash values between frontend and backend.
- Modify: `web/src/store/useStore.js` & `web/src/hooks/useSimulation.js` — track `projectRevision`, `dependencyHashes`, and per-domain staleness (`staleDomains: { mesh, multibody, fem }`).
- Modify: `engine/simulation/simulation_c_api.h`, `simulation_c_api.cpp`, `tools/cpp_bridge.py` — finalize C ABI v2 (`RealisStatus`, `RealisApiInfo`, `RealisVec3d`, `RealisQuatd`, `RealisJointReaction`, separate `max_force_N` & `max_torque_Nm`, ownership & error-code contract).
- Tests: `web/src/scene/__tests__/versioning.test.js`, `tests/python/test_versioning_parity.py`, `tests/verification/test_c_api_v2.cpp`.

---

### Task 1: Dependency-Graph SHA-256 Engineering Versioning (JS + Python Parity)

**Files:**
- Create: `web/src/scene/sha256.js`, `web/src/scene/versioning.js`
- Create: `tools/ir/__init__.py`, `tools/ir/versioning.py`
- Modify: `web/src/store/useStore.js`, `web/src/hooks/useSimulation.js`
- Test: `web/src/scene/__tests__/versioning.test.js`, `tests/python/test_versioning_parity.py`

**Interfaces:**
- Consumes: `buildCanonicalScene(state)` from `web/src/scene/buildCanonicalScene.js`.
- Produces:
  - `computeDependencyHashes(canonicalScene: object) -> { geometry_hash, topology_hash, material_mass_hash, material_structural_hash, assembly_hash, constraints_hash, loads_hash, boundary_conditions_hash }` (all 64-char hex SHA-256).
  - `computeStaleDomains(currentHashes, cachedProvenance) -> { mesh: bool, multibody: bool, fem: bool, reasons: string[] }`.
  - Matching Python `compute_dependency_hashes(scene_dict: dict) -> dict` producing byte-identical SHA-256 digests on identical canonical JSON.

- [ ] **Step 1: Write failing tests (`web/src/scene/__tests__/versioning.test.js` & `tests/python/test_versioning_parity.py`)**
Pin Review Focus #1:
- Changing rod dimension changes `geometry_hash` -> marks `{ mesh: true, multibody: true, fem: true }`.
- Changing material `density` changes `material_mass_hash` -> marks `{ mesh: false, multibody: true, fem: true }`.
- Changing material `youngsModulus` changes `material_structural_hash` -> marks `{ mesh: false, multibody: false, fem: true }`.
- Changing `motorSpeed` changes `constraints_hash` -> marks `{ mesh: false, multibody: true, fem: true }`.
- Changing render `color` or `camera` changes **no hash** -> `{ mesh: false, multibody: false, fem: false }`.
- Verify JS & Python produce identical SHA-256 digests on the same fixture JSON.

- [ ] **Step 2: Run tests to verify fail**
Run: `cd web && node --test src/scene/__tests__/versioning.test.js` and `python -m unittest tests/python/test_versioning_parity.py -v`

- [ ] **Step 3: Implement `sha256.js`, `versioning.js`, `tools/ir/versioning.py`, and wire `projectRevision` + `staleDomains` in `useStore.js` & `useSimulation.js`**
Canonicalize numbers (fixed normalized float representation), sort keys recursively, omit UI/render fields (`color`, `visible`, `selected`, `updatedAt`, `camera`), hash each domain slice separately with SHA-256.

- [ ] **Step 4: Run tests to verify pass**
Run: `cd web && npm test` and `python -m unittest discover -s tests/python -v`
Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git add web/src/scene/sha256.js web/src/scene/versioning.js web/src/scene/__tests__/versioning.test.js tools/ir/ tests/python/test_versioning_parity.py web/src/store/useStore.js web/src/hooks/useSimulation.js
git commit -m "feat(versioning): add SHA-256 dependency-graph hashes and selective staleness invalidation"
```

---

### Task 2: Finalize C ABI v2 Contract (Double Precision, Separated Force/Torque, Error Codes, Ownership)

**Files:**
- Modify: `engine/simulation/simulation_c_api.h`, `engine/simulation/simulation_c_api.cpp`
- Modify: `tools/cpp_bridge.py`
- Modify: `engine/CMakeLists.txt` (register `test_c_api_v2`, export new v2 symbols in `REALIS_WASM_EXPORTS`)
- Test: `tests/verification/test_c_api_v2.cpp`, `tests/python/test_physics_and_api.py`

**Interfaces:**
- Produces:
  - `RealisStatus` enum (`REALIS_OK`, `REALIS_ERR_INVALID_ARG`, `REALIS_ERR_NOT_INITIALIZED`, `REALIS_ERR_SINGULAR`, `REALIS_ERR_DIVERGED`, `REALIS_ERR_OOM`)
  - `RealisApiInfo realis_sim_get_api_info()` (`abi_version = 2`, `struct_size`, `precision_bits = 64`)
  - `RealisVec3d { double x, y, z; }`, `RealisQuatd { double x, y, z, w; }` (plus `float32` `RealisVec3`/`RealisQuat` retained strictly for compact `RealisFrameOutput` pose streaming)
  - `RealisStatus realis_sim_get_body_state_d(RealisSim* sim, const char* id, RealisBodyStateD* out)` (exact `double` single-body V&V query)
  - `RealisConstraintDef`: separate `double max_force_N; double max_torque_Nm; double target_linear_velocity_mps; double target_angular_velocity_rad_s;`
  - `RealisJointReaction { uint64_t joint_id; RealisVec3d force_N; RealisVec3d torque_Nm; double constraint_error; }`
  - `RealisStatus realis_sim_get_reactions(RealisSim* sim, RealisJointReaction** out, size_t* count)` + `void realis_sim_free_reactions(RealisJointReaction* arr)`
  - Explicit header comments documenting pointer lifetime, allocation ownership, and per-instance thread affinity.

- [ ] **Step 1: Write failing test (`tests/verification/test_c_api_v2.cpp`)**
Pin Review Focus #2: assert `realis_sim_get_api_info()` reports `abi_version == 2`, `precision_bits == 64`; assert null handles or invalid `struct_size` return `REALIS_ERR_INVALID_ARG`; assert `realis_sim_get_reactions` / `realis_sim_free_reactions` round-trip cleanly with zero leaks.

- [ ] **Step 2: Build & run CTest to verify fail**
Run: `cd build && cmake ../engine && cmake --build . --target test_c_api_v2 && ctest -R test_c_api_v2 --output-on-failure`

- [ ] **Step 3: Implement C ABI v2 in `simulation_c_api.h`/`.cpp` and update `tools/cpp_bridge.py` ctypes structs 1-to-1**

- [ ] **Step 4: Build & run CTest + Python tests**
Run: `cd build && cmake --build . && ctest --output-on-failure` and `python -m unittest discover -s tests/python -v`
Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git add engine/simulation/ engine/CMakeLists.txt tools/cpp_bridge.py tests/verification/test_c_api_v2.cpp tests/python/test_physics_and_api.py
git commit -m "feat(abi): finalize C ABI v2 with double precision, force/torque unit separation, and error codes"
```

---

## Stage 2 — Verified Multibody Engine (Native + WASM + Crank–Slider Flagship)

### File Map (Stage 2)
- Create: `engine/math/real.hpp` (`using Real = double;`), promote `engine/math/*`, `engine/core/*`, `engine/dynamics/*`, `engine/constraints/*`, `engine/collision/*`, `engine/simulation/*` to `Real` (`double`).
- Create: `engine/constraints/revolute_joint.hpp` (5-DOF block revolute + rotational motor `max_torque_Nm` + reaction force/torque accumulator), `prismatic_joint.hpp` (5-DOF block prismatic + linear motor `max_force_N` + reaction accumulator), `gear_constraint.hpp` (separate benchmark).
- Create: `engine/collision/spatial_hash.hpp`, oriented box–box SAT manifold + angular contact impulse (`r × J`) in `engine/collision/solver.cpp`.
- Create: `engine/verification/residuals.hpp` — scale-normalized force & moment equilibrium residuals (`R_F`, `R_M`).
- Create: `web/src/workers/wasmSimWorker.js`, `web/src/services/wasmBridge.js` — double-precision Emscripten/WASM worker.
- Tests (10-benchmark suite + parity): `tests/verification/verify_crank_slider.cpp`, `verify_pendulum.cpp`, `verify_double_pendulum.cpp`, `verify_gear_train.cpp`, `verify_angular_momentum.cpp`, `tests/physics/test_sat_angular_collision.cpp`, `tests/regression/test_conditioning_sweep.cpp`, `tests/python/test_native_wasm_parity.py`.

---

### Task 3: Promote C++ Internal Solver to `double` (`Real`) & Add Scale-Normalized Equilibrium Residuals

**Files:**
- Create: `engine/math/real.hpp`, `engine/verification/residuals.hpp`
- Modify: `engine/math/{vec3,mat3,quat}.*`, `engine/core/{world,integrator,timestep}.*`, `engine/dynamics/*`, `engine/constraints/*`, `engine/collision/*`, `engine/simulation/rigid_body_simulation.*`
- Test: `tests/regression/test_conditioning_sweep.cpp`

**Interfaces:**
- Produces:
  - `realis::Real` (`double`) throughout solver math.
  - `realis::verification::compute_force_residual(Vec3 sum_F_ext, Vec3 ma, Real F_ref, Real F_scale = 1e-6) -> Real`
  - `realis::verification::compute_moment_residual(Vec3 sum_M_ext, Vec3 I_alpha_plus_w_x_Iw, Real M_ref, Real M_scale = 1e-6) -> Real`

- [ ] **Step 1: Write failing conditioning & residual sweep test (`tests/regression/test_conditioning_sweep.cpp`)**
Pin Review Focus #3: sweep mass ratios `{1, 10, 50, 100}` and spring stiffness ratios `{10, 100, 1000}` across mechanism length scales `{0.05 m, 0.5 m, 5.0 m}` -> assert finite state, drift `< 1%`, and scale-normalized residuals `R_F < 1e-3`, `R_M < 1e-3`.

- [ ] **Step 2: Register in `engine/CMakeLists.txt` and run to observe baseline behavior**

- [ ] **Step 3: Promote solver math to `Real = double` and implement `residuals.hpp`**

- [ ] **Step 4: Build & run full CTest suite**
Run: `cd build && cmake --build . && ctest --output-on-failure`
Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git add engine/ tests/regression/test_conditioning_sweep.cpp
git commit -m "feat(engine): promote internal dynamics to float64 and add scale-normalized residuals"
```

---

### Task 4: Multi-Row 5-DOF Revolute & Prismatic Joints, Gear Constraint, Warm-Starting & Reaction Forces

**Files:**
- Create: `engine/constraints/revolute_joint.hpp` (3 point rows + 2 perpendicular angular alignment rows + optional rotational motor clamped to `±max_torque_Nm * dt`)
- Create: `engine/constraints/prismatic_joint.hpp` (2 transverse linear rows + 3 angular lock rows + optional axial limit + optional linear motor clamped to `±max_force_N * dt`)
- Create: `engine/constraints/gear_constraint.hpp` (`ω_A · a_A + ratio · (ω_B · a_B) = 0`)
- Modify: `engine/constraints/constraint.hpp`, `constraint_solver.cpp`, `engine/simulation/rigid_body_simulation.cpp` (populate `RealisJointReaction` force `[N]` and torque `[N·m]` per joint from accumulated impulses divided by `dt`)
- Test: `tests/verification/verify_gear_train.cpp`

**Interfaces:**
- Produces: Multi-row `RevoluteJoint`, `PrismaticJoint`, `GearConstraint`, warm-start impulse cache, and `RigidBodySimulation::get_joint_reactions() -> std::vector<JointReaction>`.

- [ ] **Step 1: Write failing test (`tests/verification/verify_gear_train.cpp`)**
Verify 2:1 gear train driven by revolute motor (`target_angular_velocity_rad_s = 10.0`, `max_torque_Nm = 20.0`): assert `|ω₂/ω₁ + 0.5| < 1e-2`, reaction torque ratio `|τ₂/τ₁ - 2.0| < 0.05`, motor torque strictly `≤ 20.0 N·m`, and scale-normalized moment residual `R_M < 1e-2`.

- [ ] **Step 2: Build & run CTest to verify fail**

- [ ] **Step 3: Implement multi-row joints, warm-starting, and reaction force/torque readouts**

- [ ] **Step 4: Build & run CTest + Python bridge tests**
Run: `cd build && cmake --build . && ctest --output-on-failure` and `python -m unittest discover -s tests/python -v`
Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git add engine/ tools/cpp_bridge.py tests/verification/verify_gear_train.cpp
git commit -m "feat(constraints): implement 5-DOF revolute/prismatic joints, gears, and reaction readouts"
```

---

### Task 5: Flagship Crank–Slider Mechanism & Full 10-Benchmark Multibody Verification Suite

**Files:**
- Create: `tests/verification/verify_crank_slider.cpp` (exact 4-body / 4-joint topology: Ground, Crank–Ground Revolute w/ motor, Crank–Rod Revolute, Rod–Piston Revolute, Piston–Ground Prismatic)
- Create: `tests/verification/verify_pendulum.cpp`, `verify_double_pendulum.cpp`, `verify_angular_momentum.cpp`
- Create: `tests/physics/test_sat_angular_collision.cpp` + oriented SAT box–box & angular contact impulse (`r × J`) + `engine/collision/spatial_hash.hpp`
- Modify: `engine/verification/benchmark_library.hpp`, `engine/CMakeLists.txt`

**Interfaces:**
- Consumes: `RigidBodySimulation`, `RevoluteJoint`, `PrismaticJoint`, `BenchmarkLibrary`, `ConservationResiduals`, `ErrorNorms`, `residuals.hpp`.
- Produces: Complete 10-benchmark CTest gate (Free fall, Simple pendulum + convergence `dt/dt÷2/dt÷4`, Double pendulum coupled dynamics, Rigid-body angular momentum conservation, Gear train, Crank-slider kinematics + reaction equilibrium, Off-center SAT angular collision, Mass/stiffness ratio sweep, Stiff spring stability, Constraint drift stress test).

- [ ] **Step 1: Write all benchmark CTest targets with explicit analytical & scale-normalized assertions**
For `verify_crank_slider.cpp` (`r = 0.05 m`, `l = 0.15 m`, `ω = 10 rad/s`, `max_torque_Nm = 50 N·m`):
- Piston `x(θ)` matches `r cos(θ) + √(l² - r² sin²(θ))` within `1e-3 m` across 3 revolutions.
- Stroke equals `2r = 0.10 m`; `ẋ(θ)` and `ẍ(θ)` match analytical derivatives within `2%`.
- Transverse piston drift `< 1e-4 m`; joint position errors `< 1e-4 m`.
- Scale-normalized dynamic force & moment equilibrium on the connecting rod: `R_F < 1e-2`, `R_M < 1e-2`.

- [ ] **Step 2: Implement spatial hash, oriented SAT + `r × J` contacts, and tune solver iterations until all 10 benchmarks pass**

- [ ] **Step 3: Run full CTest suite**
Run: `cd build && cmake ../engine && cmake --build . && ctest --output-on-failure`
Expected: ALL 10 multibody benchmarks + unit/FEM/C-API tests PASS.

- [ ] **Step 4: Commit**
```bash
git add engine/ tests/
git commit -m "test(vv): complete 10-benchmark multibody suite with canonical crank-slider topology"
```

---

### Task 6: Double-Precision WASM Build & Automated Native-vs-WASM Numerical Parity Test

**Files:**
- Create: `web/src/workers/wasmSimWorker.js`, `web/src/services/wasmBridge.js`
- Modify: `engine/CMakeLists.txt` (verify `realis_sim_wasm` compiles with `double` internal math & exports C ABI v2)
- Modify: `web/src/hooks/useSimulation.js` (support `wasm_live` preview backed by `wasmBridge.js` with honest provenance `engineUsed: "cpp_realis_wasm_f64"`)
- Test: `tests/python/test_native_wasm_parity.py` (or Node parity script `tests/parity/check_native_wasm_parity.mjs`)

**Interfaces:**
- Produces: Automated parity harness running identical crank-slider and pendulum inputs through native `realis_sim` (`ctypes`) and `realis_sim_wasm` (Node WebAssembly runtime) and asserting `max_pose_diff < 1e-5` (float32 frame boundary), `max_body_state_d_diff < 1e-8`, and `max_reaction_diff_rel < 1e-8` (Review Focus #2). Also enforces in `tools/server.py` that reaction-load extraction, FEM handoff, and V&V routes require native `realis_sim` (`503` if absent; Python fallback allowed for preview only).

- [ ] **Step 1: Write parity test (`tests/parity/check_native_wasm_parity.mjs` + Python driver `tests/python/test_native_wasm_parity.py`)**

- [ ] **Step 2: Build WASM target via Emscripten (`emcmake cmake ../engine && cmake --build . --target realis_sim_wasm`) and implement `wasmSimWorker.js` + `wasmBridge.js`**

- [ ] **Step 3: Run parity test + `cd web && npm test`**
Expected: PASS (explicit skip with actionable message if `emcc` not installed on host).

- [ ] **Step 4: Commit**
```bash
git add engine/CMakeLists.txt web/src/workers/ web/src/services/wasmBridge.js web/src/hooks/useSimulation.js tests/parity/ tests/python/test_native_wasm_parity.py
git commit -m "feat(wasm): wire double-precision WASM worker and native-vs-WASM numerical parity tests"
```

---

## Stage 3 — Integrated v1 Mechanical CAD Workspace (`build123d` / OpenCASCADE — 2D & 3D Parity)

### File Map (Stage 3)
- Create: `tools/cad/__init__.py`, `tools/cad/ocp_service.py`, `tools/cad/parametric_parts.py` (crank, connecting rod with big-end/small-end cylindrical bore surface IDs, piston, ground bracket), `tools/cad/extrude_2d.py` (2D closed-profile extrusion with automatic interior-circle through-hole/bore subtraction & cylindrical face tagging), `tools/cad/api.py`.
- Modify: `web/src/scene/units.js` (update default `pixelsPerMetre` to `1000 px/m = 1 mm/px` with explicit backward-compatible preservation when importing v2 JSON carrying its own `units.pixelsPerMetre`), `web/src/workspaces/DesignWorkspace.jsx` (explicit `mm`/`m` engineering grid & dimension labels on 2D canvas + unify `/simulate`).
- Create: `web/src/components/JointGizmos.jsx`, `web/src/components/StaleBanner.jsx`, `web/src/components/CrankSliderPreset.jsx`.
- Modify: `web/src/components/Viewport3D.jsx`, `web/src/components/PropertiesPanel.jsx`.
- Tests: `tests/python/test_cad_service.py`, `tests/python/test_extrude_2d_cad.py`, `web/src/scene/__tests__/jointAuthoring.test.js`.

**Explicit v1 CAD Scope:** Parameter-driven 3D component generation, **2D-to-CAD engineering extrusion with automatic interior bore subtraction**, STEP import/export, assembly hierarchy & transforms, joint/material authoring, B-Rep topology validation, and geometry revision tracking. (Full 2D sketch constraint solver, feature-history tree, and complex surface modeling are deferred to Post-v1.)

---

### Task 7: `build123d` (OpenCASCADE) Parametric Parts, 2D-to-CAD Bore Extrusion, STEP Exchange & Topology Tagging

**Files:**
- Create: `tools/cad/__init__.py`, `tools/cad/ocp_service.py`, `tools/cad/parametric_parts.py`, `tools/cad/extrude_2d.py`, `tools/cad/api.py`
- Modify: `tools/server.py` (mount `cad_router`, report `cad_kernel` in `/health`), `web/src/scene/units.js` (`1000 px/m` default with saved-scene migration compatibility)
- Test: `tests/python/test_cad_service.py`, `tests/python/test_extrude_2d_cad.py`

**Interfaces:**
- Produces:
  - `build_connecting_rod(length_m, width_m, thickness_m, big_end_radius_m, small_end_radius_m, fillet_radius_m) -> CadArtifact`
  - `extrude_2d_profile(outer_profile, interior_circles, thickness_m) -> CadArtifact` (converts closed 2D `mm`/`m` profile into watertight `build123d` solid, subtracting interior circles as through-holes and tagging each cylindrical bore face ID)
  - `CadArtifact { cad_id, geometry_hash, topology_hash, brep_path, step_path, render_mesh, named_faces: {"big_end_bore": face_id, "small_end_bore": face_id, "shank_fillet_probe": face_id}, volume_m3, inertia_unit_density, valid, diagnostics }`
  - `import_step(step_path) -> CadArtifact` with strict watertight/manifold/positive-volume checks (Review Focus #5).

- [ ] **Step 1: Write failing tests (`tests/python/test_cad_service.py`, `tests/python/test_extrude_2d_cad.py`)**
Verify: (1) parametric connecting rod produces positive volume, tagged bore face IDs, render mesh, and STEP export; (2) 2D closed rectangle (`200 mm × 30 mm`, thickness `10 mm`) containing two interior circles (`r = 10 mm`, `r = 6 mm`) extrudes to exact subtracted volume `V = (0.2*0.03 - π*0.01² - π*0.006²) * 0.01` within `1e-6 m³` with 2 tagged bore surfaces; (3) zero-thickness, open-contour, or corrupt STEP returns `valid == False` cleanly.

- [ ] **Step 2: Implement `tools/cad/` services and routes**

- [ ] **Step 3: Run Python tests**
Run: `python -m unittest discover -s tests/python -v`
Expected: PASS.

- [ ] **Step 4: Commit**
```bash
git add tools/cad/ tools/server.py tests/python/test_cad_service.py
git commit -m "feat(cad): add OpenCASCADE parametric connecting-rod/crank/piston generator, STEP I/O, and bore tagging"
```

---

### Task 8: Assembly Joint/Motor Authoring UI, Crank–Slider Preset & Selective Staleness Badges

**Files:**
- Create: `web/src/components/JointGizmos.jsx`, `web/src/components/StaleBanner.jsx`
- Modify: `web/src/components/Viewport3D.jsx`, `web/src/components/PropertiesPanel.jsx`, `web/src/workspaces/DesignWorkspace.jsx`
- Test: `web/src/scene/__tests__/jointAuthoring.test.js`

**Interfaces:**
- Consumes: `staleDomains` (Task 1), `/api/cad/part` (Task 7), `useSimulation()` (Task 6).
- Produces: Interactive parameter sliders for connecting-rod thickness/length, material (`density`, `E`, `ν`, `σ_y`), crank motor (`targetAngularVelocityRadS`, `maxTorqueNm`), 3D joint/axis gizmos, and clear per-domain stale indicators ("Mesh & FEM stale — geometry edited" vs. "FEM stale — modulus edited").

- [ ] **Step 1: Write failing test (`web/src/scene/__tests__/jointAuthoring.test.js`)**
Verify crank-slider canonical assembly builds valid `/simulate` payload with separated `max_torque_Nm` on crank revolute joint and `max_force_N` on prismatic joint, and editing thickness marks `{mesh: true, multibody: true, fem: true}` while editing color marks nothing stale.

- [ ] **Step 2: Implement `JointGizmos.jsx`, `StaleBanner.jsx`, PropertiesPanel controls, and unify `DesignWorkspace.jsx` onto `useSimulation`**

- [ ] **Step 3: Run `cd web && npm test`**
Expected: PASS.

- [ ] **Step 4: Commit**
```bash
git add web/src/components/ web/src/workspaces/DesignWorkspace.jsx web/src/scene/__tests__/jointAuthoring.test.js
git commit -m "feat(web): add assembly joint gizmos, crank-slider authoring, and selective stale-result banners"
```

---

## Stage 4 — Async Job Queue, Physical Load Transfer, Gmsh & CalculiX Structural Verification

### File Map (Stage 4)
- Create: `tools/solvers/__init__.py`, `tools/solvers/base.py`, `tools/solvers/job_manager.py` (async `JobQueue` + isolated `WorkerManager` + SHA-256 `ArtifactStore` + `ProvenanceRegistry`), `tools/solvers/api.py`.
- Create: `tools/solvers/load_transfer.py` — dedicated Multibody-to-FEM Load-Transfer subsystem (P0).
- Create: `tools/solvers/gmsh_adapter.py` — B-Rep/STEP to `C3D10` mesh with `min_jacobian_det`, `min_scaled_jacobian`, `minSICN` quality metrics and named bore/probe node sets.
- Create: `tools/solvers/calculix_adapter.py` — `.inp` deck builder (bearing pressure distribution + kinematic coupling + optional quasi-static inertial load), isolated `ccx` execution with timeout/memory cap, `.frd`/`.dat` parser.
- Create: `web/src/components/StressOverlay.jsx`, `web/src/components/ColorbarLegend.jsx`.
- Tests: `tests/python/test_job_manager.py`, `tests/python/test_load_transfer.py`, `tests/python/test_gmsh_calculix_fem.py`, `web/src/scene/__tests__/stressColorMap.test.js`.

---

### Task 9: Local SQLite Asynchronous Solver Job Queue, Isolated Subprocess Workers & SHA-256 Provenance Registry

**Files:**
- Create: `tools/solvers/__init__.py`, `tools/solvers/base.py`, `tools/solvers/job_manager.py` (SQLite job/provenance DB at `data/jobs/realis_jobs.db` + isolated per-job subprocess worker pool under `data/jobs/<job_id>/`), `tools/solvers/api.py`
- Modify: `tools/server.py` (mount `solvers_router`)
- Test: `tests/python/test_job_manager.py`

**Interfaces:**
- Produces:
  - `JobState = Literal["queued", "running", "completed", "failed", "cancelled", "unavailable"]`
  - `SolverJob { job_id, domain, solver_name, dependency_hashes, config, work_dir, timeout_s, state, progress, logs, error }`
  - `JobManager.submit(...) -> job_id`, `status(job_id)`, `cancel(job_id)`, `get_result(job_id)`
  - FastAPI routes: `GET /api/solvers/capabilities`, `POST /api/jobs`, `GET /api/jobs/{job_id}`, `POST /api/jobs/{job_id}/cancel`, `GET /api/jobs/{job_id}/result`.
  - Artifact cache keyed by exact domain dependency hashes (`mesh_hash` skips remeshing when only `material_structural_hash` changes!).

- [ ] **Step 1: Write failing tests (`tests/python/test_job_manager.py`)**
Pin Review Focus #1 & missing-solver handling:
- Job transitions `queued → running → completed` asynchronously without blocking request threads; supports `cancel()` and timeout termination.
- Changing `material_structural_hash` reuses cached `mesh_hash` artifact while invalidating FEM `result_hash`.
- Requesting unavailable solver returns `state="unavailable"` with explicit install instructions.

- [ ] **Step 2: Implement `tools/solvers/{base,job_manager,api}.py` and mount in `tools/server.py`**

- [ ] **Step 3: Run Python test suite**
Run: `python -m unittest discover -s tests/python -v`
Expected: PASS.

- [ ] **Step 4: Commit**
```bash
git add tools/solvers/ tools/server.py tests/python/test_job_manager.py
git commit -m "feat(solvers): add async job queue, isolated worker manager, and SHA-256 artifact registry"
```

---

### Task 10: Dual-Mode Reaction-to-FEM Load-Transfer Subsystem & Gmsh `C3D10` Meshing Worker (P0)

**Files:**
- Create: `tools/solvers/load_transfer.py`
- Create: `tools/solvers/gmsh_adapter.py`
- Test: `tests/python/test_load_transfer.py`, `tests/python/test_gmsh_adapter.py`

**Interfaces:**
- Produces:
  - `LoadTransferMode = Literal["pinned_bore_quasistatic", "self_equilibrated_inertia_relief"]`
  - `LoadCase { case_id, mode: LoadTransferMode, crank_angle_rad, sim_time_s, bore_loads: list[BearingLoad], constrained_bores: list[str], inertial_body_accel_mps2, inertial_ang_accel_rads2, stabilization_321_enabled: bool, reference_frame, assumptions: list[str] }`
  - `BearingLoad { surface_name, force_local_N, torque_local_Nm, distribution_model: "cosine_half_bore" | "kinematic_coupling" }`
  - `extract_peak_load_cases(frames, reactions, body_id, joint_map, mode="pinned_bore_quasistatic") -> list[LoadCase]` (requires authoritative native `cpp_realis_core` reactions; transforms world reaction forces & torques into component local CAD frame at peak tension/compression/bending crank angles; computes half-bore cosine bearing pressure `p(φ) = p₀ cos(φ)` over loaded `[-π/2, +π/2]` arc integrating exactly to `force_local_N`; in `self_equilibrated_inertia_relief` mode loads BOTH bores + D'Alembert body acceleration + 3-2-1 weak springs with `R_spring < 1e-4` check).
  - `mesh_step_c3d10(step_path, named_faces, out_dir, characteristic_length_m) -> MeshArtifact` reporting `node_count`, `element_count`, `min_jacobian_det`, `min_scaled_jacobian`, `min_sicn`, surface node sets, and probe-region node sets.

- [ ] **Step 1: Write failing tests (`tests/python/test_load_transfer.py`, `tests/python/test_gmsh_adapter.py`)**
Pin Review Focus #4 & #5:
- Verify integrated half-bore cosine nodal forces recover `force_local_N` with scale-normalized residual `R_F < 1e-6` and apply zero tension on the unloaded half-bore!
- Verify BOTH modes (`pinned_bore_quasistatic` default and `self_equilibrated_inertia_relief` with D'Alembert body forces) preserve equilibrium and reject non-authoritative fallback reaction inputs.
- Verify Gmsh `C3D10` mesh on connecting-rod STEP produces `min_jacobian_det > 0`, `min_sicn > 0.1`, monotonic element count increase at refinement ratio `r = 1.4`, and clean rejection of corrupt/non-manifold STEP.

- [ ] **Step 2: Implement `load_transfer.py` and `gmsh_adapter.py`**

- [ ] **Step 3: Run Python tests**
Run: `python -m unittest discover -s tests/python -v`
Expected: PASS.

- [ ] **Step 4: Commit**
```bash
git add tools/solvers/load_transfer.py tools/solvers/gmsh_adapter.py tests/python/test_load_transfer.py tests/python/test_gmsh_adapter.py
git commit -m "feat(fem): add physical bearing-pressure load transfer and Gmsh C3D10 meshing worker"
```

---

### Task 11: CalculiX Structural Worker, Multi-QoI Mesh Convergence & Three.js Visualization

**Files:**
- Create: `tools/solvers/calculix_adapter.py`
- Create: `tools/vv/mesh_convergence.py`
- Create: `web/src/components/StressOverlay.jsx`, `web/src/components/ColorbarLegend.jsx`
- Modify: `web/src/components/Viewport3D.jsx`, `web/src/workspaces/AnalyzeWorkspace.jsx`
- Test: `tests/python/test_gmsh_calculix_fem.py`, `web/src/scene/__tests__/stressColorMap.test.js`

**Interfaces:**
- Produces:
  - `FemStaticResult { max_displacement_m, strain_energy_J, probe_von_mises_pa: dict[str, float], p99_von_mises_pa, max_von_mises_pa, singularity_ratio, static_yield_safety_ratio, material_model, load_case_summary, reaction_residual_F, reaction_residual_M, nodal_positions, nodal_displacements, nodal_von_mises, surface_triangles, assumptions, limitations, provenance }`
  - `run_mesh_convergence(step_path, load_case, material, h_values=[h0, h0/r, h0/r²]) -> MeshConvergenceReport` computing Richardson extrapolation & GCI on `max_displacement_m`, `strain_energy_J`, and named fillet/shank probe stress, plus explicit singularity warning if `max_von_mises / p99_von_mises` grows monotonically with refinement.

- [ ] **Step 1: Write failing tests (`tests/python/test_gmsh_calculix_fem.py` & `web/src/scene/__tests__/stressColorMap.test.js`)**
- Cantilever beam benchmark (`L = 1.0 m`, `P = 1000 N`, steel `E = 210 GPa`, `ν = 0.3`): tip displacement matches `PL³/(3EI)` within `3%`, `reaction_residual_F < 1e-2`, `reaction_residual_M < 1e-2`.
- Connecting rod under peak crank-slider `LoadCase`: solves cleanly, outputs finite displacement, strain energy, named fillet probe stress, `static_yield_safety_ratio`, and 3-mesh convergence GCI report.
- Frontend stress colormap test: `Pa → MPa`, safe `min == max`/`NaN` handling, configurable safety-ratio target (no hardcoded universal `1.0`/`1.5` claim), and stale banner enforcement.

- [ ] **Step 2: Implement `calculix_adapter.py`, `mesh_convergence.py`, `StressOverlay.jsx`, and `ColorbarLegend.jsx`**

- [ ] **Step 3: Run Python & frontend tests**
Run: `python -m unittest discover -s tests/python -v` and `cd web && npm test`
Expected: PASS.

- [ ] **Step 4: Commit**
```bash
git add tools/solvers/calculix_adapter.py tools/vv/mesh_convergence.py web/src/components/StressOverlay.jsx web/src/components/ColorbarLegend.jsx web/src/components/Viewport3D.jsx web/src/workspaces/AnalyzeWorkspace.jsx tests/python/test_gmsh_calculix_fem.py web/src/scene/__tests__/stressColorMap.test.js
git commit -m "feat(fem,viz): add CalculiX structural worker, multi-QoI mesh convergence, and stress overlay"
```

---

## Stage 5 — Engineering Credibility, ASME V&V Reports & Experimental Validation Harness

### File Map (Stage 5)
- Create: `tools/vv/__init__.py`, `tools/vv/timestep_convergence.py`, `tools/vv/experimental_validation.py`, `tools/vv/report.py`, `tools/vv/api.py`.
- Modify: `tools/server.py` (mount `vv_router`), `web/src/workspaces/WorkspaceRenderer.jsx` (replace placeholder `verify` & `limit` tabs with live V&V Diagnostics, Convergence, Experimental Comparison & Validity Envelope views).
- Tests: `tests/python/test_vv_reports_and_validation.py`.

---

### Task 12: Automated Timestep Convergence, Physical Rig Validation Harness & Reproducible ASME V&V 10 Report Exporter

**Files:**
- Create: `tools/vv/__init__.py`, `tools/vv/timestep_convergence.py`, `tools/vv/experimental_validation.py`, `tools/vv/validation_envelope.py`, `tools/vv/report.py`, `tools/vv/api.py`
- Create: `data/validation/published/` (published mechanism/structural experimental benchmark fixtures for parallel harness development) & `data/validation/crank_slider_rig/` (schema & ingestion directory for calibrated benchtop crank-slider rig calibration + independent validation runs)
- Modify: `tools/server.py`, `web/src/workspaces/WorkspaceRenderer.jsx`
- Test: `tests/python/test_vv_reports_and_validation.py`

**Interfaces:**
- Produces:
  - `run_timestep_convergence(sim_req, dts=[dt, dt/2, dt/4]) -> TimestepConvergenceReport` (observed order `p`, energy drift & joint drift trend).
  - `compare_against_experiment(sim_series, exp_dataset, calibration_cert, repeatability_runs, acceptance_criteria) -> ValidationComparisonReport`:
    - Ingests multi-run calibrated sensor traces (**crank position**, **piston displacement**, **motor torque**, **connecting-rod strain**, and **direct reaction loads** where feasible).
    - Separates **calibration runs** from **independent validation runs**, computes repeatability (Type A uncertainty) + sensor calibration uncertainty (`u_D`) + combined ASME V&V 10 uncertainty `u_val = √(u_num² + u_input² + u_D²)` and validation comparison error `E = S - D`.
  - `check_validation_envelope(current_hashes, operating_conditions, validated_registry) -> { validated: bool, envelope_id: str | None, deviations: list[str] }` — binds validation strictly to specific `geometry_hash`, `material_*_hash`, operating envelope (`rpm`, `torque`), and `solver_hash`; marks ANY user design outside that envelope as **`unvalidated`**.
  - `export_engineering_report(bundle) -> { markdown: str, json: dict }` containing: `project_revision`, all SHA-256 dependency hashes, solver binary/engine versions, native/WASM parity summary, load-transfer mode & assumptions, Code Verification, Solution Verification (timestep + multi-QoI mesh convergence GCI), Experimental Validation status & envelope check, and explicit non-certification / non-universal-validation notice.

- [ ] **Step 1: Write failing tests (`tests/python/test_vv_reports_and_validation.py`)**
Verify:
1. Free-fall & crank-slider timestep convergence returns observed order `p` and shrinking error.
2. Experimental comparison computes repeatability Type A dispersion, `E = S - D`, and `u_val` on published benchmark datasets and rejects datasets that fail to separate calibration vs. independent validation runs.
3. `check_validation_envelope` returns `validated = True` ONLY when geometry/material/solver hashes and RPM/torque match a registered validated envelope, and marks modified user designs `validated = False` (`"unvalidated"`).
4. Exported ASME V&V 10 report includes all SHA-256 hashes, solver versions, load-transfer mode, assumptions, and non-certification notice.

- [ ] **Step 2: Implement `tools/vv/` modules, mount `/api/vv/*`, and wire `verify`/`limit` tabs in `web/`**

- [ ] **Step 3: Parallel Physical Rig Milestone (v1.0 Release Gate)**
Instrument and calibrate the physical crank-slider benchtop test rig (crank encoder, piston displacement sensor, motor torque measurement, connecting-rod strain gauge, direct reaction load cell where feasible), run repeatability & independent validation trials, ingest into `data/validation/crank_slider_rig/`, and archive the signed ASME V&V 10 evidence report.

- [ ] **Step 4: Run full CTest, Python, and Web suites (v1.0 Release Gate)**
Run:
```powershell
cd build; ctest --output-on-failure
cd ..; python -m unittest discover -s tests/python -v
cd web; npm test; npm run build
```
Expected: ALL v1.0 Definition-of-Done gates PASS (Code Verification + Solution Verification + Instrumented Rig Physical Validation).

- [ ] **Step 4: Commit**
```bash
git add tools/vv/ tools/server.py web/src/workspaces/ tests/python/test_vv_reports_and_validation.py
git commit -m "feat(vv): add timestep convergence, experimental validation harness, and reproducible V&V report exporter"
```

---

## Post-v1 Roadmap — Stage 6 (Explicitly Deferred Until v1.0 Passes All Gates)

Do not begin these tracks until the v1.0 crank–slider vertical slice passes every item in the Spec Definition of Done:
- **6A — Thermal & Thermomechanical Coupling:** Elmer / CalculiX steady & transient heat conduction + thermal-expansion stress, validated against 1D/2D analytical diffusion & experimental heat-transfer benchmarks (ASME V&V 20-2009 (R2021)).
- **6B — Fluid Dynamics (OpenFOAM):** Dedicated fluid-domain modeling layer (turbulence model selection, `y+` boundary-layer meshing, inlet/outlet BCs, residual & domain convergence)—treated as a full domain subsystem, not a simple plugin wrapper.
- **6C — GPU Engineering Pass (NVIDIA Warp):** Custom Warp-compiled reduced-order FEM / contact kernels benchmarked directly against CalculiX & `realis_core` on consumer GPUs.
- **6D — Grounded AI Engineering Assistant & Unified OpenCV Sketch Pipeline:** Consolidate `core/ai_import/` onto `tools/sketch_ai/` and ground LLM assistance in verified V&V provenance.
- **6E — Advanced CAD, WebXR & Public Solver SDK:** Full 2D sketch constraint solver & parametric feature history, WebXR viewport over canonical simulation state, and sandboxed third-party solver plugin SDK.

---

## Self-Review Checklist (Rev 2)
- **P0 fixes verified:**
  1. Dependency-graph SHA-256 hashes (`geometry_hash` … `result_hash`) + monotonic `project_revision` with selective invalidation matrix (Task 1 & Task 9).
  2. Dedicated Multibody-to-FEM Load-Transfer subsystem with local-frame transform, cosine half-bore bearing pressure + moment + optional quasi-static inertial load & assumption logging (Task 10).
  3. Formal C ABI v2 with `RealisVec3d`, `RealisJointReaction` (`double`), `RealisApiInfo`, `RealisStatus`, separated `max_force_N` / `max_torque_Nm`, ownership rules, and native/WASM numerical parity test (Task 2 & Task 6).
- **P1 fixes verified:**
  4. Full 10-benchmark multibody suite, exact 4-body/4-joint crank-slider topology, mass/stiffness-ratio sweep, and scale-normalized force/moment residuals `R_F`, `R_M` (Tasks 3–5).
  5. Multi-QoI mesh convergence (displacement, strain energy, non-singular fillet probe stress, `σ_max/σ_p99` singularity check, Gmsh `minSICN`/`minSJ`), **Static Yield Safety Ratio** honest framing, async isolated Job Queue / Workers, and ASME V&V 10/20 Code/Solution/Experimental separation (Tasks 9–12).
- **v1.0 scope discipline verified:** OpenFOAM, Elmer, NVIDIA Warp, expanded AI, WebXR, full sketch-solver CAD, and Public SDK are cleanly quarantined to Post-v1 (Stage 6).
