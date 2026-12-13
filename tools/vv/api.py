"""FastAPI routes for REALIS ASME V&V 10 convergence, envelope, and report export."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .experimental_validation import compare_against_experiment
from .report import export_engineering_report
from .timestep_convergence import run_timestep_convergence
from .validation_envelope import check_validation_envelope

vv_router = APIRouter(prefix="/api/vv", tags=["vv"])


class EnvelopeCheckRequest(BaseModel):
    current_hashes: Dict[str, str]
    operating_conditions: Dict[str, float]
    validated_registry: List[Dict[str, Any]] = []


class ExperimentalCompareRequest(BaseModel):
    sim_series: Dict[str, List[float]]
    exp_dataset: Dict[str, Any]
    u_num_by_channel: Optional[Dict[str, float]] = None
    u_input_by_channel: Optional[Dict[str, float]] = None
    acceptance_criteria: Optional[Dict[str, float]] = None


class TimestepConvergenceRequest(BaseModel):
    sim_request: Dict[str, Any]
    dts: List[float] = [0.008, 0.004, 0.002]
    target_body_id: str = "ball"
    qoi_axis: str = "y"


class ReportExportRequest(BaseModel):
    bundle: Dict[str, Any]


@vv_router.post("/envelope/check")
def api_check_envelope(req: EnvelopeCheckRequest):
    return check_validation_envelope(
        req.current_hashes, req.operating_conditions, req.validated_registry
    )


@vv_router.post("/experimental/compare")
def api_compare_experiment(req: ExperimentalCompareRequest):
    try:
        report = compare_against_experiment(
            req.sim_series,
            req.exp_dataset,
            u_num_by_channel=req.u_num_by_channel,
            u_input_by_channel=req.u_input_by_channel,
            acceptance_criteria=req.acceptance_criteria,
        )
        return report.to_dict()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@vv_router.post("/timestep_convergence")
def api_timestep_convergence(req: TimestepConvergenceRequest):
    try:
        report = run_timestep_convergence(
            req.sim_request,
            dts=req.dts,
            target_body_id=req.target_body_id,
            qoi_axis=req.qoi_axis,
        )
        return report.to_dict()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@vv_router.post("/report/export")
def api_export_report(req: ReportExportRequest):
    return export_engineering_report(req.bundle)
