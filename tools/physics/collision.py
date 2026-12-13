"""Collision detection and impulse resolution for the REALIS Python physics engine.

Uses AABB overlap tests (with unified half-extents for both spheres and boxes)
to compute contact normal, penetration depth, surface contact point, velocity
impulse (restitution + Coulomb friction), and Baumgarte positional projection.
"""

import math

_EPS = 1e-8


def _sphere_aabb_radius(body):
    """Effective half-extents for a sphere treated as an AABB for collision."""
    r = body.get("radius", 0.0) or 0.0
    return r, r, r


def _half_extents(body):
    if body["geo_type"] == "sphere":
        rx, ry, rz = _sphere_aabb_radius(body)
    else:
        rx = body.get("half_x", 0.0) or 0.0
        ry = body.get("half_y", 0.0) or 0.0
        rz = body.get("half_z", 0.0) or 0.0
    return rx, ry, rz


def _aabb_overlap(a, b):
    ax, ay, az = _half_extents(a)
    bx, by, bz = _half_extents(b)
    return not (
        a["px"] + ax <= b["px"] - bx or
        a["px"] - ax >= b["px"] + bx or
        a["py"] + ay <= b["py"] - by or
        a["py"] - ay >= b["py"] + by or
        a["pz"] + az <= b["pz"] - bz or
        a["pz"] - az >= b["pz"] + bz
    )


def _penetration_depth(a, b, axis):
    """Axis-aligned penetration depth on one axis; positive means overlap."""
    ha, hb = _half_extents(a)[axis], _half_extents(b)[axis]
    if axis == 0:
        return (ha + hb) - abs(a["px"] - b["px"])
    if axis == 1:
        return (ha + hb) - abs(a["py"] - b["py"])
    return (ha + hb) - abs(a["pz"] - b["pz"])


def _contact_normal(a, b, axis):
    """Outward normal from b towards a along the given axis."""
    if axis == 0:
        n = 1.0 if a["px"] >= b["px"] else -1.0
        return (n, 0.0, 0.0)
    if axis == 1:
        n = 1.0 if a["py"] >= b["py"] else -1.0
        return (0.0, n, 0.0)
    n = 1.0 if a["pz"] >= b["pz"] else -1.0
    return (0.0, 0.0, n)


def _contact_point(a, b, axis, normal):
    """Contact point on the shared contact plane along the collision axis."""
    nx, ny, nz = normal
    ha = _half_extents(a)
    hb = _half_extents(b)
    if axis == 0:
        cx = 0.5 * ((a["px"] - nx * ha[0]) + (b["px"] + nx * hb[0]))
        return (cx, 0.5 * (a["py"] + b["py"]), 0.5 * (a["pz"] + b["pz"]))
    if axis == 1:
        cy = 0.5 * ((a["py"] - ny * ha[1]) + (b["py"] + ny * hb[1]))
        return (0.5 * (a["px"] + b["px"]), cy, 0.5 * (a["pz"] + b["pz"]))
    cz = 0.5 * ((a["pz"] - nz * ha[2]) + (b["pz"] + nz * hb[2]))
    return (0.5 * (a["px"] + b["px"]), 0.5 * (a["py"] + b["py"]), cz)


def detect_collisions(bodies):
    """Detect and resolve collisions for all overlapping body pairs."""
    contacts = []
    n = len(bodies)
    for i in range(n):
        a = bodies[i]
        for j in range(i + 1, n):
            b = bodies[j]
            if a["is_static"] and b["is_static"]:
                continue
            if not _aabb_overlap(a, b):
                continue

            axs = _half_extents(a)
            bxs = _half_extents(b)
            if (axs[0] == 0 and axs[1] == 0 and axs[2] == 0) or (
                bxs[0] == 0 and bxs[1] == 0 and bxs[2] == 0
            ):
                continue

            depths = [
                (0, _penetration_depth(a, b, 0)),
                (1, _penetration_depth(a, b, 1)),
                (2, _penetration_depth(a, b, 2)),
            ]
            depths = [d for d in depths if d[1] >= 0.0]
            if not depths:
                continue

            axis, depth = min(depths, key=lambda d: d[1])
            normal = _contact_normal(a, b, axis)
            point = _contact_point(a, b, axis, normal)

            contacts.append({
                "a": a["id"],
                "b": b["id"],
                "normal": normal,
                "depth": depth,
                "point": point,
            })

            _resolve_contact(a, b, normal, depth)
    return contacts


def _resolve_contact(a, b, normal, depth):
    """Apply velocity impulse (if approaching) and positional correction."""
    nx, ny, nz = normal
    inv_a = a["inv_mass"]
    inv_b = b["inv_mass"]
    inv_sum = inv_a + inv_b
    if inv_sum < _EPS:
        return

    rvx = a["vx"] - b["vx"]
    rvy = a["vy"] - b["vy"]
    rvz = a["vz"] - b["vz"]
    vel_along_normal = rvx * nx + rvy * ny + rvz * nz

    if vel_along_normal < 0.0:
        e = min(a.get("restitution", 0.3) or 0.0, b.get("restitution", 0.3) or 0.0)
        j = -(1.0 + e) * vel_along_normal / inv_sum
        jx, jy, jz = j * nx, j * ny, j * nz

        a["vx"] += inv_a * jx
        a["vy"] += inv_a * jy
        a["vz"] += inv_a * jz
        b["vx"] -= inv_b * jx
        b["vy"] -= inv_b * jy
        b["vz"] -= inv_b * jz

        # Coulomb tangential friction impulse
        tx = rvx - vel_along_normal * nx
        ty = rvy - vel_along_normal * ny
        tz = rvz - vel_along_normal * nz
        t_len = math.sqrt(tx * tx + ty * ty + tz * tz)
        if t_len > _EPS:
            mu = min(a.get("friction", 0.3) or 0.0, b.get("friction", 0.3) or 0.0)
            jt = -t_len / inv_sum
            jt = max(-mu * abs(j), min(mu * abs(j), jt))
            fx, fy, fz = tx / t_len * jt, ty / t_len * jt, tz / t_len * jt
            a["vx"] += inv_a * fx
            a["vy"] += inv_a * fy
            a["vz"] += inv_a * fz
            b["vx"] -= inv_b * fx
            b["vy"] -= inv_b * fy
            b["vz"] -= inv_b * fz

    # Always apply Baumgarte-slop positional separation when penetrating.
    slop = 0.002
    correction = max(depth - slop, 0.0) / inv_sum * 0.4
    if correction > 0.0:
        cx, cy, cz = nx * correction, ny * correction, nz * correction
        a["px"] += inv_a * cx
        a["py"] += inv_a * cy
        a["pz"] += inv_a * cz
        b["px"] -= inv_b * cx
        b["py"] -= inv_b * cy
        b["pz"] -= inv_b * cz
