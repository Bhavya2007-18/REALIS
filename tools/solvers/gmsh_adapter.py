"""Gmsh C3D10 Quadratic Tetrahedral Meshing Worker (Stage 4 Task 10, Review Focus #5).

Converts validated STEP B-Rep geometry into quadratic 10-node tetrahedral (C3D10)
meshes with full Gmsh element quality metrics (`min_jacobian_det`, `min_scaled_jacobian`,
`min_sicn`), named bore/probe node sets, and Abaqus/CalculiX `.inp` export.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from pathlib import Path
import threading
from typing import Any, Callable, Dict, List, Optional

from .base import SolverAdapter, SolverCapability, SolverResult

_GMSH_LOCK = threading.Lock()


@dataclass
class MeshArtifact:
    valid: bool
    mesh_inp_path: Optional[str] = None
    mesh_msh_path: Optional[str] = None
    element_type: str = "C3D10"
    characteristic_length_m: float = 0.004
    node_count: int = 0
    element_count: int = 0
    min_jacobian_det: float = 0.0
    min_scaled_jacobian: float = 0.0
    min_sicn: float = 0.0
    nodes: Dict[int, List[float]] = field(default_factory=dict)
    elements: List[List[int]] = field(default_factory=list)
    surface_triangles: List[List[int]] = field(default_factory=list)
    node_sets: Dict[str, List[int]] = field(default_factory=dict)
    diagnostics: List[str] = field(default_factory=list)
    gmsh_version: str = "unavailable"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def is_gmsh_available() -> bool:
    try:
        import gmsh  # noqa: F401
        return True
    except Exception:
        return False


def gmsh_version_str() -> Optional[str]:
    try:
        import gmsh
        return str(getattr(gmsh, "__version__", "unknown"))
    except Exception:
        return None


def mesh_step_c3d10(
    step_path: str | Path,
    named_faces: Optional[Dict[str, int]] = None,
    out_dir: Optional[str | Path] = None,
    characteristic_length_m: float = 0.004,
) -> MeshArtifact:
    """Mesh a STEP solid with Gmsh C3D10 quadratic tetrahedra and check quality."""
    p = Path(step_path)
    if not p.is_file() or p.stat().st_size == 0:
        return MeshArtifact(
            valid=False,
            characteristic_length_m=float(characteristic_length_m),
            diagnostics=[f"STEP file missing or empty: {p}"],
        )

    if not math.isfinite(characteristic_length_m) or characteristic_length_m <= 0.0:
        return MeshArtifact(
            valid=False,
            characteristic_length_m=float(characteristic_length_m),
            diagnostics=[f"characteristic_length_m must be > 0 (got {characteristic_length_m})."],
        )

    if not is_gmsh_available():
        return MeshArtifact(
            valid=False,
            characteristic_length_m=float(characteristic_length_m),
            diagnostics=["Gmsh Python package not installed; install via `pip install gmsh`."],
        )

    import gmsh

    target_dir = Path(out_dir) if out_dir else p.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    inp_path = target_dir / f"{p.stem}_c3d10.inp"
    msh_path = target_dir / f"{p.stem}_c3d10.msh"

    with _GMSH_LOCK:
        try:
            gmsh.initialize(interruptible=False)
        except TypeError:
            gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.option.setString("Geometry.OCCTargetUnit", "M")
            gmsh.model.add("realis_c3d10")

            try:
                volumes = gmsh.model.occ.importShapes(str(p))
                gmsh.model.occ.synchronize()
            except Exception as exc:
                return MeshArtifact(
                    valid=False,
                    characteristic_length_m=float(characteristic_length_m),
                    diagnostics=[f"Gmsh failed to import STEP file: {exc}"],
                    gmsh_version=gmsh_version_str() or "unknown",
                )

            vol_entities = [e for e in volumes if e[0] == 3]
            if not vol_entities:
                return MeshArtifact(
                    valid=False,
                    characteristic_length_m=float(characteristic_length_m),
                    diagnostics=["Imported STEP contains no 3D solid volumes (corrupt or non-manifold)."],
                    gmsh_version=gmsh_version_str() or "unknown",
                )

            gmsh.option.setNumber("Mesh.CharacteristicLengthMin", float(characteristic_length_m) * 0.5)
            gmsh.option.setNumber("Mesh.CharacteristicLengthMax", float(characteristic_length_m))
            gmsh.option.setNumber("Mesh.ElementOrder", 2)
            gmsh.option.setNumber("Mesh.HighOrderOptimize", 2)

            gmsh.model.mesh.generate(3)

            node_tags, node_coords, _ = gmsh.model.mesh.getNodes()
            nodes: Dict[int, List[float]] = {}
            for i, tag in enumerate(node_tags):
                nodes[int(tag)] = [
                    float(node_coords[3 * i]),
                    float(node_coords[3 * i + 1]),
                    float(node_coords[3 * i + 2]),
                ]

            # Extract 10-node quadratic tetrahedra (Gmsh element type 11) and swap
            # midside nodes [8] <-> [9] to match CalculiX / Abaqus C3D10 ordering.
            elem_types, elem_tags_list, elem_node_tags_list = gmsh.model.mesh.getElements(3)
            tet10_tags: List[int] = []
            elements: List[List[int]] = []
            for etype, etags, enodes in zip(elem_types, elem_tags_list, elem_node_tags_list):
                if int(etype) == 11:
                    tet10_tags.extend(int(t) for t in etags)
                    for idx in range(len(etags)):
                        raw = [int(n) for n in enodes[10 * idx : 10 * idx + 10]]
                        raw[8], raw[9] = raw[9], raw[8]
                        elements.append(raw)

            if not elements:
                return MeshArtifact(
                    valid=False,
                    characteristic_length_m=float(characteristic_length_m),
                    diagnostics=["Gmsh produced zero C3D10 tetrahedral elements."],
                    gmsh_version=gmsh_version_str() or "unknown",
                )

            # Quality metrics (ASME V&V 10 / Review Focus #5): minDetJac, minSJ, minSICN
            det_jacs = gmsh.model.mesh.getElementQualities(tet10_tags, "minDetJac")
            sjs = gmsh.model.mesh.getElementQualities(tet10_tags, "minSJ")
            sicns = gmsh.model.mesh.getElementQualities(tet10_tags, "minSICN")

            min_jac = float(min(det_jacs)) if len(det_jacs) else 0.0
            min_sj = float(min(sjs)) if len(sjs) else 0.0
            min_sicn = float(min(sicns)) if len(sicns) else 0.0

            s_types, _s_tags, s_nodes_list = gmsh.model.mesh.getElements(2)
            surface_triangles: List[List[int]] = []
            for stype, snodes in zip(s_types, s_nodes_list):
                if int(stype) == 2:
                    for i in range(0, len(snodes), 3):
                        surface_triangles.append([int(snodes[i]), int(snodes[i + 1]), int(snodes[i + 2])])
                elif int(stype) == 9:
                    for i in range(0, len(snodes), 6):
                        surface_triangles.append([int(snodes[i]), int(snodes[i + 1]), int(snodes[i + 2])])

            node_sets: Dict[str, List[int]] = {}
            surf_entities = gmsh.model.getEntities(2)
            available_surf_tags = {int(t) for _dim, t in surf_entities}
            for name, zero_idx in (named_faces or {}).items():
                gmsh_tag = int(zero_idx) + 1
                if gmsh_tag in available_surf_tags:
                    ntags, _, _ = gmsh.model.mesh.getNodes(2, gmsh_tag, includeBoundary=True)
                    node_sets[name] = sorted({int(t) for t in ntags})

            gmsh.write(str(msh_path))
            gmsh.write(str(inp_path))

            diagnostics: List[str] = []
            if min_jac <= 0.0:
                diagnostics.append(f"Inverted tetrahedral elements detected (minDetJac={min_jac:.6g}).")
            if min_sicn < 0.05:
                diagnostics.append(f"Low mesh quality warning: minSICN={min_sicn:.4f} (< 0.05).")

            return MeshArtifact(
                valid=(min_jac > 0.0 and len(elements) > 0),
                mesh_inp_path=str(inp_path),
                mesh_msh_path=str(msh_path),
                element_type="C3D10",
                characteristic_length_m=float(characteristic_length_m),
                node_count=len(nodes),
                element_count=len(elements),
                min_jacobian_det=min_jac,
                min_scaled_jacobian=min_sj,
                min_sicn=min_sicn,
                nodes=nodes,
                elements=elements,
                surface_triangles=surface_triangles,
                node_sets=node_sets,
                diagnostics=diagnostics,
                gmsh_version=gmsh_version_str() or "unknown",
            )
        finally:
            gmsh.finalize()


class GmshSolverAdapter(SolverAdapter):
    name = "gmsh_c3d10"
    domain = "mesh"

    def capability(self) -> SolverCapability:
        avail = is_gmsh_available()
        return SolverCapability(
            name=self.name,
            domain=self.domain,
            available=avail,
            version=gmsh_version_str() if avail else None,
            install_hint="pip install gmsh",
            description="Gmsh quadratic C3D10 tetrahedral volume mesher with minSICN/minSJ checks",
        )

    def run(
        self,
        config: Dict[str, Any],
        work_dir: Path,
        *,
        dependency_hashes: Dict[str, str],
        result_hash: str,
        cancel_check: Callable[[], bool],
        progress_cb: Callable[[float, str], None],
        timeout_s: float,
    ) -> SolverResult:
        progress_cb(0.2, "Running Gmsh C3D10 meshing")
        art = mesh_step_c3d10(
            step_path=config["step_path"],
            named_faces=config.get("named_faces"),
            out_dir=work_dir,
            characteristic_length_m=float(config.get("characteristic_length_m", 0.004)),
        )
        progress_cb(0.95, f"Generated {art.element_count} C3D10 elements")
        return SolverResult(
            ok=art.valid,
            domain=self.domain,
            solver_name=self.name,
            solver_version=art.gmsh_version,
            result_hash=result_hash,
            dependency_hashes=dependency_hashes,
            payload=art.to_dict(),
            warnings=art.diagnostics,
            assumptions=["Quadratic 10-node tetrahedral (C3D10) solid discretization from exact B-Rep STEP."],
        )
