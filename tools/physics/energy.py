"""Energy tracking for the REALIS Python physics engine.

Computes translational + rotational kinetic energy and signed gravitational
potential energy across dynamic bodies only (`is_static` bodies are excluded),
plus percentage drift against the initial total mechanical energy.
"""


def _body_inertia_diag(b):
    m = b["mass"]
    if b.get("geo_type") == "sphere":
        r = b.get("radius") or max(b.get("half_x", 0.5), 1e-4)
        i = 0.4 * m * r * r
        return (i, i, i)
    w = 2.0 * (b.get("half_x") or 0.5)
    h = 2.0 * (b.get("half_y") or 0.5)
    d = 2.0 * (b.get("half_z") or 0.5)
    return (
        (1.0 / 12.0) * m * (h * h + d * d),
        (1.0 / 12.0) * m * (w * w + d * d),
        (1.0 / 12.0) * m * (w * w + h * h),
    )


def compute_energy(bodies, gravity):
    """Return (kinetic, potential, total) in Joules for dynamic bodies.

    `gravity` may be either a scalar `gravity_y` (e.g. -9.81) or a 3-tuple
    `(gx, gy, gz)` in m/s². Potential energy uses U = -m (g · p) with zero
    reference at the origin so conservation holds for both positive and
    negative coordinates.
    """
    if isinstance(gravity, (tuple, list)):
        gx, gy, gz = float(gravity[0]), float(gravity[1]), float(gravity[2])
    else:
        gx, gy, gz = 0.0, float(gravity), 0.0

    ke = 0.0
    pe = 0.0

    for b in bodies:
        if b.get("is_static") or b.get("inv_mass", 0.0) <= 0.0:
            continue

        m = b["mass"]
        v2 = b["vx"] ** 2 + b["vy"] ** 2 + b["vz"] ** 2
        ke += 0.5 * m * v2

        ix, iy, iz = _body_inertia_diag(b)
        wx, wy, wz = b.get("wx", 0.0), b.get("wy", 0.0), b.get("wz", 0.0)
        ke += 0.5 * (ix * wx * wx + iy * wy * wy + iz * wz * wz)

        pe += -m * (gx * b["px"] + gy * b["py"] + gz * b["pz"])

    total = ke + pe
    return ke, pe, total


def energy_summary(bodies, gravity, initial_total=None):
    """Return energy telemetry dict for the simulation summary."""
    ke, pe, total = compute_energy(bodies, gravity)

    drift = 0.0
    if initial_total is not None and abs(initial_total) > 1e-9:
        drift = abs(total - initial_total) / abs(initial_total) * 100.0

    return {
        "kinetic": round(ke, 4),
        "potential": round(pe, 4),
        "total": round(total, 4),
        "drift_percent": round(drift, 4),
    }
