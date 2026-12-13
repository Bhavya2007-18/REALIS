"""2D-to-CAD Engineering Profile Extrusion with Automatic Interior Bore Subtraction.

Supports full 2D + 3D v1 CAD parity:
- Accepts closed 2D outer profiles (`rect`, `circle`, `polygon`) in SI metres.
- Automatically subtracts interior circles as through-hole cylindrical bores.
- Tags every cylindrical bore face ID deterministically (`bore_0`, `bore_1`, or custom name).
- Rejects zero-thickness, open contours, degenerate areas, or out-of-bounds holes cleanly.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .ocp_service import (
    CadArtifact,
    finalize_cad_artifact,
    is_cad_kernel_available,
    make_invalid_artifact,
)


def _polygon_signed_area(points: List[Tuple[float, float]]) -> float:
    area = 0.0
    n = len(points)
    for i in range(n):
        x0, y0 = points[i]
        x1, y1 = points[(i + 1) % n]
        area += x0 * y1 - x1 * y0
    return 0.5 * area


def _point_in_polygon(px: float, py: float, poly: List[Tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-18) + xi):
            inside = not inside
        j = i
    return inside


def _dist_point_to_segment(px: float, py: float, x0: float, y0: float, x1: float, y1: float) -> float:
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy
    if l2 <= 1e-18:
        return math.hypot(px - x0, py - y0)
    t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / l2))
    return math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))


def validate_2d_profile_geometry(
    outer_profile: Dict[str, Any],
    interior_circles: Optional[List[Dict[str, Any]]],
    thickness_m: float,
) -> Tuple[bool, List[str], float]:
    """Validate 2D profile + interior bores analytically and return expected volume [m^3]."""
    errors: List[str] = []
    if not isinstance(thickness_m, (int, float)) or not math.isfinite(thickness_m) or thickness_m <= 0.0:
        errors.append(f"Extrusion thickness_m must be > 0 (got {thickness_m}).")

    if not isinstance(outer_profile, dict):
        return False, errors + ["outer_profile must be a dict."], 0.0

    kind = str(outer_profile.get("kind", "")).lower()
    outer_area = 0.0
    poly_pts: Optional[List[Tuple[float, float]]] = None
    outer_circle: Optional[Tuple[float, float, float]] = None

    if kind == "rect":
        w = float(outer_profile.get("width_m", 0.0))
        h = float(outer_profile.get("height_m", 0.0))
        cx, cy = outer_profile.get("center_m", [0.0, 0.0])
        cx, cy = float(cx), float(cy)
        if not (math.isfinite(w) and math.isfinite(h) and w > 0.0 and h > 0.0):
            errors.append(f"Rect outer_profile requires positive width_m and height_m (got {w}, {h}).")
        else:
            outer_area = w * h
            hw, hh = 0.5 * w, 0.5 * h
            poly_pts = [(cx - hw, cy - hh), (cx + hw, cy - hh), (cx + hw, cy + hh), (cx - hw, cy + hh)]
    elif kind == "circle":
        r = float(outer_profile.get("radius_m", 0.0))
        cx, cy = outer_profile.get("center_m", [0.0, 0.0])
        cx, cy = float(cx), float(cy)
        if not (math.isfinite(r) and r > 0.0):
            errors.append(f"Circle outer_profile requires positive radius_m (got {r}).")
        else:
            outer_area = math.pi * r * r
            outer_circle = (cx, cy, r)
    elif kind == "polygon":
        if outer_profile.get("closed") is False:
            errors.append("Polygon outer_profile is marked open (closed=False); cannot extrude solid.")
        raw_pts = outer_profile.get("points_m") or []
        if len(raw_pts) < 3:
            errors.append(f"Polygon outer_profile requires at least 3 vertices (got {len(raw_pts)}).")
        else:
            pts = [(float(p[0]), float(p[1])) for p in raw_pts]
            if len(pts) >= 4 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-12:
                pts = pts[:-1]
            area = abs(_polygon_signed_area(pts))
            if not math.isfinite(area) or area <= 1e-12:
                errors.append("Polygon outer_profile has zero or degenerate area.")
            else:
                outer_area = area
                poly_pts = pts
    else:
        errors.append(f"Unsupported outer_profile kind: {kind!r} (expected 'rect', 'circle', or 'polygon').")

    circles = interior_circles or []
    hole_area = 0.0
    parsed_circles: List[Tuple[float, float, float]] = []

    for idx, c in enumerate(circles):
        if not isinstance(c, dict):
            errors.append(f"Interior circle #{idx} must be a dict.")
            continue
        cx, cy = c.get("center_m", [0.0, 0.0])
        cx, cy = float(cx), float(cy)
        r = float(c.get("radius_m", 0.0))
        if not (math.isfinite(cx) and math.isfinite(cy) and math.isfinite(r) and r > 0.0):
            errors.append(f"Interior circle #{idx} requires finite center_m and positive radius_m.")
            continue

        # Ensure bore stays strictly inside outer profile
        if poly_pts is not None:
            if not _point_in_polygon(cx, cy, poly_pts):
                errors.append(f"Interior circle #{idx} center ({cx}, {cy}) lies outside outer profile.")
            else:
                min_edge_dist = min(
                    _dist_point_to_segment(
                        cx, cy,
                        poly_pts[i][0], poly_pts[i][1],
                        poly_pts[(i + 1) % len(poly_pts)][0], poly_pts[(i + 1) % len(poly_pts)][1],
                    )
                    for i in range(len(poly_pts))
                )
                if r >= min_edge_dist - 1e-9:
                    errors.append(
                        f"Interior circle #{idx} (r={r}) breaks through outer profile boundary (clearance={min_edge_dist:.6f})."
                    )
        elif outer_circle is not None:
            ocx, ocy, orad = outer_circle
            if math.hypot(cx - ocx, cy - ocy) + r >= orad - 1e-9:
                errors.append(f"Interior circle #{idx} extends outside outer circular profile.")

        # Check overlap with previous interior circles
        for prev_idx, (px, py, pr) in enumerate(parsed_circles):
            if math.hypot(cx - px, cy - py) <= (r + pr + 1e-9):
                errors.append(f"Interior circle #{idx} overlaps interior circle #{prev_idx}.")

        parsed_circles.append((cx, cy, r))
        hole_area += math.pi * r * r

    net_area = outer_area - hole_area
    if not errors and net_area <= 1e-12:
        errors.append("Net cross-section area after bore subtraction is non-positive.")

    expected_vol = net_area * float(thickness_m) if not errors else 0.0
    return (len(errors) == 0), errors, expected_vol


def extrude_2d_profile(
    outer_profile: Dict[str, Any],
    interior_circles: Optional[List[Dict[str, Any]]] = None,
    thickness_m: float = 0.01,
    out_dir: Optional[Path] = None,
) -> CadArtifact:
    """Extrude a closed 2D engineering profile into a build123d solid with subtracted bore holes."""
    circles = list(interior_circles or [])
    params = {
        "outer_profile": outer_profile,
        "interior_circles": circles,
        "thickness_m": float(thickness_m),
    }

    ok, errors, _expected_vol = validate_2d_profile_geometry(outer_profile, circles, thickness_m)
    if not ok:
        return make_invalid_artifact("extruded_2d", errors, params)

    if not is_cad_kernel_available():
        return make_invalid_artifact(
            "extruded_2d",
            ["CAD kernel build123d is not installed; install via `pip install build123d`."],
            params,
        )

    from build123d import (
        Align,
        BuildPart,
        BuildSketch,
        Circle,
        Cylinder,
        Locations,
        Mode,
        Polygon,
        Rectangle,
        extrude,
    )

    kind = str(outer_profile.get("kind", "")).lower()
    with BuildPart() as bp:
        with BuildSketch():
            if kind == "rect":
                cx, cy = outer_profile.get("center_m", [0.0, 0.0])
                with Locations((float(cx), float(cy))):
                    Rectangle(float(outer_profile["width_m"]), float(outer_profile["height_m"]))
            elif kind == "circle":
                cx, cy = outer_profile.get("center_m", [0.0, 0.0])
                with Locations((float(cx), float(cy))):
                    Circle(float(outer_profile["radius_m"]))
            elif kind == "polygon":
                pts = [(float(p[0]), float(p[1])) for p in outer_profile["points_m"]]
                if len(pts) >= 4 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-12:
                    pts = pts[:-1]
                Polygon(*pts, align=None)
        extrude(amount=float(thickness_m), both=False)

        # Subtract every interior circle as a clean cylindrical through-bore
        for c in circles:
            cx, cy = c.get("center_m", [0.0, 0.0])
            r = float(c["radius_m"])
            with Locations((float(cx), float(cy), 0.5 * float(thickness_m))):
                Cylinder(
                    radius=r,
                    height=float(thickness_m) * 2.5,
                    align=(Align.CENTER, Align.CENTER, Align.CENTER),
                    mode=Mode.SUBTRACT,
                )

    solid = bp.part

    # Deterministically tag each subtracted cylindrical bore face
    named_faces: Dict[str, int] = {}
    faces = list(solid.faces())
    for c_idx, c in enumerate(circles):
        cx, cy = c.get("center_m", [0.0, 0.0])
        cx, cy = float(cx), float(cy)
        r = float(c["radius_m"])
        bore_name = str(c.get("name") or f"bore_{c_idx}")
        for f_idx, face in enumerate(faces):
            if "CYLINDER" not in str(face.geom_type).upper():
                continue
            fc = face.center()
            if math.hypot(fc.X - cx, fc.Y - cy) < 1e-3 and abs(float(face.radius) - r) < 1e-4:
                named_faces[bore_name] = f_idx
                break

    return finalize_cad_artifact(
        solid,
        part_type="extruded_2d",
        params=params,
        named_faces=named_faces,
        out_dir=out_dir,
    )
