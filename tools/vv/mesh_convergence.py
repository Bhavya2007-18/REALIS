"""Multi-QoI Singularity-Aware Mesh Convergence & ASME V&V 20 GCI Analysis (Stage 4 Task 11).

Tracks multiple Quantities of Interest (max displacement, strain energy, named
fillet/mid-shank probe stress) across 3 systematically refined meshes and flags
stress singularities when `sigma_max / sigma_p99` diverges monotonically.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from tools.solvers.calculix_adapter import run_calculix_static
from tools.solvers.gmsh_adapter import mesh_step_c3d10
from tools.solvers.load_transfer import LoadCase


@dataclass
class QoIConvergenceMetric:
    name: str
    units: str
    coarse: float
    medium: float
    fine: float
    observed_order_p: Optional[float]
    richardson_extrapolated: Optional[float]
    gci_fine_percent: Optional[float]
    converged: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MeshConvergenceReport:
    refinement_ratio: float
    h_values_m: List[float]
    element_counts: List[int]
    metrics: List[QoIConvergenceMetric]
    singularity_ratios: List[float]
    singularity_warning: bool
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_gci_triplet(
    name: str,
    units: str,
    f3_coarse: float,
    f2_medium: float,
    f1_fine: float,
    r: float = 1.4,
    gci_threshold_percent: float = 5.0,
) -> QoIConvergenceMetric:
    """Compute ASME V&V 20-2009 Grid Convergence Index (GCI) on 3 uniform-ratio meshes."""
    eps32 = f3_coarse - f2_medium
    eps21 = f2_medium - f1_fine
    denom_fine = max(abs(f1_fine), 1e-15)

    # Exact/machine-converged solution
    if abs(eps21) / denom_fine < 1e-12:
        return QoIConvergenceMetric(
            name=name,
            units=units,
            coarse=f3_coarse,
            medium=f2_medium,
            fine=f1_fine,
            observed_order_p=None,
            richardson_extrapolated=f1_fine,
            gci_fine_percent=0.0,
            converged=True,
        )

    observed_p: Optional[float] = None
    extrapolated: Optional[float] = None
    gci_fine_pct: Optional[float] = None
    diverging = False

    if eps21 != 0.0 and (eps32 / eps21) > 1.0 and r > 1.0:
        observed_p = math.log(abs(eps32 / eps21)) / math.log(r)
        p_eff = max(0.5, min(observed_p, 4.0))
        rp = r ** p_eff
        extrapolated = f1_fine + (f1_fine - f2_medium) / (rp - 1.0)
        e_a = abs((f1_fine - f2_medium) / denom_fine)
        # ASME V&V 20 safety factor Fs = 1.25 for 3-grid studies
        gci_fine_pct = 1.25 * e_a / (rp - 1.0) * 100.0
    else:
        diverging = (eps32 * eps21 > 0.0) and (abs(eps21) > abs(eps32))
        e_a = abs((f1_fine - f2_medium) / denom_fine)
        gci_fine_pct = 3.0 * e_a * 100.0

    converged = (not diverging) and (gci_fine_pct is not None) and (gci_fine_pct <= gci_threshold_percent)
    return QoIConvergenceMetric(
        name=name,
        units=units,
        coarse=f3_coarse,
        medium=f2_medium,
        fine=f1_fine,
        observed_order_p=observed_p,
        richardson_extrapolated=extrapolated,
        gci_fine_percent=gci_fine_pct,
        converged=converged,
    )


def evaluate_convergence_from_results(
    results: Sequence[Dict[str, Any]],
    h_values_m: Sequence[float],
    element_counts: Sequence[int],
    probe_name: str = "shank_fillet_probe",
) -> MeshConvergenceReport:
    """Compute multi-QoI GCI and singularity divergence warning from 3 FEM results."""
    if len(results) != 3 or len(h_values_m) != 3 or len(element_counts) != 3:
        raise ValueError("Mesh convergence requires exactly 3 refinement levels (coarse, medium, fine).")

    r = float(h_values_m[0]) / max(float(h_values_m[1]), 1e-12)
    u_vals = [float(res["max_displacement_m"]) for res in results]
    e_vals = [float(res["strain_energy_J"]) for res in results]
    p_vals = [
        float((res.get("probe_von_mises_pa") or {}).get(probe_name, res.get("p99_von_mises_pa", 0.0)))
        for res in results
    ]
    sing_ratios = [
        float(res["max_von_mises_pa"]) / max(float(res.get("p99_von_mises_pa", 1e-6)), 1e-6)
        for res in results
    ]

    metrics = [
        compute_gci_triplet("max_displacement", "m", u_vals[0], u_vals[1], u_vals[2], r=r),
        compute_gci_triplet("strain_energy", "J", e_vals[0], e_vals[1], e_vals[2], r=r),
        compute_gci_triplet(f"probe_stress:{probe_name}", "Pa", p_vals[0], p_vals[1], p_vals[2], r=r),
    ]

    # Flag mathematical stress singularity if sigma_max / sigma_p99 grows monotonically
    sing_warning = (
        (sing_ratios[2] > sing_ratios[1] * 1.05 and sing_ratios[1] > sing_ratios[0] * 1.05)
        or sing_ratios[2] > 2.5
    )
    warnings: List[str] = []
    if sing_warning:
        warnings.append(
            f"Potential stress singularity detected: sigma_max/sigma_p99 grew across refinement "
            f"({sing_ratios[0]:.2f} -> {sing_ratios[1]:.2f} -> {sing_ratios[2]:.2f}); "
            "rely on non-singular fillet probe stress and displacement/strain energy rather than raw peak."
        )

    return MeshConvergenceReport(
        refinement_ratio=r,
        h_values_m=[float(h) for h in h_values_m],
        element_counts=[int(c) for c in element_counts],
        metrics=metrics,
        singularity_ratios=sing_ratios,
        singularity_warning=sing_warning,
        warnings=warnings,
    )


def run_mesh_convergence(
    step_path: str | Path,
    named_faces: Dict[str, int],
    load_case: LoadCase,
    material: Dict[str, float],
    out_dir: str | Path,
    h0: float = 0.008,
    refinement_ratio: float = 1.4,
    probe_name: str = "shank_fillet_probe",
    timeout_s: float = 120.0,
    cancel_check=None,
) -> MeshConvergenceReport:
    """Run 3-level Gmsh C3D10 + CalculiX static FEM study and compute multi-QoI GCI."""
    h_vals = [h0, h0 / refinement_ratio, h0 / (refinement_ratio ** 2)]
    results: List[Dict[str, Any]] = []
    elem_counts: List[int] = []
    base_dir = Path(out_dir)

    for idx, h in enumerate(h_vals):
        if cancel_check and cancel_check():
            raise RuntimeError("Mesh convergence study cancelled by user.")
        lvl_dir = base_dir / f"level_{idx}"
        mesh = mesh_step_c3d10(step_path, named_faces, out_dir=lvl_dir, characteristic_length_m=h)
        if not mesh.valid:
            raise RuntimeError(f"Meshing failed at level {idx} (h={h}): {mesh.diagnostics}")
        if cancel_check and cancel_check():
            raise RuntimeError("Mesh convergence study cancelled by user.")
        fem = run_calculix_static(
            mesh,
            load_case,
            material,
            work_dir=lvl_dir,
            timeout_s=timeout_s,
            cancel_check=cancel_check,
        )
        if not fem.valid:
            raise RuntimeError(f"CalculiX failed at level {idx} (h={h}): {fem.diagnostics}")
        results.append(fem.to_dict())
        elem_counts.append(mesh.element_count)

    return evaluate_convergence_from_results(results, h_vals, elem_counts, probe_name=probe_name)
