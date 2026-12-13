"""Async Local SQLite Job Queue & SHA-256 Artifact Cache Tests (Stage 4 Task 9).

Run with: python -m unittest tests/python/test_job_manager.py -v
"""

from __future__ import annotations

from pathlib import Path
import tempfile
import time
import unittest
from typing import Any, Callable, Dict

from tools.solvers.base import SolverAdapter, SolverCapability, SolverResult
from tools.solvers.job_manager import JobManager


class _MockMeshAdapter(SolverAdapter):
    name = "mock_gmsh"
    domain = "mesh"

    def __init__(self) -> None:
        self.run_count = 0

    def capability(self) -> SolverCapability:
        return SolverCapability(name=self.name, domain=self.domain, available=True, version="mock-1.0")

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
        self.run_count += 1
        delay = float(config.get("delay_s", 0.02))
        steps = max(1, int(delay / 0.01))
        for i in range(steps):
            if cancel_check():
                return SolverResult(
                    ok=False,
                    domain=self.domain,
                    solver_name=self.name,
                    solver_version="mock-1.0",
                    result_hash=result_hash,
                    dependency_hashes=dependency_hashes,
                    warnings=["Cancelled"],
                )
            time.sleep(0.01)
            progress_cb((i + 1) / steps, f"Meshing step {i + 1}/{steps}")
        return SolverResult(
            ok=True,
            domain=self.domain,
            solver_name=self.name,
            solver_version="mock-1.0",
            result_hash=result_hash,
            dependency_hashes=dependency_hashes,
            payload={"element_count": 420, "work_dir": str(work_dir)},
        )


class _UnavailableAdapter(SolverAdapter):
    name = "missing_solver"
    domain = "fem"

    def capability(self) -> SolverCapability:
        return SolverCapability(
            name=self.name,
            domain=self.domain,
            available=False,
            install_hint="Install ccx.exe on PATH",
        )

    def run(self, *args, **kwargs) -> SolverResult:
        raise AssertionError("Unavailable adapter must never execute")


class TestJobManager(unittest.TestCase):
    def test_async_lifecycle_and_selective_mesh_cache_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = JobManager(jobs_dir=Path(tmp), max_workers=2)
            try:
                mesh_adapter = _MockMeshAdapter()
                mgr.register_adapter(mesh_adapter)

                base_hashes = {
                    "geometry_hash": "g_aaa",
                    "topology_hash": "t_aaa",
                    "mesh_hash": "m_aaa",
                    "material_structural_hash": "e_steel",
                }
                j1 = mgr.submit(
                    domain="mesh",
                    solver_name="mock_gmsh",
                    config={"delay_s": 0.02},
                    dependency_hashes=base_hashes,
                )
                done1 = mgr.wait(j1.job_id, timeout=5.0)
                self.assertEqual(done1.state, "completed")
                self.assertFalse(done1.cache_hit)
                self.assertEqual(mesh_adapter.run_count, 1)

                # Changing Young's modulus (`material_structural_hash`) MUST reuse cached mesh!
                edited_mod_hashes = {**base_hashes, "material_structural_hash": "e_aluminum"}
                j2 = mgr.submit(
                    domain="mesh",
                    solver_name="mock_gmsh",
                    config={"delay_s": 0.02},
                    dependency_hashes=edited_mod_hashes,
                )
                self.assertEqual(j2.state, "completed")
                self.assertTrue(j2.cache_hit)
                self.assertEqual(mesh_adapter.run_count, 1)

                # Changing geometry MUST miss cache and remesh
                edited_geom_hashes = {**base_hashes, "geometry_hash": "g_bbb", "mesh_hash": "m_bbb"}
                j3 = mgr.submit(
                    domain="mesh",
                    solver_name="mock_gmsh",
                    config={"delay_s": 0.02},
                    dependency_hashes=edited_geom_hashes,
                )
                done3 = mgr.wait(j3.job_id, timeout=5.0)
                self.assertEqual(done3.state, "completed")
                self.assertFalse(done3.cache_hit)
                self.assertEqual(mesh_adapter.run_count, 2)
            finally:
                mgr.shutdown()

    def test_cancel_and_unavailable_solver(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = JobManager(jobs_dir=Path(tmp), max_workers=2)
            try:
                mgr.register_adapter(_MockMeshAdapter())
                mgr.register_adapter(_UnavailableAdapter())

                unavail = mgr.submit(domain="fem", solver_name="missing_solver", config={})
                self.assertEqual(unavail.state, "unavailable")
                self.assertIn("ccx.exe", unavail.error)

                slow = mgr.submit(
                    domain="mesh",
                    solver_name="mock_gmsh",
                    config={"delay_s": 1.0},
                    dependency_hashes={"geometry_hash": "cancel_case"},
                    use_cache=False,
                )
                self.assertTrue(mgr.cancel(slow.job_id))
                final = mgr.wait(slow.job_id, timeout=5.0)
                self.assertEqual(final.state, "cancelled")
            finally:
                mgr.shutdown()


if __name__ == "__main__":
    unittest.main()
