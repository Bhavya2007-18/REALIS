# REALIS Option A Architecture Specification — Modular Web/Hybrid Engineering Platform (Rev 2)

**Date:** 2026-12-13
**Status:** Approved baseline (Option A committed, revised after technical review)
**v1.0 Acceptance Target:** A unified mechanical design and verification environment for articulated mechanisms, demonstrated end-to-end on a **motor-driven crank–connecting-rod–piston assembly**: modify connecting-rod geometry/material → set crank motor speed & torque limit → simulate motion in real time (native + WASM parity) → extract joint reaction forces & torques → transfer loads onto bore interfaces → generate validated Gmsh `C3D10` mesh → solve structural FEM in CalculiX → run multi-QoI mesh convergence → inspect static yield safety ratio & deformation in Three.js → export a reproducible ASME V&V engineering report.

---

## 1. Intent & Engineering Claim

Engineers currently split design and analysis across disconnected CAD, meshing, multibody, FEM, and visualization packages—rebuilding models and losing provenance on every geometry edit. Conversely, browser physics demos prioritize visual plausibility over numerical truth.

**Engineering Claim:** REALIS **quantifies predicted mechanical performance, identifies failure risks, and reports the solver versions, inputs, assumptions, numerical convergence, and limitations behind every result**. Generating a V&V report does not constitute industrial certification or guaranteed real-world survival.

**Progress Metric:** Measure REALIS by how many engineering problems it solves correctly, reproducibly, and explainably—not by how many external solvers are loosely integrated.

---

## 2. Strict Scope Split: REALIS v1.0 vs. Post-v1

