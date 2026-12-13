"""Python ctypes bridge to the native REALIS C++17 shared library (realis_sim).

Loads `realis_sim.dll` / `librealis_sim.so` / `librealis_sim.dylib` built from
`engine/CMakeLists.txt` (`realis_sim_shared`) using the Hybrid C ABI v2 contract
in `engine/simulation/simulation_c_api.h`. Avoids pybind11 Windows ABI fragility.
"""

from __future__ import annotations

import ctypes
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REALIS_C_ABI_VERSION = 2

REALIS_OK = 0
REALIS_ERR_INVALID_ARG = 1
REALIS_ERR_NOT_INITIALIZED = 2
REALIS_ERR_SINGULAR = 3
REALIS_ERR_DIVERGED = 4
REALIS_ERR_OOM = 5


class RealisApiInfo(ctypes.Structure):
    _fields_ = [
        ("abi_version", ctypes.c_uint32),
        ("struct_size", ctypes.c_uint32),
        ("precision_bits", ctypes.c_uint32),
    ]


class RealisVec3(ctypes.Structure):
    _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_float), ("z", ctypes.c_float)]


class RealisQuat(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_float),
        ("y", ctypes.c_float),
        ("z", ctypes.c_float),
        ("w", ctypes.c_float),
    ]


class RealisVec3d(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double), ("z", ctypes.c_double)]


class RealisQuatd(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_double),
        ("y", ctypes.c_double),
        ("z", ctypes.c_double),
        ("w", ctypes.c_double),
    ]


class RealisSimConfig(ctypes.Structure):
    _fields_ = [
        ("dt", ctypes.c_float),
        ("sub_steps", ctypes.c_int),
        ("fixed_timestep", ctypes.c_int),
        ("max_dt", ctypes.c_float),
        ("integrator", ctypes.c_char_p),
        ("gravity", RealisVec3),
        ("enable_collision", ctypes.c_int),
        ("enable_constraints", ctypes.c_int),
        ("constraint_iterations", ctypes.c_int),
        ("baumgarte_beta", ctypes.c_float),
        ("penetration_slop", ctypes.c_float),
        ("max_correction", ctypes.c_float),
    ]


class RealisBodyDef(ctypes.Structure):
    _fields_ = [
        ("id", ctypes.c_char_p),
        ("position", RealisVec3),
        ("velocity", RealisVec3),
        ("angular_velocity", RealisVec3),
        ("orientation", RealisQuat),
        ("mass", ctypes.c_float),
        ("restitution", ctypes.c_float),
        ("friction", ctypes.c_float),
        ("is_static", ctypes.c_int),
        ("shape_type", ctypes.c_char_p),
        ("half_extents", RealisVec3),
        ("radius", ctypes.c_float),
        ("material_id", ctypes.c_char_p),
    ]


class RealisConstraintDef(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("id", ctypes.c_char_p),
        ("type", ctypes.c_char_p),
        ("body_a", ctypes.c_char_p),
        ("body_b", ctypes.c_char_p),
        ("anchor_a", RealisVec3d),
        ("anchor_b", RealisVec3d),
        ("axis", RealisVec3d),
        ("distance", ctypes.c_double),
        ("motor_enabled", ctypes.c_int),
        ("target_linear_velocity_mps", ctypes.c_double),
        ("max_force_N", ctypes.c_double),
        ("target_angular_velocity_rad_s", ctypes.c_double),
        ("max_torque_Nm", ctypes.c_double),
        ("min_limit", ctypes.c_double),
        ("max_limit", ctypes.c_double),
    ]


class RealisContactInfo(ctypes.Structure):
    _fields_ = [
        ("body_a", ctypes.c_char_p),
        ("body_b", ctypes.c_char_p),
        ("point", RealisVec3),
        ("normal", RealisVec3),
        ("penetration", ctypes.c_float),
        ("restitution", ctypes.c_float),
        ("friction", ctypes.c_float),
    ]


