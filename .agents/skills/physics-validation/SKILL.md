---
name: realis-physics-validation
description: Enforces ASME V&V 10-2019 (R2025) and V&V 20-2009 (R2021) verification and validation for REALIS multibody, constraint, collision, load-transfer, and FEM pipelines. Use before considering any physics, mechanism, C ABI, load transfer, meshing, or FEM feature complete — verifies analytical equations, scale-normalized equilibrium residuals, conditioning sweeps, native/WASM parity, multi-QoI mesh convergence, and honest provenance reporting.
---

# REALIS Physics Validation (V&V) Skill

## 1. Core Mandate
**Never treat a visually plausible animation as a verified simulation, and never confuse code verification with physical validation or certification.**

Separate all numerical claims cleanly into three ASME V&V 10-2019 (R2025) / V&V 20-2009 (R2021) pillars:
1. **Code Verification** — Equations, SI units (including linear `max_force_N` vs. rotational `max_torque_Nm`), Jacobians, analytical benchmarks, and native-vs-WASM numerical parity.
2. **Solution Verification** — Scale-normalized force/moment residuals (`R_F`, `R_M`), mass/stiffness conditioning sweeps, timestep convergence (`dt`, `dt/2`, `dt/4`), and multi-QoI mesh convergence (displacement, strain energy, non-singular probe stress, GCI).
3. **Physical Validation** — Comparison against real experimental sensor data (`E = S - D`, combined uncertainty `u_val`) with explicit statement when experimental validation has not yet been performed.

## 2. Scale-Normalized Residuals & Conditioning
- Use dimensionless equilibrium residuals instead of absolute Newton cutoffs:
  - `R_F = ‖∑F_external - m a‖ / max(F_ref, F_scale)`
  - `R_M = ‖∑M_external - (I α + ω × I ω)‖ / max(M_ref, M_scale)`
- Sweep mass ratios (`1:1`, `1:10`, `1:50`, `1:100`) and stiffness orders rather than testing a single well-conditioned case.

## 3. Domain Checklists (v1.0 Mechanical Assemblies)

### Canonical Crank–Connecting-Rod–Piston (v1.0 Flagship)
- Exact 4-body / 4-joint topology: `Ground` (fixed), `Crank–Ground` (motorized revolute, `max_torque_Nm`), `Crank–Rod` (revolute), `Rod–Piston` (revolute), `Piston–Ground` (prismatic).
- Piston position matches `x(θ) = r cos(θ) + √(l² - r² sin²(θ))`, stroke `2r`, and numerical `ẋ(θ)`, `ẍ(θ)` match analytical derivatives.
- Transverse drift `< 1e-4 m`, joint errors bounded across cycles, scale-normalized `R_F` & `R_M` pass on the rod.
- Native (`ctypes`) and WASM (`f64`) trajectories and reaction loads agree within documented tolerances.

### Supporting Multibody Benchmarks
- Free fall, simple pendulum (`T = 2π√(L/g)`, large-angle period increase, zero unexplained energy gain), double pendulum, angular momentum conservation, gear train (`ω₂/ω₁ = -N₁/N₂`, `τ₂/τ₁ = -N₂/N₁`, clamped `max_torque_Nm * dt`), off-center collision (`r × J`), stiff spring, and constraint drift stress test.

### Reaction-to-FEM Load Transfer & CalculiX Structural FEM
- Load transfer preserves force magnitude/direction, moment/torque, crank angle, local CAD frame, physical half-bore bearing pressure distribution (not raw point loads), and optional quasi-static inertial body loads with explicit logged assumptions.
- Gmsh `C3D10` quality checks verify `min_jacobian_det > 0`, `min_scaled_jacobian`, and `minSICN`.
- **Never judge mesh convergence from raw `max(σ_vonMises)` alone** (singularities diverge as `h → 0`); track `‖u‖_max`, strain energy `U`, named fillet/mid-shank probe stress, `σ_p99` vs. `σ_max` singularity ratio, and `R_F`/`R_M` across systematic refinement ratio `r ≥ 1.3`.
- Report **Static Yield Safety Ratio** (`σ_yield / σ_vonMises`, isotropic ductile quasi-static scope, user-configurable acceptance criteria) — never universal safety verdicts.

## 4. Automated Test & Provenance Gate
- Every C++ test in `tests/` is registered via `add_test(...)` in `engine/CMakeLists.txt` and returns non-zero on failure.
- Every simulation/FEM output carries `project_revision` + SHA-256 dependency hashes (`geometry_hash`, `topology_hash`, `material_mass_hash`, `material_structural_hash`, etc.) so edits invalidate only affected domains and stale results are never shown as current.
