"""Dependency-Graph SHA-256 Engineering Versioning (Python parity with web/src/scene/versioning.js).

Produces byte-for-byte identical canonical JSON strings and SHA-256 digests to the
JavaScript implementation so frontend and backend share an exact provenance contract.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
from typing import Any, Dict, List, Mapping, Optional

RENDER_ONLY_KEYS = frozenset({
    "color",
    "fill",
    "stroke",
    "roughness",
    "metalness",
    "appearance",
    "visible",
    "selected",
    "camera",
    "updatedAt",
    "createdAt",
    "name",
    "layerId",
    "activeLayerId",
    "layers",
})

DOMAIN_DEPENDENCIES: Dict[str, tuple[str, ...]] = {
    "mesh": ("geometry_hash", "topology_hash", "mesh_hash"),
    "multibody": (
        "geometry_hash",
        "material_mass_hash",
        "assembly_hash",
        "constraints_hash",
        "loads_hash",
        "solver_hash",
    ),
    "fem": (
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
    ),
}

_MAX_SAFE_INT = 9007199254740991


def sha256_hex(text: str | bytes) -> str:
    """Return lowercase 64-character SHA-256 hex digest."""
    raw = text if isinstance(text, (bytes, bytearray)) else str(text).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def normalize_number(value: int | float) -> str:
    """Normalize a finite number identically to web/src/scene/versioning.js::normalizeNumber."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "null"
    if not math.isfinite(value):
        return "null"
    if value == 0:
        return "0"
    if isinstance(value, int) and abs(value) <= _MAX_SAFE_INT:
        return str(value)
    if isinstance(value, float) and value.is_integer() and abs(value) <= _MAX_SAFE_INT:
        return str(int(value))

    # Match JS Number.prototype.toExponential(11) half-away-from-zero rounding on exact ties.
    d = Decimal.from_float(float(value))
    sign_prefix = "-" if d.is_signed() else ""
    d_abs = abs(d)
    exp = d_abs.adjusted()
    scaled = (d_abs.scaleb(-exp)).quantize(Decimal("1.00000000000"), rounding=ROUND_HALF_UP)
    if scaled >= Decimal("10"):
        scaled = (scaled / Decimal("10")).quantize(Decimal("1.00000000000"), rounding=ROUND_HALF_UP)
        exp += 1
    mantissa = f"{sign_prefix}{scaled:f}"
    if "." in mantissa:
        mantissa = mantissa.rstrip("0").rstrip(".")
    if exp == 0:
        return mantissa
    exp_sign = "+" if exp >= 0 else ""
    return f"{mantissa}e{exp_sign}{exp}"


