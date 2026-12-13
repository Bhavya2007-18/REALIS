"""Dual-Mode Multibody-to-FEM Load-Transfer Verification Tests (Stage 4 Task 10).

Run with: python -m unittest tests/python/test_load_transfer.py -v
"""

from __future__ import annotations

import math
import unittest

from tools.solvers.load_transfer import (
    distribute_cosine_half_bore,
    extract_peak_load_cases,
    verify_nodal_force_equilibrium,
    world_to_local,
)


class TestLoadTransfer(unittest.TestCase):
    def test_half_bore_cosine_distribution_exact_equilibrium_and_zero_unloaded_tension(self):
        # Unstructured ring of 36 nodes around a cylindrical bore of radius 0.014 m
        r = 0.014
        bore_nodes = []
        for i in range(36):
            # Non-uniform angular spacing to test unstructured mesh exactness
            phi = (2.0 * math.pi * i / 36.0) + 0.03 * math.sin(3.0 * i)
            z = -0.006 if i % 2 == 0 else 0.006
            bore_nodes.append((i + 1, (r * math.cos(phi), r * math.sin(phi), z)))

        F_target = [1200.0, -350.0, 25.0]
        nodal = distribute_cosine_half_bore(bore_nodes, F_target)

        # 1. Exact resultant equilibrium R_F < 1e-12
        R_F = verify_nodal_force_equilibrium(nodal, F_target)
        self.assertLess(R_F, 1e-12)

        # 2. Zero force on every node in the unloaded half-bore
        u_load = [1200.0 / math.hypot(1200.0, -350.0), -350.0 / math.hypot(1200.0, -350.0)]
        unloaded_count = 0
        loaded_count = 0
        for nid, pt in bore_nodes:
            dot = (pt[0] / r) * u_load[0] + (pt[1] / r) * u_load[1]
            f = nodal[nid]
            f_mag = math.sqrt(f[0] ** 2 + f[1] ** 2 + f[2] ** 2)
            if dot <= 0.0:
                self.assertEqual(f_mag, 0.0, f"Unloaded half-bore node {nid} received non-zero force")
                unloaded_count += 1
            else:
                self.assertGreater(f_mag, 0.0)
                loaded_count += 1
        self.assertGreater(unloaded_count, 10)
        self.assertGreater(loaded_count, 10)

    def test_rejects_unverified_non_authoritative_solver_source(self):
        fake_py_result = {
            "engine_used": "python_reference_v0.2",
            "frames": [],
        }
        with self.assertRaises(ValueError):
            extract_peak_load_cases(fake_py_result)

    def test_dual_mode_extraction_and_world_to_local_transform(self):
        # 90-degree Z-rotated rod: world +Y force maps to local +X force
        fl = world_to_local([0.0, 500.0, 0.0], [0.0, 0.0, math.pi * 0.5])
        self.assertAlmostEqual(fl[0], 500.0, places=6)
        self.assertAlmostEqual(fl[1], 0.0, places=6)

        # Synthetic authoritative C++ reaction frames
        sim_result = {
            "engine_used": "cpp_realis_core",
            "frames": [
                {
                    "time": 0.0,
                    "states": [
                        {"id": "crank", "rotation": {"x": 0, "y": 0, "z": 0.0}, "linear_velocity": {"x": 0, "y": 0, "z": 0}, "angular_velocity": {"x": 0, "y": 0, "z": 10}},
                        {"id": "conrod", "rotation": {"x": 0, "y": 0, "z": 0.0}, "linear_velocity": {"x": 0.0, "y": 0.0, "z": 0.0}, "angular_velocity": {"x": 0, "y": 0, "z": 0}},
                    ],
                    "reactions": [
                        {"id": "j_crank_rod", "force_N": {"x": -800.0, "y": 100.0, "z": 0.0}, "torque_Nm": {"x": 0.0, "y": 0.0, "z": 0.0}},
                        {"id": "j_rod_piston", "force_N": {"x": -800.0, "y": 100.0, "z": 0.0}, "torque_Nm": {"x": 0.0, "y": 0.0, "z": 0.0}},
                    ],
                },
                {
                    "time": 0.01,
                    "states": [
                        {"id": "crank", "rotation": {"x": 0, "y": 0, "z": 0.1}, "linear_velocity": {"x": 0, "y": 0, "z": 0}, "angular_velocity": {"x": 0, "y": 0, "z": 10}},
                        {"id": "conrod", "rotation": {"x": 0, "y": 0, "z": 0.0}, "linear_velocity": {"x": 0.0, "y": 0.0, "z": 0.0}, "angular_velocity": {"x": 0, "y": 0, "z": 0}},
                    ],
                    "reactions": [
                        {"id": "j_crank_rod", "force_N": {"x": 600.0, "y": 250.0, "z": 0.0}, "torque_Nm": {"x": 0.0, "y": 0.0, "z": 0.0}},
                        {"id": "j_rod_piston", "force_N": {"x": 600.0, "y": 250.0, "z": 0.0}, "torque_Nm": {"x": 0.0, "y": 0.0, "z": 0.0}},
                    ],
                },
                {
                    "time": 0.02,
                    "states": [
                        {"id": "crank", "rotation": {"x": 0, "y": 0, "z": 0.2}, "linear_velocity": {"x": 0, "y": 0, "z": 0}, "angular_velocity": {"x": 0, "y": 0, "z": 10}},
                        {"id": "conrod", "rotation": {"x": 0, "y": 0, "z": 0.0}, "linear_velocity": {"x": 0.0, "y": 0.0, "z": 0.0}, "angular_velocity": {"x": 0, "y": 0, "z": 0}},
                    ],
                    "reactions": [
                        {"id": "j_crank_rod", "force_N": {"x": 100.0, "y": 400.0, "z": 0.0}, "torque_Nm": {"x": 0.0, "y": 0.0, "z": 0.0}},
                        {"id": "j_rod_piston", "force_N": {"x": 100.0, "y": 400.0, "z": 0.0}, "torque_Nm": {"x": 0.0, "y": 0.0, "z": 0.0}},
                    ],
                },
            ],
        }

        pinned = extract_peak_load_cases(sim_result, mode="pinned_bore_quasistatic")
        self.assertGreaterEqual(len(pinned), 2)
        self.assertEqual(pinned[0].constrained_bores, ["small_end_bore"])
        self.assertFalse(pinned[0].stabilization_321_enabled)

        inertia = extract_peak_load_cases(
            sim_result,
            mode="self_equilibrated_inertia_relief",
            body_mass_kg=0.3,
            gravity_world_mps2=(0.0, 0.0, 0.0),
        )
        self.assertEqual(inertia[0].constrained_bores, [])
        self.assertTrue(inertia[0].stabilization_321_enabled)
        self.assertEqual(len(inertia[0].bore_loads), 2)
        # Zero acceleration with equal & opposite bore reactions -> exact equilibrium R_F == 0
        self.assertLess(inertia[0].equilibrium_check_R_F, 1e-12)


if __name__ == "__main__":
    unittest.main()
