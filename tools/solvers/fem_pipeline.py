"""Async End-to-End Connecting-Rod FEM Vertical-Slice Solver Adapter.

Orchestrates: build123d CAD -> authoritative native C++ crank-slider simulation ->
dual-mode reaction load transfer -> Gmsh C3D10 meshing -> CalculiX static FEM
(and optional 3-mesh multi-QoI GCI convergence) inside an isolated JobManager worker.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List

from tools.cad import build_connecting_rod, is_cad_kernel_available
from tools.cpp_bridge import is_cpp_available, simulate_cpp
from tools.solvers.base import SolverAdapter, SolverCapability, SolverResult
from tools.solvers.calculix_adapter import find_ccx_binary, run_calculix_static
from tools.solvers.gmsh_adapter import is_gmsh_available, mesh_step_c3d10
from tools.solvers.load_transfer import extract_peak_load_cases
from tools.vv.mesh_convergence import run_mesh_convergence


class ConnectingRodFemPipelineAdapter(SolverAdapter):
    name = "conrod_fem_pipeline"
    domain = "fem"

    def capability(self) -> SolverCapability:
        missing: List[str] = []
        if not is_cpp_available():
            missing.append("native realis_sim library (cmake -S engine -B build && cmake --build build)")
        if not is_cad_kernel_available():
            missing.append("build123d (pip install build123d)")
        if not is_gmsh_available():
            missing.append("gmsh (pip install gmsh)")
        if not find_ccx_binary():
            missing.append("CalculiX ccx on PATH or REALIS_CCX_PATH")

        return SolverCapability(
            name=self.name,
            domain=self.domain,
            available=(len(missing) == 0),
            version="v1.0-vertical-slice",
            install_hint=("Missing: " + "; ".join(missing)) if missing else "",
            description="End-to-end crank-slider CAD -> C++ MBD -> Load Transfer -> Gmsh C3D10 -> CalculiX FEM",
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
        r = float(config.get("crank_radius_m", 0.05))
        l = float(config.get("rod_length_m", 0.15))
        rod_w = float(config.get("rod_width_m", 0.022))
        rod_t = float(config.get("rod_thickness_m", 0.012))
        omega = float(config.get("crank_speed_rad_s", 10.0))
        max_torque = float(config.get("max_torque_Nm", 50.0))
        load_mode = str(config.get("load_transfer_mode", "pinned_bore_quasistatic"))
        h_mesh = float(config.get("characteristic_length_m", 0.006))
        run_conv = bool(config.get("run_convergence", False))
        material = dict(config.get("material") or {
            "density": 7850.0,
            "youngs_modulus_pa": 205e9,
            "poissons_ratio": 0.29,
            "yield_strength_pa": 310e6,
        })
        rho = float(material.get("density", 7850.0))

        # 1. Parametric CAD connecting rod
        progress_cb(0.10, "Generating parametric connecting-rod B-Rep (build123d)")
        cad = build_connecting_rod(
            length_m=l,
            width_m=rod_w,
            thickness_m=rod_t,
            out_dir=work_dir / "cad",
        )
        if not cad.valid:
            return SolverResult(
                ok=False, domain=self.domain, solver_name=self.name, solver_version="v1.0",
                result_hash=result_hash, dependency_hashes=dependency_hashes,
                warnings=cad.diagnostics,
            )
        if cancel_check():
            raise RuntimeError("Cancelled after CAD generation")

        # 2. Authoritative native C++ crank-slider simulation
        progress_cb(0.28, "Running authoritative C++17 crank-slider multibody dynamics")
        rod_mass = max(0.05, rho * cad.volume_m3)
        crank_mass = max(0.05, rho * r * 0.016 * 0.016)
        piston_mass = max(0.05, 2700.0 * 0.03 ** 3)

        objects = [
            {
                "id": "ground",
                "geometry": {"type": "box", "position": {"x": 0, "y": 0, "z": 0}, "rotation": {"x": 0, "y": 0, "z": 0}, "dimensions": {"x": 0.5, "y": 0.04, "z": 0.1}},
                "physics": {"mass": 0.0, "is_static": True},
            },
            {
                "id": "crank",
                "geometry": {"type": "box", "position": {"x": 0.5 * r, "y": 0, "z": 0}, "rotation": {"x": 0, "y": 0, "z": 0}, "dimensions": {"x": r, "y": 0.016, "z": 0.016}},
                "physics": {"mass": crank_mass, "is_static": False},
            },
            {
                "id": "conrod",
                "geometry": {"type": "box", "position": {"x": r + 0.5 * l, "y": 0, "z": 0}, "rotation": {"x": 0, "y": 0, "z": 0}, "dimensions": {"x": l, "y": rod_w, "z": rod_t}},
                "physics": {"mass": rod_mass, "is_static": False},
            },
            {
                "id": "piston",
                "geometry": {"type": "box", "position": {"x": r + l, "y": 0, "z": 0}, "rotation": {"x": 0, "y": 0, "z": 0}, "dimensions": {"x": 0.03, "y": 0.03, "z": 0.03}},
                "physics": {"mass": piston_mass, "is_static": False},
            },
        ]
        constraints = [
            {
                "id": "j_crank_ground", "type": "revolute", "target_a": "crank", "target_b": "ground",
                "pivot_a": {"x": -0.5 * r, "y": 0, "z": 0}, "pivot_b": {"x": 0, "y": 0, "z": 0},
                "axis": {"x": 0, "y": 0, "z": 1}, "motor_enabled": True,
                "target_angular_velocity_rad_s": omega, "max_torque_Nm": max_torque,
            },
            {
                "id": "j_crank_rod", "type": "revolute", "target_a": "conrod", "target_b": "crank",
                "pivot_a": {"x": -0.5 * l, "y": 0, "z": 0}, "pivot_b": {"x": 0.5 * r, "y": 0, "z": 0},
                "axis": {"x": 0, "y": 0, "z": 1},
            },
            {
                "id": "j_rod_piston", "type": "revolute", "target_a": "piston", "target_b": "conrod",
                "pivot_a": {"x": 0, "y": 0, "z": 0}, "pivot_b": {"x": 0.5 * l, "y": 0, "z": 0},
                "axis": {"x": 0, "y": 0, "z": 1},
            },
            {
                "id": "j_piston_ground", "type": "prismatic", "target_a": "piston", "target_b": "ground",
                "pivot_a": {"x": 0, "y": 0, "z": 0}, "pivot_b": {"x": 0, "y": 0, "z": 0},
                "axis": {"x": 1, "y": 0, "z": 0},
            },
        ]

        sim_res = simulate_cpp(
            objects,
            constraints,
            time_step=0.001,
            duration=float(config.get("duration_s", 0.7)),
            gravity=(0.0, -9.81, 0.0),
            sub_steps=1,
            constraint_iterations=60,
            enable_collision=False,
            capture_reactions=True,
        )
        if cancel_check():
            raise RuntimeError("Cancelled after multibody simulation")

        # 3. Extract peak bearing load cases
        progress_cb(0.45, f"Extracting peak load cases ({load_mode})")
        load_cases = extract_peak_load_cases(
            sim_res,
            body_id="conrod",
            joint_map={
                "j_crank_rod": {"surface": "big_end_bore", "sign": 1.0, "center_local_m": [-0.5 * l, 0.0, 0.0]},
                "j_rod_piston": {"surface": "small_end_bore", "sign": -1.0, "center_local_m": [0.5 * l, 0.0, 0.0]},
            },
            mode=load_mode,
            body_mass_kg=rod_mass,
        )
        peak_case = load_cases[0]

        # 4. Mesh with Gmsh C3D10
        progress_cb(0.60, f"Meshing connecting rod with Gmsh C3D10 (h={h_mesh * 1000:.1f} mm)")
        mesh = mesh_step_c3d10(
            cad.step_path,
            cad.named_faces,
            out_dir=work_dir / "mesh",
            characteristic_length_m=h_mesh,
        )
        if not mesh.valid:
            return SolverResult(
                ok=False, domain=self.domain, solver_name=self.name, solver_version="v1.0",
                result_hash=result_hash, dependency_hashes=dependency_hashes,
                warnings=mesh.diagnostics,
            )
        if cancel_check():
            raise RuntimeError("Cancelled after meshing")

        # 5. Solve static FEM with CalculiX
        progress_cb(0.78, "Solving C3D10 static FEM in CalculiX (ccx)")
        fem = run_calculix_static(
            mesh,
            peak_case,
            material,
            work_dir=work_dir / "ccx",
            timeout_s=timeout_s,
            cancel_check=cancel_check,
        )
        if not fem.valid:
            return SolverResult(
                ok=False, domain=self.domain, solver_name=self.name, solver_version=fem.solver_version,
                result_hash=result_hash, dependency_hashes=dependency_hashes,
                warnings=fem.diagnostics,
            )

        conv_report = None
        if run_conv and not cancel_check():
            progress_cb(0.88, "Running 3-level multi-QoI mesh convergence (GCI)")
            conv = run_mesh_convergence(
                cad.step_path,
                cad.named_faces,
                peak_case,
                material,
                out_dir=work_dir / "convergence",
                h0=h_mesh * 1.4,
                refinement_ratio=1.4,
                timeout_s=timeout_s,
                cancel_check=cancel_check,
            )
            conv_report = conv.to_dict()

        progress_cb(0.98, "Assembling FEM & provenance bundle")
        return SolverResult(
            ok=True,
            domain=self.domain,
            solver_name=self.name,
            solver_version=fem.solver_version,
            result_hash=result_hash,
            dependency_hashes=dependency_hashes,
            payload={
                "cad": {
                    "cad_id": cad.cad_id,
                    "volume_m3": cad.volume_m3,
                    "named_faces": cad.named_faces,
                    "step_path": cad.step_path,
                    "geometry_hash": cad.geometry_hash,
                    "topology_hash": cad.topology_hash,
                },
                "mesh": {
                    "element_type": mesh.element_type,
                    "node_count": mesh.node_count,
                    "element_count": mesh.element_count,
                    "min_jacobian_det": mesh.min_jacobian_det,
                    "min_scaled_jacobian": mesh.min_scaled_jacobian,
                    "min_sicn": mesh.min_sicn,
                },
                "load_case": peak_case.to_dict(),
                "fem": fem.to_dict(),
                "convergence": conv_report,
            },
            warnings=fem.diagnostics,
            assumptions=fem.assumptions,
            limitations=fem.limitations,
        )
