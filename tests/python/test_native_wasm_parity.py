"""Automated Native C++ (ctypes) vs. WASM (f64) Numerical Parity Test (Stage 2 Task 6).

Verifies Review Focus #2:
  - float32 frame streaming poses agree within <= 1e-5
  - double-precision energy and joint reactions agree within <= 1e-8 (relative / abs)

Skips cleanly with actionable Emscripten build instructions if `realis_sim.js`/`.wasm`
or native `realis_sim` library has not been built on this host.

Run with:
    python -m unittest tests/python/test_native_wasm_parity.py -v
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

from tools.cpp_bridge import is_cpp_available, simulate_cpp

ROOT = Path(__file__).resolve().parents[2]


def _find_wasm_js() -> Optional[Path]:
    env_p = os.environ.get("REALIS_WASM_JS")
    candidates = [Path(env_p)] if env_p else []
    candidates.extend([
        ROOT / "build_wasm" / "realis_sim.js",
        ROOT / "web" / "public" / "wasm" / "realis_sim.js",
        ROOT / "build" / "realis_sim.js",
    ])
    for c in candidates:
        if c.is_file():
            return c
    return None


def _run_wasm(request: Dict[str, Any], wasm_js: Path) -> Dict[str, Any]:
    node_bin = shutil.which("node")
    if not node_bin:
        raise RuntimeError("node binary not found on PATH")
    script = ROOT / "tests" / "parity" / "check_native_wasm_parity.mjs"
    proc = subprocess.run(
        [node_bin, str(script), str(wasm_js)],
        input=json.dumps(request),
        capture_output=True,
        text=True,
        check=True,
        cwd=str(ROOT),
    )
    return json.loads(proc.stdout)


def _pendulum_request() -> Dict[str, Any]:
    L = 1.0
    th = 0.15
    return {
        "time_step": 0.002,
        "duration": 0.5,
        "sub_steps": 1,
        "constraint_iterations": 40,
        "gravity": {"x": 0.0, "y": -9.81, "z": 0.0},
        "enable_collision": False,
        "objects": [
            {
                "id": "pivot",
                "geometry": {
                    "type": "sphere",
                    "position": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "dimensions": {"x": 0.1, "y": 0.1, "z": 0.1},
                },
                "physics": {"mass": 0.0, "is_static": True},
            },
            {
                "id": "bob",
                "geometry": {
                    "type": "sphere",
                    "position": {"x": L * math.sin(th), "y": -L * math.cos(th), "z": 0.0},
                    "rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "dimensions": {"x": 0.04, "y": 0.04, "z": 0.04},
                },
                "physics": {"mass": 1.0, "is_static": False},
            },
        ],
        "constraints": [
            {
                "id": "rod",
                "type": "distance",
                "target_a": "pivot",
                "target_b": "bob",
                "distance": L,
            }
        ],
    }


def _crank_slider_request() -> Dict[str, Any]:
    r, l = 0.05, 0.15
    return {
        "time_step": 0.001,
        "duration": 0.4,
        "sub_steps": 1,
        "constraint_iterations": 60,
        "gravity": {"x": 0.0, "y": -9.81, "z": 0.0},
        "enable_collision": False,
        "objects": [
            {
                "id": "ground",
                "geometry": {
                    "type": "box",
                    "position": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "dimensions": {"x": 0.5, "y": 0.04, "z": 0.1},
                },
                "physics": {"mass": 0.0, "is_static": True},
            },
            {
                "id": "crank",
                "geometry": {
                    "type": "box",
                    "position": {"x": 0.5 * r, "y": 0.0, "z": 0.0},
                    "rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "dimensions": {"x": r, "y": 0.016, "z": 0.016},
                },
                "physics": {"mass": 0.2, "is_static": False},
            },
            {
                "id": "conrod",
                "geometry": {
                    "type": "box",
                    "position": {"x": r + 0.5 * l, "y": 0.0, "z": 0.0},
                    "rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "dimensions": {"x": l, "y": 0.012, "z": 0.012},
                },
                "physics": {"mass": 0.3, "is_static": False},
            },
            {
                "id": "piston",
                "geometry": {
                    "type": "box",
                    "position": {"x": r + l, "y": 0.0, "z": 0.0},
                    "rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "dimensions": {"x": 0.03, "y": 0.03, "z": 0.03},
                },
                "physics": {"mass": 0.25, "is_static": False},
            },
        ],
        "constraints": [
            {
                "id": "j_crank_ground",
                "type": "revolute",
                "target_a": "crank",
                "target_b": "ground",
                "pivot_a": {"x": -0.5 * r, "y": 0.0, "z": 0.0},
                "pivot_b": {"x": 0.0, "y": 0.0, "z": 0.0},
                "axis": {"x": 0.0, "y": 0.0, "z": 1.0},
                "motor_enabled": True,
                "target_angular_velocity_rad_s": 10.0,
                "max_torque_Nm": 50.0,
            },
            {
                "id": "j_crank_rod",
                "type": "revolute",
                "target_a": "conrod",
                "target_b": "crank",
                "pivot_a": {"x": -0.5 * l, "y": 0.0, "z": 0.0},
                "pivot_b": {"x": 0.5 * r, "y": 0.0, "z": 0.0},
                "axis": {"x": 0.0, "y": 0.0, "z": 1.0},
            },
            {
                "id": "j_rod_piston",
                "type": "revolute",
                "target_a": "piston",
                "target_b": "conrod",
                "pivot_a": {"x": 0.0, "y": 0.0, "z": 0.0},
                "pivot_b": {"x": 0.5 * l, "y": 0.0, "z": 0.0},
                "axis": {"x": 0.0, "y": 0.0, "z": 1.0},
            },
            {
                "id": "j_piston_ground",
                "type": "prismatic",
                "target_a": "piston",
                "target_b": "ground",
                "pivot_a": {"x": 0.0, "y": 0.0, "z": 0.0},
                "pivot_b": {"x": 0.0, "y": 0.0, "z": 0.0},
                "axis": {"x": 1.0, "y": 0.0, "z": 0.0},
            },
        ],
    }


class TestNativeWasmParity(unittest.TestCase):
    def _assert_parity(self, req: Dict[str, Any]) -> None:
        if not is_cpp_available():
            self.skipTest("Native realis_sim library not built (cmake ../engine && cmake --build .)")
        wasm_js = _find_wasm_js()
        if wasm_js is None:
            self.skipTest(
                "WASM artifact realis_sim.js not built "
                "(emcmake cmake -B build_wasm engine && cmake --build build_wasm --target realis_sim_wasm)"
            )
        if not shutil.which("node"):
            self.skipTest("node executable not available on PATH")

        native = simulate_cpp(
            req["objects"],
            req["constraints"],
            time_step=req["time_step"],
            duration=req["duration"],
            gravity=(req["gravity"]["x"], req["gravity"]["y"], req["gravity"]["z"]),
            sub_steps=req["sub_steps"],
            constraint_iterations=req["constraint_iterations"],
            enable_collision=req.get("enable_collision", True),
        )
        wasm = _run_wasm(req, wasm_js)

        self.assertEqual(wasm["engine_used"], "cpp_realis_wasm_f64")
        self.assertEqual(wasm["abi_info"]["abi_version"], 2)
        self.assertEqual(wasm["abi_info"]["precision_bits"], 64)
        self.assertEqual(len(native["frames"]), len(wasm["frames"]))

        f_nat = native["frames"][-1]
        f_wasm = wasm["frames"][-1]

        nat_by_id = {s["id"]: s for s in f_nat["states"]}
        wasm_by_id = {s["id"]: s for s in f_wasm["states"]}
        for bid, ns in nat_by_id.items():
            ws = wasm_by_id[bid]
            for axis in ("x", "y", "z"):
                self.assertLess(
                    abs(ns["position"][axis] - ws["position"][axis]),
                    1e-5,
                    f"Pose mismatch on {bid}.{axis}",
                )

        for key in ("kinetic", "potential", "total"):
            e_nat = float(f_nat["energy"][key])
            e_wasm = float(f_wasm["energy"][key])
            e_scale = max(1.0, abs(e_nat))
            self.assertLess(
                abs(e_nat - e_wasm) / e_scale,
                1e-8,
                f"Double-precision energy parity mismatch on {key}: nat={e_nat} wasm={e_wasm}",
            )

        nat_rx = {r["id"]: r for r in f_nat.get("reactions", [])}
        wasm_rx = {r["id"]: r for r in f_wasm.get("reactions", [])}
        for jid, nr in nat_rx.items():
            wr = wasm_rx[jid]
            for field in ("force_N", "torque_Nm"):
                for axis in ("x", "y", "z"):
                    scale = max(1.0, abs(nr[field][axis]))
                    rel = abs(nr[field][axis] - wr[field][axis]) / scale
                    self.assertLess(rel, 1e-8, f"Reaction parity mismatch on {jid}.{field}.{axis}")

    def test_pendulum_native_vs_wasm_parity(self):
        self._assert_parity(_pendulum_request())

    def test_crank_slider_native_vs_wasm_parity(self):
        self._assert_parity(_crank_slider_request())


if __name__ == "__main__":
    unittest.main()
