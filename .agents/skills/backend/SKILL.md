---
name: realis-backend
description: Develops and maintains the REALIS Python/FastAPI orchestration backend (tools/server.py, tools/cpp_bridge.py, tools/physics/, tools/sketch_ai/) and pluggable external solver adapters (OpenCASCADE, Gmsh, CalculiX, Elmer, NVIDIA Warp). Use when modifying API routes, Pydantic request/response schemas, C++ ctypes C-API bridging, solver orchestration, provenance metadata, or AI context endpoints.
---

# REALIS Backend & Solver Orchestration Skill

## 1. Purpose
The REALIS backend (`tools/`) is the orchestration hub of the Option A Modular Web/Hybrid architecture. It connects the React/R3F frontend (`web/`), native C++17 `realis_core` (`engine/` via `simulation_c_api.h` + `ctypes`), Python reference solvers (`tools/physics/`), computer vision (`tools/sketch_ai/`), AI context (`/api/context`, `/api/chat`), and pluggable external CAE solvers (`OpenCASCADE`, `Gmsh`, `CalculiX`, `Elmer`, `OpenFOAM`, `NVIDIA Warp`).

```
web/ (Canonical SI JSON)
        ↓
FastAPI (tools/server.py)
        ↓
┌───────────────────────┬──────────────────────────┬────────────────────────┐
│ Real-Time Multibody   │ Fast GPU Pass (Stage 5)  │ High-Fidelity CAE      │
│ tools/cpp_bridge.py   │ NVIDIA Warp adapter      │ OpenCASCADE (OCP)      │
│ (realis_sim C ABI)    │                          │ Gmsh + CalculiX/Elmer  │
│ fallback: tools/physics│                         │                        │
└───────────────────────┴──────────────────────────┴────────────────────────┘
        ↓
Authoritative Frame + Telemetry + Provenance + /api/context
```

## 2. Core Contracts

### API & Schema Discipline
- All simulation API coordinates, dimensions, masses, velocities, forces, and gravity vectors use **SI units**, **right-handed Y-up** (`gravity = (0, -9.81, 0)`).
- Never drop request fields silently between Pydantic models and solver calls (e.g., `geometry.rotation`, `motor_enabled`, `target_velocity`, `max_force`, `min_limit`, `max_limit`, `angle_limit`).
- Every simulation response MUST include honest provenance:
  - `engine_used` (`"cpp_realis_core"` vs `"python_reference_v0.2"` vs external solver id)
  - `energy_drift` (computed from `t = 0` initial energy vs final energy, never hardcoded `0.0`)
  - `warnings` (NaN/clamp/fallback/assumption notes)

### C++ Bridging Rule
- Prefer the stable C ABI (`engine/simulation/simulation_c_api.h`) compiled as `realis_sim_shared` and loaded via Python `ctypes` (`tools/cpp_bridge.py`) over `pybind11` (which broke Windows binary compatibility).
- Always pair every C-API allocation (`realis_sim_get_frame`, `realis_sim_get_state`) with its matching free function (`realis_sim_free_frame`, `realis_sim_free_state`) inside `try/finally`.
- When the native C++ shared library is not built on the host, fall back transparently to `tools/physics/` and report `cpp_engine_available: false` on `/health` and `engine_used: "python_reference_v0.2"` in `/simulate`.

### External Solver Orchestration (Stage 3+)
- Version and hash `(geometry_version, materials, constraints, loads, solver_config)` before invoking meshing or FEM/CFD jobs.
- Reject or flag stale results whenever CAD geometry or material parameters change.
- Run heavy external solvers (`gmsh`, `ccx`, `ElmerSolver`, `OpenFOAM`) in isolated working directories with timeouts and structured stdout/stderr diagnostics.

### AI & Context Endpoints
- `/api/context` returns a compact, authoritative snapshot of the most recent simulation run (objects, constraints, `engine_used`, energy summary, `energy_drift`, contact count, final states, warnings).
- `/api/chat` must ground answers in `req.scene` and `/api/context`; never invent fake metrics or ignore supplied scene/simulation context.

## 3. Verification
Run backend and physics tests from the repo root:
```bash
python -m unittest discover -s tests/python -v
```
Every bug fix in `tools/server.py`, `tools/physics/`, or `tools/cpp_bridge.py` must add a targeted regression test under `tests/python/`.
