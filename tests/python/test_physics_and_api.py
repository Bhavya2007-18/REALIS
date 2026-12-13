"""REALIS Python verification & regression tests for tools/physics and tools/cpp_bridge.

Run from repository root:
    python -m unittest discover -s tests/python -v
"""

import ctypes
import math
import unittest

from tools.physics import simulate, compute_energy
from tools.cpp_bridge import (
    REALIS_C_ABI_VERSION,
    RealisApiInfo,
    RealisBodyStateD,
    RealisConstraintDef,
    RealisJointReaction,
    cpp_api_info,
    is_cpp_available,
    simulate_cpp,
)


def _make_body(
    body_id,
    *,
    gtype="box",
    pos=(0.0, 0.0, 0.0),
    rot=(0.0, 0.0, 0.0),
    dim=(1.0, 1.0, 1.0),
    mass=1.0,
    restitution=0.5,
    friction=0.3,
    is_static=False,
    vel=(0.0, 0.0, 0.0),
    ang_vel=(0.0, 0.0, 0.0),
):
    return {
        "id": body_id,
        "geometry": {
            "id": body_id,
            "type": gtype,
            "position": {"x": pos[0], "y": pos[1], "z": pos[2]},
            "rotation": {"x": rot[0], "y": rot[1], "z": rot[2]},
            "dimensions": {"x": dim[0], "y": dim[1], "z": dim[2]},
        },
        "physics": {
            "mass": mass,
            "restitution": restitution,
            "friction": friction,
            "is_static": is_static,
            "initial_velocity": {"x": vel[0], "y": vel[1], "z": vel[2]},
            "initial_angular_velocity": {"x": ang_vel[0], "y": ang_vel[1], "z": ang_vel[2]},
        },
    }


