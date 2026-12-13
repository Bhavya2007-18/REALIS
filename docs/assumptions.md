# Core Assumptions & Conventions

## Coordinate Systems

### Canonical Right-Handed Coordinate System
REALIS uses a **right-handed, Y-up** coordinate system across the C++ engine, FastAPI `/simulate` API, and canonical scene schema (`web/src/scene/units.js`):
- **X-axis**: Right
- **Y-axis**: Up (standard Earth gravity is `g = (0, -9.81, 0) m/s²`)
- **Z-axis**: Out of screen (toward viewer)
- **Rotations**: Right-hand rule; quaternions `(w, x, y, z)` internally in C++, Euler XYZ radians at serialization boundaries.

### Documented Legacy Frontend Boundaries
To avoid silently altering existing editor behavior, legacy screen-space conventions in `web/` convert explicitly at boundaries (`web/src/scene/units.js`):
- `useStore.simulationSettings.gravity.y = +9.81` (down-positive) → negated to `-9.81` when building canonical scenes or calling `/simulate`.
- 2D draft `objects[]` store pixel coordinates and clockwise scalar degrees → converted to SI metres (`DEFAULT_PIXELS_PER_METRE = 100`) and radians via `buildCanonicalScene`.

## Units

### SI Base Units
All physics equations and canonical scene exports use **SI units**:
- Length: meters (`m`)
- Mass: kilograms (`kg`)
- Time: seconds (`s`)
- Angle: radians (`rad`)
- Force: newtons (`N`)
- Torque: newton-meters (`N·m`)
- Energy: joules (`J`)
- Stress (FEM stage): pascals (`Pa`)

### Physical Constants
- Gravitational constant: `G = 6.67430 × 10⁻¹¹ m³ kg⁻¹ s⁻²`
- Standard gravity: `g = 9.81 m/s²` (`9.80665 m/s²` for high-precision analytical benchmarks)

## Numerical Precision

### Current vs. Target Floating-Point Precision
- **Current C++ engine (`engine/`)**: `float` (32-bit IEEE 754) for real-time structures and C ABI (`RealisVec3`).
- **Python discovery & reference (`physics_lab/`, `tools/physics/`)**: `float64` (64-bit).
- **Target precision policy (Option A Stage 2)**: Promote internal C++ solver state/constraints/accumulators to `double` (`float64`) to prevent catastrophic cancellation on stiff mechanisms and small timesteps, downcasting to `float32` only at the render/WASM vertex buffer boundary.
- **Default comparison tolerance**: `ε = 1×10⁻⁶` (analytical) / `1×10⁻⁴` (float32 C++ vs float64 Python).

## Time Stepping Policy
- **Real-Time Multibody Core (`engine/`, `tools/physics/`)**: **Fixed timestep only** (default `dt = 0.01 s` / `100 Hz`, configurable sub-steps) to guarantee determinism and reproducible replay.
- **High-Fidelity External Solvers (FEM / Thermal / CFD)**: Adaptive or solver-specific stepping (implicit Newmark, static nonlinear Newton-Raphson, CFL-controlled CFD) is explicitly permitted and recorded in simulation provenance metadata.

## Geometry Representation Separation
REALIS treats three representations of an engineering assembly as **distinct, versioned artifacts** (never interchangeable):
1. **Exact CAD geometry** (parametric features / B-Rep via OpenCASCADE in Stage 1–3).
2. **Render mesh** (tessellated triangle geometry optimized for Three.js / WebGL display).
3. **Solver geometry / mesh** (collision primitives / convex hulls for multibody; Gmsh tetrahedral/hexahedral mesh for FEM).

Modifying CAD geometry increments its version hash and explicitly invalidates dependent meshes and prior simulation results.

## Physics Assumptions (Real-Time Rigid-Body Tier)
- Bodies are rigid (`inv_mass = 0` and `inv_inertia_tensor = 0` for static bodies).
- Uniform density when mass is derived from canonical volume (`m = ρV`).
- Contacts use sequential-impulse resolution with Coulomb friction (`μ ≥ 0`), restitution (`0 ≤ e ≤ 1`), and Baumgarte/slop positional projection.
- Bilateral joints (distance, fixed, hinge/revolute, slider/prismatic, spring) use iterative velocity-level impulses with bounded Baumgarte stabilization (`β ≈ 0.2`) and impulse-clamped motors (`|λ| ≤ F_max · dt`).

## Determinism
- **Guaranteed (same platform & build)**: Identical initial conditions, `dt`, sub-steps, and solver iterations produce identical frame trajectories.
- **Not guaranteed across**: Different compilers/SIMD flags, fast-math optimizations, or non-deterministic multi-threaded reductions.

## Engineering Philosophy
1. **Physics first**: Visual plausibility never substitutes for mathematical and numerical verification.
2. **Explicit provenance**: Every result declares solver backend, precision, `dt`, energy drift, and assumptions.
3. **No silent failures**: Invalid scenes, NaN states, or offline fallbacks surface explicit diagnostics.
4. **Measure everything**: Track KE (translational + rotational), PE, momentum, and constraint drift.

---

**Last updated**: 2026-12-13
