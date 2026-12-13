# Known Limitations (Honest Engineering Ledger)

This document records actual, verified limitations of the current codebase so users and contributors never mistake approximations for industrial-grade accuracy.

## 1. Physics Engine (`engine/` & `tools/physics/`)

### Numerical Precision
- **C++ engine (`engine/`)** currently uses 32-bit `float` (`Vec3`, `Quat`, `Mat3`, `RealisVec3`). Large scale ratios (masses outside `[0.01, 1000] kg`, coordinates `> 1000 m`, or very stiff joints) suffer precision loss. Promotion to internal `double` precision is planned in Stage 2.

### Collision Detection & Response
- **Broadphase (`engine/collision/broadphase.cpp`)**: `O(n²)` pairwise bounding-sphere check; intended for `< 500` rigid bodies until spatial hashing / BVH is implemented.
- **Narrowphase (`engine/collision/narrowphase.cpp`)**: Supports sphere–sphere, sphere–plane, box–plane (single deepest corner), sphere–box, and axis-aligned box–box approximations. Full oriented box–box SAT manifold clipping, GJK/EPA convex-hull contacts, and Continuous Collision Detection (CCD) are **not yet implemented**.
- **Contact solver (`engine/collision/solver.cpp`)**: Linear sequential impulse with Coulomb friction and Baumgarte/slop positional projection; full multi-point contact manifolds with angular impulse coupling (`r × J`) and warm-starting are planned for Stage 2.

### Constraints & Multibody
- **Current C++ `ConstraintSolver`**: Single-row sequential impulse solver with bounded Baumgarte stabilization (`beta / dt`). Full 5-DOF revolute and 5-DOF prismatic constraints are approximated using reduced constraint rows until multi-row block joint constraints (Stage 2) are completed.
- **Python fallback solver (`tools/physics/`)**: Pure-Python particle/rigid-body approximation with AABB collisions, distance/fixed/hinge/slider/spring constraints, and basic angular/linear motors. Intended as a transparent fallback when the compiled C++ `realis_sim` library is absent—not for high-stiffness industrial assemblies.

### Multiphysics & External Solvers
- **Not yet integrated**: OpenCASCADE (`OCP`) parametric B-Rep CAD kernel, Gmsh meshing, CalculiX / Elmer structural & thermal FEM orchestration, OpenFOAM CFD, NVIDIA Warp GPU passes, Featherstone articulated dynamics, and 3D soft-body FEM.
- **Present as 1D prototypes only**: 1D axial bar FEM (`engine/fem/bar1d_solver.hpp`), 1D compressible flow (`engine/fluids/compressible_1d.cpp`), and simplified rigid–FEM sphere coupling (`engine/coupling/rigid_fem_coupler.cpp`).

## 2. Backend, AI & Computer Vision (`tools/`, `core/`)
- **C++ native bridge (`tools/cpp_bridge.py`)**: Automatically uses `realis_sim.dll` / `librealis_sim.so` when built via CMake (`engine/CMakeLists.txt`). If the shared library has not been compiled yet, `/simulate` transparently falls back to `tools/physics/` and reports `engine_used: "python_reference_v0.2"`.
- **`/api/chat`**: Currently deterministic rule-based parsing + live `/api/context` simulation summary inspection (no live external LLM API key configured by default).
- **Sketch pipelines**: Local OpenCV contour/Hough detection (`tools/sketch_ai/`) handles clean 2D geometric sketches (rectangles, circles, lines) with approximate scale; `core/ai_import/` remains a prototype pipeline awaiting unified consolidation.

## 3. Frontend (`web/`)
- **WASM runtime**: CMake defines the `realis_sim_wasm` target, but prebuilt `.wasm`/`.js` artifacts and a browser WASM worker loader are not yet wired into `web/public/`; live browser simulations currently execute via `POST /simulate` (with explicit offline warning if the backend is unreachable).
- **Legacy 2D/3D dual state**: `useStore` still maintains `objects[]` (2D pixel drafts) and `shapes3D[]` (native 3D) projected through `web/src/scene/buildCanonicalScene.js`. Several secondary tabs (`realis`, `verify`, `limit`, `material`) and sidebar views (`search`, `git`, `debug`, `extensions`) are placeholder panels scheduled for Stage 1–4 implementation.
- **Unit convention boundary**: `useStore.simulationSettings.gravity.y` remains down-positive (`+9.81`) for legacy compatibility and is negated at API/canonical boundaries (`web/src/scene/units.js`).

---

**Last updated**: 2026-12-13
