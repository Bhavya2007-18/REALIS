"""Dependency-Graph SHA-256 Versioning & JS/Python Parity Tests (Stage 1 Task 1).

Run with: python -m unittest tests/python/test_versioning_parity.py -v
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.ir.versioning import (
    canonical_json,
    compute_dependency_hashes,
    compute_result_hash,
    compute_stale_domains,
    normalize_number,
)

FIXTURE_PATH = ROOT / "tests" / "fixtures" / "canonical_crank_slider_scene.json"


def load_fixture() -> dict:
    with FIXTURE_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


class TestDependencyVersioning(unittest.TestCase):
    def test_canonical_number_normalization(self):
        self.assertEqual(normalize_number(-0.0), "0")
        self.assertEqual(normalize_number(0), "0")
        self.assertEqual(normalize_number(7850.0), "7850")
        self.assertEqual(normalize_number(205e9), "205000000000")
        self.assertEqual(normalize_number(-9.81), "-9.81")
        self.assertEqual(normalize_number(0.016), "1.6e-2")
        self.assertEqual(canonical_json({"b": 1.0, "a": -0.0}), '{"a":0,"b":1}')

    def test_dimension_change_invalidates_all_domains(self):
        base = load_fixture()
        base_h = compute_dependency_hashes(base)

        edited = copy.deepcopy(base)
        for o in edited["objects"]:
            if o["id"] == "conrod":
                o["geometry"]["dimensions"]["y"] = 0.008
                o["geometry"]["parameters"]["height"] = 0.008
        next_h = compute_dependency_hashes(edited)

        self.assertNotEqual(next_h["geometry_hash"], base_h["geometry_hash"])
        stale = compute_stale_domains(next_h, {"dependency_hashes": base_h})
        self.assertTrue(stale["mesh"])
        self.assertTrue(stale["multibody"])
        self.assertTrue(stale["fem"])

    def test_density_change_invalidates_multibody_and_fem_only(self):
        base = load_fixture()
        base_h = compute_dependency_hashes(base)

        edited = copy.deepcopy(base)
        edited["materials"][0]["density"] = 2700
        next_h = compute_dependency_hashes(edited)

        self.assertNotEqual(next_h["material_mass_hash"], base_h["material_mass_hash"])
        self.assertEqual(next_h["material_structural_hash"], base_h["material_structural_hash"])
        stale = compute_stale_domains(next_h, {"dependency_hashes": base_h})
        self.assertFalse(stale["mesh"])
        self.assertTrue(stale["multibody"])
        self.assertTrue(stale["fem"])

    def test_youngs_modulus_change_invalidates_fem_only(self):
        base = load_fixture()
        base_h = compute_dependency_hashes(base)

        edited = copy.deepcopy(base)
        edited["materials"][0]["youngsModulusPa"] = 69e9
        next_h = compute_dependency_hashes(edited)

        self.assertNotEqual(next_h["material_structural_hash"], base_h["material_structural_hash"])
        self.assertEqual(next_h["material_mass_hash"], base_h["material_mass_hash"])
        stale = compute_stale_domains(next_h, {"dependency_hashes": base_h})
        self.assertFalse(stale["mesh"])
        self.assertFalse(stale["multibody"])
        self.assertTrue(stale["fem"])

    def test_motor_speed_change_invalidates_multibody_and_fem_only(self):
        base = load_fixture()
        base_h = compute_dependency_hashes(base)

        edited = copy.deepcopy(base)
        edited["constraints"][0]["parameters"]["target_angular_velocity_rad_s"] = 25.0
        next_h = compute_dependency_hashes(edited)

        self.assertNotEqual(next_h["constraints_hash"], base_h["constraints_hash"])
        stale = compute_stale_domains(next_h, {"dependency_hashes": base_h})
        self.assertFalse(stale["mesh"])
        self.assertTrue(stale["multibody"])
        self.assertTrue(stale["fem"])

    def test_render_only_edits_invalidate_nothing(self):
        base = load_fixture()
        base_h = compute_dependency_hashes(base)

        edited = copy.deepcopy(base)
        edited["objects"][0]["appearance"]["color"] = "#ff00aa"
        edited["objects"][0]["visible"] = False
        edited["objects"][0]["name"] = "Renamed Crank"
        edited["metadata"]["updatedAt"] = "2026-12-13T12:00:00.000Z"
        next_h = compute_dependency_hashes(edited)

        self.assertEqual(next_h, base_h)
        stale = compute_stale_domains(next_h, {"dependency_hashes": base_h})
        self.assertFalse(stale["mesh"])
        self.assertFalse(stale["multibody"])
        self.assertFalse(stale["fem"])

    def test_js_and_python_produce_byte_identical_digests(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node executable not available on PATH for JS/Python parity check")

        fixture = load_fixture()
        py_hashes = compute_dependency_hashes(fixture)
        py_results = {
            dom: compute_result_hash(dom, py_hashes) for dom in ("mesh", "multibody", "fem")
        }

        versioning_url = (ROOT / "web" / "src" / "scene" / "versioning.js").as_uri()
        js_script = (
            f"import fs from 'node:fs';"
            f"import {{ computeDependencyHashes, computeResultHash }} from '{versioning_url}';"
            f"const scene = JSON.parse(fs.readFileSync({json.dumps(str(FIXTURE_PATH))}, 'utf8'));"
            f"const hashes = computeDependencyHashes(scene);"
            f"const results = {{ mesh: computeResultHash('mesh', hashes), multibody: computeResultHash('multibody', hashes), fem: computeResultHash('fem', hashes) }};"
            f"process.stdout.write(JSON.stringify({{ hashes, results }}));"
        )
        proc = subprocess.run(
            [node_bin, "--input-type=module", "-e", js_script],
            capture_output=True,
            text=True,
            check=True,
            cwd=str(ROOT),
        )
        js_out = json.loads(proc.stdout)
        self.assertEqual(js_out["hashes"], py_hashes)
        self.assertEqual(js_out["results"], py_results)


if __name__ == "__main__":
    unittest.main()