def canonical_json(value: Any) -> str:
    """Deterministic canonical JSON matching web/src/scene/versioning.js::canonicalJson."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return normalize_number(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(canonical_json(item) for item in value) + "]"
    if isinstance(value, Mapping):
        parts = [
            f"{json.dumps(str(k), ensure_ascii=False)}:{canonical_json(value[k])}"
            for k in sorted(value.keys(), key=str)
        ]
        return "{" + ",".join(parts) + "}"
    return "null"


def _strip_render_fields(val: Any) -> Any:
    if val is None or not isinstance(val, (Mapping, list, tuple)):
        return val
    if isinstance(val, (list, tuple)):
        return [_strip_render_fields(item) for item in val]
    out: Dict[str, Any] = {}
    for k, v in val.items():
        if k in RENDER_ONLY_KEYS:
            continue
        out[k] = _strip_render_fields(v)
    return out


def _sort_by_id(items: List[Any]) -> List[Any]:
    def _key(x: Any) -> str:
        if not isinstance(x, Mapping):
            return ""
        val = x.get("id")
        return "" if val is None else str(val)

    return sorted(items, key=_key)


def _num_or_none(v: Any) -> Optional[int | float]:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) and math.isfinite(v):
        return v
    return None


def _hash_slice(domain_tag: str, payload: Any) -> str:
    return sha256_hex(f"{domain_tag}:{canonical_json(payload)}")


def _first_present(mapping: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return None


def compute_dependency_hashes(
    canonical_scene: Mapping[str, Any],
    *,
    mesh_settings: Any = None,
    fem_settings: Any = None,
    boundary_conditions: Optional[List[Any]] = None,
) -> Dict[str, str]:
    """Compute SHA-256 dependency-graph hashes for a canonical engineering scene."""
    scene = canonical_scene or {}
    raw_objects = scene.get("objects")
    objects = _sort_by_id([
        o for o in (raw_objects if isinstance(raw_objects, list) else [])
        if isinstance(o, Mapping) and (o.get("physical") or {}).get("simulable", True) is not False
    ])
    raw_materials = scene.get("materials")
    materials = _sort_by_id(raw_materials if isinstance(raw_materials, list) else [])
    raw_constraints = scene.get("constraints")
    constraints = _sort_by_id(raw_constraints if isinstance(raw_constraints, list) else [])
    raw_forces = scene.get("forces")
    forces = raw_forces if isinstance(raw_forces, list) else []

    if boundary_conditions is not None:
        bcs = boundary_conditions
    else:
        raw_bcs = scene.get("boundaryConditions")
        bcs = raw_bcs if isinstance(raw_bcs, list) else []

    eff_mesh_settings = mesh_settings if mesh_settings is not None else scene.get("meshSettings")
    eff_fem_settings = fem_settings if fem_settings is not None else scene.get("femSettings")

    geometry_payload = [
        {
            "id": o.get("id"),
            "type": o.get("type"),
            "origin": o.get("origin"),
            "geometry": _strip_render_fields(o.get("geometry") or {}),
        }
        for o in objects
    ]
    geometry_hash = _hash_slice("geometry", geometry_payload)

    topology_payload = []
    for o in objects:
        geom = o.get("geometry") or {}
        params = geom.get("parameters") or {}
        topology_payload.append({
            "id": o.get("id"),
            "kind": geom.get("kind"),
            "bores": _strip_render_fields(params.get("bores")),
            "faces": _strip_render_fields(params.get("faces")),
            "stepHash": params.get("stepHash") if params.get("stepHash") is not None else geom.get("stepHash"),
        })
    topology_hash = _hash_slice("topology", topology_payload)

    material_mass_payload = {
        "materials": [
            {
                "id": m.get("id"),
                "density": _num_or_none(m.get("density")),
                "restitution": _num_or_none(m.get("restitution")),
                "staticFriction": _num_or_none(_first_present(m, "staticFriction", "static_friction")),
                "dynamicFriction": _num_or_none(_first_present(m, "dynamicFriction", "dynamic_friction")),
            }
            for m in materials
        ],
        "bodies": [
            {
                "id": o.get("id"),
                "materialId": o.get("materialId"),
                "mass": _num_or_none((o.get("physical") or {}).get("mass")),
                "restitution": _num_or_none((o.get("physical") or {}).get("restitution")),
                "friction": _num_or_none((o.get("physical") or {}).get("friction")),
                "isStatic": bool((o.get("physical") or {}).get("isStatic", False)),
            }
            for o in objects
        ],
    }
    material_mass_hash = _hash_slice("material_mass", material_mass_payload)

    material_structural_payload = {
        "materials": [
            {
                "id": m.get("id"),
                "youngsModulusPa": _num_or_none(
                    _first_present(m, "youngsModulusPa", "youngs_modulus_pa", "youngsModulus")
                ),
                "poissonsRatio": _num_or_none(
                    _first_present(m, "poissonsRatio", "poissons_ratio")
                ),
                "yieldStrengthPa": _num_or_none(
                    _first_present(m, "yieldStrengthPa", "yield_strength_pa", "yieldStrength")
                ),
            }
            for m in materials
        ],
        "bindings": [
            {
                "id": o.get("id"),
                "materialId": o.get("materialId"),
            }
            for o in objects
        ],
    }
    material_structural_hash = _hash_slice("material_structural", material_structural_payload)

    assembly_payload = [
        {
            "id": o.get("id"),
            "transform": _strip_render_fields(o.get("transform") or {}),
        }
        for o in objects
    ]
    assembly_hash = _hash_slice("assembly", assembly_payload)

    constraints_payload = [
        {
            "id": c.get("id"),
            "type": c.get("type"),
            "objectA": c.get("objectA"),
            "objectB": c.get("objectB"),
            "parameters": _strip_render_fields(c.get("parameters") or {}),
        }
        for c in constraints
    ]
    constraints_hash = _hash_slice("constraints", constraints_payload)

    loads_payload = {
        "environment": _strip_render_fields(scene.get("environment") or {}),
        "forces": _strip_render_fields(forces),
    }
    loads_hash = _hash_slice("loads", loads_payload)

    boundary_conditions_hash = _hash_slice("boundary_conditions", _strip_render_fields(bcs))

    mesh_hash = _hash_slice("mesh", {
        "geometry_hash": geometry_hash,
        "topology_hash": topology_hash,
        "settings": _strip_render_fields(eff_mesh_settings),
    })

    solver_hash = _hash_slice("solver", {
        "simulationSettings": _strip_render_fields(scene.get("simulationSettings") or {}),
        "femSettings": _strip_render_fields(eff_fem_settings),
    })

    return {
        "geometry_hash": geometry_hash,
        "topology_hash": topology_hash,
        "material_mass_hash": material_mass_hash,
        "material_structural_hash": material_structural_hash,
        "assembly_hash": assembly_hash,
        "constraints_hash": constraints_hash,
        "loads_hash": loads_hash,
        "boundary_conditions_hash": boundary_conditions_hash,
        "mesh_hash": mesh_hash,
        "solver_hash": solver_hash,
    }


def compute_result_hash(domain: str, dep_hashes: Mapping[str, str]) -> str:
    """Compute composite result hash for 'mesh', 'multibody', or 'fem'."""
    if domain not in DOMAIN_DEPENDENCIES:
        raise ValueError(f"Unknown engineering domain: {domain!r}")
    subset = {k: dep_hashes.get(k) for k in DOMAIN_DEPENDENCIES[domain]}
    return _hash_slice(f"result:{domain}", subset)


def compute_stale_domains(
    current_hashes: Mapping[str, str],
    cached_provenance: Optional[Mapping[str, Any]],
) -> Dict[str, Any]:
    """Return selective staleness flags `{mesh, multibody, fem, reasons}`."""
    if not cached_provenance:
        return {"mesh": False, "multibody": False, "fem": False, "reasons": []}

    reasons: List[str] = []
    stale = {"mesh": False, "multibody": False, "fem": False}
    domains_map = cached_provenance.get("domains") if isinstance(cached_provenance, Mapping) else None

    for domain in ("mesh", "multibody", "fem"):
        baseline: Any = None
        if isinstance(domains_map, Mapping) and domain in domains_map:
            dom_entry = domains_map[domain]
            baseline = (
                dom_entry.get("dependency_hashes")
                if isinstance(dom_entry, Mapping) and "dependency_hashes" in dom_entry
                else dom_entry
            )
        elif "dependency_hashes" in cached_provenance:
            baseline = cached_provenance["dependency_hashes"]
        else:
            baseline = cached_provenance

        if not isinstance(baseline, Mapping):
            continue

        changed = [
            key
            for key in DOMAIN_DEPENDENCIES[domain]
            if key in baseline and current_hashes.get(key) != baseline.get(key)
        ]
        if changed:
            stale[domain] = True
            reasons.append(f"{domain} invalidated by {', '.join(changed)}")

    return {**stale, "reasons": reasons}
