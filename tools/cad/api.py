"""FastAPI router for REALIS v1 CAD generation, 2D bore extrusion, and STEP import."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .extrude_2d import extrude_2d_profile
from .ocp_service import cad_kernel_info, import_step, is_cad_kernel_available
from .parametric_parts import (
    build_connecting_rod,
    build_crank,
    build_ground_bracket,
    build_piston,
)

cad_router = APIRouter(prefix="/api/cad", tags=["cad"])

REPO_ROOT = Path(__file__).resolve().parents[2]
_CAD_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="realis_cad_worker")


async def _run_cad_worker(fn, *args, **kwargs):
    """Execute build123d/OpenCASCADE work on a dedicated worker thread off the HTTP handler."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_CAD_EXECUTOR, partial(fn, *args, **kwargs))


class CadPartRequest(BaseModel):
    part_type: str = "connecting_rod"
    params: Dict[str, Any] = {}


class Extrude2DRequest(BaseModel):
    outer_profile: Dict[str, Any]
    interior_circles: List[Dict[str, Any]] = []
    thickness_m: float = 0.01


class ImportStepRequest(BaseModel):
    step_path: str


@cad_router.get("/status")
def cad_status():
    return cad_kernel_info()


@cad_router.post("/part")
async def generate_cad_part(req: CadPartRequest):
    if not is_cad_kernel_available():
        raise HTTPException(
            status_code=503,
            detail="CAD kernel build123d is not installed on this host (pip install build123d).",
        )

    ptype = req.part_type.lower().strip()
    p = {k: v for k, v in (req.params or {}).items() if k != "out_dir"}
    builders = {
        "connecting_rod": build_connecting_rod,
        "crank": build_crank,
        "piston": build_piston,
        "ground_bracket": build_ground_bracket,
    }
    if ptype not in builders:
        raise HTTPException(status_code=400, detail=f"Unknown parametric part_type: {ptype!r}")

    try:
        artifact = await _run_cad_worker(builders[ptype], **p)
    except (TypeError, ValueError, KeyError, IndexError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid parameters for {ptype}: {exc}")

    if not artifact.valid:
        raise HTTPException(status_code=422, detail="; ".join(artifact.diagnostics))
    return artifact.to_dict()


@cad_router.post("/extrude_2d")
async def api_extrude_2d(req: Extrude2DRequest):
    if not is_cad_kernel_available():
        raise HTTPException(
            status_code=503,
            detail="CAD kernel build123d is not installed on this host (pip install build123d).",
        )
    try:
        artifact = await _run_cad_worker(
            extrude_2d_profile,
            outer_profile=req.outer_profile,
            interior_circles=req.interior_circles,
            thickness_m=req.thickness_m,
        )
    except (TypeError, ValueError, KeyError, IndexError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid 2D extrusion profile: {exc}")
    if not artifact.valid:
        raise HTTPException(status_code=422, detail="; ".join(artifact.diagnostics))
    return artifact.to_dict()


@cad_router.post("/import_step")
async def api_import_step(req: ImportStepRequest):
    if not is_cad_kernel_available():
        raise HTTPException(
            status_code=503,
            detail="CAD kernel build123d is not installed on this host (pip install build123d).",
        )
    resolved = Path(req.step_path).resolve()
    try:
        resolved.relative_to(REPO_ROOT)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="STEP import path must reside inside the REALIS workspace directory.",
        )

    try:
        artifact = await _run_cad_worker(import_step, resolved)
    except (TypeError, ValueError, OSError) as exc:
        raise HTTPException(status_code=422, detail=f"STEP import failed: {exc}")
    if not artifact.valid:
        raise HTTPException(status_code=422, detail="; ".join(artifact.diagnostics))
    return artifact.to_dict()