### Included in REALIS v1.0 (Stages 1–5)
- **Local workstation runtime**: Browser React 19 + Three.js/R3F UI (`web/`) talking to `localhost` FastAPI (`tools/server.py`) with local SQLite job/provenance store and filesystem `data/` artifact cache.
- Dependency-graph SHA-256 engineering versioning & selective stale-result invalidation.
- Formal **Hybrid C ABI v2** (`double` internal solver, `RealisJointReaction`, energy, time, `RealisSimState`, and single-body `realis_sim_get_body_state_d` V&V queries; `float32` per-body pose arrays in `RealisFrameOutput`; error codes, explicit ownership, separated `max_force_N` `[N]` vs. `max_torque_Nm` `[N·m]`).
- **Authoritative Solver Policy**: Double-precision Emscripten/WASM (`realis_sim_wasm`) for 60 FPS interactive preview + native C++17 `realis_core` (`realis_sim` via `ctypes`) as the **sole authoritative engine** for reaction-load extraction, FEM handoff, and V&V reports (blocking FEM/V&V if native C++ is absent; Python fallback preview-only with explicit unverified banner), verified via automated native-vs-WASM numerical parity tests (`≤ 1e-8` for `double` reactions/energy, `≤ 1e-5` for `float32` frame poses).
- Exact 4-body / 4-joint crank–connecting-rod–piston flagship mechanism + 10-benchmark physics verification suite (including separate gear-train benchmark, mass/stiffness-ratio sweep, and scale-normalized equilibrium residuals).
- **Full 2D + 3D v1 CAD parity via `pip`-installable `build123d` (wrapping `cadquery-ocp`/`OCP`)**: parameter-driven mechanical parts, STEP import/export, assembly hierarchy & transforms, joint/material authoring, B-Rep validation, geometry revision tracking, AND **2D canvas engineering units** (`mm`/`m` display, configurable `pixelsPerMetre` defaulting to `1000 px/m = 1 mm/px` with v2 migration support) that auto-extrude closed 2D profiles into `build123d` solids and subtract interior circles as tagged through-hole/pin bores.
- Asynchronous local SQLite job queue & isolated subprocess workers (`CADWorker`, `GmshWorker` via `pip gmsh`, `CalculiXWorker` via local `ccx.exe` on `PATH`/`REALIS_CCX_PATH`) with Artifact Store and Provenance Registry.
- **Dual-Mode Multibody-to-FEM Load-Transfer subsystem**: default **Pinned-Bore Quasi-Static** (wristpin constrained, crankpin half-bore cosine bearing pressure + reaction moment) + toggleable **Self-Equilibrated Inertia-Relief** (both bores loaded + D'Alembert inertial body forces + statically determinate 3-2-1 zero-reaction equilibrium check), with explicit assumption logging.
- Gmsh `C3D10` meshing (`min_jacobian_det`, `min_scaled_jacobian`, `minSICN`) + CalculiX static structural FEM + multi-QoI mesh convergence + Three.js von Mises stress / displacement / static yield safety ratio visualization.
- **Mandatory v1.0 Physical Validation Policy (ASME V&V 10-2019 (R2025))**: Requires an **instrumented physical crank-slider test rig** (measuring crank position, piston displacement, motor torque, connecting-rod strain, and direct reaction loads where feasible; calibrated sensors, repeatability/Type A uncertainty, measurement uncertainty `u_D`, independent validation runs separate from calibration, documented acceptance criteria), developed alongside the experimental validation comparison harness tested on published datasets. All validation results bind to exact geometry/material/operating-condition/solver SHA-256 hashes; user designs outside the validated envelope are explicitly marked **unvalidated**; reports never claim universal validation or certification.

### Explicitly Deferred to Post-v1 (Stage 6+)
- Full CFD / OpenFOAM (requires dedicated turbulence, boundary-condition, meshing, and convergence engineering—not a turnkey plugin).
- Thermal and thermomechanical coupling (Elmer / CalculiX thermal).
- GPU computing via NVIDIA Warp (Warp is a kernel programming framework, not a turnkey engineering solver).
- Expanded AI sketch generation and LLM engineering assistant (existing `web/` & `tools/sketch_ai/` routes remain in maintenance mode without gating v1.0).
- Full 2D sketch constraint solver, parametric feature-history tree, and complex surface modeling.
- WebXR / spatial interfaces and Public Third-Party Solver Plugin SDK.

---

## 3. Core Architectural Foundations

### 3.1 Dependency-Based Engineering Versioning (P0)
A single global scene hash cannot distinguish a geometry change from a Young's modulus change or a cosmetic color edit. REALIS uses **SHA-256** content hashes across a typed dependency graph plus a monotonically increasing `project_revision`:

```
Engineering Model (project_revision: uint64)
├── geometry_hash              # Exact B-Rep / parametric dimensions
├── topology_hash              # B-Rep faces/edges/bore surface IDs
├── material_mass_hash         # Density (mass, CoM, inertia tensor)
├── material_structural_hash   # E, nu, yield_strength, constitutive model
├── assembly_hash              # Component transforms & hierarchy
├── constraints_hash           # Joint topology, axes, anchors, limits, motors
├── loads_hash                 # External loads, gravity, reaction load transfer
├── boundary_conditions_hash   # FEM supports / constraints / contact surfaces
├── mesh_hash                  # f(geometry_hash, topology_hash, mesh_config)
├── solver_hash                # Solver binary version + numerical config
└── result_hash                # f(upstream dependency hashes for that domain)
```

**Selective Invalidation Matrix:**
| Change | Invalidated Artifacts | Preserved Artifacts |
| :--- | :--- | :--- |
| Connecting-rod length/thickness | `geometry`, `topology`, `mesh`, multibody, FEM | Unchanged parts |
| Material density (`ρ`) | Mass properties, multibody dynamics, dependent FEM loads | CAD geometry, Gmsh mesh |
| Young's modulus (`E`) / `ν` / `σ_y` | Structural FEM only | CAD geometry, Gmsh mesh, multibody dynamics |
| Motor speed / torque limit | Multibody dynamics, dependent FEM loads | CAD geometry, Gmsh mesh |
| Render color / viewport camera | **Nothing physical** | Everything |

### 3.2 Three Distinct Geometry Representations
1. **Exact CAD geometry** (OpenCASCADE B-Rep / STEP) — geometric source of truth.
2. **Render mesh** (triangulated WebGL buffers for Three.js) — visual display only.
3. **Solver geometry / mesh** (multibody collision primitives / convex hulls; Gmsh `C3D10` quadratic tetrahedra for CalculiX) — numerical discretization only.

### 3.3 C ABI v2 Contract (P0)
All Python (`ctypes`) and browser (`WASM`) bindings consume a versioned C ABI (`engine/simulation/simulation_c_api.h`) with explicit error codes, `double` precision for physics/reactions, separated linear vs. angular actuator units, and documented ownership:

```c
typedef enum {
    REALIS_OK = 0,
    REALIS_ERR_INVALID_ARG = 1,
    REALIS_ERR_NOT_INITIALIZED = 2,
    REALIS_ERR_SINGULAR = 3,
    REALIS_ERR_DIVERGED = 4,
    REALIS_ERR_OOM = 5
} RealisStatus;

typedef struct {
    uint32_t abi_version;      // Semantic ABI version (v2)
    uint32_t struct_size;      // Caller sizeof() check for ABI safety
    uint32_t precision_bits;   // 64 (double internal & reaction API)
} RealisApiInfo;

typedef struct { double x, y, z; } RealisVec3d;
typedef struct { double x, y, z, w; } RealisQuatd;

typedef struct {
    uint64_t joint_id;
    RealisVec3d force_N;       // Reaction force in SI Newtons
    RealisVec3d torque_Nm;     // Reaction torque in SI Newton-meters
    double constraint_error;   // Position/angle constraint drift
} RealisJointReaction;
```

- **Hybrid Precision Boundary:** Internal solver state, `RealisJointReaction`, energy, time, `RealisSimState`, and `realis_sim_get_body_state_d` use `double` (`float64`); per-body pose arrays in `RealisFrameOutput` stay `float32` for compact streaming buffers.
- **Actuator Unit Separation:** Linear/prismatic constraints expose `double max_force_N` (impulse clamp `J_max = max_force_N * dt` in `N·s`); revolute/rotational constraints expose `double max_torque_Nm` (angular impulse clamp `L_max = max_torque_Nm * dt` in `N·m·s`). Generic untyped `max_force` is retired.
- **Memory & Threading Rules:** Every `realis_sim_get_*` allocating buffers has a paired `realis_sim_free_*`; returned pointers remain valid until freed by caller; each `RealisSim*` handle is single-thread affine (distinct instances are independent and thread-safe).
- **Native / WASM Parity & Authority:** `realis_sim_wasm` (`f64`) drives 60 FPS interactive preview; native `realis_sim` (`ctypes`) is the sole authoritative engine for reaction-load extraction, FEM handoff, and V&V reports (FEM/V&V fail explicitly if native C++ is unavailable; Python fallback is preview-only with an unverified banner). Automated parity tests enforce `≤ 1e-8` on `double` reactions/energy and `≤ 1e-5` on `float32` poses.

### 3.4 Canonical v1 Flagship Mechanism: Crank–Connecting-Rod–Piston
Exact 1-DOF articulated closed-loop topology:
| Component | Connection | Constraint Type |
| :--- | :--- | :--- |
| `Ground` | Fixed reference frame | Static (`inv_mass = 0`, `inv_inertia = 0`) |
| `Crank` | Ground ↔ Crank | **Revolute** (motorized: `target_angular_velocity_rad_s`, `max_torque_Nm`) |
| `ConnectingRod` | Crank ↔ ConnectingRod | **Revolute** (crankpin at radius `r`) |
| `Piston` | ConnectingRod ↔ Piston | **Revolute** (wristpin at rod length `l`) |
| `Piston` | Ground ↔ Piston | **Prismatic** (slider along cylinder axis `X`) |

### 3.5 Dual-Mode Multibody-to-FEM Load-Transfer Subsystem (P0)
```
Multibody Engine (Native C++ Reaction Force & Torque Time History per Joint)
        ↓
Critical Load-Case Selection (Crank Angle θ, Time t, Peak Axial/Bending Cases)
        ↓
Coordinate Transformation (World Frame → Component Local CAD Frame)
        ↓
Physical Joint Interface Model (Bore Cylindrical Surface IDs from Topology Hash)
        ↓
Select Load-Transfer Mode:
  ├── [Default] Pinned-Bore Quasi-Static:
  │     Small-end wristpin constrained (kinematic coupling / pinned support),
  │     Big-end crankpin loaded with half-bore cosine bearing pressure + moment
  └── [Toggleable] Self-Equilibrated Inertia-Relief:
        Both bores loaded with half-bore cosine bearing pressures + moments +
        D'Alembert inertial body forces (-ρ·a_cm, -α × r) +
        statically determinate 3-2-1 weak springs (verifying near-zero reaction R_spring < 1e-4)
        ↓
CalculiX .inp Boundary Conditions & Load Deck (with Explicit Assumption Metadata)
```

### 3.6 Asynchronous Solver Job Architecture
External CAE tools (`OCP`, `gmsh`, `ccx`) NEVER execute synchronously inside FastAPI HTTP request handlers:

```
FastAPI API (/api/jobs/*)
        ↓
Solver Orchestrator ──► Provenance Registry & SHA-256 Artifact Store
        ↓
    Job Queue (queued | running | completed | failed | cancelled | unavailable)
        ↓
  Worker Manager (isolated working dirs, timeouts, memory/CPU limits, cancellation)
   ├── CAD Worker (OpenCASCADE OCP)
   ├── Gmsh Worker (C3D10 meshing + minSICN/minSJ quality)
   └── CalculiX Worker (ccx static FEM + .frd/.dat extraction)
```

---

## 4. V&V & Numerical Credibility Standards

- **ASME V&V 10-2019 (R2025)** (computational solid mechanics) & **ASME V&V 20-2009 (R2021)** (CFD/heat transfer) guide three distinct layers:
  1. **Code Verification:** Mathematical equations, units, Jacobians, and analytical benchmarks (10-benchmark multibody suite + Euler-Bernoulli cantilever / 1D bar FEM).
  2. **Solution Verification:** Scale-normalized force/moment equilibrium residuals (`R_F = ‖∑F_ext - m a‖ / max(F_ref, F_scale)`), timestep convergence (`dt`, `dt/2`, `dt/4`), and multi-QoI mesh convergence (`‖u‖_max`, strain energy `U`, named fillet/mid-shank probe stress away from singularities, 99th-percentile stress vs. peak singularity check, systematic refinement ratio `r ≥ 1.3`, GCI uncertainty estimate).
  3. **Physical Validation:** Experimental comparison harness ingesting real benchtop rig sensor traces (crank `ω`, piston `x(t)`, acceleration, pin force, connecting-rod strain gauge) with explicit uncertainty envelopes.
- **Static Yield Safety Ratio (Honest Framing):** Reported strictly as `Static Yield Safety Ratio = σ_yield / σ_vonMises` scoped to isotropic ductile material under quasi-static linear elastic loading, with user/code-configurable acceptance targets—never universal hardcoded `1.0`/`1.5` safety verdicts and explicitly noting fatigue, buckling, plasticity, and thermal effects are outside v1.0 scope.

---

## 5. REALIS v1.0 Definition of Done
1. Crank-slider analytical kinematics (`x(θ)`, `ẋ(θ)`, `ẍ(θ)`, stroke `2r`) pass documented tolerances (2D auto-extruded and 3D parametric assemblies).
2. Native (`ctypes`) and WASM (`f64`) outputs agree within documented numerical parity tolerances (`≤ 1e-8` double reactions/energy; `≤ 1e-5` float32 poses).
3. Scale-normalized force and moment equilibrium residuals pass (`R_F`, `R_M` within tolerance); FEM/V&V refuse unverified fallback solvers.
4. Joint constraint drift stays bounded across mass-ratio and stiffness-ratio sweeps.
5. Gmsh `C3D10` mesh quality checks (`min_jacobian_det > 0`, `min_scaled_jacobian`, `minSICN`) pass.
6. CalculiX FEM passes cantilever benchmark, both load-transfer modes (Pinned-Bore Quasi-Static default + Self-Equilibrated Inertia-Relief), and multi-QoI mesh convergence (displacement, strain energy, non-singular probe stress, equilibrium).
7. Selective dependency-graph invalidation marks affected results stale after geometry, material, or load changes while preserving unaffected artifacts.
8. Physical validation against calibrated, repeatable, independent runs of the instrumented crank-slider test rig (crank position, piston displacement, motor torque, connecting-rod strain, and reaction loads where feasible) passes documented ASME V&V 10 acceptance criteria within its validated envelope, and user designs outside that envelope are explicitly marked **unvalidated**.
9. Every exported engineering report records solver versions, SHA-256 input/dependency hashes, load-transfer assumptions, convergence metrics, validation envelope status, and explicit non-certification limitations.
