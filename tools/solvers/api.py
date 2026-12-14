"""FastAPI routes for async solver jobs and solver capability inspection."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .job_manager import get_default_job_manager

solvers_router = APIRouter(prefix="/api", tags=["solvers"])


class SubmitJobRequest(BaseModel):
    domain: str  # "mesh" | "fem" | "cad" | "multibody"
    solver_name: str  # "gmsh_c3d10" | "calculix_ccx" | "conrod_fem_pipeline"
    config: Dict[str, Any] = {}
    dependency_hashes: Dict[str, str] = {}
    timeout_s: float = 120.0
    use_cache: bool = True


class ConnectingRodFemRequest(BaseModel):
    crank_radius_m: float = 0.05
    rod_length_m: float = 0.15
    rod_width_m: float = 0.022
    rod_thickness_m: float = 0.012
    crank_speed_rad_s: float = 10.0
    max_torque_Nm: float = 50.0
    load_transfer_mode: str = "pinned_bore_quasistatic"
    characteristic_length_m: float = 0.006
    run_convergence: bool = False
    material: Dict[str, float] = {
        "density": 7850.0,
        "youngs_modulus_pa": 205e9,
        "poissons_ratio": 0.29,
        "yield_strength_pa": 310e6,
    }
    dependency_hashes: Dict[str, str] = {}
    timeout_s: float = 180.0


@solvers_router.post("/fem/connecting_rod")
def submit_connecting_rod_fem(req: ConnectingRodFemRequest):
    """Submit async connecting-rod CAD -> MBD -> Load Transfer -> Gmsh -> CalculiX FEM job."""
    mgr = get_default_job_manager()
    job = mgr.submit(
        domain="fem",
        solver_name="conrod_fem_pipeline",
        config=req.model_dump(exclude={"dependency_hashes", "timeout_s"}),
        dependency_hashes=req.dependency_hashes,
        timeout_s=req.timeout_s,
    )
    return job.to_dict()


@solvers_router.get("/solvers/capabilities")
def solver_capabilities():
    mgr = get_default_job_manager()
    return {"solvers": mgr.list_capabilities()}


@solvers_router.post("/jobs")
def submit_job(req: SubmitJobRequest):
    mgr = get_default_job_manager()
    job = mgr.submit(
        domain=req.domain,
        solver_name=req.solver_name,
        config=req.config,
        dependency_hashes=req.dependency_hashes,
        timeout_s=req.timeout_s,
        use_cache=req.use_cache,
    )
    return job.to_dict()


@solvers_router.get("/jobs/{job_id}")
def get_job_status(job_id: str):
    mgr = get_default_job_manager()
    job = mgr.status(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    return job.to_dict()


@solvers_router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    mgr = get_default_job_manager()
    job = mgr.status(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    cancelled = mgr.cancel(job_id)
    return {"job_id": job_id, "cancelled": cancelled, "state": mgr.status(job_id).state}


@solvers_router.get("/jobs/{job_id}/result")
def get_job_result(job_id: str):
    mgr = get_default_job_manager()
    job = mgr.status(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    res = mgr.get_result(job_id)
    if res is None:
        raise HTTPException(
            status_code=409,
            detail=f"Job '{job_id}' has no result yet (current state: {job.state}).",
        )
    return res
