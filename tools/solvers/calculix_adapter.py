"""CalculiX (ccx) Linear-Elastic Static Structural FEM Worker (Stage 4 Task 11).

Generates `.inp` decks from Gmsh C3D10 meshes + dual-mode `LoadCase` bearing loads,
executes `ccx` in isolated subprocess workspaces with timeouts, parses `.frd` nodal
displacements/stresses/reactions, and reports honest Static Yield Safety Ratio +
scale-normalized equilibrium residuals (`reaction_residual_F`, `reaction_residual_M`).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
import os
from pathlib import Path
import shutil
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .base import SolverAdapter, SolverCapability, SolverResult
from .gmsh_adapter import MeshArtifact
from .load_transfer import BearingLoad, LoadCase, distribute_cosine_half_bore


@dataclass
class FemStaticResult:
    valid: bool
    max_displacement_m: float = 0.0
    strain_energy_J: float = 0.0
    probe_von_mises_pa: Dict[str, float] = field(default_factory=dict)
    p99_von_mises_pa: float = 0.0
    max_von_mises_pa: float = 0.0
    singularity_ratio: float = 1.0
    static_yield_safety_ratio: float = 0.0
    yield_strength_pa: float = 250e6
    material_model: str = "isotropic_linear_elastic_quasistatic"
    load_case_summary: Dict[str, Any] = field(default_factory=dict)
    reaction_residual_F: float = 0.0
    reaction_residual_M: float = 0.0
    spring_stabilization_residual: Optional[float] = None
    nodal_positions: Dict[int, List[float]] = field(default_factory=dict)
    nodal_displacements: Dict[int, List[float]] = field(default_factory=dict)
    nodal_von_mises: Dict[int, float] = field(default_factory=dict)
    surface_triangles: List[List[int]] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)
    diagnostics: List[str] = field(default_factory=list)
    solver_version: str = "unavailable"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def find_ccx_binary() -> Optional[str]:
    env_p = os.environ.get("REALIS_CCX_PATH")
    if env_p and Path(env_p).is_file():
        return env_p
    for candidate in ("ccx", "ccx.exe", "ccx_static", "ccx_static.exe"):
        found = shutil.which(candidate)
        if found:
            return found
    return None


def ccx_version_str(ccx_bin: Optional[str] = None) -> Optional[str]:
    exe = ccx_bin or find_ccx_binary()
    if not exe:
        return None
    try:
        proc = subprocess.run([exe, "-v"], capture_output=True, text=True, timeout=5)
        out = (proc.stdout or proc.stderr or "").strip().splitlines()
        return out[0] if out else "ccx"
    except Exception:
        return "ccx"


def compute_von_mises(sxx: float, syy: float, szz: float, sxy: float, syz: float, szx: float) -> float:
    """Exact 3D von Mises equivalent stress [Pa] from symmetric Cauchy stress tensor."""
    term = (
        (sxx - syy) ** 2
        + (syy - szz) ** 2
        + (szz - sxx) ** 2
        + 6.0 * (sxy * sxy + syz * syz + szx * szx)
    )
    return math.sqrt(max(0.0, 0.5 * term))


def _percentile(values: Sequence[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = max(0, min(len(s) - 1, int(math.ceil(q * len(s))) - 1))
    return float(s[idx])


def _select_321_nodes(nodes: Dict[int, List[float]]) -> List[int]:
    """Select 3 nodes non-collinear in XY for nonsingular 3-2-1 stabilization."""
    items = sorted(nodes.items(), key=lambda kv: (kv[1][0], kv[1][1], kv[1][2]))
    if len(items) < 3:
        raise ValueError("Mesh requires at least 3 nodes for 3-2-1 stabilization.")
    n1, p1 = items[0]
    # Pick n2 with largest |dx| so constraining n2:(uy, uz) locks Z and Y rotations
    n2, p2 = max(items[1:], key=lambda kv: (abs(kv[1][0] - p1[0]), abs(kv[1][1] - p1[1])))
    if abs(p2[0] - p1[0]) < 1e-12:
        raise ValueError("Mesh nodes are degenerate along X; cannot form nonsingular 3-2-1 constraints.")
    v12x = p2[0] - p1[0]
    v12y = p2[1] - p1[1]

    # Pick n3 maximizing XY-projected triangle area so constraining n3:(uz) locks X rotation
    def xy_area(item: Tuple[int, List[float]]) -> float:
        p = item[1]
        return abs(v12x * (p[1] - p1[1]) - v12y * (p[0] - p1[0]))

    n3, _ = max(items, key=xy_area)
    if xy_area((n3, nodes[n3])) < 1e-12:
        raise ValueError("Mesh nodes are collinear in XY; cannot form nonsingular 3-2-1 constraints.")
    return [n1, n2, n3]


def build_calculix_inp(
    mesh: MeshArtifact,
    load_case: LoadCase,
    material: Dict[str, float],
    out_inp_path: Path,
) -> Tuple[Path, Dict[int, List[float]]]:
    """Generate CalculiX `.inp` deck from C3D10 mesh + LoadCase and return applied nodal forces."""
    E = float(material.get("youngs_modulus_pa", material.get("youngsModulusPa", 205e9)))
    nu = float(material.get("poissons_ratio", material.get("poissonsRatio", 0.29)))
    rho = float(material.get("density", 7850.0))

    lines: List[str] = ["** REALIS Stage 4 CalculiX C3D10 Linear-Elastic Static Deck"]
    lines.append("*NODE, NSET=NALL")
    for nid in sorted(mesh.nodes.keys()):
        x, y, z = mesh.nodes[nid]
        lines.append(f"{nid}, {x:.10g}, {y:.10g}, {z:.10g}")

    lines.append("*ELEMENT, TYPE=C3D10, ELSET=EALL")
    for eid, conn in enumerate(mesh.elements, start=1):
        lines.append(f"{eid}, " + ", ".join(str(n) for n in conn))

    lines.append("*MATERIAL, NAME=MAT1")
    lines.append("*ELASTIC")
    lines.append(f"{E:.10g}, {nu:.10g}")
    lines.append("*DENSITY")
    lines.append(f"{rho:.10g}")
    lines.append("*SOLID SECTION, ELSET=EALL, MATERIAL=MAT1")

    lines.append("*STEP")
    lines.append("*STATIC")

    # Boundary conditions
    lines.append("*BOUNDARY")
    if load_case.stabilization_321_enabled:
        n1, n2, n3 = _select_321_nodes(mesh.nodes)
        lines.append(f"{n1}, 1, 3, 0.0")
        lines.append(f"{n2}, 2, 3, 0.0")
        lines.append(f"{n3}, 3, 3, 0.0")
    else:
        constrained_ids: List[int] = []
        for surf in load_case.constrained_bores:
            constrained_ids.extend(mesh.node_sets.get(surf, []))
        if not constrained_ids:
            raise ValueError(
                f"Constrained bore node sets {load_case.constrained_bores} were not found in mesh.node_sets "
                f"(available: {sorted(mesh.node_sets.keys())})."
            )
        for nid in sorted(set(constrained_ids)):
            lines.append(f"{nid}, 1, 3, 0.0")

    # Concentrated nodal bearing loads via cosine half-bore distribution
    applied_forces: Dict[int, List[float]] = {}
    for bl in load_case.bore_loads:
        surf_nids = mesh.node_sets.get(bl.surface_name, [])
        if not surf_nids:
            continue
        bore_nodes = [(nid, mesh.nodes[nid]) for nid in surf_nids if nid in mesh.nodes]
        nodal_f = distribute_cosine_half_bore(
            bore_nodes,
            bl.force_local_N,
            bore_center_local_m=bl.bore_center_local_m,
            bore_axis_local=bl.bore_axis_local,
        )
        for nid, vec in nodal_f.items():
            prev = applied_forces.get(nid, [0.0, 0.0, 0.0])
            applied_forces[nid] = [prev[0] + vec[0], prev[1] + vec[1], prev[2] + vec[2]]

    if applied_forces:
        lines.append("*CLOAD")
        for nid in sorted(applied_forces.keys()):
            fx, fy, fz = applied_forces[nid]
            if abs(fx) > 1e-15:
                lines.append(f"{nid}, 1, {fx:.10g}")
            if abs(fy) > 1e-15:
                lines.append(f"{nid}, 2, {fy:.10g}")
            if abs(fz) > 1e-15:
                lines.append(f"{nid}, 3, {fz:.10g}")

    # Optional D'Alembert body acceleration in inertia-relief mode
    ax, ay, az = load_case.inertial_body_accel_mps2
    a_mag = math.sqrt(ax * ax + ay * ay + az * az)
    if load_case.stabilization_321_enabled and a_mag > 1e-9:
        lines.append("*DLOAD")
        lines.append(f"EALL, GRAV, {a_mag:.10g}, {ax / a_mag:.10g}, {ay / a_mag:.10g}, {az / a_mag:.10g}")

    lines.append("*NODE FILE")
    lines.append("U, RF")
    lines.append("*EL FILE")
    lines.append("S")
    lines.append("*END STEP")

    out_inp_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_inp_path, applied_forces


def parse_calculix_frd(frd_path: Path) -> Tuple[Dict[int, List[float]], Dict[int, float], Dict[int, List[float]]]:
    """Parse CalculiX ASCII `.frd` file for nodal displacements, von Mises stress, and reactions."""
    displacements: Dict[int, List[float]] = {}
    von_mises: Dict[int, float] = {}
    reactions: Dict[int, List[float]] = {}

    if not frd_path.is_file():
        return displacements, von_mises, reactions

    section = None
    with frd_path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith(" -4"):
                if "DISP" in line:
                    section = "DISP"
                elif "STRESS" in line:
                    section = "STRESS"
                elif "FORC" in line:
                    section = "FORC"
                else:
                    section = None
                continue
            if line.startswith(" -3"):
                section = None
                continue
            if section is None or not line.startswith(" -1"):
                continue

            try:
                nid = int(line[3:13].strip())
            except ValueError:
                continue

            if section == "DISP" and len(line) >= 49:
                ux = float(line[13:25])
                uy = float(line[25:37])
                uz = float(line[37:49])
                displacements[nid] = [ux, uy, uz]
            elif section == "FORC" and len(line) >= 49:
                fx = float(line[13:25])
                fy = float(line[25:37])
                fz = float(line[37:49])
                reactions[nid] = [fx, fy, fz]
            elif section == "STRESS" and len(line) >= 85:
                sxx = float(line[13:25])
                syy = float(line[25:37])
                szz = float(line[37:49])
                sxy = float(line[49:61])
                syz = float(line[61:73])
                szx = float(line[73:85])
                von_mises[nid] = compute_von_mises(sxx, syy, szz, sxy, syz, szx)

    return displacements, von_mises, reactions


def _coerce_mesh_artifact(mesh: MeshArtifact | Dict[str, Any]) -> MeshArtifact:
    if isinstance(mesh, MeshArtifact):
        return mesh
    raw = dict(mesh)
    raw["nodes"] = {int(k): [float(x) for x in v] for k, v in (raw.get("nodes") or {}).items()}
    raw["node_sets"] = {str(k): [int(n) for n in v] for k, v in (raw.get("node_sets") or {}).items()}
    return MeshArtifact(**raw)


def _coerce_load_case(load_case: LoadCase | Dict[str, Any]) -> LoadCase:
    if isinstance(load_case, LoadCase):
        return load_case
    raw = dict(load_case)
    raw["bore_loads"] = [
        bl if isinstance(bl, BearingLoad) else BearingLoad(**bl)
        for bl in (raw.get("bore_loads") or [])
    ]
    return LoadCase(**raw)


def run_calculix_static(
    mesh: MeshArtifact | Dict[str, Any],
    load_case: LoadCase | Dict[str, Any],
    material: Dict[str, float],
    work_dir: str | Path,
    timeout_s: float = 120.0,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> FemStaticResult:
    """Execute CalculiX `ccx` in isolated `work_dir` and return full V&V structural result."""
    mesh = _coerce_mesh_artifact(mesh)
    load_case = _coerce_load_case(load_case)
    ccx_bin = find_ccx_binary()
    if not ccx_bin:
        return FemStaticResult(
            valid=False,
            diagnostics=["CalculiX binary `ccx` not found on PATH or REALIS_CCX_PATH."],
        )

    if not mesh.valid or not mesh.nodes or not mesh.elements:
        return FemStaticResult(
            valid=False,
            diagnostics=["Cannot run CalculiX on an invalid or empty mesh artifact."],
        )

    wdir = Path(work_dir)
    wdir.mkdir(parents=True, exist_ok=True)
    job_stem = "realis_fem"
    inp_path = wdir / f"{job_stem}.inp"
    _, applied_forces = build_calculix_inp(mesh, load_case, material, inp_path)

    proc = subprocess.Popen(
        [ccx_bin, "-i", job_stem],
        cwd=str(wdir),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.monotonic() + float(timeout_s)
    while proc.poll() is None:
        if cancel_check and cancel_check():
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
            return FemStaticResult(
                valid=False,
                diagnostics=["CalculiX job cancelled."],
                solver_version=ccx_version_str(ccx_bin) or "ccx",
            )
        if time.monotonic() > deadline:
            proc.kill()
            return FemStaticResult(
                valid=False,
                diagnostics=[f"CalculiX timed out after {timeout_s:.1f}s."],
                solver_version=ccx_version_str(ccx_bin) or "ccx",
            )
        time.sleep(0.05)

    stdout_txt, stderr_txt = proc.communicate()
    frd_path = wdir / f"{job_stem}.frd"
    if proc.returncode != 0 or not frd_path.is_file():
        return FemStaticResult(
            valid=False,
            diagnostics=[
                f"CalculiX exited with code {proc.returncode}.",
                (stderr_txt or stdout_txt or "")[-600:],
            ],
            solver_version=ccx_version_str(ccx_bin) or "ccx",
        )

    disps, vm_map, reactions = parse_calculix_frd(frd_path)
    if not disps or not vm_map:
        return FemStaticResult(
            valid=False,
            diagnostics=["CalculiX finished but `.frd` contained no displacement or stress records."],
            solver_version=ccx_version_str(ccx_bin) or "ccx",
        )

    max_disp = max(math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2) for u in disps.values())

    # Strain energy U = 0.5 * sum(F_ext . u)
    strain_energy = 0.5 * sum(
        applied_forces[nid][0] * disps[nid][0]
        + applied_forces[nid][1] * disps[nid][1]
        + applied_forces[nid][2] * disps[nid][2]
        for nid in applied_forces
        if nid in disps
    )

    vm_vals = list(vm_map.values())
    max_vm = max(vm_vals)
    p99_vm = _percentile(vm_vals, 0.99)
    singularity_ratio = max_vm / max(p99_vm, 1e-6)

    probe_vm: Dict[str, float] = {}
    for name, nids in mesh.node_sets.items():
        vals = [vm_map[nid] for nid in nids if nid in vm_map]
        if vals:
            probe_vm[name] = sum(vals) / len(vals)

    # Global force & moment equilibrium residuals: sum(F_applied + RF) == 0
    f_app = [0.0, 0.0, 0.0]
    m_app = [0.0, 0.0, 0.0]
    for nid, fv in applied_forces.items():
        p = mesh.nodes.get(nid, [0.0, 0.0, 0.0])
        for i in range(3):
            f_app[i] += fv[i]
        m_app[0] += p[1] * fv[2] - p[2] * fv[1]
        m_app[1] += p[2] * fv[0] - p[0] * fv[2]
        m_app[2] += p[0] * fv[1] - p[1] * fv[0]

    f_rx = [0.0, 0.0, 0.0]
    m_rx = [0.0, 0.0, 0.0]
    for nid, rv in reactions.items():
        p = mesh.nodes.get(nid, [0.0, 0.0, 0.0])
        for i in range(3):
            f_rx[i] += rv[i]
        m_rx[0] += p[1] * rv[2] - p[2] * rv[1]
        m_rx[1] += p[2] * rv[0] - p[0] * rv[2]
        m_rx[2] += p[0] * rv[1] - p[1] * rv[0]

    f_ref = max(math.sqrt(sum(v * v for v in f_app)), 1e-6)
    m_ref = max(math.sqrt(sum(v * v for v in m_app)), f_ref * 0.05, 1e-6)
    res_f = math.sqrt(sum((f_app[i] + f_rx[i]) ** 2 for i in range(3))) / f_ref
    res_m = math.sqrt(sum((m_app[i] + m_rx[i]) ** 2 for i in range(3))) / m_ref

    spring_res = (math.sqrt(sum(v * v for v in f_rx)) / f_ref) if load_case.stabilization_321_enabled else None

    yield_pa = float(material.get("yield_strength_pa", material.get("yieldStrengthPa", 250e6)))
    ref_stress = p99_vm if p99_vm > 1e-6 else max(max_vm, 1e-6)
    static_yield_ratio = yield_pa / ref_stress

    return FemStaticResult(
        valid=True,
        max_displacement_m=max_disp,
        strain_energy_J=strain_energy,
        probe_von_mises_pa=probe_vm,
        p99_von_mises_pa=p99_vm,
        max_von_mises_pa=max_vm,
        singularity_ratio=singularity_ratio,
        static_yield_safety_ratio=static_yield_ratio,
        yield_strength_pa=yield_pa,
        load_case_summary={
            "case_id": load_case.case_id,
            "mode": load_case.mode,
            "crank_angle_rad": load_case.crank_angle_rad,
            "sim_time_s": load_case.sim_time_s,
        },
        reaction_residual_F=res_f,
        reaction_residual_M=res_m,
        spring_stabilization_residual=spring_res,
        nodal_positions=mesh.nodes,
        nodal_displacements=disps,
        nodal_von_mises=vm_map,
        surface_triangles=mesh.surface_triangles,
        assumptions=list(load_case.assumptions),
        limitations=[
            "Static Yield Safety Ratio (sigma_yield / sigma_p99) applies strictly to isotropic ductile quasi-static loading.",
            "Does not certify fatigue life, buckling, creep, thermal shock, or manufacturing defects.",
        ],
        solver_version=ccx_version_str(ccx_bin) or "ccx",
    )


class CalculiXSolverAdapter(SolverAdapter):
    name = "calculix_ccx"
    domain = "fem"

    def capability(self) -> SolverCapability:
        exe = find_ccx_binary()
        return SolverCapability(
            name=self.name,
            domain=self.domain,
            available=exe is not None,
            version=ccx_version_str(exe) if exe else None,
            binary_path=exe,
            install_hint="Install CalculiX (`ccx.exe`) on PATH or set REALIS_CCX_PATH.",
            description="CalculiX 3D C3D10 linear-elastic static structural FEM solver",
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
        progress_cb(0.15, "Building CalculiX C3D10 deck")
        mesh = config["mesh"]
        load_case = config["load_case"]
        material = config["material"]
        res = run_calculix_static(
            mesh, load_case, material, work_dir, timeout_s=timeout_s, cancel_check=cancel_check
        )
        progress_cb(0.95, "Parsed CalculiX .frd displacements and stresses")
        return SolverResult(
            ok=res.valid,
            domain=self.domain,
            solver_name=self.name,
            solver_version=res.solver_version,
            result_hash=result_hash,
            dependency_hashes=dependency_hashes,
            payload=res.to_dict(),
            warnings=res.diagnostics,
            assumptions=res.assumptions,
            limitations=res.limitations,
        )
