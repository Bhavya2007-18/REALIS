"""OpenCASCADE / build123d B-Rep service, tessellation, topology tagging, and STEP exchange."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import uuid

from tools.ir.versioning import canonical_json, sha256_hex

DEFAULT_CAD_CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cad_cache"


@dataclass
class CadArtifact:
    cad_id: str
    part_type: str
    geometry_hash: str
    topology_hash: str
    brep_path: Optional[str] = None
    step_path: Optional[str] = None
    render_mesh: Optional[Dict[str, Any]] = None
    named_faces: Dict[str, int] = field(default_factory=dict)
    volume_m3: float = 0.0
    bbox_min_m: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    bbox_max_m: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    inertia_unit_density: List[List[float]] = field(
        default_factory=lambda: [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
    )
    valid: bool = False
    diagnostics: List[str] = field(default_factory=list)
    kernel_used: str = "unavailable"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def is_cad_kernel_available() -> bool:
    try:
        import build123d  # noqa: F401
        return True
    except Exception:
        return False


def cad_kernel_info() -> Dict[str, Any]:
    try:
        import build123d
        version = getattr(build123d, "__version__", "unknown")
        return {"available": True, "kernel": "build123d_ocp", "version": str(version)}
    except Exception as exc:
        return {
            "available": False,
            "kernel": "unavailable",
            "version": None,
            "install_hint": "pip install build123d",
            "reason": str(exc),
        }


def make_invalid_artifact(part_type: str, diagnostics: List[str], params: Optional[Dict[str, Any]] = None) -> CadArtifact:
    seed = canonical_json({"part_type": part_type, "params": params or {}, "diagnostics": diagnostics})
    return CadArtifact(
        cad_id=f"cad_invalid_{sha256_hex(seed)[:12]}",
        part_type=part_type,
        geometry_hash=sha256_hex(f"invalid_geom:{seed}"),
        topology_hash=sha256_hex(f"invalid_topo:{seed}"),
        valid=False,
        diagnostics=list(diagnostics),
        kernel_used="build123d_ocp" if is_cad_kernel_available() else "unavailable",
    )


def _extract_render_mesh(shape: Any, tolerance: float = 0.0005) -> Dict[str, Any]:
    """Tessellate a build123d shape into indexed triangles for Three.js preview."""
    vertices, triangles = shape.tessellate(tolerance)
    flat_verts: List[List[float]] = [
        [float(v.X), float(v.Y), float(v.Z)] for v in vertices
    ]
    flat_indices: List[int] = []
    for tri in triangles:
        flat_indices.extend([int(tri[0]), int(tri[1]), int(tri[2])])
    return {
        "vertices": flat_verts,
        "indices": flat_indices,
        "vertex_count": len(flat_verts),
        "triangle_count": len(triangles),
    }


def _extract_cylindrical_bores(shape: Any) -> List[Dict[str, Any]]:
    """Inspect B-Rep faces and return metadata for every cylindrical face."""
    bores: List[Dict[str, Any]] = []
    faces = list(shape.faces())
    for idx, face in enumerate(faces):
        try:
            geom_type = str(face.geom_type).upper()
        except Exception:
            geom_type = ""
        if "CYLINDER" not in geom_type:
            continue
        try:
            center = face.center()
            radius = float(face.radius)
            bores.append({
                "face_index": idx,
                "center_m": [float(center.X), float(center.Y), float(center.Z)],
                "radius_m": radius,
                "area_m2": float(face.area),
            })
        except Exception:
            continue
    return bores


def _validate_ocp_shape(shape: Any) -> Tuple[bool, List[str], float]:
    """Run strict watertight/manifold/positive-volume B-Rep checks."""
    diagnostics: List[str] = []
    if shape is None:
        return False, ["CAD shape is None."], 0.0

    solids = list(shape.solids()) if hasattr(shape, "solids") else []
    if not solids:
        return False, ["Shape contains no closed 3D solid volume (open shell or 2D sheet)."], 0.0

    try:
        raw_valid = shape.is_valid
        is_valid = bool(raw_valid() if callable(raw_valid) else raw_valid)
    except Exception as exc:
        is_valid = False
        diagnostics.append(f"B-Rep validity check raised error: {exc}")

    if not is_valid:
        diagnostics.append("OpenCASCADE BRepCheck failed: geometry is non-manifold or self-intersecting.")

    try:
        volume = float(shape.volume)
    except Exception as exc:
        return False, diagnostics + [f"Failed to compute solid volume: {exc}"], 0.0

    if not math.isfinite(volume) or volume <= 1e-12:
        diagnostics.append(f"Solid has non-positive or degenerate volume ({volume} m^3).")

    return (len(diagnostics) == 0), diagnostics, volume


def finalize_cad_artifact(
    shape: Any,
    *,
    part_type: str,
    params: Dict[str, Any],
    named_faces: Optional[Dict[str, int]] = None,
    out_dir: Optional[Path] = None,
    tessellation_tol: float = 0.0005,
) -> CadArtifact:
    """Validate, export STEP/BREP, tessellate, and hash a build123d solid."""
    from build123d import export_brep, export_step

    ok, diagnostics, volume = _validate_ocp_shape(shape)
    if not ok:
        return make_invalid_artifact(part_type, diagnostics, params)

    bbox = shape.bounding_box()
    bbox_min = [float(bbox.min.X), float(bbox.min.Y), float(bbox.min.Z)]
    bbox_max = [float(bbox.max.X), float(bbox.max.Y), float(bbox.max.Z)]

    try:
        m = shape.matrix_of_inertia
        inertia = [[float(m[r][c]) for c in range(3)] for r in range(3)]
    except Exception:
        inertia = [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]

    bores = _extract_cylindrical_bores(shape)
    tags = dict(named_faces or {})
    if not tags:
        for b_idx, bore in enumerate(bores):
            tags[f"bore_{b_idx}"] = int(bore["face_index"])

    geom_hash = sha256_hex(
        f"cad_geometry:{canonical_json({'part_type': part_type, 'params': params, 'volume': volume, 'bbox_min': bbox_min, 'bbox_max': bbox_max})}"
    )
    topo_hash = sha256_hex(
        f"cad_topology:{canonical_json({'face_count': len(list(shape.faces())), 'named_faces': tags, 'bores': bores})}"
    )

    target_dir = Path(out_dir) if out_dir else DEFAULT_CAD_CACHE_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    cad_id = f"{part_type}_{geom_hash[:12]}"
    step_path = target_dir / f"{cad_id}.step"
    brep_path = target_dir / f"{cad_id}.brep"

    try:
        from build123d import Unit
        export_step(shape, str(step_path), unit=Unit.M)
    except TypeError:
        export_step(shape, str(step_path))
    export_brep(shape, str(brep_path))

    render_mesh = _extract_render_mesh(shape, tolerance=tessellation_tol)

    return CadArtifact(
        cad_id=cad_id,
        part_type=part_type,
        geometry_hash=geom_hash,
        topology_hash=topo_hash,
        brep_path=str(brep_path),
        step_path=str(step_path),
        render_mesh=render_mesh,
        named_faces=tags,
        volume_m3=volume,
        bbox_min_m=bbox_min,
        bbox_max_m=bbox_max,
        inertia_unit_density=inertia,
        valid=True,
        diagnostics=[],
        kernel_used="build123d_ocp",
    )


def import_step(step_path: str | Path, out_dir: Optional[Path] = None) -> CadArtifact:
    """Import and strictly validate an external STEP file (Review Focus #5)."""
    p = Path(step_path)
    if not p.is_file():
        return make_invalid_artifact("imported_step", [f"STEP file not found: {p}"])

    if not is_cad_kernel_available():
        return make_invalid_artifact(
            "imported_step",
            ["CAD kernel build123d is not installed; install via `pip install build123d`."],
        )

    try:
        from build123d import import_step as b3d_import_step
        shape = b3d_import_step(str(p))
    except Exception as exc:
        return make_invalid_artifact("imported_step", [f"Failed to parse STEP file: {exc}"])

    content_hash = sha256_hex(p.read_bytes())
    return finalize_cad_artifact(
        shape,
        part_type="imported_step",
        params={"source_step_sha256": content_hash, "filename": p.name},
        out_dir=out_dir,
    )
