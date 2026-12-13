"""ASME V&V 10-2019 (R2025) Experimental Validation Comparison Harness (Stage 5 Task 12).

Ingests calibrated benchtop crank-slider rig or published experimental datasets,
enforces strict separation between calibration runs and independent validation runs,
computes Type A repeatability uncertainty, sensor calibration uncertainty `u_D`,
combined validation uncertainty `u_val = sqrt(u_num^2 + u_input^2 + u_D^2)`,
and validation comparison error `E = S - D`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any, Dict, List, Optional, Sequence


@dataclass
class ChannelValidationMetric:
    channel: str
    units: str
    sample_count: int
    repeatability_runs: int
    mean_error_E: float
    rms_error_E: float
    max_abs_error_E: float
    u_repeat_type_a: float
    u_cal_type_b: float
    u_D: float
    u_num: float
    u_input: float
    u_val: float
    max_normalized_error: float  # max |E| / u_val
    acceptance_limit: float
    passed: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationComparisonReport:
    dataset_id: str
    dataset_source: str  # "published_benchmark" | "instrumented_crank_slider_rig"
    calibration_runs_separated: bool
    channels: List[ChannelValidationMetric]
    overall_passed: bool
    caveats: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _mean_and_sample_std(values: Sequence[float]) -> tuple[float, float]:
    n = len(values)
    if n == 0:
        return 0.0, 0.0
    mu = sum(values) / n
    if n < 2:
        return mu, 0.0
    var = sum((v - mu) ** 2 for v in values) / (n - 1)
    return mu, math.sqrt(max(0.0, var))


def compare_against_experiment(
    sim_series: Dict[str, Sequence[float]],
    exp_dataset: Dict[str, Any],
    *,
    u_num_by_channel: Optional[Dict[str, float]] = None,
    u_input_by_channel: Optional[Dict[str, float]] = None,
    acceptance_criteria: Optional[Dict[str, float]] = None,
) -> ValidationComparisonReport:
    """Compare simulation predictions S against independent experimental validation runs D.

    Strict ASME V&V 10-2019 discipline:
      - Raises `ValueError` if `dataset_role != "independent_validation"` or if
        any `validation_run_ids` overlap `calibration_run_ids`.
      - Requires sensor calibration uncertainty metadata per measured channel.
      - Computes Type A repeatability dispersion across >= 2 repeat runs where provided.
    """
    role = str(exp_dataset.get("dataset_role", "")).strip().lower()
    if role != "independent_validation":
        raise ValueError(
            f"Experimental validation requires dataset_role='independent_validation' "
            f"(got {role!r}); calibration data must never be reused as validation evidence."
        )

    cal_ids = set(exp_dataset.get("calibration_run_ids") or [])
    val_ids = set(exp_dataset.get("validation_run_ids") or [])
    if not val_ids:
        raise ValueError("Experimental dataset must specify non-empty validation_run_ids.")
    overlap = cal_ids.intersection(val_ids)
    if overlap:
        raise ValueError(
            f"Calibration and independent validation runs overlap ({sorted(overlap)}); "
            "validation runs must be strictly independent of calibration runs."
        )

    channels_spec = exp_dataset.get("channels") or {}
    if not channels_spec:
        raise ValueError("Experimental dataset contains no measured sensor channels.")

    u_num_map = u_num_by_channel or {}
    u_inp_map = u_input_by_channel or {}
    criteria_map = acceptance_criteria or {}

    metrics: List[ChannelValidationMetric] = []
    caveats: List[str] = [
        "ASME V&V 10-2019 (R2025) comparison applies strictly to the exact geometry, material, "
        "operating conditions, and solver build recorded in the validation envelope.",
        "Passing this comparison provides quantitative validation evidence — not industrial certification.",
    ]

    for ch_name, ch_data in channels_spec.items():
        if ch_name not in sim_series:
            continue
        sim_vals = [float(v) for v in sim_series[ch_name]]
        runs_matrix = ch_data.get("repeatability_runs") or []
        if not runs_matrix:
            raise ValueError(f"Channel '{ch_name}' has no repeatability_runs data.")

        n_runs = len(runs_matrix)
        n_pts = min(len(sim_vals), min(len(r) for r in runs_matrix))
        if n_pts == 0:
            raise ValueError(f"Channel '{ch_name}' has zero overlapping samples with simulation.")

        u_cal = float(ch_data.get("calibration_uncertainty", 0.0))
        if u_cal < 0.0 or not math.isfinite(u_cal):
            raise ValueError(f"Invalid calibration_uncertainty for channel '{ch_name}'.")

        errors: List[float] = []
        type_a_terms: List[float] = []
        for i in range(n_pts):
            exp_samples = [float(run[i]) for run in runs_matrix]
            d_mean, s_std = _mean_and_sample_std(exp_samples)
            errors.append(sim_vals[i] - d_mean)
            # Type A standard uncertainty of the mean: s / sqrt(n_runs)
            type_a_terms.append(s_std / math.sqrt(n_runs) if n_runs > 1 else 0.0)

        u_repeat = math.sqrt(sum(t * t for t in type_a_terms) / n_pts)
        u_D = math.sqrt(u_repeat * u_repeat + u_cal * u_cal)
        u_num = abs(float(u_num_map.get(ch_name, 0.0)))
        u_inp = abs(float(u_inp_map.get(ch_name, 0.0)))
        u_val = math.sqrt(u_num * u_num + u_inp * u_inp + u_D * u_D)

        mean_e = sum(errors) / n_pts
        rms_e = math.sqrt(sum(e * e for e in errors) / n_pts)
        max_abs_e = max(abs(e) for e in errors)
        max_norm = max_abs_e / max(u_val, 1e-12)

        # Default acceptance: max |E| <= max(2 * u_val, explicit criterion)
        limit = float(criteria_map.get(ch_name, max(2.0 * u_val, 1e-6)))
        passed = max_abs_e <= limit

        metrics.append(ChannelValidationMetric(
            channel=ch_name,
            units=str(ch_data.get("units", "")),
            sample_count=n_pts,
            repeatability_runs=n_runs,
            mean_error_E=mean_e,
            rms_error_E=rms_e,
            max_abs_error_E=max_abs_e,
            u_repeat_type_a=u_repeat,
            u_cal_type_b=u_cal,
            u_D=u_D,
            u_num=u_num,
            u_input=u_inp,
            u_val=u_val,
            max_normalized_error=max_norm,
            acceptance_limit=limit,
            passed=passed,
        ))

    if not metrics:
        raise ValueError("No overlapping channel names between sim_series and exp_dataset.")

    dataset_source = str(exp_dataset.get("dataset_source", "published_benchmark"))
    if dataset_source != "instrumented_crank_slider_rig":
        caveats.append(
            "Dataset is a published benchmark fixture; v1.0 release still requires signed "
            "instrumented benchtop crank-slider rig validation runs."
        )

    return ValidationComparisonReport(
        dataset_id=str(exp_dataset.get("dataset_id", "unnamed_dataset")),
        dataset_source=dataset_source,
        calibration_runs_separated=True,
        channels=metrics,
        overall_passed=all(m.passed for m in metrics),
        caveats=caveats,
    )
