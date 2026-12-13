"""Parametric CAD & STEP Validation Tests (Stage 3 Task 7, Review Focus #5).

Run with: python -m unittest tests/python/test_cad_service.py -v
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.cad import (
    build_connecting_rod,
    build_crank,
    build_ground_bracket,
    build_piston,
    cad_kernel_info,
    import_step,
    is_cad_kernel_available,
)


class TestCadService(unittest.TestCase):
    def test_zero_thickness_and_invalid_dimensions_rejected_cleanly(self):
        art_zero = build_connecting_rod(thickness_m=0.0)
        self.assertFalse(art_zero.valid)
        self.assertTrue(len(art_zero.diagnostics) > 0)

        art_overlap = build_connecting_rod(
            length_m=0.02, big_end_radius_m=0.015, small_end_radius_m=0.015
        )
        self.assertFalse(art_overlap.valid)

        art_piston_bad = build_piston(diameter_m=0.02, length_m=0.02, pin_bore_radius_m=0.015)
        self.assertFalse(art_piston_bad.valid)

    def test_missing_and_corrupt_step_rejected_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = import_step(Path(tmp) / "does_not_exist.step")
            self.assertFalse(missing.valid)

            corrupt_path = Path(tmp) / "corrupt.step"
            corrupt_path.write_text("NOT A VALID ISO-10303-21 STEP FILE", encoding="utf-8")
            corrupt = import_step(corrupt_path, out_dir=Path(tmp))
            self.assertFalse(corrupt.valid)

    def test_parametric_crank_slider_parts_when_build123d_installed(self):
        info = cad_kernel_info()
        if not is_cad_kernel_available():
            self.skipTest(f"build123d not installed ({info.get('install_hint')})")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rod = build_connecting_rod(
                length_m=0.15,
                width_m=0.022,
                thickness_m=0.012,
                big_end_radius_m=0.014,
                small_end_radius_m=0.009,
                fillet_radius_m=0.002,
                out_dir=out,
            )
            self.assertTrue(rod.valid, rod.diagnostics)
            self.assertGreater(rod.volume_m3, 0.0)
            self.assertIn("big_end_bore", rod.named_faces)
            self.assertIn("small_end_bore", rod.named_faces)
            self.assertIn("shank_fillet_probe", rod.named_faces)
            self.assertIsNotNone(rod.step_path)
            self.assertTrue(Path(rod.step_path).is_file())
            self.assertGreater(rod.render_mesh["triangle_count"], 12)

            # Round-trip STEP import preserves valid solid
            reimported = import_step(rod.step_path, out_dir=out)
            self.assertTrue(reimported.valid, reimported.diagnostics)
            self.assertAlmostEqual(reimported.volume_m3, rod.volume_m3, delta=1e-6)

            # Crank, piston, ground bracket
            crank = build_crank(out_dir=out)
            self.assertTrue(crank.valid, crank.diagnostics)
            self.assertIn("main_shaft_bore", crank.named_faces)
            self.assertIn("crankpin_bore", crank.named_faces)

            piston = build_piston(out_dir=out)
            self.assertTrue(piston.valid, piston.diagnostics)
            self.assertIn("wristpin_bore", piston.named_faces)

            bracket = build_ground_bracket(out_dir=out)
            self.assertTrue(bracket.valid, bracket.diagnostics)


if __name__ == "__main__":
    unittest.main()
