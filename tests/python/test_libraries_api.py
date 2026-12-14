"""Unit tests for REALIS Libraries backend catalog and FastAPI routes."""

from __future__ import annotations

import unittest

from tools.libraries import (
    COMPONENT_LIBRARY,
    PHYSICS_LABS,
    get_component_item,
    get_libraries_catalog,
    get_physics_lab,
)


class TestLibrariesCatalog(unittest.TestCase):
    def test_catalog_contains_physics_labs_and_components(self):
        cat = get_libraries_catalog()
        self.assertEqual(cat["group"], "libraries")
        self.assertEqual(cat["counts"]["physics_labs"], len(PHYSICS_LABS))
        self.assertEqual(cat["counts"]["components"], len(COMPONENT_LIBRARY))
        self.assertGreaterEqual(len(cat["physics_labs"]), 10)
        self.assertGreaterEqual(len(cat["components"]), 5)

        lab_ids = {item["id"] for item in cat["physics_labs"]}
        self.assertIn("v6_engine_simulation", lab_ids)
        self.assertIn("revolute_crank_slider", lab_ids)
        self.assertIn("elastic_inelastic_collision", lab_ids)

    def test_query_and_category_filtering(self):
        filtered = get_libraries_catalog(query="pendulum")
        lab_ids = [item["id"] for item in filtered["physics_labs"]]
        self.assertEqual(lab_ids, ["single_pendulum", "double_pendulum"])
        self.assertEqual(filtered["components"], [])

        engine_only = get_libraries_catalog(category="Engine")
        self.assertTrue(all(c["category"] == "Engine" for c in engine_only["components"]))
        self.assertGreaterEqual(len(engine_only["components"]), 3)

    def test_single_item_lookup_returns_copy(self):
        lab = get_physics_lab("free_fall")
        self.assertIsNotNone(lab)
        self.assertEqual(lab["name"], "Free Fall")
        lab["name"] = "Mutated"
        self.assertEqual(get_physics_lab("free_fall")["name"], "Free Fall")
        self.assertIsNone(get_physics_lab("nonexistent_lab"))

        comp = get_component_item("component_piston")
        self.assertIsNotNone(comp)
        self.assertEqual(comp["material"], "aluminum")
        self.assertIsNone(get_component_item("nonexistent_component"))

    def test_fastapi_routes(self):
        try:
            from fastapi.testclient import TestClient
            from tools.server import app
        except Exception as exc:
            self.skipTest(f"FastAPI TestClient unavailable: {exc}")

        client = TestClient(app)

        res = client.get("/api/libraries")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["group"], "libraries")
        self.assertEqual(body["counts"]["physics_labs"], len(PHYSICS_LABS))

        res_labs = client.get("/api/libraries/physics-labs", params={"q": "crank"})
        self.assertEqual(res_labs.status_code, 200)
        self.assertEqual(res_labs.json()["items"][0]["id"], "revolute_crank_slider")

        res_missing = client.get("/api/libraries/physics-labs/does_not_exist")
        self.assertEqual(res_missing.status_code, 404)

        res_comps = client.get("/api/libraries/components")
        self.assertEqual(res_comps.status_code, 200)
        self.assertEqual(res_comps.json()["count"], len(COMPONENT_LIBRARY))

        res_comp = client.get("/api/libraries/components/component_gear")
        self.assertEqual(res_comp.status_code, 200)
        self.assertEqual(res_comp.json()["name"], "Spur Gear")


if __name__ == "__main__":
    unittest.main()
