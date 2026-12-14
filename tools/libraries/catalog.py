"""Canonical backend catalog for REALIS Libraries (Physics Labs + 3D Component Library)."""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional


PHYSICS_LABS: List[Dict[str, Any]] = [
    {
        "id": "v6_engine_simulation",
        "name": "V6 Engine",
        "category": "Mechanisms",
        "mode": "3d",
        "load_mode": "demo",
        "accent": "#ef4444",
        "description": "6-cylinder 60-degree V6 crank-rod-piston multibody assembly in 3D.",
        "workspace": "simulate",
    },
    {
        "id": "revolute_crank_slider",
        "name": "Crank-Slider",
        "category": "Mechanisms",
        "mode": "3d",
        "load_mode": "demo",
        "accent": "#ec4899",
        "description": "Motor-driven crank, connecting rod, and reciprocating piston mechanism.",
        "workspace": "simulate",
    },
    {
        "id": "free_fall",
        "name": "Free Fall",
        "category": "Kinematics",
        "mode": "lab",
        "load_mode": "preset",
        "accent": "#38bdf8",
        "description": "Gravity drop experiment comparing numerical integration against analytical trajectory.",
        "workspace": "simulate",
    },
    {
        "id": "projectile_motion",
        "name": "Projectile Motion",
        "category": "Kinematics",
        "mode": "lab",
        "load_mode": "preset",
        "accent": "#f59e0b",
        "description": "Ballistic launch lab with adjustable velocity, angle, gravity, and drag.",
        "workspace": "simulate",
    },
    {
        "id": "single_pendulum",
        "name": "Single Pendulum",
        "category": "Oscillations",
        "mode": "lab",
        "load_mode": "preset",
        "accent": "#34d399",
        "description": "Nonlinear pendulum dynamics with period verification and energy tracking.",
        "workspace": "simulate",
    },
    {
        "id": "double_pendulum",
        "name": "Double Pendulum",
        "category": "Oscillations",
        "mode": "lab",
        "load_mode": "preset",
        "accent": "#a78bfa",
        "description": "Coupled chaotic two-link pendulum dynamics and total energy monitor.",
        "workspace": "simulate",
    },
    {
        "id": "spring_oscillator",
        "name": "Spring Oscillator",
        "category": "Oscillations",
        "mode": "lab",
        "load_mode": "preset",
        "accent": "#fbbf24",
        "description": "Damped harmonic mass-spring system with stiffness and damping sweeps.",
        "workspace": "simulate",
    },
    {
        "id": "orbital_mechanics",
        "name": "Orbital Mechanics",
        "category": "Astrodynamics",
        "mode": "lab",
        "load_mode": "preset",
        "accent": "#22d3ee",
        "description": "Central inverse-square gravity orbit with angular momentum conservation.",
        "workspace": "simulate",
    },
    {
        "id": "inclined_friction_ramp",
        "name": "Inclined Friction Ramp",
        "category": "Dynamics",
        "mode": "lab",
        "load_mode": "preset",
        "accent": "#fb7185",
        "description": "Static vs kinetic Coulomb friction threshold and sliding acceleration lab.",
        "workspace": "simulate",
    },
    {
        "id": "elastic_inelastic_collision",
        "name": "Elastic & Inelastic Collision",
        "category": "Collisions",
        "mode": "lab",
        "load_mode": "preset",
        "accent": "#10b981",
        "description": "1D/2D momentum conservation and coefficient of restitution impact lab.",
        "workspace": "simulate",
    },
]