class RealisBodyState(ctypes.Structure):
    _fields_ = [
        ("id", ctypes.c_char_p),
        ("position", RealisVec3),
        ("orientation", RealisQuat),
        ("linear_velocity", RealisVec3),
        ("angular_velocity", RealisVec3),
        ("force", RealisVec3),
        ("torque", RealisVec3),
        ("sleeping", ctypes.c_int),
        ("on_ground", ctypes.c_int),
    ]


class RealisBodyStateD(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("position", RealisVec3d),
        ("orientation", RealisQuatd),
        ("linear_velocity", RealisVec3d),
        ("angular_velocity", RealisVec3d),
        ("force", RealisVec3d),
        ("torque", RealisVec3d),
        ("sleeping", ctypes.c_int),
        ("on_ground", ctypes.c_int),
    ]


class RealisJointReaction(ctypes.Structure):
    _fields_ = [
        ("joint_id", ctypes.c_uint64),
        ("id", ctypes.c_char_p),
        ("force_N", RealisVec3d),
        ("torque_Nm", RealisVec3d),
        ("constraint_error", ctypes.c_double),
    ]


class RealisFrameOutput(ctypes.Structure):
    _fields_ = [
        ("time", ctypes.c_double),
        ("bodies", ctypes.POINTER(RealisBodyState)),
        ("body_count", ctypes.c_size_t),
        ("contacts", ctypes.POINTER(RealisContactInfo)),
        ("contact_count", ctypes.c_size_t),
        ("energy", ctypes.c_double),
        ("kinetic_energy", ctypes.c_double),
        ("potential_energy", ctypes.c_double),
    ]


class RealisSimState(ctypes.Structure):
    _fields_ = [
        ("time", ctypes.c_double),
        ("step_count", ctypes.c_uint64),
        ("paused", ctypes.c_int),
        ("system_state", ctypes.POINTER(ctypes.c_double)),
        ("state_size", ctypes.c_size_t),
        ("warnings", ctypes.POINTER(ctypes.c_char_p)),
        ("warning_count", ctypes.c_size_t),
    ]


_LIB_CACHE: Optional[ctypes.CDLL] = None
_LIB_SEARCHED: bool = False
_LIB_PATH: Optional[str] = None
_API_INFO: Optional[Dict[str, int]] = None


def _candidate_library_paths() -> List[Path]:
    env_path = os.environ.get("REALIS_LIB_PATH")
    candidates: List[Path] = []
    if env_path:
        candidates.append(Path(env_path))

    repo_root = Path(__file__).resolve().parent.parent
    names = ["realis_sim.dll", "librealis_sim.dll", "librealis_sim.so", "librealis_sim.dylib"]
    search_dirs = [
        repo_root / "build",
        repo_root / "build" / "Release",
        repo_root / "build" / "Debug",
        repo_root / "engine" / "build",
        repo_root / "engine" / "build" / "Release",
        repo_root / "engine" / "build" / "Debug",
    ]
    for d in search_dirs:
        for name in names:
            candidates.append(d / name)
    return candidates


