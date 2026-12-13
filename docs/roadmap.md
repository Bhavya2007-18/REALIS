# REALIS Development Roadmap (Option A — Modular Web/Hybrid Platform, Rev 2)

## Strategic Philosophy
Measure REALIS's progress by **how many engineering problems it solves correctly, reproducibly, and explainably** — not by how many external solvers are loosely integrated.

- **v1.0 Acceptance Target:** A unified mechanical design and verification environment for articulated mechanisms, demonstrated end-to-end on a **motor-driven crank–connecting-rod–piston assembly** (parametric CAD edit → verified native & WASM multibody dynamics → reaction forces/torques → physical bore load transfer → Gmsh `C3D10` mesh → CalculiX structural FEM → multi-QoI convergence → Three.js stress/displacement visualization → reproducible V&V report).
- **Implementation Order:** Validate the data/ABI foundation and multibody physics engine **before** expanding CAD and external FEM workers, and defer non-v1 domains (CFD, thermal, Warp, expanded AI, WebXR, public SDK) to Stage 6.

---

## Stage 0 — Baseline Audit & Stabilization (Completed)
- [x] Codebase audit across `engine/`, `tools/`, `core/`, `web/`, `tests/`, `docs/`, `.agents/skills/`.
- [x] Fixed C++17 `realis_core` compile errors, `World` constraint stepping, Baumgarte scaling, broadphase/narrowphase basics, `realis_sim_shared` C ABI DLL exports, and CTest registration.
- [x] Added Python `ctypes` bridge (`tools/cpp_bridge.py`), fixed `tools/physics/` reference solver & `tools/server.py` provenance/context wiring, and fixed critical `web/` HTTP 422, telemetry, serialization, and workspace bugs.

## Stage 1 — Engineering Data Foundation & C ABI v2 (v1.0 P0)
- [ ] Dependency-graph **SHA-256** versioning (`geometry_hash`, `topology_hash`, `material_mass_hash`, `material_structural_hash`, `assembly_hash`, `constraints_hash`, `loads_hash`, `boundary_conditions_hash`, `mesh_hash`, `solver_hash`, `result_hash`) + monotonic `project_revision` with selective invalidation (JS + Python hash parity).
- [ ] Formal **C ABI v2** (`RealisStatus`, `RealisApiInfo`, `RealisVec3d`/`RealisQuatd`, `double` `RealisJointReaction`, explicit pointer ownership/thread affinity, and separated `max_force_N` `[N]` vs. `max_torque_Nm` `[N·m]`).

## Stage 2 — Verified Multibody Engine (Native + WASM + Crank–Slider)
- [ ] Promote internal C++ solver arithmetic to `double` (`float64`) and add scale-normalized force/moment equilibrium residuals (`R_F`, `R_M`).
- [ ] Implement 5-DOF multi-row revolute & prismatic joints, gear constraints (separate benchmark), warm-starting, and joint reaction force/torque readouts.
- [ ] Complete the 10-benchmark verification suite (free fall, simple & double pendulum, angular momentum, gear train, canonical 4-body/4-joint crank–slider, off-center SAT angular collision, mass/stiffness-ratio sweep, stiff spring, constraint drift stress test).
- [ ] Wire double-precision `realis_sim_wasm` WebWorker into `web/` and pass automated **native-vs-WASM numerical parity tests**.

## Stage 3 — Integrated v1 Mechanical CAD Workspace (`OpenCASCADE`)
- [ ] Scoped v1 CAD via OpenCASCADE (`OCP`): parameter-driven mechanical parts (crank, connecting rod with tagged bore faces, piston), STEP import/export, assembly transforms, material & joint authoring, B-Rep validation, and geometry revision tracking.
- [ ] 3D joint/axis/motor gizmos and per-domain stale-result banners in `web/`.

## Stage 4 — Async Structural Verification (`Load Transfer` + `Gmsh` + `CalculiX`)
- [ ] Asynchronous `SolverOrchestrator` → `JobQueue` → isolated `WorkerManager` (`CADWorker`, `GmshWorker`, `CalculiXWorker`) → SHA-256 `ArtifactStore` & `ProvenanceRegistry` (never execute external solvers inline in FastAPI).
- [ ] Dedicated **Multibody-to-FEM Load-Transfer subsystem**: local-frame transform, half-bore cosine bearing pressure + moment distribution, optional quasi-static D'Alembert inertial loads, and explicit assumption logging.
- [ ] Gmsh `C3D10` meshing (`min_jacobian_det`, `min_scaled_jacobian`, `minSICN`) + CalculiX static FEM + multi-QoI mesh convergence (displacement, strain energy, non-singular fillet probe stress, `σ_max/σ_p99` singularity check, GCI).
- [ ] Three.js von Mises stress, displacement, and **Static Yield Safety Ratio** visualization with configurable acceptance criteria.

## Stage 5 — Engineering Credibility & V&V Reports (v1.0 Release Gate)
- [ ] Automated timestep convergence runner (`dt`, `dt/2`, `dt/4`) and reproducible engineering report exporter (solver versions, SHA-256 hashes, inputs, assumptions, limitations, non-certification notice).
- [ ] Experimental validation comparison harness (ASME V&V 10-2019 (R2025): `E = S - D`, combined uncertainty `u_val`) ready to ingest benchtop crank-slider rig measurements (crank `ω`, piston `x(t)`, acceleration, pin forces, rod strain gauges).

## Stage 6 — Post-v1 Expansion (Explicitly Deferred)
- [ ] Thermal & thermomechanical coupling (Elmer / CalculiX thermal).
- [ ] Fluid dynamics domain subsystem (OpenFOAM — turbulence, boundary layers, convergence per ASME V&V 20-2009 (R2021)).
- [ ] GPU engineering kernels (NVIDIA Warp framework benchmarked against CalculiX/`realis_core`).
- [ ] Grounded LLM engineering assistant & consolidated OpenCV sketch pipeline.
- [ ] Full parametric sketch-constraint / feature-history CAD, WebXR spatial interface, and sandboxed Public Solver SDK.

---

**Detailed implementation plan**: [docs/superpowers/plans/2026-12-13-realis-option-a-dev-plan.md](superpowers/plans/2026-12-13-realis-option-a-dev-plan.md)
**Architecture specification**: [docs/superpowers/specs/2026-12-13-realis-option-a-architecture.md](superpowers/specs/2026-12-13-realis-option-a-architecture.md)
**Last updated**: 2026-12-13
