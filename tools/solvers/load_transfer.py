"""Dual-Mode Multibody-to-FEM Load-Transfer Subsystem (Stage 4 Task 10, Review Focus #4).

Transforms authoritative native C++ (`cpp_realis_core`) joint reaction time histories
into component local CAD coordinates and builds physically meaningful bearing-pressure
boundary conditions for CalculiX structural FEM:

1. `pinned_bore_quasistatic` (default):
   Constrains the wristpin bore (`small_end_bore`) and applies half-bore cosine
   bearing pressure + reaction moment on the crankpin bore (`big_end_bore`).
2. `self_equilibrated_inertia_relief` (toggleable):
   Applies reaction loads on BOTH bores plus D'Alembert inertial body acceleration
   (`-a_local`, `-alpha_local`) with statically determinate 3-2-1 weak-spring
   stabilization (`R_spring < 1e-4` equilibrium verification).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

LoadTransferMode = Literal["pinned_bore_quasistatic", "self_equilibrated_inertia_relief"]
DistributionModel = Literal["cosine_half_bore", "kinematic_coupling"]

AUTHORITATIVE_ENGINE_NAMES = frozenset({"cpp_realis_core"})


@dataclass
class BearingLoad:
    surface_name: str
    force_local_N: List[float]
    torque_local_Nm: List[float]
    distribution_model: DistributionModel = "cosine_half_bore"
    bore_center_local_m: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    bore_axis_local: List[float] = field(default_factory=lambda: [0.0, 0.0, 1.0])

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LoadCase:
    case_id: str
    mode: LoadTransferMode
    crank_angle_rad: float
    sim_time_s: float
    bore_loads: List[BearingLoad]
    constrained_bores: List[str]
    inertial_body_accel_mps2: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    inertial_ang_accel_rads2: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    stabilization_321_enabled: bool = False
    reference_frame: str = "component_local_cad"
    assumptions: List[str] = field(default_factory=list)
    source_engine: str = "cpp_realis_core"
    equilibrium_check_R_F: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _rotation_matrix_xyz(rx: float, ry: float, rz: float) -> Tuple[Tuple[float, float, float], ...]:
    """Compute R = Rz(rz) * Ry(ry) * Rx(rx) matching cpp_bridge Euler XYZ convention."""
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    return (
        (cy * cz, cz * sx * sy - cx * sz, cx * cz * sy + sx * sz),
        (cy * sz, cx * cz + sx * sy * sz, cx * sy * sz - cz * sx),
        (-sy, cy * sx, cx * cy),
    )


def world_to_local(vec_world: Sequence[float], euler_xyz: Sequence[float]) -> List[float]:
    """Transform a world-frame vector into component local frame using R^T * v."""
    R = _rotation_matrix_xyz(float(euler_xyz[0]), float(euler_xyz[1]), float(euler_xyz[2]))
    vx, vy, vz = float(vec_world[0]), float(vec_world[1]), float(vec_world[2])
    return [
        R[0][0] * vx + R[1][0] * vy + R[2][0] * vz,
        R[0][1] * vx + R[1][1] * vy + R[2][1] * vz,
        R[0][2] * vx + R[1][2] * vy + R[2][2] * vz,
    ]


def _vec_mag(v: Sequence[float]) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _normalize(v: Sequence[float], fallback: Tuple[float, float, float] = (0.0, 0.0, 1.0)) -> List[float]:
    m = _vec_mag(v)
    if m <= 1e-12:
        return list(fallback)
    return [v[0] / m, v[1] / m, v[2] / m]


def distribute_cosine_half_bore(
    bore_nodes: Sequence[Tuple[int, Sequence[float]]],
    force_local_N: Sequence[float],
    bore_center_local_m: Sequence[float] = (0.0, 0.0, 0.0),
    bore_axis_local: Sequence[float] = (0.0, 0.0, 1.0),
) -> Dict[int, List[float]]:
    """Distribute resultant force over the loaded half-bore using p(phi) = p0 * cos(phi).

    - Nodes on the unloaded half-bore (`n_i . u_load <= 0`) receive EXACTLY zero force
      (no unphysical tension on the unloaded side of a pin bore).
    - Nodes on the loaded half-bore (`n_i . u_load > 0`) receive cosine-weighted forces
      normalized so `sum(f_i) == force_local_N` to machine precision (`R_F < 1e-12`).
    """
    if not bore_nodes:
        raise ValueError("bore_nodes must be non-empty.")

    fx, fy, fz = float(force_local_N[0]), float(force_local_N[1]), float(force_local_N[2])
    f_mag = math.sqrt(fx * fx + fy * fy + fz * fz)
    if f_mag <= 1e-15:
        return {int(nid): [0.0, 0.0, 0.0] for nid, _ in bore_nodes}

    ax = _normalize(bore_axis_local, (0.0, 0.0, 1.0))
    f_dot_a = fx * ax[0] + fy * ax[1] + fz * ax[2]
    f_rad = [fx - f_dot_a * ax[0], fy - f_dot_a * ax[1], fz - f_dot_a * ax[2]]
    f_rad_mag = _vec_mag(f_rad)
    u_load = _normalize(f_rad, (1.0, 0.0, 0.0)) if f_rad_mag > 1e-12 else None

    cx, cy, cz = float(bore_center_local_m[0]), float(bore_center_local_m[1]), float(bore_center_local_m[2])
    weights: List[Tuple[int, float]] = []
    total_w = 0.0

    for nid, pt in bore_nodes:
        rx = float(pt[0]) - cx
        ry = float(pt[1]) - cy
        rz = float(pt[2]) - cz
        r_dot_a = rx * ax[0] + ry * ax[1] + rz * ax[2]
        r_perp = [rx - r_dot_a * ax[0], ry - r_dot_a * ax[1], rz - r_dot_a * ax[2]]
        r_mag = _vec_mag(r_perp)
        if u_load is None:
            w = 1.0
        elif r_mag <= 1e-12:
            w = 0.0
        else:
            cos_phi = (r_perp[0] * u_load[0] + r_perp[1] * u_load[1] + r_perp[2] * u_load[2]) / r_mag
            w = cos_phi if cos_phi > 0.0 else 0.0
        weights.append((int(nid), w))
        total_w += w

    if total_w <= 1e-12:
        raise ValueError("No bore nodes lie on the loaded half-bore arc; verify bore geometry and center.")

    nodal_forces: Dict[int, List[float]] = {}
    for nid, w in weights:
        if w <= 0.0:
            nodal_forces[nid] = [0.0, 0.0, 0.0]
        else:
            frac = w / total_w
            nodal_forces[nid] = [fx * frac, fy * frac, fz * frac]
    return nodal_forces


def verify_nodal_force_equilibrium(
    nodal_forces: Dict[int, Sequence[float]],
    expected_force_N: Sequence[float],
    F_scale: float = 1e-6,
) -> float:
    """Compute scale-normalized residual R_F = ||sum(f_i) - F_expected|| / max(||F_expected||, F_scale)."""
    sx = sum(float(v[0]) for v in nodal_forces.values())
    sy = sum(float(v[1]) for v in nodal_forces.values())
    sz = sum(float(v[2]) for v in nodal_forces.values())
    ex, ey, ez = float(expected_force_N[0]), float(expected_force_N[1]), float(expected_force_N[2])
    err = math.sqrt((sx - ex) ** 2 + (sy - ey) ** 2 + (sz - ez) ** 2)
    denom = max(math.sqrt(ex * ex + ey * ey + ez * ez), F_scale)
    return err / denom


def extract_peak_load_cases(
    sim_result: Dict[str, Any],
    *,
    body_id: str = "conrod",
    joint_map: Optional[Dict[str, Dict[str, Any]]] = None,
    mode: LoadTransferMode = "pinned_bore_quasistatic",
    body_mass_kg: Optional[float] = None,
    crank_body_id: str = "crank",
    gravity_world_mps2: Sequence[float] = (0.0, -9.81, 0.0),
) -> List[LoadCase]:
    """Extract peak axial tension, compression, and bending load cases from authoritative multibody output.

    Args:
        sim_result: Response dictionary from `simulate_cpp` (`engine_used == "cpp_realis_core"`).
        body_id: Target structural component body ID (e.g. `"conrod"`).
        joint_map: Maps joint_id -> `{"surface": "big_end_bore", "sign": +1|-1, "center_local_m": [...]}`
            where `sign = +1` when `body_id` is `body_a` of the joint and `-1` when `body_id` is `body_b`.
        mode: `"pinned_bore_quasistatic"` (default) or `"self_equilibrated_inertia_relief"`.
    """
    engine_used = str(sim_result.get("engine_used", ""))
    if engine_used not in AUTHORITATIVE_ENGINE_NAMES:
        raise ValueError(
            f"FEM load transfer requires authoritative native C++ reactions (engine_used='cpp_realis_core'); "
            f"refusing unverified source '{engine_used}'."
        )

    if mode not in ("pinned_bore_quasistatic", "self_equilibrated_inertia_relief"):
        raise ValueError(f"Unsupported load transfer mode: {mode!r}")

    frames = sim_result.get("frames") or []
    if not frames:
        raise ValueError("Simulation result contains no frames.")

    jmap = joint_map or {
        "j_crank_rod": {"surface": "big_end_bore", "sign": 1.0, "center_local_m": [-0.075, 0.0, 0.0]},
        "j_rod_piston": {"surface": "small_end_bore", "sign": -1.0, "center_local_m": [0.075, 0.0, 0.0]},
    }

    records: List[Dict[str, Any]] = []
    for idx, frame in enumerate(frames):
        states = {s["id"]: s for s in (frame.get("states") or [])}
        if body_id not in states:
            continue
        body_st = states[body_id]
        rot = body_st.get("rotation") or {"x": 0.0, "y": 0.0, "z": 0.0}
        euler = (float(rot["x"]), float(rot["y"]), float(rot["z"]))

        crank_angle = 0.0
        if crank_body_id in states:
            crot = states[crank_body_id].get("rotation") or {}
            crank_angle = float(crot.get("z", 0.0))

        rx_by_id = {r["id"]: r for r in (frame.get("reactions") or [])}
        local_loads: Dict[str, Tuple[List[float], List[float], List[float]]] = {}
        for jid, jcfg in jmap.items():
            if jid not in rx_by_id:
                continue
            r = rx_by_id[jid]
            sgn = float(jcfg.get("sign", 1.0))
            fw = [sgn * float(r["force_N"]["x"]), sgn * float(r["force_N"]["y"]), sgn * float(r["force_N"]["z"])]
            tw = [sgn * float(r["torque_Nm"]["x"]), sgn * float(r["torque_Nm"]["y"]), sgn * float(r["torque_Nm"]["z"])]
            fl = world_to_local(fw, euler)
            tl = world_to_local(tw, euler)
            local_loads[jcfg["surface"]] = (fl, tl, list(jcfg.get("center_local_m", [0.0, 0.0, 0.0])))

        if not local_loads:
            continue

        # Finite-difference acceleration (central interior, one-sided on first/last frames)
        accel_local = [0.0, 0.0, 0.0]
        ang_accel_local = [0.0, 0.0, 0.0]
        if len(frames) >= 2:
            i0 = max(0, idx - 1)
            i1 = min(len(frames) - 1, idx + 1)
            prev_s = {s["id"]: s for s in (frames[i0].get("states") or [])}.get(body_id)
            next_s = {s["id"]: s for s in (frames[i1].get("states") or [])}.get(body_id)
            dt_span = float(frames[i1]["time"]) - float(frames[i0]["time"])
            if prev_s and next_s and dt_span > 1e-9:
                av = [
                    (float(next_s["linear_velocity"][ax]) - float(prev_s["linear_velocity"][ax])) / dt_span
                    for ax in ("x", "y", "z")
                ]
                aa = [
                    (float(next_s["angular_velocity"][ax]) - float(prev_s["angular_velocity"][ax])) / dt_span
                    for ax in ("x", "y", "z")
                ]
                accel_local = world_to_local(av, euler)
                ang_accel_local = world_to_local(aa, euler)

        g_local = world_to_local(gravity_world_mps2, euler)

        primary_surface = "big_end_bore" if "big_end_bore" in local_loads else next(iter(local_loads.keys()))
        f_primary = local_loads[primary_surface][0]
        records.append({
            "frame_idx": idx,
            "time_s": float(frame["time"]),
            "crank_angle_rad": crank_angle,
            "local_loads": local_loads,
            "axial_fx": f_primary[0],
            "transverse_fy": abs(f_primary[1]),
            "accel_local": accel_local,
            "ang_accel_local": ang_accel_local,
            "g_local": g_local,
        })

    if not records:
        raise ValueError(f"No matching joint reactions found for body '{body_id}' across frames.")

    # Select peak tension (max +Fx), peak compression (min Fx), and peak transverse bending (max |Fy|)
    candidates = [
        ("peak_compression", min(records, key=lambda r: r["axial_fx"])),
        ("peak_tension", max(records, key=lambda r: r["axial_fx"])),
        ("peak_bending", max(records, key=lambda r: r["transverse_fy"])),
    ]

    load_cases: List[LoadCase] = []
    seen_frames = set()
    for label, rec in candidates:
        if rec["frame_idx"] in seen_frames and len(load_cases) > 0:
            continue
        seen_frames.add(rec["frame_idx"])

        bore_loads: List[BearingLoad] = []
        constrained: List[str] = []
        assumptions: List[str] = [
            "Linear-elastic isotropic quasi-static structural evaluation at selected dynamic snapshot.",
            "Half-bore cosine bearing pressure distribution p(phi) = p0 cos(phi) over loaded 180-degree arc (zero tension on unloaded arc).",
            "Does not account for fatigue life, thermal expansion, clearance impact, or nonlinear contact plasticity.",
        ]

        if mode == "pinned_bore_quasistatic":
            constrained = ["small_end_bore"] if "small_end_bore" in rec["local_loads"] else []
            for surf, (fl, tl, ctr) in rec["local_loads"].items():
                if surf in constrained:
                    continue
                bore_loads.append(BearingLoad(
                    surface_name=surf,
                    force_local_N=fl,
                    torque_local_Nm=tl,
                    distribution_model="cosine_half_bore",
                    bore_center_local_m=ctr,
                ))
            assumptions.append("Pinned-bore quasi-static boundary condition: small_end_bore fixed against translation.")
            stab_321 = False
            inertial_a = [0.0, 0.0, 0.0]
            inertial_alpha = [0.0, 0.0, 0.0]
            eq_rf = None
        else:
            # Self-equilibrated inertia-relief mode: load BOTH bores + D'Alembert body acceleration + 3-2-1 springs
            for surf, (fl, tl, ctr) in rec["local_loads"].items():
                bore_loads.append(BearingLoad(
                    surface_name=surf,
                    force_local_N=fl,
                    torque_local_Nm=tl,
                    distribution_model="cosine_half_bore",
                    bore_center_local_m=ctr,
                ))
            constrained = []
            stab_321 = True
            # D'Alembert body force per unit mass in local frame: g_local - a_local
            inertial_a = [rec["g_local"][i] - rec["accel_local"][i] for i in range(3)]
            inertial_alpha = [-a for a in rec["ang_accel_local"]]
            assumptions.append(
                "Self-equilibrated inertia-relief mode: both bores loaded with D'Alembert body forces "
                "and statically determinate 3-2-1 weak springs (requires R_spring < 1e-4)."
            )
            eq_rf = None
            if body_mass_kg and body_mass_kg > 0.0:
                net_f = [
                    sum(bl.force_local_N[i] for bl in bore_loads) + body_mass_kg * inertial_a[i]
                    for i in range(3)
                ]
                f_ref = max(
                    max((_vec_mag(bl.force_local_N) for bl in bore_loads), default=0.0),
                    body_mass_kg * _vec_mag(inertial_a),
                    1e-6,
                )
                eq_rf = _vec_mag(net_f) / f_ref

        load_cases.append(LoadCase(
            case_id=f"{body_id}_{label}_f{rec['frame_idx']}",
            mode=mode,
            crank_angle_rad=rec["crank_angle_rad"],
            sim_time_s=rec["time_s"],
            bore_loads=bore_loads,
            constrained_bores=constrained,
            inertial_body_accel_mps2=inertial_a,
            inertial_ang_accel_rads2=inertial_alpha,
            stabilization_321_enabled=stab_321,
            assumptions=assumptions,
            source_engine=engine_used,
            equilibrium_check_R_F=eq_rf,
        ))

    return load_cases