def _configure_signatures(lib: ctypes.CDLL) -> None:
    lib.realis_sim_get_api_info.argtypes = []
    lib.realis_sim_get_api_info.restype = RealisApiInfo

    lib.realis_sim_create.argtypes = []
    lib.realis_sim_create.restype = ctypes.c_void_p

    lib.realis_sim_destroy.argtypes = [ctypes.c_void_p]
    lib.realis_sim_destroy.restype = None

    lib.realis_sim_initialize.argtypes = [ctypes.c_void_p, ctypes.POINTER(RealisSimConfig)]
    lib.realis_sim_initialize.restype = ctypes.c_int

    lib.realis_sim_step.argtypes = [ctypes.c_void_p]
    lib.realis_sim_step.restype = None

    lib.realis_sim_step_checked.argtypes = [ctypes.c_void_p]
    lib.realis_sim_step_checked.restype = ctypes.c_int

    lib.realis_sim_add_body.argtypes = [ctypes.c_void_p, ctypes.POINTER(RealisBodyDef)]
    lib.realis_sim_add_body.restype = None

    lib.realis_sim_add_constraint.argtypes = [ctypes.c_void_p, ctypes.POINTER(RealisConstraintDef)]
    lib.realis_sim_add_constraint.restype = ctypes.c_int

    lib.realis_sim_get_frame.argtypes = [ctypes.c_void_p]
    lib.realis_sim_get_frame.restype = RealisFrameOutput

    lib.realis_sim_free_frame.argtypes = [RealisFrameOutput]
    lib.realis_sim_free_frame.restype = None

    lib.realis_sim_get_body_state_d.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(RealisBodyStateD),
    ]
    lib.realis_sim_get_body_state_d.restype = ctypes.c_int

    lib.realis_sim_get_reactions.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.POINTER(RealisJointReaction)),
        ctypes.POINTER(ctypes.c_size_t),
    ]
    lib.realis_sim_get_reactions.restype = ctypes.c_int

    lib.realis_sim_free_reactions.argtypes = [
        ctypes.POINTER(RealisJointReaction),
        ctypes.c_size_t,
    ]
    lib.realis_sim_free_reactions.restype = None

    lib.realis_sim_get_state.argtypes = [ctypes.c_void_p]
    lib.realis_sim_get_state.restype = RealisSimState

    lib.realis_sim_free_state.argtypes = [RealisSimState]
    lib.realis_sim_free_state.restype = None

    lib.realis_sim_compute_energy.argtypes = [ctypes.c_void_p]
    lib.realis_sim_compute_energy.restype = ctypes.c_double

    lib.realis_sim_validate.argtypes = [ctypes.c_void_p]
    lib.realis_sim_validate.restype = ctypes.c_int


def load_cpp_library(force_reload: bool = False) -> Optional[ctypes.CDLL]:
    global _LIB_CACHE, _LIB_SEARCHED, _LIB_PATH, _API_INFO
    if _LIB_SEARCHED and not force_reload:
        return _LIB_CACHE

    _LIB_SEARCHED = True
    _LIB_CACHE = None
    _LIB_PATH = None
    _API_INFO = None

    for path in _candidate_library_paths():
        if path.is_file():
            try:
                lib = ctypes.CDLL(str(path))
                _configure_signatures(lib)
                info = lib.realis_sim_get_api_info()
                if (
                    info.abi_version != REALIS_C_ABI_VERSION
                    or info.struct_size != ctypes.sizeof(RealisApiInfo)
                ):
                    continue
                _LIB_CACHE = lib
                _LIB_PATH = str(path)
                _API_INFO = {
                    "abi_version": int(info.abi_version),
                    "struct_size": int(info.struct_size),
                    "precision_bits": int(info.precision_bits),
                }
                return lib
            except (OSError, AttributeError):
                continue
    return None


def is_cpp_available() -> bool:
    return load_cpp_library() is not None


def cpp_library_path() -> Optional[str]:
    load_cpp_library()
    return _LIB_PATH


def cpp_api_info() -> Optional[Dict[str, int]]:
    load_cpp_library()
    return dict(_API_INFO) if _API_INFO else None


def _euler_xyz_to_quat(rx: float, ry: float, rz: float) -> RealisQuat:
    cx, sx = math.cos(rx * 0.5), math.sin(rx * 0.5)
    cy, sy = math.cos(ry * 0.5), math.sin(ry * 0.5)
    cz, sz = math.cos(rz * 0.5), math.sin(rz * 0.5)
    return RealisQuat(
        sx * cy * cz - cx * sy * sz,
        cx * sy * cz + sx * cy * sz,
        cx * cy * sz - sx * sy * cz,
        cx * cy * cz + sx * sy * sz,
    )


