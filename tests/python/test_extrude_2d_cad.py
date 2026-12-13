"""2D-to-CAD Profile Extrusion & Automatic Bore Subtraction Tests (Stage 3 Task 7).

Run with: python -m unittest tests/python/test_extrude_2d_cad.py -v
"""

from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from tools.cad import (
    extrude_2d_profile,
    is_cad_kernel_available,
    validate_2d_profile_geometry,
)


class TestExtrude2DCad(unittest.TestCase):
    def test_analytical_2d_validation_and_rejection(self):
        outer = {"kind": "rect", "width_m": 0.20, "height_m": 0.03, "center_m": [0.0, 0.0]}
        holes = [
            {"name": "big_end_bore", "center_m": [-0.075, 0.0], "radius_m": 0.010},
            {"name": "small_end_bore", "center_m": [0.075, 0.0], "radius_m": 0.006},
        ]
        ok, errs, expected_vol = validate_2d_profile_geometry(outer, holes, thickness_m=0.01)
        self.assertTrue(ok, errs)
        analytical = (0.20 * 0.03 - math.pi * 0.010**2 - math.pi * 0.006**2) * 0.01
        self.assertAlmostEqual(expected_vol, analytical, delta=1e-12)

        # Zero thickness rejected
        bad_zero = extrude_2d_profile(outer, holes, thickness_m=0.0)
        self.assertFalse(bad_zero.valid)

        # Open contour rejected
        bad_open = extrude_2d_profile(
            {"kind": "polygon", "closed": False, "points_m": [[0, 0], [0.1, 0], [0.1, 0.1]]},
            [],
            thickness_m=0.01,
        )
        self.assertFalse(bad_open.valid)

        # Hole breaking outside profile rejected
        bad_hole = extrude_2d_profile(
            outer,
            [{"center_m": [0.095, 0.0], "radius_m": 0.01}],
            thickness_m=0.01,
        )
        self.assertFalse(bad_hole.valid)

    def test_build123d_2d_extrusion_volume_and_bore_tagging(self):
        if not is_cad_kernel_available():
            self.skipTest("build123d not installed (pip install build123d)")

        outer = {"kind": "rect", "width_m": 0.20, "height_m": 0.03, "center_m": [0.0, 0.0]}
        holes = [
            {"name": "big_end_bore", "center_m": [-0.075, 0.0], "radius_m": 0.010},
            {"name": "small_end_bore", "center_m": [0.075, 0.0], "radius_m": 0.006},
        ]
        analytical_vol = (0.20 * 0.03 - math.pi * 0.010**2 - math.pi * 0.006**2) * 0.01

        with tempfile.TemporaryDirectory() as tmp:
            art = extrude_2d_profile(outer, holes, thickness_m=0.01, out_dir=Path(tmp))
            self.assertTrue(art.valid, art.diagnostics)
            self.assertAlmostEqual(art.volume_m3, analytical_vol, delta=1e-6)
            self.assertIn("big_end_bore", art.named_faces)
            self.assertIn("small_end_bore", art.named_faces)
            self.assertEqual(len(art.named_faces), 2)
            self.assertTrue(Path(art.step_path).is_file())


if __name__ == "__main__":
    unittest.main()
