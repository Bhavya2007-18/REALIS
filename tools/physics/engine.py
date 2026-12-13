"""Main simulation loop for the REALIS Python reference physics engine.

Integrates bodies with gravity and forces, resolves collisions and
constraints each sub-step, and emits SimulationFrame-compatible dicts
(`{time, states, contacts, energy}`) plus accurate energy-drift tracking
and solver provenance.
"""

import math

from .collision import detect_collisions
from .constraints import solve_constraints
from .energy import compute_energy, energy_summary


def _normalize_object(obj):
    """Convert a SimulationRequest-style object dict into an internal body dict."""
    geom = obj.get("geometry") or {}
    geo = geom.get("position") or {}
    rot = geom.get("rotation") or {}
    dim = geom.get("dimensions") or {}
    pos = obj.get("position") or {}
    phys = obj.get("physics") or {}
    gtype = geom.get("type", obj.get("type", "box"))

    px = float(geo.get("x", pos.get("x", 0.0)))
    py = float(geo.get("y", pos.get("y", 0.0)))
    pz = float(geo.get("z", pos.get("z", 0.0)))

    rx = float(rot.get("x", 0.0))
    ry = float(rot.get("y", 0.0))
    rz = float(rot.get("z", 0.0))

    init_v = phys.get("initial_velocity") or {}
    init_w = phys.get("initial_angular_velocity") or {}
    vx = float(init_v.get("x", 0.0))
    vy = float(init_v.get("y", 0.0))
    vz = float(init_v.get("z", 0.0))
    wx = float(init_w.get("x", 0.0))
    wy = float(init_w.get("y", 0.0))
    wz = float(init_w.get("z", 0.0))

    mass = float(phys.get("mass", 1.0))
    is_static = bool(phys.get("is_static", False))
    restitution = float(phys.get("restitution", 0.3))
    friction = float(phys.get("friction", 0.3))

    dim_x = float(dim.get("x", 1.0))
    dim_y = float(dim.get("y", 1.0))
    dim_z = float(dim.get("z", 1.0))
    half_x = dim_x * 0.5
    half_y = dim_y * 0.5
    half_z = dim_z * 0.5
    # Sphere dimensions are diameter (x = 2r) in canonical scene, or positive radius fallback.
    radius = half_x if gtype == "sphere" else 0.0

    return {
        "id": obj["id"],
        "px": px, "py": py, "pz": pz,
        "vx": vx, "vy": vy, "vz": vz,
        "wx": wx, "wy": wy, "wz": wz,
        "rx": rx, "ry": ry, "rz": rz,
        "mass": 0.0 if is_static else mass,
        "inv_mass": 0.0 if is_static or mass <= 1e-4 else 1.0 / mass,
        "is_static": is_static,
        "restitution": restitution,
        "friction": friction,
        "geo_type": gtype,
        "radius": radius,
        "half_x": half_x, "half_y": half_y, "half_z": half_z,
        "fnet_x": 0.0, "fnet_y": 0.0, "fnet_z": 0.0,
    }


def _normalize_constraint(con):
    def to_tuple(v):
        if v is None:
            return None
        if isinstance(v, (list, tuple)):
            return tuple(float(x) for x in v[:3])
        if isinstance(v, dict):
            return (float(v.get("x", 0.0)), float(v.get("y", 0.0)), float(v.get("z", 0.0)))
        return None

    return {
        "id": con.get("id", ""),
        "type": con.get("type", "distance"),
        "target_a": con.get("target_a"),
        "target_b": con.get("target_b"),
        "distance": float(con.get("distance") or 0.0),
        "pivot_a": to_tuple(con.get("pivot_a")),
        "pivot_b": to_tuple(con.get("pivot_b")),
        "axis": to_tuple(con.get("axis")),
        "motor_enabled": bool(con.get("motor_enabled", False)),
        "target_velocity": float(con.get("target_velocity") or 0.0),
        "max_force": float(con.get("max_force") or 1000.0),
        "min_limit": con.get("min_limit"),
        "max_limit": con.get("max_limit"),
        "angle_limit": con.get("angle_limit"),
    }


def _snapshot_frame(t, bodies, gravity_tuple, frame_contacts, sub):
    ke, pe, total = compute_energy(bodies, gravity_tuple)
    states = [{
        "id": b["id"],
        "position": {"x": b["px"], "y": b["py"], "z": b["pz"]},
        "rotation": {"x": b["rx"], "y": b["ry"], "z": b["rz"]},
        "linear_velocity": {"x": b["vx"], "y": b["vy"], "z": b["vz"]},
        "angular_velocity": {"x": b["wx"], "y": b["wy"], "z": b["wz"]},
        "force": {
            "x": b["fnet_x"] / sub,
            "y": b["fnet_y"] / sub,
            "z": b["fnet_z"] / sub,
        },
    } for b in bodies]

    contacts_out = [{
        "id_a": c["a"],
        "id_b": c["b"],
        "point": {
            "x": round(c["point"][0], 4),
            "y": round(c["point"][1], 4),
            "z": round(c["point"][2], 4),
        },
    } for c in frame_contacts]

    return {
        "time": round(t, 6),
        "states": states,
        "contacts": contacts_out,
        "energy": {
            "kinetic": round(ke, 6),
            "potential": round(pe, 6),
            "total": round(total, 6),
        },
    }, ke, pe, total