def _quat_to_euler_xyz(q: RealisQuat) -> Tuple[float, float, float]:
    sinr_cosp = 2.0 * (q.w * q.x + q.y * q.z)
    cosr_cosp = 1.0 - 2.0 * (q.x * q.x + q.y * q.y)
    rx = math.atan2(sinr_cosp, cosr_cosp)

    sinp = 2.0 * (q.w * q.y - q.z * q.x)
    ry = math.copysign(math.pi * 0.5, sinp) if abs(sinp) >= 1.0 else math.asin(sinp)

    siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
    cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
    rz = math.atan2(siny_cosp, cosy_cosp)
    return (rx, ry, rz)


def _vec3_from_dict(
    d: Optional[Dict[str, Any]], default: Tuple[float, float, float] = (0.0, 0.0, 0.0)
) -> RealisVec3:
    if not d:
        return RealisVec3(*default)
    return RealisVec3(
        float(d.get("x", default[0])),
        float(d.get("y", default[1])),
        float(d.get("z", default[2])),
    )


def _vec3d_from_dict(
    d: Optional[Dict[str, Any]], default: Tuple[float, float, float] = (0.0, 0.0, 0.0)
) -> RealisVec3d:
    if not d:
        return RealisVec3d(*default)
    return RealisVec3d(
        float(d.get("x", default[0])),
        float(d.get("y", default[1])),
        float(d.get("z", default[2])),
    )


def _first_float(con: Dict[str, Any], keys: Tuple[str, ...], default: float) -> float:
    for k in keys:
        if con.get(k) is not None:
            return float(con[k])
    return default


