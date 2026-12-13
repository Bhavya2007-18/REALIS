"""CalculiX FEM & Multi-QoI Mesh Convergence Verification Tests (Stage 4 Task 11).

Run with: python -m unittest tests/python/test_gmsh_calculix_fem.py -v
"""

from __future__ import annotations

import math
from pathlib import Path
import tempfile
import unittest

from tools.cad import build_connecting_rod, is_cad_kernel_available
from tools.solvers.calculix_adapter import (
    compute_von_mises,
    find_ccx_binary,
    run_calculix_static,
)
from tools.solvers.gmsh_adapter import is_gmsh_available, mesh_step_c3d10
from tools.solvers.load_transfer import BearingLoad, LoadCase
from tools.vv.mesh_convergence import (
    compute_gci_triplet,
    evaluate_convergence_from_results,
    run_mesh_convergence,
)


class TestCalculixAndMeshConvergence(unittest.TestCase):
    def test_von_mises_and_gci_math_with_singularity_detection(self):
        # Uniaxial tension sigma_xx = 100 MPa -> sigma_vM == 100 MPa
        self.assertAlmostEqual(compute_von_mises(100e6, 0, 0, 0, 0, 0), 100e6, places=3)
        # Pure shear tau_xy = 50 MPa -> sigma_vM == sqrt(3) * 50 MPa
        self.assertAlmostEqual(
            compute_von_mises(0, 0, 0, 50e6, 0, 0), math.sqrt(3.0) * 50e6, places=2
        )

        # Synthetic 2nd-order converging QoI: f(h) = 1.0 + 0.1 * h^2
        r = 1.4
        h = [0.008, 0.008 / r, 0.008 / (r * r)]
        q = [1.0 + 1000.0 * (hi ** 2) for hi in h]
        metric = compute_gci_triplet("disp", "m", q[0], q[1], q[2], r=r)
        self.assertAlmostEqual(metric.observed_order_p, 2.0, delta=0.05)
        self.assertAlmostEqual(metric.richardson_extrapolated, 1.0, delta=1e-4)
        self.assertTrue(metric.converged)

        # Singularity detection: raw peak diverges while displacement & probe converge
        synth_results = [
            {
                "max_displacement_m": q[0],
                "strain_energy_J": 2.0 + 500.0 * h[0] ** 2,
                "probe_von_mises_pa": {"shank_fillet_probe": 80e6 + 1e9 * h[0] ** 2},
                "p99_von_mises_pa": 85e6,
                "max_von_mises_pa": 110e6,
            },
            {
                "max_displacement_m": q[1],
                "strain_energy_J": 2.0 + 500.0 * h[1] ** 2,
                "probe_von_mises_pa": {"shank_fillet_probe": 80e6 + 1e9 * h[1] ** 2},
                "p99_von_mises_pa": 85e6,
                "max_von_mises_pa": 170e6,
            },
            {
                "max_displacement_m": q[2],
                "strain_energy_J": 2.0 + 500.0 * h[2] ** 2,
                "probe_von_mises_pa": {"shank_fillet_probe": 80e6 + 1e9 * h[2] ** 2},
                "p99_von_mises_pa": 85e6,
                "max_von_mises_pa": 290e6,
            },
        ]
        report = evaluate_convergence_from_results(synth_results, h, [500, 1400, 3800])
        self.assertTrue(report.singularity_warning)
        self.assertTrue(all(m.converged for m in report.metrics))

    def test_connecting_rod_end_to_end_calculix_when_binaries_available(self):
        if not (is_cad_kernel_available() and is_gmsh_available() and find_ccx_binary()):
            self.skipTest("Requires build123d, gmsh, and CalculiX `ccx` binary on PATH")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rod = build_connecting_rod(out_dir=out)
            self.assertTrue(rod.valid, rod.diagnostics)

            mesh = mesh_step_c3d10(rod.step_path, rod.named_faces, out_dir=out, characteristic_length_m=0.006)
            self.assertTrue(mesh.valid, mesh.diagnostics)

            lc = LoadCase(
                case_id="conrod_test_tension",
                mode="pinned_bore_quasistatic",
                crank_angle_rad=0.0,
                sim_time_s=0.1,
                bore_loads=[
                    BearingLoad(
                        surface_name="big_end_bore",
                        force_local_N=[-1000.0, 150.0, 0.0],
                        torque_local_Nm=[0.0, 0.0, 0.0],
                        bore_center_local_m=[-0.075, 0.0, 0.0],
                    )
                ],
                constrained_bores=["small_end_bore"],
            )
            mat = {"youngs_modulus_pa": 205e9, "poissons_ratio": 0.29, "density": 7850.0, "yield_strength_pa": 310e6}
            fem = run_calculix_static(mesh, lc, mat, work_dir=out / "ccx")
            self.assertTrue(fem.valid, fem.diagnostics)
            self.assertGreater(fem.max_displacement_m, 0.0)
            self.assertGreater(fem.strain_energy_J, 0.0)
            self.assertGreater(fem.static_yield_safety_ratio, 0.0)
            self.assertLess(fem.reaction_residual_F, 1e-2)
            self.assertLess(fem.reaction_residual_M, 1e-2)

            conv = run_mesh_convergence(
                rod.step_path, rod.named_faces, lc, mat, out_dir=out / "conv", h0=0.008, refinement_ratio=1.4
            )
            self.assertEqual(len(conv.metrics), 3)


if __name__ == "__main__":
    unittest.main()
