# REALIS — Engineering & Physics Simulation Platform

**Real-time, Engineered, Advanced Learning, Interactive Simulation**

REALIS is a **modular web/hybrid engineering simulation environment** built on **One-Way Engineering Truth** and **Multi-Fidelity Think-and-Verify**:

```
Python (physics_lab/) → 3-Tier V&V → C++ (engine/) & External Solvers → Automated Tests → 3D Web Workspace (web/)
```

> **Engineering Claim:** REALIS quantifies predicted mechanical performance, identifies failure risks, and reports the solver provenance, assumptions, numerical drift, and uncertainty behind every result.

## Architecture (Option A: Modular Web/Hybrid)

| Layer | Directory | Technology | Role |
| :--- | :--- | :--- | :--- |
| **Application & 3D Viewport** | `web/` | React 19, Vite, Three.js, React Three Fiber, Drei, Zustand/Zundo, Tailwind v4 | Interactive CAD/assembly editor, 3D visualization, energy/constraint telemetry, AI chat |
| **Orchestration & API** | `tools/`, `core/` | Python, FastAPI, Pydantic, OpenCV, `ctypes` C-API bridge | Simulation API (`/simulate`), C++ solver bridge (`tools/cpp_bridge.py`), Python reference solver (`tools/physics/`), sketch-to-scene pipeline, AI context (`/api/context`), external solver orchestration |
| **Native Real-Time Engine** | `engine/` | C++17 (`realis_core`), C ABI (`simulation_c_api.h`), Emscripten/WASM | Deterministic fixed-timestep rigid-body dynamics, contacts, constraints, motors, energy monitoring, 1D FEM/fluids |
| **Physics Discovery** | `physics_lab/` | Python, NumPy | Mathematical derivation, analytical benchmarks, convergence & instability studies |
| **Verification & Regression** | `tests/` | CTest (C++), `unittest`/`pytest` (Python), `node --test` (JS) | Unit, analytical physics, FEM, regression, and canonical scene round-trip tests |
| **Engineering Docs & Skills** | `docs/`, `.agents/skills/`, `AGENTS.md` | Markdown | Assumptions, ASME V&V methodology, honest limitations, roadmap, agent skills |

### Multi-Fidelity Solver Strategy
1. **Thought Sandbox (Real-Time):** Native C++17 `realis_core` (via C ABI shared library `realis_sim` / `ctypes` or WASM) for fixed-step multibody kinematics, joints, motors, collisions, and reaction loads.
2. **Engineering Pass (Fast Analysis):** Reduced-order / GPU-accelerated models (e.g., NVIDIA Warp) as pluggable backend modules.
3. **High-Fidelity Verification:** Pluggable external engineering solvers orchestrated from the unified canonical data model — **OpenCASCADE (`OCP`)** for exact B-Rep CAD, **Gmsh** for meshing, and **CalculiX / Elmer / OpenFOAM** for structural FEM, thermal, and CFD verification.

### Initial v1 Domain Focus
**Mechanical assemblies and mechanisms** (crank–connecting-rod–piston, gear trains, joints, motors): author or import parts, attach revolute/prismatic/distance/fixed/spring constraints and motors, run verified real-time multibody dynamics, inspect reaction loads and energy drift, and pass peak loads into structural FEM verification.

## Project Structure

```
REALIS/
├── AGENTS.md          # Authoritative engineering rules & architecture conventions
├── docs/              # Assumptions, V&V methodology, limitations, roadmap, plans
├── engine/            # C++17 real-time physics engine + C ABI + WASM target
├── physics_lab/       # Python physics discovery & analytical benchmarks
├── tools/             # FastAPI backend, C++ ctypes bridge, Python fallback solver, OpenCV sketch AI
├── core/              # Sketch-to-simulation pipeline contracts
├── web/               # React 19 + Three.js / R3F CAD & simulation workspace
├── tests/             # C++ (CTest) and Python verification & regression suites
├── data/              # Material properties, canonical scenes, reproducible results
└── examples/          # C++ phase demonstrations
```

## Quick Start

### 1. Build & Test the C++ Engine + Shared Library (`realis_sim`)
Prerequisites: CMake 3.15+, C++17 compiler (MSVC, GCC, or Clang).

```bash
mkdir build
cd build
cmake ../engine
cmake --build .
ctest --output-on-failure
```

Building `realis_sim_shared` places the native C-API library (`realis_sim.dll` / `librealis_sim.so`) in `build/`, which `tools/cpp_bridge.py` automatically detects at startup.

### 2. Run the Python Backend & Tests
Install dependencies from the repository **root** (do not run `pip install` inside `web/`):

```bash
pip install -r requirements.txt
python -m unittest discover -s tests/python -v
uvicorn tools.server:app --reload --port 8000
```

Check solver status at `http://localhost:8000/health` — it reports honestly whether `cpp_realis_core` or `python_reference_v0.2` is active.

### 3. Run the Frontend Workspace & Tests

```bash
cd web
npm install
npm test
npm run dev
```

## Contributing
1. Read [AGENTS.md](AGENTS.md), [docs/assumptions.md](docs/assumptions.md), and [docs/validation.md](docs/validation.md).
2. Follow **One-Way Engineering Truth**: validate math & conservation in `physics_lab/` before implementing in `engine/`, and add automated regression tests in `tests/`.
3. Never commit fabricated UI metrics or silently swallow solver/validation errors.