def simulate_cpp(
    objects: List[Dict[str, Any]],
    constraints: Optional[List[Dict[str, Any]]] = None,
    *,
    time_step: float = 0.01,
    duration: float = 2.0,
    gravity: Tuple[float, float, float] = (0.0, -9.81, 0.0),
    sub_steps: int = 4,
    constraint_iterations: int = 20,
    enable_collision: bool = True,
    capture_reactions: bool = True,
) -> Dict[str, Any]:
    """Run rigid-body simulation via native C++17 `realis_sim` Hybrid C ABI v2 library."""
    lib = load_cpp_library()
    if lib is None:
        raise RuntimeError(
            "Native C++ library realis_sim (ABI v2) not found; build engine/CMakeLists.txt first."
        )

    sim = lib.realis_sim_create()
    if not sim:
        raise RuntimeError("realis_sim_create() returned NULL.")

    dt = float(time_step)
    steps = max(0, int(round(duration / dt)))
    frames: List[Dict[str, Any]] = []
    warnings: List[str] = []
    total_contacts = 0

    try:
        cfg = RealisSimConfig(
            dt=dt,
            sub_steps=max(1, int(sub_steps)),
            fixed_timestep=1,
            max_dt=max(0.1, dt * 4.0),
            integrator=b"semi_implicit_euler",
            gravity=RealisVec3(float(gravity[0]), float(gravity[1]), float(gravity[2])),
            enable_collision=1 if enable_collision else 0,
            enable_constraints=1,
            constraint_iterations=max(1, int(constraint_iterations)),
            baumgarte_beta=0.2,
            penetration_slop=0.005,
            max_correction=0.1,
        )
        if not lib.realis_sim_initialize(sim, ctypes.byref(cfg)):
            raise RuntimeError("realis_sim_initialize() failed.")

        for obj in objects:
            geo = obj.get("geometry", {}) or {}
            phys = obj.get("physics", {}) or {}
            gtype = str(geo.get("type", "box")).lower()
            shape_type = "sphere" if gtype == "sphere" else ("plane" if gtype == "plane" else "box")
            dim = geo.get("dimensions", {}) or {}
            dx = float(dim.get("x", 1.0))
            dy = float(dim.get("y", 1.0))
            dz = float(dim.get("z", 1.0))
            rot = geo.get("rotation", {}) or {}

            body_def = RealisBodyDef(
                id=str(obj.get("id", "")).encode("utf-8"),
                position=_vec3_from_dict(geo.get("position")),
                velocity=_vec3_from_dict(phys.get("initial_velocity")),
                angular_velocity=_vec3_from_dict(phys.get("initial_angular_velocity")),
                orientation=_euler_xyz_to_quat(
                    float(rot.get("x", 0.0)),
                    float(rot.get("y", 0.0)),
                    float(rot.get("z", 0.0)),
                ),
                mass=float(phys.get("mass", 1.0)),
                restitution=float(phys.get("restitution", 0.5)),
                friction=float(phys.get("friction", 0.3)),
                is_static=1 if phys.get("is_static", False) else 0,
                shape_type=shape_type.encode("utf-8"),
                half_extents=RealisVec3(dx * 0.5, dy * 0.5, dz * 0.5),
                radius=dx * 0.5 if dx > 0 else 0.5,
                material_id=b"",
            )
            lib.realis_sim_add_body(sim, ctypes.byref(body_def))

        for idx, con in enumerate(constraints or []):
            cid = str(con.get("id") or f"con_{idx}")
            ctype = str(con.get("type") or "distance").lower()
            body_a = str(con.get("target_a") or "")
            body_b = str(con.get("target_b") or "")
            min_lim = float(con.get("min_limit")) if con.get("min_limit") is not None else -1e20
            max_lim = float(con.get("max_limit")) if con.get("max_limit") is not None else 1e20
            if con.get("angle_limit") is not None and min_lim < -1e10 and max_lim > 1e10:
                ang = abs(float(con["angle_limit"]))
                min_lim, max_lim = -ang, ang

            is_rotational = ctype in ("hinge", "revolute")
            target_lin = _first_float(
                con,
                ("target_linear_velocity_mps", "target_velocity") if not is_rotational else ("target_linear_velocity_mps",),
                0.0,
            )
            max_force_n = _first_float(
                con,
                ("max_force_N", "max_force") if not is_rotational else ("max_force_N",),
                1000.0,
            )
            target_ang = _first_float(
                con,
                ("target_angular_velocity_rad_s", "target_velocity") if is_rotational else ("target_angular_velocity_rad_s",),
                0.0,
            )
            max_torque_nm = _first_float(
                con,
                ("max_torque_Nm", "max_force") if is_rotational else ("max_torque_Nm",),
                100.0,
            )

            cdef = RealisConstraintDef(
                struct_size=ctypes.sizeof(RealisConstraintDef),
                id=cid.encode("utf-8"),
                type=ctype.encode("utf-8"),
                body_a=body_a.encode("utf-8"),
                body_b=body_b.encode("utf-8"),
                anchor_a=_vec3d_from_dict(con.get("pivot_a")),
                anchor_b=_vec3d_from_dict(con.get("pivot_b")),
                axis=_vec3d_from_dict(con.get("axis"), (0.0, 0.0, 1.0)),
                distance=float(con.get("distance") or 0.0),
                motor_enabled=1 if con.get("motor_enabled", False) else 0,
                target_linear_velocity_mps=target_lin,
                max_force_N=max_force_n,
                target_angular_velocity_rad_s=target_ang,
                max_torque_Nm=max_torque_nm,
                min_limit=min_lim,
                max_limit=max_lim,
            )
            status = lib.realis_sim_add_constraint(sim, ctypes.byref(cdef))
            if status != REALIS_OK:
                raise RuntimeError(f"realis_sim_add_constraint('{cid}') failed with status {status}.")

        def capture_reactions_list() -> List[Dict[str, Any]]:
            if not capture_reactions:
                return []
            r_ptr = ctypes.POINTER(RealisJointReaction)()
            r_count = ctypes.c_size_t(0)
            status = lib.realis_sim_get_reactions(sim, ctypes.byref(r_ptr), ctypes.byref(r_count))
            if status != REALIS_OK or r_count.value == 0 or not r_ptr:
                return []
            try:
                out = []
                for i in range(r_count.value):
                    r = r_ptr[i]
                    out.append({
                        "joint_id": int(r.joint_id),
                        "id": r.id.decode("utf-8") if r.id else "",
                        "force_N": {
                            "x": float(r.force_N.x),
                            "y": float(r.force_N.y),
                            "z": float(r.force_N.z),
                        },
                        "torque_Nm": {
                            "x": float(r.torque_Nm.x),
                            "y": float(r.torque_Nm.y),
                            "z": float(r.torque_Nm.z),
                        },
                        "constraint_error": float(r.constraint_error),
                    })
                return out
            finally:
                lib.realis_sim_free_reactions(r_ptr, r_count.value)

        def capture_frame() -> Tuple[Dict[str, Any], float, float, float]:
            nonlocal total_contacts
            raw = lib.realis_sim_get_frame(sim)
            try:
                states = []
                for i in range(raw.body_count):
                    b = raw.bodies[i]
                    rx, ry, rz = _quat_to_euler_xyz(b.orientation)
                    states.append({
                        "id": b.id.decode("utf-8") if b.id else "",
                        "position": {"x": float(b.position.x), "y": float(b.position.y), "z": float(b.position.z)},
                        "rotation": {"x": rx, "y": ry, "z": rz},
                        "linear_velocity": {"x": float(b.linear_velocity.x), "y": float(b.linear_velocity.y), "z": float(b.linear_velocity.z)},
                        "angular_velocity": {"x": float(b.angular_velocity.x), "y": float(b.angular_velocity.y), "z": float(b.angular_velocity.z)},
                        "force": {"x": float(b.force.x), "y": float(b.force.y), "z": float(b.force.z)},
                    })
                contacts = []
                for i in range(raw.contact_count):
                    c = raw.contacts[i]
                    contacts.append({
                        "id_a": c.body_a.decode("utf-8") if c.body_a else "",
                        "id_b": c.body_b.decode("utf-8") if c.body_b else "",
                        "point": {"x": round(float(c.point.x), 4), "y": round(float(c.point.y), 4), "z": round(float(c.point.z), 4)},
                    })
                total_contacts += len(contacts)
                ke = float(raw.kinetic_energy)
                pe = float(raw.potential_energy)
                tot = float(raw.energy)
                frame_dict = {
                    "time": round(float(raw.time), 6),
                    "states": states,
                    "contacts": contacts,
                    "reactions": capture_reactions_list(),
                    "energy": {"kinetic": ke, "potential": pe, "total": tot},
                }
                return frame_dict, ke, pe, tot
            finally:
                lib.realis_sim_free_frame(raw)

        # Record initial t = 0 frame before stepping.
        f0, last_ke, last_pe, initial_energy = capture_frame()
        frames.append(f0)
        last_total = initial_energy

        diverged_reported = False
        for step_idx in range(steps):
            status = lib.realis_sim_step_checked(sim)
            if status == REALIS_ERR_DIVERGED:
                if not diverged_reported:
                    warnings.append(
                        f"C++ engine detected diverged/non-finite state at step {step_idx + 1}."
                    )
                    diverged_reported = True
            elif status != REALIS_OK:
                raise RuntimeError(f"realis_sim_step_checked failed with status {status} at step {step_idx + 1}.")
            fi, last_ke, last_pe, last_total = capture_frame()
            frames.append(fi)

        st = lib.realis_sim_get_state(sim)
        try:
            for i in range(st.warning_count):
                if st.warnings[i]:
                    warnings.append(st.warnings[i].decode("utf-8", errors="replace"))
        finally:
            lib.realis_sim_free_state(st)

        if not lib.realis_sim_validate(sim):
            warnings.append("C++ engine validation detected non-finite body state.")

        if abs(initial_energy) > 1e-9:
            drift_percent = abs(last_total - initial_energy) / abs(initial_energy) * 100.0
        else:
            drift_percent = 0.0

        return {
            "frames": frames,
            "energy_drift": round(drift_percent, 4),
            "contacts_count": total_contacts,
            "energy": {
                "kinetic": last_ke,
                "potential": last_pe,
                "total": last_total,
                "drift_percent": round(drift_percent, 4),
            },
            "engine_used": "cpp_realis_core",
            "abi_info": cpp_api_info(),
            "warnings": warnings,
        }
    finally:
        lib.realis_sim_destroy(sim)
