"""Reproducible ASME V&V 10-2019 (R2025) Engineering Report Exporter (Stage 5 Task 12)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

NON_CERTIFICATION_NOTICE = (
    "IMPORTANT ENGINEERING NOTICE (ASME V&V 10-2019 (R2025)): "
    "This report records reproducible Code Verification, Solution Verification, and "
    "(where present) Experimental Validation evidence for the exact SHA-256 input snapshot "
    "and solver versions listed below. It does NOT constitute universal mechanical validation "
    "or certified industrial sign-off. Static Yield Safety Ratios apply strictly to isotropic "
    "ductile quasi-static loading and do not evaluate fatigue, buckling, creep, thermal effects, "
    "or manufacturing defects."
)


def export_engineering_report(bundle: Dict[str, Any]) -> Dict[str, Any]:
    """Build a reproducible Markdown + JSON ASME V&V 10 engineering report."""
    generated_at = bundle.get("generated_at") or datetime.now(timezone.utc).isoformat()
    project_name = str(bundle.get("project_name", "REALIS Mechanical Assembly"))
    project_revision = int(bundle.get("project_revision") or 0)
    dep_hashes: Dict[str, str] = dict(bundle.get("dependency_hashes") or {})
    solvers: Dict[str, Any] = dict(bundle.get("solvers") or {})
    parity: Dict[str, Any] = dict(bundle.get("native_wasm_parity") or {})
    load_transfer: Dict[str, Any] = dict(bundle.get("load_transfer") or {})
    code_vv: List[Dict[str, Any]] = list(bundle.get("code_verification") or [])
    timestep_vv: Dict[str, Any] = dict(bundle.get("timestep_convergence") or {})
    mesh_vv: Dict[str, Any] = dict(bundle.get("mesh_convergence") or {})
    fem_summary: Dict[str, Any] = dict(bundle.get("fem_summary") or {})
    exp_val: Dict[str, Any] = dict(bundle.get("experimental_validation") or {})
    envelope: Dict[str, Any] = dict(bundle.get("validation_envelope") or {
        "validated": False,
        "status": "unvalidated",
        "deviations": ["No validation envelope check supplied."],
    })
    assumptions: List[str] = list(bundle.get("assumptions") or [])
    limitations: List[str] = list(bundle.get("limitations") or [])

    md: List[str] = [
        f"# REALIS Engineering V&V Report — {project_name}",
        "",
        f"- **Generated (UTC):** `{generated_at}`",
        f"- **Project Revision:** `rev {project_revision}`",
        f"- **Validation Envelope Status:** `{envelope.get('status', 'unvalidated')}`",
        "",
        f"> **Notice:** {NON_CERTIFICATION_NOTICE}",
        "",
        "## 1. Provenance & Dependency-Graph SHA-256 Hashes",
        "",
        "| Concern | SHA-256 Digest |",
        "|---|---|",
    ]
    for k in sorted(dep_hashes.keys()):
        md.append(f"| `{k}` | `{dep_hashes[k]}` |")

    md.extend([
        "",
        "## 2. Solver Versions & Native/WASM Parity",
        "",
    ])
    for name, ver in sorted(solvers.items()):
        md.append(f"- **{name}:** `{ver}`")
    if parity:
        md.append(f"- **Native vs. WASM f64 Parity:** `{parity}`")

    md.extend([
        "",
        "## 3. Load-Transfer Configuration & Structural Summary",
        "",
        f"- **Load-Transfer Mode:** `{load_transfer.get('mode', 'unspecified')}`",
    ])
    if fem_summary:
        md.append(f"- **Max Displacement:** `{fem_summary.get('max_displacement_m', 'n/a')} m`")
        md.append(f"- **Strain Energy:** `{fem_summary.get('strain_energy_J', 'n/a')} J`")
        md.append(f"- **p99 von Mises Stress:** `{fem_summary.get('p99_von_mises_pa', 'n/a')} Pa`")
        md.append(f"- **Static Yield Safety Ratio (quasi-static ductile):** `{fem_summary.get('static_yield_safety_ratio', 'n/a')}`")
        md.append(f"- **Reaction Residuals:** `R_F={fem_summary.get('reaction_residual_F', 'n/a')}`, `R_M={fem_summary.get('reaction_residual_M', 'n/a')}`")

    md.extend(["", "## 4. Code & Solution Verification", ""])
    for bench in code_vv:
        status = "PASS" if bench.get("passed") else "FAIL"
        md.append(f"- [{status}] **{bench.get('name', 'benchmark')}** — error={bench.get('error', 'n/a')}")
    if timestep_vv:
        md.append(f"- **Timestep Convergence:** order `p={timestep_vv.get('observed_order_p')}`, converged=`{timestep_vv.get('converged')}`")
    if mesh_vv:
        md.append(f"- **Mesh Convergence:** singularity_warning=`{mesh_vv.get('singularity_warning')}`")
        for m in mesh_vv.get("metrics") or []:
            md.append(f"  - `{m.get('name')}`: fine=`{m.get('fine')}` {m.get('units', '')}, GCI=`{m.get('gci_fine_percent')}%`, converged=`{m.get('converged')}`")

    md.extend([
        "",
        "## 5. Experimental Validation & Envelope",
        "",
        f"- **Envelope Validated:** `{envelope.get('validated', False)}` (`{envelope.get('status', 'unvalidated')}`)",
    ])
    for dev in envelope.get("deviations") or []:
        md.append(f"  - Deviation: {dev}")
    if exp_val:
        md.append(f"- **Dataset:** `{exp_val.get('dataset_id')}` (`{exp_val.get('dataset_source')}`), passed=`{exp_val.get('overall_passed')}`")

    md.extend(["", "## 6. Assumptions & Limitations", ""])
    for a in assumptions:
        md.append(f"- Assumption: {a}")
    for lim in limitations:
        md.append(f"- Limitation: {lim}")
    md.append(f"- Policy: {NON_CERTIFICATION_NOTICE}")

    report_json = {
        "schema": "realis_vv_report_v1",
        "generated_at": generated_at,
        "project_name": project_name,
        "project_revision": project_revision,
        "dependency_hashes": dep_hashes,
        "solvers": solvers,
        "native_wasm_parity": parity,
        "load_transfer": load_transfer,
        "code_verification": code_vv,
        "timestep_convergence": timestep_vv,
        "mesh_convergence": mesh_vv,
        "fem_summary": fem_summary,
        "experimental_validation": exp_val,
        "validation_envelope": envelope,
        "assumptions": assumptions,
        "limitations": limitations,
        "non_certification_notice": NON_CERTIFICATION_NOTICE,
    }

    return {"markdown": "\n".join(md) + "\n", "json": report_json}
