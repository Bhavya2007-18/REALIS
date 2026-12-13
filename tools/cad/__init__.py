"""REALIS v1 Mechanical CAD Service (build123d / OpenCASCADE B-Rep kernel)."""

from .ocp_service import (
    CadArtifact,
    cad_kernel_info,
    import_step,
    is_cad_kernel_available,
)
from .parametric_parts import (
    build_connecting_rod,
    build_crank,
    build_ground_bracket,
    build_piston,
)
from .extrude_2d import extrude_2d_profile, validate_2d_profile_geometry

__all__ = [
    "CadArtifact",
    "cad_kernel_info",
    "is_cad_kernel_available",
    "import_step",
    "build_connecting_rod",
    "build_crank",
    "build_piston",
    "build_ground_bracket",
    "extrude_2d_profile",
    "validate_2d_profile_geometry",
]
