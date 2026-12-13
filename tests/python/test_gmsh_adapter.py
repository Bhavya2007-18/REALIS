"""Gmsh C3D10 Meshing Worker Tests (Stage 4 Task 10, Review Focus #5).

Run with: python -m unittest tests/python/test_gmsh_adapter.py -v
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.cad import build_connecting_rod, is_cad_kernel_available
from tools.solvers.gmsh_adapter import is_gmsh_available, mesh_step_c3d10


class TestGmshAdapter(unittest.TestCase):
    def test_rejects_missing_and_corrupt_step_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            res_missing = mesh_step_c3d10(Path(tmp) / "missing.step", out_dir=Path(tmp))
            self.assertFalse(res_missing.valid)

            corrupt = Path(tmp) / "corrupt.step"
            corrupt.write_text("CORRUPT STEP DATA", encoding="utf-8")
            res_corrupt = mesh_step_c3d10(corrupt, out_dir=Path(tmp))
            self.assertFalse(res_corrupt.valid)

    def test_connecting_rod_c3d10_quality_and_monotonic_refinement(self):
        if not (is_cad_kernel_available() and is_gmsh_available()):
            self.skipTest("Requires both build123d and gmsh installed (pip install build123d gmsh)")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rod = build_connecting_rod(out_dir=out)
            self.assertTrue(rod.valid, rod.diagnostics)

            coarse = mesh_step_c3d10(
                rod.step_path, rod.named_faces, out_dir=out / "coarse", characteristic_length_m=0.008
            )
            fine = mesh_step_c3d10(
                rod.step_path, rod.named_faces, out_dir=out / "fine", characteristic_length_m=0.008 / 1.4
            )
            self.assertTrue(coarse.valid, coarse.diagnostics)
            self.assertTrue(fine.valid, fine.diagnostics)
            self.assertGreater(coarse.min_jacobian_det, 0.0)
            self.assertGreater(coarse.min_sicn, 0.1)
            self.assertGreater(fine.element_count, coarse.element_count)
            self.assertIn("big_end_bore", fine.node_sets)
            self.assertIn("small_end_bore", fine.node_sets)


if __name__ == "__main__":
    unittest.main()