def simulate(objects, constraints=None, *, time_step=0.01, duration=2.0,
             gravity=(0.0, -9.81, 0.0), point_gravity=None, sub_steps=4,
             air_resistance=0.0):
    """Run the simulation and return a dict with frames, energy, and provenance."""
    constraints = constraints or []
    bodies = [_normalize_object(o) for o in objects]
    cons = [_normalize_constraint(c) for c in constraints]

    gx, gy, gz = float(gravity[0]), float(gravity[1]), float(gravity[2])
    gravity_tuple = (gx, gy, gz)
    dt = float(time_step)
    sub = max(1, int(sub_steps))
    sub_dt = dt / sub

    pg_center = None
    pg_strength = 0.0
    if point_gravity:
        c = point_gravity.get("center", {})
        pg_center = (float(c.get("x", 0.0)), float(c.get("y", 0.0)), float(c.get("z", 0.0)))
        pg_strength = float(point_gravity.get("strength", 0.0))

    ar = float(air_resistance or 0.0)
    steps = max(0, int(round(duration / dt)))
    frames = []
    all_contacts = []
    warnings = []

    # Record initial t = 0 state BEFORE stepping.
    f0, _, _, initial_energy = _snapshot_frame(0.0, bodies, gravity_tuple, [], 1)
    frames.append(f0)
    final_energy = initial_energy

    for step_i in range(1, steps + 1):
        t = step_i * dt
        frame_contacts = []

        for b in bodies:
            b["fnet_x"], b["fnet_y"], b["fnet_z"] = 0.0, 0.0, 0.0

        for _ in range(sub):
            for b in bodies:
                if b["is_static"]:
                    continue

                if pg_center and pg_strength > 0.0:
                    dx = pg_center[0] - b["px"]
                    dy = pg_center[1] - b["py"]
                    dz = pg_center[2] - b["pz"]
                    dist_sq = dx * dx + dy * dy + dz * dz
                    dist = math.sqrt(dist_sq) if dist_sq > 0.01 else 0.1
                    force = pg_strength / dist_sq if dist_sq > 0.1 else 0.0
                    ax = force * dx / dist / b["mass"]
                    ay = force * dy / dist / b["mass"]
                    az = force * dz / dist / b["mass"]
                else:
                    ax, ay, az = gx, gy, gz

                b["fnet_x"] += ax * b["mass"]
                b["fnet_y"] += ay * b["mass"]
                b["fnet_z"] += az * b["mass"]

                b["vx"] += ax * sub_dt
                b["vy"] += ay * sub_dt
                b["vz"] += az * sub_dt

                if ar > 0.0:
                    damp = max(0.0, 1.0 - ar * sub_dt)
                    b["vx"] *= damp
                    b["vy"] *= damp
                    b["vz"] *= damp

                vmax = 500.0
                for key in ("vx", "vy", "vz"):
                    v = b[key]
                    if not math.isfinite(v):
                        b[key] = 0.0
                        warnings.append(f"Body {b['id']}: non-finite velocity reset")
                    elif v > vmax:
                        b[key] = vmax
                    elif v < -vmax:
                        b[key] = -vmax

                b["px"] += b["vx"] * sub_dt
                b["py"] += b["vy"] * sub_dt
                b["pz"] += b["vz"] * sub_dt

                b["rx"] += b["wx"] * sub_dt
                b["ry"] += b["wy"] * sub_dt
                b["rz"] += b["wz"] * sub_dt

            contacts = detect_collisions(bodies)
            if contacts:
                all_contacts.extend(contacts)
                frame_contacts = contacts

            if cons:
                solve_constraints(cons, bodies, iterations=4, dt=sub_dt)

        frame, _, _, final_energy = _snapshot_frame(t, bodies, gravity_tuple, frame_contacts, sub)
        frames.append(frame)

    if abs(initial_energy) > 1e-9:
        drift_percent = abs(final_energy - initial_energy) / abs(initial_energy) * 100.0
    else:
        drift_percent = 0.0

    summary = energy_summary(bodies, gravity_tuple, initial_energy)
    return {
        "frames": frames,
        "energy_drift": round(drift_percent, 4),
        "contacts_count": len(all_contacts),
        "energy": summary,
        "engine_used": "python_reference_v0.2",
        "warnings": warnings,
    }