COMPONENT_LIBRARY: List[Dict[str, Any]] = [
    {
        "id": "component_piston",
        "name": "Piston Head",
        "description": "Standard aluminum piston head for internal combustion.",
        "category": "Engine",
        "type": "cylinder",
        "is3D": True,
        "mass": 1.2,
        "friction": 0.1,
        "restitution": 0.2,
        "roughness": 0.3,
        "metalness": 0.8,
        "color": "#d1d5db",
        "material": "aluminum",
        "position": [0, 0, 0],
        "rotation": [0, 0, 0],
        "scale": [1, 1, 1],
        "params": {
            "radiusTop": 40,
            "radiusBottom": 40,
            "height": 60,
            "segments": 32,
        },
    },
    {
        "id": "component_cylinder",
        "name": "Cylinder Sleeve",
        "description": "Cast iron cylinder sleeve.",
        "category": "Engine",
        "type": "cylinder",
        "is3D": True,
        "mass": 5.0,
        "friction": 0.2,
        "restitution": 0.1,
        "roughness": 0.6,
        "metalness": 0.6,
        "color": "#4b5563",
        "material": "cast_iron",
        "position": [0, 0, 0],
        "rotation": [0, 0, 0],
        "scale": [1, 1, 1],
        "params": {
            "radiusTop": 45,
            "radiusBottom": 45,
            "height": 100,
            "segments": 16,
        },
    },
    {
        "id": "component_gear",
        "name": "Spur Gear",
        "description": "Steel spur gear for power transmission.",
        "category": "Mechanics",
        "type": "cylinder",
        "is3D": True,
        "mass": 2.5,
        "friction": 0.3,
        "restitution": 0.3,
        "roughness": 0.4,
        "metalness": 0.9,
        "color": "#9ca3af",
        "material": "steel",
        "position": [0, 0, 0],
        "rotation": [math.pi / 2, 0, 0],
        "scale": [1, 1, 1],
        "params": {
            "radiusTop": 30,
            "radiusBottom": 30,
            "height": 15,
            "segments": 24,
        },
    },
    {
        "id": "component_crankshaft",
        "name": "Crankshaft Section",
        "description": "Forged steel crankshaft segment.",
        "category": "Engine",
        "type": "cylinder",
        "is3D": True,
        "mass": 8.0,
        "friction": 0.1,
        "restitution": 0.4,
        "roughness": 0.5,
        "metalness": 0.9,
        "color": "#6b7280",
        "material": "steel",
        "position": [0, 0, 0],
        "rotation": [0, 0, math.pi / 2],
        "scale": [1, 1, 1],
        "params": {
            "radiusTop": 25,
            "radiusBottom": 25,
            "height": 100,
            "segments": 32,
        },
    },
    {
        "id": "component_ibeam",
        "name": "I-Beam (1m)",
        "description": "Structural steel I-Beam for load-bearing.",
        "category": "Structural",
        "type": "cube",
        "is3D": True,
        "mass": 45.0,
        "friction": 0.4,
        "restitution": 0.1,
        "roughness": 0.7,
        "metalness": 0.8,
        "color": "#eab308",
        "material": "structural_steel",
        "position": [0, 0, 0],
        "rotation": [0, 0, 0],
        "scale": [1, 1, 1],
        "params": {
            "width": 100,
            "height": 200,
            "depth": 1000,
        },
    },
]


def _filter_items(
    items: List[Dict[str, Any]],
    category: Optional[str] = None,
    query: Optional[str] = None,
) -> List[Dict[str, Any]]:
    cat_norm = category.strip().lower() if category else ""
    q_norm = query.strip().lower() if query else ""
    out: List[Dict[str, Any]] = []
    for item in items:
        if cat_norm and str(item.get("category", "")).lower() != cat_norm:
            continue
        if q_norm:
            haystack = " ".join(
                str(item.get(k, ""))
                for k in ("id", "name", "category", "description", "material", "mode")
            ).lower()
            if q_norm not in haystack:
                continue
        out.append(copy.deepcopy(item))
    return out


def get_physics_labs(
    category: Optional[str] = None,
    query: Optional[str] = None,
) -> List[Dict[str, Any]]:
    return _filter_items(PHYSICS_LABS, category=category, query=query)


def get_physics_lab(lab_id: str) -> Optional[Dict[str, Any]]:
    target = lab_id.strip().lower()
    for item in PHYSICS_LABS:
        if item["id"].lower() == target:
            return copy.deepcopy(item)
    return None


def get_component_library(
    category: Optional[str] = None,
    query: Optional[str] = None,
) -> List[Dict[str, Any]]:
    return _filter_items(COMPONENT_LIBRARY, category=category, query=query)


def get_component_item(component_id: str) -> Optional[Dict[str, Any]]:
    target = component_id.strip().lower()
    for item in COMPONENT_LIBRARY:
        if item["id"].lower() == target:
            return copy.deepcopy(item)
    return None


def get_libraries_catalog(
    category: Optional[str] = None,
    query: Optional[str] = None,
) -> Dict[str, Any]:
    labs = get_physics_labs(category=category, query=query)
    components = get_component_library(category=category, query=query)
    return {
        "group": "libraries",
        "physics_labs": labs,
        "components": components,
        "counts": {
            "physics_labs": len(labs),
            "components": len(components),
            "total": len(labs) + len(components),
        },
    }
