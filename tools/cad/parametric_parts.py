"""Parametric mechanical component generators (build123d / OpenCASCADE).

Generates v1 crank-slider mechanism solids with exact SI metre coordinates,
tagged cylindrical bore faces (`big_end_bore`, `small_end_bore`, `shank_fillet_probe`),
watertight STEP/BREP export, and Three.js render tessellation.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ocp_service import (
    CadArtifact,
    finalize_cad_artifact,
    is_cad_kernel_available,
    make_invalid_artifact,
)


def _check_positive(params: Dict[str, float]) -> List[str]:
    errs: List[str] = []
    for name, val in params.items():
        if not isinstance(val, (int, float)) or not math.isfinite(val) or val <= 0.0:
            errs.append(f"Parameter '{name}' must be a positive finite number in metres (got {val}).")
    return errs


def _safe_float_dict(raw: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in raw.items():
        try:
            out[k] = float(v)
        except (TypeError, ValueError):
            out[k] = v
    return out


def build_connecting_rod(
    length_m: float = 0.15,
    width_m: float = 0.022,
    thickness_m: float = 0.012,
    big_end_radius_m: float = 0.014,
    small_end_radius_m: float = 0.009,
    fillet_radius_m: float = 0.002,
    out_dir: Optional[Path] = None,
) -> CadArtifact:
    """Build parametric connecting rod aligned along X from -L/2 (big end) to +L/2 (small end)."""
    params = _safe_float_dict({
        "length_m": length_m,
        "width_m": width_m,
        "thickness_m": thickness_m,
        "big_end_radius_m": big_end_radius_m,
        "small_end_radius_m": small_end_radius_m,
        "fillet_radius_m": fillet_radius_m,
    })

    errs = _check_positive({
        "length_m": params["length_m"],
        "width_m": params["width_m"],
        "thickness_m": params["thickness_m"],
        "big_end_radius_m": params["big_end_radius_m"],
        "small_end_radius_m": params["small_end_radius_m"],
    })
    fr = params["fillet_radius_m"]
    if not isinstance(fr, (int, float)) or fr < 0.0 or not math.isfinite(fr):
        errs.append(f"Parameter 'fillet_radius_m' must be >= 0 (got {fillet_radius_m}).")
    if errs:
        return make_invalid_artifact("connecting_rod", errs, params)

    length_m = float(params["length_m"])
    width_m = float(params["width_m"])
    thickness_m = float(params["thickness_m"])
    big_end_radius_m = float(params["big_end_radius_m"])
    small_end_radius_m = float(params["small_end_radius_m"])
    fillet_radius_m = float(params["fillet_radius_m"])

    big_outer_r = max(big_end_radius_m * 1.55, width_m * 0.65)
    small_outer_r = max(small_end_radius_m * 1.55, width_m * 0.55)
    if big_outer_r + small_outer_r >= length_m * 0.98:
        errs.append(
            f"Center distance length_m={length_m} is too short for big/small end bosses "
            f"(outer radii {big_outer_r:.4f} + {small_outer_r:.4f})."
        )
    if errs:
        return make_invalid_artifact("connecting_rod", errs, params)

    if not is_cad_kernel_available():
        return make_invalid_artifact(
            "connecting_rod",
            ["CAD kernel build123d is not installed; install via `pip install build123d`."],
            params,
        )

    from build123d import Align, Box, Cylinder, Locations, Mode, BuildPart, fillet

    half_l = 0.5 * length_m
    with BuildPart() as bp:
        # Shank beam centered at origin
        Box(length_m, width_m, thickness_m, align=(Align.CENTER, Align.CENTER, Align.CENTER))
        # Big-end boss at (-L/2, 0, 0) and small-end boss at (+L/2, 0, 0)
        with Locations((-half_l, 0.0, 0.0)):
            Cylinder(radius=big_outer_r, height=thickness_m, align=(Align.CENTER, Align.CENTER, Align.CENTER))
        with Locations((half_l, 0.0, 0.0)):
            Cylinder(radius=small_outer_r, height=thickness_m, align=(Align.CENTER, Align.CENTER, Align.CENTER))
        # Subtract through-hole cylindrical pin bores
        with Locations((-half_l, 0.0, 0.0)):
            Cylinder(
                radius=big_end_radius_m,
                height=thickness_m * 2.0,
                align=(Align.CENTER, Align.CENTER, Align.CENTER),
                mode=Mode.SUBTRACT,
            )
        with Locations((half_l, 0.0, 0.0)):
            Cylinder(
                radius=small_end_radius_m,
                height=thickness_m * 2.0,
                align=(Align.CENTER, Align.CENTER, Align.CENTER),
                mode=Mode.SUBTRACT,
            )
        # Optional shank-to-boss edge fillet (guarded against geometry over-filleting)
        if fillet_radius_m > 1e-6:
            try:
                vertical_edges = [
                    e for e in bp.edges()
                    if abs(abs(e.tangent_at(0.5).Z) - 1.0) < 0.05
                    and abs(e.center().X) < half_l * 0.95
                ]
                if vertical_edges:
                    fillet(vertical_edges, radius=min(fillet_radius_m, width_m * 0.25))
            except Exception:
                pass

    solid = bp.part

    # Tag exact bore faces and shank fillet/mid-shank probe face deterministically
    named_faces: Dict[str, int] = {}
    faces = list(solid.faces())
    best_shank_idx = 0
    best_shank_dist = 1e9
    for idx, face in enumerate(faces):
        center = face.center()
        geom_type = str(face.geom_type).upper()
        if "CYLINDER" in geom_type:
            r = float(face.radius)
            if abs(center.X + half_l) < 1e-3 and abs(r - big_end_radius_m) < 1e-4:
                named_faces["big_end_bore"] = idx
            elif abs(center.X - half_l) < 1e-3 and abs(r - small_end_radius_m) < 1e-4:
                named_faces["small_end_bore"] = idx
        # Mid-shank outer side face closest to (0, +width/2, 0) serves as non-singular probe
        dist_probe = math.hypot(center.X, center.Y - 0.5 * width_m)
        if abs(center.Z) < 1e-3 and dist_probe < best_shank_dist:
            best_shank_dist = dist_probe
            best_shank_idx = idx
    named_faces["shank_fillet_probe"] = best_shank_idx

    return finalize_cad_artifact(
        solid,
        part_type="connecting_rod",
        params=params,
        named_faces=named_faces,
        out_dir=out_dir,
    )


def build_crank(
    radius_m: float = 0.05,
    width_m: float = 0.024,
    thickness_m: float = 0.014,
    main_bore_radius_m: float = 0.008,
    pin_bore_radius_m: float = 0.008,
    out_dir: Optional[Path] = None,
) -> CadArtifact:
    """Build parametric crank arm spanning x in [-r/2, +r/2] with main & crankpin bores."""
    params = {
        "radius_m": float(radius_m),
        "width_m": float(width_m),
        "thickness_m": float(thickness_m),
        "main_bore_radius_m": float(main_bore_radius_m),
        "pin_bore_radius_m": float(pin_bore_radius_m),
    }
    errs = _check_positive(params)
    boss_r = max(main_bore_radius_m * 1.6, pin_bore_radius_m * 1.6, width_m * 0.55)
    if main_bore_radius_m + pin_bore_radius_m >= radius_m * 0.95:
        errs.append("Crank radius_m is too small for specified main and pin bore radii.")
    if errs:
        return make_invalid_artifact("crank", errs, params)

    if not is_cad_kernel_available():
        return make_invalid_artifact(
            "crank",
            ["CAD kernel build123d is not installed; install via `pip install build123d`."],
            params,
        )

    from build123d import Align, Box, BuildPart, Cylinder, Locations, Mode

    half_r = 0.5 * radius_m
    with BuildPart() as bp:
        Box(radius_m, width_m, thickness_m, align=(Align.CENTER, Align.CENTER, Align.CENTER))
        with Locations((-half_r, 0.0, 0.0), (half_r, 0.0, 0.0)):
            Cylinder(radius=boss_r, height=thickness_m, align=(Align.CENTER, Align.CENTER, Align.CENTER))
        with Locations((-half_r, 0.0, 0.0)):
            Cylinder(
                radius=main_bore_radius_m,
                height=thickness_m * 2.0,
                align=(Align.CENTER, Align.CENTER, Align.CENTER),
                mode=Mode.SUBTRACT,
            )
        with Locations((half_r, 0.0, 0.0)):
            Cylinder(
                radius=pin_bore_radius_m,
                height=thickness_m * 2.0,
                align=(Align.CENTER, Align.CENTER, Align.CENTER),
                mode=Mode.SUBTRACT,
            )

    solid = bp.part
    named_faces: Dict[str, int] = {}
    for idx, face in enumerate(solid.faces()):
        if "CYLINDER" not in str(face.geom_type).upper():
            continue
        c = face.center()
        r = float(face.radius)
        if abs(c.X + half_r) < 1e-3 and abs(r - main_bore_radius_m) < 1e-4:
            named_faces["main_shaft_bore"] = idx
        elif abs(c.X - half_r) < 1e-3 and abs(r - pin_bore_radius_m) < 1e-4:
            named_faces["crankpin_bore"] = idx

    return finalize_cad_artifact(solid, part_type="crank", params=params, named_faces=named_faces, out_dir=out_dir)


def build_piston(
    diameter_m: float = 0.04,
    length_m: float = 0.036,
    pin_bore_radius_m: float = 0.008,
    out_dir: Optional[Path] = None,
) -> CadArtifact:
    """Build parametric cylindrical piston aligned along X with Z-axis wristpin through-bore."""
    params = {
        "diameter_m": float(diameter_m),
        "length_m": float(length_m),
        "pin_bore_radius_m": float(pin_bore_radius_m),
    }
    errs = _check_positive(params)
    if pin_bore_radius_m >= 0.45 * min(diameter_m, length_m):
        errs.append("pin_bore_radius_m exceeds safe piston wall margin.")
    if errs:
        return make_invalid_artifact("piston", errs, params)

    if not is_cad_kernel_available():
        return make_invalid_artifact(
            "piston",
            ["CAD kernel build123d is not installed; install via `pip install build123d`."],
            params,
        )

    from build123d import Align, BuildPart, Cylinder, Mode, Plane

    with BuildPart() as bp:
        with BuildPart(Plane.YZ):
            Cylinder(radius=0.5 * diameter_m, height=length_m, align=(Align.CENTER, Align.CENTER, Align.CENTER))
        Cylinder(
            radius=pin_bore_radius_m,
            height=diameter_m * 2.0,
            align=(Align.CENTER, Align.CENTER, Align.CENTER),
            mode=Mode.SUBTRACT,
        )

    solid = bp.part
    named_faces: Dict[str, int] = {}
    for idx, face in enumerate(solid.faces()):
        if "CYLINDER" not in str(face.geom_type).upper():
            continue
        r = float(face.radius)
        if abs(r - pin_bore_radius_m) < 1e-4:
            named_faces["wristpin_bore"] = idx
        elif abs(r - 0.5 * diameter_m) < 1e-4:
            named_faces["piston_skirt"] = idx

    return finalize_cad_artifact(solid, part_type="piston", params=params, named_faces=named_faces, out_dir=out_dir)


def build_ground_bracket(
    length_m: float = 0.25,
    height_m: float = 0.04,
    thickness_m: float = 0.02,
    out_dir: Optional[Path] = None,
) -> CadArtifact:
    """Build parametric ground support frame block."""
    params = {
        "length_m": float(length_m),
        "height_m": float(height_m),
        "thickness_m": float(thickness_m),
    }
    errs = _check_positive(params)
    if errs:
        return make_invalid_artifact("ground_bracket", errs, params)

    if not is_cad_kernel_available():
        return make_invalid_artifact(
            "ground_bracket",
            ["CAD kernel build123d is not installed; install via `pip install build123d`."],
            params,
        )

    from build123d import Align, Box, BuildPart

    with BuildPart() as bp:
        Box(length_m, height_m, thickness_m, align=(Align.CENTER, Align.CENTER, Align.CENTER))

    return finalize_cad_artifact(bp.part, part_type="ground_bracket", params=params, out_dir=out_dir)
