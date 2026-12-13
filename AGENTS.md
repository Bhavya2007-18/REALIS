# REALIS — Project Engineering Rules (Option A: Modular Web/Hybrid Platform, Rev 2)

## Architecture Commitment
REALIS is a **modular web/hybrid engineering simulation platform**:
- **Frontend (`web/`)**: React 19 + Vite + Three.js / React Three Fiber / Drei + Zustand/Zundo + Tailwind v4. Visualizes canonical scene state, joint/motor gizmos, stress/displacement overlays, and simulation telemetry; **never acts as the authoritative physics solver**.
- **Orchestration Backend (`tools/`)**: FastAPI (`tools/server.py`) + asynchronous solver job queue & isolated workers (`tools/solvers/`), `ctypes` C-API bridge (`tools/cpp_bridge.py`), Python reference fallback (`tools/physics/`), and OpenCASCADE CAD service (`tools/cad/`). External CAE binaries (`OCP`, `gmsh`, `ccx`) must never run inline inside FastAPI HTTP handlers.
- **Native Real-Time Engine (`engine/`)**: C++17 `realis_core` deterministic fixed-timestep multibody physics engine (targeting `double` internal math in Stage 2), exposed through a versioned C ABI (`engine/simulation/simulation_c_api.h`) compiled as:
  1. Native shared library (`realis_sim.dll` / `librealis_sim.so`) consumed via Python `ctypes` (`tools/cpp_bridge.py`).
  2. Double-precision Emscripten/WASM module (`realis_sim_wasm`) verified against the native build via automated numerical parity tests.
- **Physics Discovery (`physics_lab/`)**: Python mathematical derivation, reference solutions, and convergence experiments.
- **Verification & Regression (`tests/`)**: C++ CTest targets (`unit/`, `physics/`, `verification/`, `fem/`, `regression/`), Python verification tests (`tests/python/`), and frontend canonical scene/versioning/simulation tests (`web/src/**/*.test.js`).

## Non-Negotiable Engineering Laws
1. **One-Way Engineering Truth**: `Python (physics_lab/) → Code/Solution/Physical V&V → C++ (engine/) / External Solver → Automated Tests (tests/) → Visualization (web/)`.
2. **ASME V&V 10-2019 (R2025) & V&V 20-2009 (R2021) Discipline**:
   - *Code Verification*: Governing equations, SI units, Jacobians, and analytical benchmarks.
   - *Solution Verification*: Scale-normalized equilibrium residuals (`R_F`, `R_M`), mass/stiffness conditioning sweeps, timestep convergence (`dt`, `dt/2`, `dt/4`), and multi-QoI mesh convergence (displacement, strain energy, non-singular fillet probe stress, `σ_max/σ_p99` singularity check, Gmsh `minSICN`/`minSJ`).
   - *Physical Validation*: Experimental comparison harness against benchtop rig sensor traces with combined uncertainty (`u_val`); never imply V&V reports equal industrial certification.
3. **Honest Provenance — Never Fabricate Metrics**:
   - Every simulation result must identify solver backend (`engine_used`), solver version, SHA-256 dependency hashes, timestep/config, residuals/drift, assumptions, and warnings.
   - Label FEM margin strictly as **Static Yield Safety Ratio** (`σ_yield / σ_vonMises`, scoped to isotropic ductile quasi-static loading with user-configurable criteria) rather than universal safety verdicts.
   - Never display hardcoded metrics or silently mask failed backend calls or stale post-edit results.
4. **Dependency-Graph Versioning & SI Units**:
   - Internal canonical convention: SI (`m`, `kg`, `s`, `rad`, `N`, `N·m`, `J`, `Pa`), right-handed Y-up, gravity `y = -9.81 m/s²`.
   - Separate linear vs. rotational actuator units explicitly (`max_force_N` `[N]` with `J_max = F_max·dt` vs. `max_torque_Nm` `[N·m]` with `L_max = τ_max·dt`).
   - Track separate SHA-256 hashes per engineering concern (`geometry_hash`, `topology_hash`, `material_mass_hash`, `material_structural_hash`, `assembly_hash`, `constraints_hash`, `loads_hash`, `boundary_conditions_hash`, `mesh_hash`, `solver_hash`, `result_hash`) + monotonic `project_revision`. Render-only edits (`color`, `camera`) invalidate nothing physical.
   - Maintain distinct **CAD geometry**, **render mesh**, and **solver mesh** representations.
5. **Strict v1.0 Domain Focus**:
   - Deliver a verified end-to-end **motor-driven crank–connecting-rod–piston** vertical slice (4-body / 4-joint topology, physical bearing-pressure load transfer, Gmsh `C3D10`, CalculiX FEM, convergence & report) before expanding into Stage 6 multiphysics (OpenFOAM, Elmer, NVIDIA Warp, expanded AI, WebXR, public SDK).
6. **Timestep Rule**:
   - Fixed timestep is mandatory for the real-time multibody core (`engine/`). External FEM/CFD solvers use solver-appropriate/adaptive stepping logged in provenance.

## Workspace Conventions
- Do not add `pybind11` back into `engine/CMakeLists.txt` without fixing Windows ABI portability; use the versioned C ABI (`simulation_c_api.h`) via `ctypes` and WASM.
- Register every C++ test executable with `add_test(...)` in `engine/CMakeLists.txt` and ensure failing assertions return a non-zero exit code.
- Keep `web/` tests runnable with `npm test` (`node --test "src/**/*.test.js"`).
