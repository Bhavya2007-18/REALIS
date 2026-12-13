"""Strict SHA-256 Validation Envelope Enforcement (Stage 5 Task 12).

Binds experimental validation evidence strictly to exact geometry, material,
operating-condition, and solver SHA-256 hashes. Any user design outside a
registered validated envelope is explicitly labeled `unvalidated`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

REQUIRED_HASH_KEYS = (
    "geometry_hash",
    "topology_hash",
    "material_mass_hash",
    "material_structural_hash",
    "assembly_hash",
    "constraints_hash",
    "loads_hash",
    "boundary_conditions_hash",
    "mesh_hash",
    "solver_hash",
)


@dataclass
class ValidatedEnvelope:
    envelope_id: str
    description: str
    required_hashes: Dict[str, str]
    rpm_range: Tuple[float, float]
    max_torque_Nm_range: Tuple[float, float]
    evidence_dataset_id: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def check_validation_envelope(
    current_hashes: Mapping[str, str],
    operating_conditions: Mapping[str, float],
    validated_registry: Sequence[ValidatedEnvelope | Mapping[str, Any]],
) -> Dict[str, Any]:
    """Verify whether the active engineering model falls inside a validated envelope.

    Returns `{validated, status, envelope_id, deviations, notice}`.
    """
    if "rpm" not in operating_conditions or "max_torque_Nm" not in operating_conditions:
        return {
            "validated": False,
            "status": "unvalidated",
            "envelope_id": None,
            "deviations": ["Missing required operating_conditions ('rpm' and 'max_torque_Nm')."],
            "notice": "Design is UNVALIDATED — operating conditions were not provided.",
        }
    rpm = float(operating_conditions["rpm"])
    torque = float(operating_conditions["max_torque_Nm"])
    if not (math.isfinite(rpm) and math.isfinite(torque)):
        return {
            "validated": False,
            "status": "unvalidated",
            "envelope_id": None,
            "deviations": ["Non-finite operating_conditions ('rpm' or 'max_torque_Nm')."],
            "notice": "Design is UNVALIDATED — non-finite operating conditions.",
        }

    if not validated_registry:
        return {
            "validated": False,
            "status": "unvalidated",
            "envelope_id": None,
            "deviations": ["No validated experimental envelopes registered."],
            "notice": "Design is UNVALIDATED — no physical validation envelope covers this configuration.",
        }

    best_deviations: Optional[List[str]] = None

    for entry in validated_registry:
        env = entry if isinstance(entry, Mapping) else entry.to_dict()
        req_hashes = env.get("required_hashes") or {}
        rpm_lo, rpm_hi = env.get("rpm_range", (0.0, 0.0))
        tq_lo, tq_hi = env.get("max_torque_Nm_range", (0.0, 0.0))

        deviations: List[str] = []
        # Enforce every hash registered on the envelope (plus core 4 always mandatory)
        keys_to_check = set(req_hashes.keys()) | {
            "geometry_hash",
            "material_mass_hash",
            "material_structural_hash",
            "solver_hash",
        }
        for k in sorted(keys_to_check):
            expected = req_hashes.get(k)
            actual = current_hashes.get(k)
            if not expected or actual != expected:
                deviations.append(f"{k} mismatch (outside validated envelope '{env.get('envelope_id')}')")

        if not (rpm_lo <= rpm <= rpm_hi):
            deviations.append(f"Operating speed {rpm:.1f} RPM outside validated range [{rpm_lo}, {rpm_hi}] RPM")
        if not (tq_lo <= torque <= tq_hi):
            deviations.append(
                f"Motor torque limit {torque:.1f} N*m outside validated range [{tq_lo}, {tq_hi}] N*m"
            )

        if not deviations:
            return {
                "validated": True,
                "status": "validated_within_envelope",
                "envelope_id": str(env.get("envelope_id")),
                "evidence_dataset_id": str(env.get("evidence_dataset_id", "")),
                "deviations": [],
                "notice": (
                    f"Exact match to validated envelope '{env.get('envelope_id')}'. "
                    "Applies strictly to this geometry, material, solver build, and operating envelope; "
                    "not a universal validation or industrial certification."
                ),
            }

        if best_deviations is None or len(deviations) < len(best_deviations):
            best_deviations = deviations

    return {
        "validated": False,
        "status": "unvalidated",
        "envelope_id": None,
        "deviations": best_deviations or ["Outside all registered validation envelopes."],
        "notice": (
            "Design is UNVALIDATED — parameters differ from all physically validated envelopes. "
            "Treat predictions as numerical estimates only until experimentally validated."
        ),
    }
