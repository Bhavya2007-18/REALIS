# REALIS v1.0 Instrumented Physical Crank–Slider Test Rig Validation Protocol

Per the REALIS v1.0 Engineering Policy (ASME V&V 10-2019 (R2025)), final v1.0 release requires physical validation against calibrated experimental measurements from an instrumented benchtop crank–slider test rig placed in this directory.

## Mandatory Measured Channels
1. `crank_angle_rad` — calibrated rotary encoder (`rad`)
2. `piston_displacement_m` — calibrated linear displacement sensor / LVDT (`m`)
3. `motor_torque_Nm` — calibrated torque transducer / current-calibrated drive (`N·m`)
4. `conrod_strain_micro` — calibrated mid-shank foil strain gauge (`µε`, non-singular probe location)
5. `pin_reaction_N` — direct load cell where feasible (`N`)

## Mandatory Experimental Rigor
- Separate **calibration runs** (`calibration_run_ids`) from **independent validation runs** (`validation_run_ids`); never tune parameters on validation runs.
- Record at least 3 repeatability trials (`repeatability_runs`) per operating point to quantify Type A uncertainty alongside sensor calibration certificates (`calibration_uncertainty` → `u_D`).
- Register the resulting SHA-256 `ValidatedEnvelope` (`geometry_hash`, `material_mass_hash`, `material_structural_hash`, `solver_hash`, `rpm_range`, `max_torque_Nm_range`). Any user design outside that exact envelope is automatically marked **`unvalidated`**.
