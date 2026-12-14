"""FastAPI router for REALIS Libraries (Physics Labs + 3D Component Library)."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from .catalog import (
    get_component_item,
    get_component_library,
    get_libraries_catalog,
    get_physics_lab,
    get_physics_labs,
)

libraries_router = APIRouter(prefix="/api/libraries", tags=["libraries"])


@libraries_router.get("")
def list_libraries(
    category: Optional[str] = Query(default=None, description="Optional category filter"),
    q: Optional[str] = Query(default=None, description="Optional case-insensitive search query"),
):
    return get_libraries_catalog(category=category, query=q)


@libraries_router.get("/physics-labs")
def list_physics_labs(
    category: Optional[str] = Query(default=None, description="Optional category filter"),
    q: Optional[str] = Query(default=None, description="Optional case-insensitive search query"),
):
    labs = get_physics_labs(category=category, query=q)
    return {"group": "libraries", "section": "physics_labs", "items": labs, "count": len(labs)}


@libraries_router.get("/physics-labs/{lab_id}")
def read_physics_lab(lab_id: str):
    item = get_physics_lab(lab_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Physics lab {lab_id!r} not found.")
    return item


@libraries_router.get("/components")
def list_components(
    category: Optional[str] = Query(default=None, description="Optional category filter"),
    q: Optional[str] = Query(default=None, description="Optional case-insensitive search query"),
):
    items = get_component_library(category=category, query=q)
    return {"group": "libraries", "section": "components", "items": items, "count": len(items)}


@libraries_router.get("/components/{component_id}")
def read_component(component_id: str):
    item = get_component_item(component_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Component {component_id!r} not found.")
    return item
