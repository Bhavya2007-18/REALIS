"""ASME V&V 10 Timestep Convergence, Experimental Validation & Report Tests (Stage 5 Task 12).

Run with: python -m unittest tests/python/test_vv_reports_and_validation.py -v
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest

from tools.physics import simulate as py_simulate
from tools.vv import (
    ValidatedEnvelope,
    check_validation_envelope,
    compare_against_experiment,
    export_engineering_report,
    run_timestep_convergence,
)

ROOT = Path(__file__).resolve().parents[2]
PUBLISHED_BENCHMARK = (
    ROOT / "data" / "validation" / "published" / "crank_slider_published_benchmark.json"
)


class TestVVReportsAndValidation(unittest.TestCase):
    def test_free_fall_timestep_convergence_shrinks_monotonically(self):
        req = {
            "duration": 0.5,
            "sub_steps": 1,
            "gravity": {"x": 0.0, "y": -9.81, "z": 0.0},
            "objects": [
                {
                    "id": "ball",
                    "geometry": {
                        "id": "ball",
                        "type": "sphere",
                        "position": {"x": 0.0, "y": 10.0, "z": 0.0},
                        "rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                        "dimensions": {"x": 0.5, "y": 0.5, "z": 0.5},
                    },
                    "physics": {
                        "mass": 1.0,
                        "restitution": 0.5,
                        "friction": 0.3,
                        "is_static": False,
                        "initial_velocity": {"x": 0.0, "y": 0.0, "z": 0.0},
                        "initial_angular_velocity": {"x": 0.0, "y": 0.0, "z": 0.0},
                    },
                }
            ],
            "constraints": [],
        }
        report = run_timestep_convergence(
            req, dts=(0.02, 0.01, 0.005), target_body_id="ball", qoi_axis="y", sim_fn=py_simulate
        )
        self.assertEqual(len(report.runs), 3)
        self.assertTrue(report.error_shrinking_monotonically)
        self.assertTrue(report.converged)
        self.assertIsNotNone(report.observed_order_p)
        self.assertGreater(report.observed_order_p, 0.8)

    def test_experimental_comparison_enforces_calibration_separation_and_computes_u_val(self):
        with PUBLISHED_BENCHMARK.open("r", encoding="utf-8") as fh:
            dataset = json.load(fh)

        sim_series = {
            "piston_displacement_m": [0.2000, 0.1819, 0.1416, 0.1001, 0.1416, 0.2000],
            "motor_torque_Nm": [0.43, 0.84, 0.32, -0.35, -0.81, 0.41],
        }
        report = compare_against_experiment(
            sim_series,
            dataset,
            u_num_by_channel={"piston_displacement_m": 0.0002, "motor_torque_Nm": 0.05},
            u_input_by_channel={"piston_displacement_m": 0.0001, "motor_torque_Nm": 0.05},
        )
        self.assertTrue(report.calibration_runs_separated)
        self.assertTrue(report.overall_passed)
        self.assertEqual(len(report.channels), 2)
        for ch in report.channels:
            self.assertGreater(ch.u_D, 0.0)
            self.assertGreater(ch.u_val, ch.u_D)
            self.assertGreater(ch.u_repeat_type_a, 0.0)

        # Reject overlapping calibration & validation run IDs
        bad_overlap = copy.deepcopy(dataset)
        bad_overlap["validation_run_ids"].append("cal_01")
        with self.assertRaises(ValueError):
            compare_against_experiment(sim_series, bad_overlap)

        # Reject dataset marked as calibration rather than independent_validation
        bad_role = copy.deepcopy(dataset)
        bad_role["dataset_role"] = "calibration"
        with self.assertRaises(ValueError):
            compare_against_experiment(sim_series, bad_role)

    def test_validation_envelope_strict_hash_and_operating_bounds(self):
        reg = [
            ValidatedEnvelope(
                envelope_id="rig_conrod_v1",
                description="Benchtop crank-slider 150 mm steel rod",
                required_hashes={
                    "geometry_hash": "geom_abc",
                    "material_mass_hash": "mass_abc",
                    "material_structural_hash": "struct_abc",
                    "solver_hash": "solver_abc",
                },
                rpm_range=(60.0, 300.0),
                max_torque_Nm_range=(10.0, 80.0),
                evidence_dataset_id="rig_run_set_01",
            )
        ]

        exact = check_validation_envelope(
            {
                "geometry_hash": "geom_abc",
                "material_mass_hash": "mass_abc",
                "material_structural_hash": "struct_abc",
                "solver_hash": "solver_abc",
            },
            {"rpm": 120.0, "max_torque_Nm": 50.0},
            reg,
        )
        self.assertTrue(exact["validated"])
        self.assertEqual(exact["status"], "validated_within_envelope")

        # Modified user geometry -> MUST be marked unvalidated
        modified = check_validation_envelope(
            {
                "geometry_hash": "geom_MODIFIED",
                "material_mass_hash": "mass_abc",
                "material_structural_hash": "struct_abc",
                "solver_hash": "solver_abc",
            },
            {"rpm": 120.0, "max_torque_Nm": 50.0},
            reg,
        )
        self.assertFalse(modified["validated"])
        self.assertEqual(modified["status"], "unvalidated")
        self.assertTrue(len(modified["deviations"]) >= 1)

        # Speed outside envelope -> MUST be marked unvalidated
        overspeed = check_validation_envelope(
            {
                "geometry_hash": "geom_abc",
                "material_mass_hash": "mass_abc",
                "material_structural_hash": "struct_abc",
                "solver_hash": "solver_abc",
            },
            {"rpm": 1200.0, "max_torque_Nm": 50.0},
            reg,
        )
        self.assertFalse(overspeed["validated"])

    def test_report_exporter_includes_hashes_versions_assumptions_and_non_certification_notice(self):
        out = export_engineering_report({
            "project_name": "Crank-Slider v1",
            "project_revision": 4,
            "dependency_hashes": {
                "geometry_hash": "a" * 64,
                "material_structural_hash": "b" * 64,
            },
            "solvers": {"multibody": "cpp_realis_core ABI v2", "fem": "CalculiX ccx"},
            "load_transfer": {"mode": "pinned_bore_quasistatic"},
            "fem_summary": {
                "max_displacement_m": 1.2e-4,
                "strain_energy_J": 0.08,
                "p99_von_mises_pa": 95e6,
                "static_yield_safety_ratio": 3.26,
                "reaction_residual_F": 1e-4,
                "reaction_residual_M": 2e-4,
            },
            "assumptions": ["Quasi-static pinned-bore cosine bearing load."],
            "limitations": ["No fatigue or buckling analysis."],
        })
        self.assertIn("a" * 64, out["markdown"])
        self.assertIn("pinned_bore_quasistatic", out["markdown"])
        self.assertIn("Static Yield Safety Ratio", out["markdown"])
        self.assertIn("ASME V&V 10-2019", out["markdown"])
        self.assertIn("NOT constitute", out["markdown"])
        self.assertEqual(out["json"]["project_revision"], 4)


if __name__ == "__main__":
    unittest.main()
