"""Automated Timestep Convergence Study (Stage 5 Task 12).

Evaluates numerical solution convergence across `[dt, dt/2, dt/4]` for rigid-body
and mechanism simulations, reporting observed order `p`, energy drift trend,
and maximum joint constraint error trend.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


@dataclass
class TimestepRunSummary:
    dt_s: float
    qoi_value: float
    energy_drift_percent: float
    max_joint_error: float
    engine_used: str


@dataclass
class TimestepConvergenceReport:
    qoi_name: str
    runs: List[TimestepRunSummary]
    observed_order_p: Optional[float]
    richardson_extrapolated: Optional[float]
    error_shrinking_monotonically: bool
    converged: bool
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_timestep_order(f_coarse: float, f_medium: float, f_fine: float, r: float = 2.0) -> Tuple[Optional[float], Optional[float]]:
    """Compute observed temporal convergence order p and Richardson-extrapolated value."""
    eps32 = f_coarse - f_medium
    eps21 = f_medium - f_fine
    if abs(eps21) < 1e-15:
        return None, f_fine
    # Require monotonic convergence (same sign and strictly shrinking error)
    if (eps32 * eps21) <= 0.0 or abs(eps32) <= abs(eps21) or r <= 1.0:
        return None, None
    p = math.log(abs(eps32 / eps21)) / math.log(r)
    p_eff = max(0.5, min(p, 4.0))
    extrap = f_fine + (f_fine - f_medium) / (r ** p_eff - 1.0)
    return p, extrap


def _extract_qoi(sim_res: Dict[str, Any], target_body_id: str, axis: str = "x") -> float:
    frames = sim_res.get("frames") or []
    if not frames:
        raise ValueError("Simulation returned zero frames.")
    for st in frames[-1].get("states") or []:
        if st.get("id") == target_body_id:
            return float(st["position"][axis])
    raise ValueError(f"Target body '{target_body_id}' not found in final frame.")


def _max_joint_error(sim_res: Dict[str, Any]) -> float:
    max_err = 0.0
    for f in sim_res.get("frames") or []:
        for r in f.get("reactions") or []:
            max_err = max(max_err, abs(float(r.get("constraint_error", 0.0))))
    return max_err


def run_timestep_convergence(
    sim_request: Dict[str, Any],
    *,
    dts: Sequence[float] = (0.008, 0.004, 0.002),
    target_body_id: str = "ball",
    qoi_axis: str = "y",
    sim_fn: Optional[Callable[..., Dict[str, Any]]] = None,
) -> TimestepConvergenceReport:
    """Run a 3-level timestep refinement study `[dt, dt/2, dt/4]` and compute observed order `p`."""
    if len(dts) != 3:
        raise ValueError("Timestep convergence requires exactly 3 timesteps [dt, dt/2, dt/4].")
    dt_sorted = sorted((float(d) for d in dts), reverse=True)
    if dt_sorted[0] <= dt_sorted[1] or dt_sorted[1] <= dt_sorted[2] or dt_sorted[2] <= 0.0:
        raise ValueError(f"Timesteps must be strictly positive and distinct: {dts}")

    runner = sim_fn
    if runner is None:
        from tools.cpp_bridge import is_cpp_available, simulate_cpp
        from tools.physics import simulate as py_simulate
        runner = simulate_cpp if is_cpp_available() else py_simulate

    if "objects" not in sim_request:
        raise ValueError("sim_request must include 'objects'.")
    gravity = sim_request.get("gravity", {"x": 0.0, "y": -9.81, "z": 0.0})
    try:
        g_tuple = (float(gravity["x"]), float(gravity["y"]), float(gravity["z"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid gravity dict in sim_request: {exc}") from exc

    runs: List[TimestepRunSummary] = []
    for dt in dt_sorted:
        res = runner(
            sim_request["objects"],
            sim_request.get("constraints", []),
            time_step=dt,
            duration=float(sim_request.get("duration", 1.0)),
            gravity=g_tuple,
            sub_steps=int(sim_request.get("sub_steps", 1)),
        )
        runs.append(TimestepRunSummary(
            dt_s=dt,
            qoi_value=_extract_qoi(res, target_body_id, qoi_axis),
            energy_drift_percent=float(res.get("energy_drift", 0.0)),
            max_joint_error=_max_joint_error(res),
            engine_used=str(res.get("engine_used", "unknown")),
        ))

    r = dt_sorted[0] / dt_sorted[1]
    p, extrap = compute_timestep_order(runs[0].qoi_value, runs[1].qoi_value, runs[2].qoi_value, r=r)
    d32 = abs(runs[0].qoi_value - runs[1].qoi_value)
    d21 = abs(runs[1].qoi_value - runs[2].qoi_value)
    shrinking = d21 <= d32 + 1e-12
    rel_change = d21 / max(abs(runs[2].qoi_value), 1e-6)
    converged = shrinking and rel_change < 0.02

    warnings: List[str] = []
    if runs[0].engine_used != "cpp_realis_core":
        warnings.append(f"Convergence ran on non-authoritative solver '{runs[0].engine_used}'.")
    if not shrinking:
        warnings.append("QoI step difference did not shrink monotonically under timestep refinement.")

    return TimestepConvergenceReport(
        qoi_name=f"{target_body_id}.position.{qoi_axis}",
        runs=runs,
        observed_order_p=p,
        richardson_extrapolated=extrap,
        error_shrinking_monotonically=shrinking,
        converged=converged,
        warnings=warnings,
    )