class TestPythonReferencePhysics(unittest.TestCase):
    def test_free_fall_t0_and_analytical_match(self):
        ball = _make_body("ball", gtype="sphere", pos=(0.0, 10.0, 0.0), dim=(1.0, 1.0, 1.0), mass=2.0)
        res = simulate([ball], time_step=0.01, duration=1.0, gravity=(0.0, -9.81, 0.0), sub_steps=4)

        self.assertEqual(res["engine_used"], "python_reference_v0.2")
        # Frame 0 must preserve unintegrated initial position at t = 0
        f0 = res["frames"][0]
        self.assertAlmostEqual(f0["time"], 0.0, places=6)
        self.assertAlmostEqual(f0["states"][0]["position"]["y"], 10.0, places=6)

        # Final frame at t = 1.0 s: y = 10 - 0.5 * g * t^2 = 5.095 m
        f_end = res["frames"][-1]
        self.assertAlmostEqual(f_end["time"], 1.0, places=4)
        expected_y = 10.0 - 0.5 * 9.81 * 1.0 * 1.0
        self.assertLess(abs(f_end["states"][0]["position"]["y"] - expected_y), 0.03)
        self.assertLess(abs(f_end["states"][0]["linear_velocity"]["y"] - (-9.81)), 0.05)
        self.assertLess(res["energy_drift"], 1.0)

    def test_static_body_excluded_from_energy_and_rotational_ke_included(self):
        floor = _make_body("floor", pos=(0.0, 5.0, 0.0), mass=100.0, is_static=True)
        spinner = _make_body("spin", gtype="sphere", pos=(0.0, 2.0, 0.0), dim=(2.0, 2.0, 2.0), mass=1.0, ang_vel=(0.0, 0.0, 4.0))
        res = simulate([floor, spinner], time_step=0.01, duration=0.0, gravity=(0.0, -9.81, 0.0))
        e0 = res["frames"][0]["energy"]
        # Solid sphere r=1, m=1 => I = 0.4, w=4 => KE_rot = 0.5 * 0.4 * 16 = 3.2 J; PE = 1 * 9.81 * 2 = 19.62 J
        self.assertAlmostEqual(e0["kinetic"], 3.2, places=3)
        self.assertAlmostEqual(e0["potential"], 19.62, places=3)

    def test_frame_contacts_populated_and_sphere_radius_consistent(self):
        s1 = _make_body("s1", gtype="sphere", pos=(-0.4, 0.0, 0.0), dim=(1.0, 1.0, 1.0), vel=(2.0, 0.0, 0.0), restitution=1.0)
        s2 = _make_body("s2", gtype="sphere", pos=(0.4, 0.0, 0.0), dim=(1.0, 1.0, 1.0), vel=(0.0, 0.0, 0.0), restitution=1.0)
        res = simulate([s1, s2], time_step=0.01, duration=0.1, gravity=(0.0, 0.0, 0.0), sub_steps=2)

        total_frame_contacts = sum(len(f["contacts"]) for f in res["frames"])
        self.assertGreater(total_frame_contacts, 0, "Frame contacts must be emitted when bodies collide")
        # Equal-mass elastic collision swaps velocities
        end_states = {s["id"]: s for s in res["frames"][-1]["states"]}
        self.assertLess(abs(end_states["s1"]["linear_velocity"]["x"]), 0.05)
        self.assertAlmostEqual(end_states["s2"]["linear_velocity"]["x"], 2.0, delta=0.05)

    def test_slider_constraint_locks_transverse_and_drives_motor(self):
        piston = _make_body("piston", pos=(0.0, 0.5, 0.0), mass=1.0)
        slider = {
            "id": "sl1",
            "type": "slider",
            "target_a": "piston",
            "target_b": None,
            "pivot_a": {"x": 0.0, "y": 0.0, "z": 0.0},
            "pivot_b": {"x": 0.0, "y": 0.0, "z": 0.0},
            "axis": {"x": 1.0, "y": 0.0, "z": 0.0},
            "motor_enabled": True,
            "target_velocity": 3.0,
            "max_force": 50.0,
        }
        res = simulate([piston], [slider], time_step=0.01, duration=0.5, gravity=(0.0, -9.81, 0.0), sub_steps=4)
        final_p = res["frames"][-1]["states"][0]
        # Transverse y drift must be pulled back near y = 0; axial vx must reach motor target 3.0 m/s
        self.assertLess(abs(final_p["position"]["y"]), 0.05)
        self.assertAlmostEqual(final_p["linear_velocity"]["x"], 3.0, delta=0.2)
        self.assertGreater(final_p["position"]["x"], 1.0)

    def test_hinge_motor_spins_about_axis(self):
        crank = _make_body("crank", gtype="sphere", pos=(0.0, 0.0, 0.0), dim=(1.0, 1.0, 1.0), mass=1.0)
        hinge = {
            "id": "h1",
            "type": "hinge",
            "target_a": "crank",
            "target_b": None,
            "pivot_a": {"x": 0.0, "y": 0.0, "z": 0.0},
            "pivot_b": {"x": 0.0, "y": 0.0, "z": 0.0},
            "axis": {"x": 0.0, "y": 0.0, "z": 1.0},
            "motor_enabled": True,
            "target_velocity": 4.0,
            "max_force": 100.0,
        }
        res = simulate([crank], [hinge], time_step=0.01, duration=0.5, gravity=(0.0, 0.0, 0.0), sub_steps=2)
        final_c = res["frames"][-1]["states"][0]
        self.assertAlmostEqual(final_c["angular_velocity"]["z"], 4.0, delta=0.1)
        self.assertGreater(final_c["rotation"]["z"], 1.5)

    def test_fixed_constraint_holds_at_zero_initial_displacement(self):
        block = _make_body("block", pos=(0.0, 0.0, 0.0), mass=1.0, vel=(0.0, -5.0, 0.0))
        fixed = {
            "id": "fx1",
            "type": "fixed",
            "target_a": "block",
            "target_b": None,
            "pivot_a": {"x": 0.0, "y": 0.0, "z": 0.0},
            "pivot_b": {"x": 0.0, "y": 0.0, "z": 0.0},
        }
        res = simulate([block], [fixed], time_step=0.01, duration=0.2, gravity=(0.0, -9.81, 0.0), sub_steps=4)
        final_b = res["frames"][-1]["states"][0]
        self.assertLess(abs(final_b["position"]["y"]), 0.05)

    def test_c_abi_v2_ctypes_struct_contracts(self):
        self.assertEqual(REALIS_C_ABI_VERSION, 2)
        self.assertEqual(ctypes.sizeof(RealisApiInfo), 12)
        cdef = RealisConstraintDef(
            struct_size=ctypes.sizeof(RealisConstraintDef),
            max_force_N=250.0,
            max_torque_Nm=40.0,
            target_linear_velocity_mps=1.5,
            target_angular_velocity_rad_s=10.0,
        )
        self.assertEqual(cdef.struct_size, ctypes.sizeof(RealisConstraintDef))
        self.assertEqual(cdef.max_force_N, 250.0)
        self.assertEqual(cdef.max_torque_Nm, 40.0)
        self.assertGreater(ctypes.sizeof(RealisBodyStateD), 0)
        self.assertGreater(ctypes.sizeof(RealisJointReaction), 0)

    def test_cpp_bridge_parity_when_library_built(self):
        if not is_cpp_available():
            self.skipTest("Native realis_sim shared library not yet built")
        info = cpp_api_info()
        self.assertIsNotNone(info)
        self.assertEqual(info["abi_version"], 2)
        self.assertEqual(info["precision_bits"], 64)
        ball = _make_body("ball", gtype="sphere", pos=(0.0, 10.0, 0.0), dim=(1.0, 1.0, 1.0), mass=1.0)
        py_res = simulate([ball], time_step=0.01, duration=1.0, gravity=(0.0, -9.81, 0.0), sub_steps=4)
        cpp_res = simulate_cpp([ball], time_step=0.01, duration=1.0, gravity=(0.0, -9.81, 0.0), sub_steps=4)
        self.assertEqual(cpp_res["engine_used"], "cpp_realis_core")
        py_y = py_res["frames"][-1]["states"][0]["position"]["y"]
        cpp_y = cpp_res["frames"][-1]["states"][0]["position"]["y"]
        self.assertLess(abs(py_y - cpp_y), 0.05)


if __name__ == "__main__":
    unittest.main()
