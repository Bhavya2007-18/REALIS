# Verification & Validation (V&V) Methodology (Rev 2)

## Philosophy

**A visually convincing animation can still be physically wrong, an energy-conserving simulation can still mispredict real-world behavior, and generating a V&V report does not certify a simulator.**

REALIS structures its numerical credibility around **ASME V&V 10-2019 (R2025)** (computational solid mechanics) and **ASME V&V 20-2009 (R2021)** (CFD & heat transfer), separating three distinct questions:

| Pillar | Question Answered | REALIS Enforcement |
| :--- | :--- | :--- |
| **1. Code Verification** | Did we implement the governing equations, units, signs, and Jacobians correctly? | 10-benchmark analytical multibody suite, Euler-Bernoulli cantilever & 1D bar FEM, native-vs-WASM numerical parity tests. |
| **2. Solution Verification** | Is the numerical discretization stable, equilibrated, and converged? | Scale-normalized force & moment residuals (`R_F`, `R_M`), mass/stiffness-ratio conditioning sweeps, timestep refinement (`dt`, `dt/2`, `dt/4`), and multi-QoI mesh convergence (displacement, strain energy, non-singular probe stress, GCI). |
| **3. Physical Validation** | Does the mathematical model represent real physical behavior within stated uncertainty? | Experimental comparison harness (`E = S - D`, combined uncertainty `u_val = √(u_num² + u_input² + u_D²)`) comparing simulated crank-slider trajectories & rod strains against instrumented benchtop test-rig data. |

---

## Scale-Normalized Equilibrium Residuals (Required)

Never rely on raw absolute force tolerances (e.g., `0.01 N`) that break across mechanism scales. Evaluate dimensionless normalized residuals:

- **Force equilibrium residual:** `R_F = ‖∑F_external - m a‖ / max(F_ref, F_scale)`
- **Moment equilibrium residual:** `R_M = ‖∑M_external - (I α + ω × I ω)‖ / max(M_ref, M_scale)`

---

## Mandatory v1.0 Multibody Benchmark Suite (10 Tests)

1. **Free fall** — gravity & integrator order (`dt`, `dt/2`, `dt/4`).
2. **Simple pendulum** — small-angle period `T = 2π√(L/g)`, large-angle period increase, bounded energy drift, no unexplained energy gain.
3. **Double pendulum** — coupled multibody dynamics & energy bounds.
4. **Rigid-body rotation** — angular momentum conservation & world-space inertia tensor consistency.
5. **Gear train (separate benchmark)** — speed ratio `ω₂/ω₁ = -N₁/N₂`, torque ratio `τ₂/τ₁ = -N₂/N₁`, opposite direction, motor torque limit (`max_torque_Nm * dt`), zero drift runaway.
6. **Crank–connecting-rod–piston (v1.0 flagship)** — exact 4-body / 4-joint topology (Ground, Crank–Ground Revolute w/ motor, Crank–Rod Revolute, Rod–Piston Revolute, Piston–Ground Prismatic): piston position `x(θ) = r cos(θ) + √(l² - r² sin²(θ))`, stroke `2r`, `ẋ(θ)`, `ẍ(θ)`, transverse drift `< 1e-4 m`, and `R_F`/`R_M` equilibrium on the connecting rod.
7. **Off-center collision** — angular impulse (`r × J`) & angular momentum conservation.
8. **Mass-ratio & stiffness-ratio sweep** — conditioning across `{1:1, 1:10, 1:50, 1:100}` mass ratios and stiffness orders (never rely on a single point).
9. **Stiff spring system** — solver stability & damping monotonicity.
10. **Constraint stress test + Native/WASM parity** — long-run drift, convergence, and automated agreement between native `ctypes` and WASM `f64` builds.

---

## Structural FEM & Multi-QoI Mesh Convergence (Stage 4)

- **Do not judge convergence solely by maximum nodal von Mises stress** — idealized corners and constrained bore edges create mathematical singularities where `σ_max` diverges as `h → 0`.
- Across systematic mesh refinement (`h₀`, `h₀/r`, `h₀/r²` with `r ≥ 1.3`), track:
  1. Maximum displacement `‖u‖_max`
  2. Total strain energy `U`
  3. Stress at physically defined fillet / mid-shank probe regions away from singularities
  4. Volume-weighted / 99th-percentile stress (`σ_p99`) and singularity ratio (`σ_max / σ_p99`)
  5. Scale-normalized reaction-force & reaction-moment equilibrium (`R_F`, `R_M`)
  6. Gmsh `C3D10` quality metrics: `min_jacobian_det > 0`, `min_scaled_jacobian`, and `minSICN` (signed inverse condition number)
- **Safety Ratio Framing:** Report `Static Yield Safety Ratio = σ_yield / σ_vonMises` explicitly scoped to isotropic ductile material under quasi-static linear elastic loading with user-configurable acceptance targets (noting fatigue, buckling, plasticity, and thermal effects are not evaluated in v1.0).

---

## Dependency-Graph Provenance & Selective Invalidation

Every simulation result is stamped with `project_revision` and SHA-256 dependency hashes (`geometry_hash`, `topology_hash`, `material_mass_hash`, `material_structural_hash`, `assembly_hash`, `constraints_hash`, `loads_hash`, `boundary_conditions_hash`, `mesh_hash`, `solver_hash`, `result_hash`). Modifying an upstream artifact explicitly marks only dependent downstream domains stale (e.g., changing Young's modulus invalidates FEM while preserving the Gmsh mesh and multibody trajectory; changing render color invalidates nothing).

---

**Last updated**: 2026-12-13
