"""Constraint solving (distance rods, hinge/revolute, fixed, slider/prismatic, spring).

Supports bilateral constraints, world-anchored joints (`target_b=None`),
rotation-aware local anchors, joint limits, and velocity-clamped motors.
"""

import math

_EPS = 1e-8


def _body_position(b):
    return (b["px"], b["py"], b["pz"])


def _apply_position(b, delta):
    b["px"] += delta[0]
    b["py"] += delta[1]
    b["pz"] += delta[2]


def _apply_impulse(a, b, impulse):
    """Apply equal and opposite linear impulse to both bodies safely."""
    if a is not None and a["inv_mass"] > 0.0:
        a["vx"] += a["inv_mass"] * impulse[0]
        a["vy"] += a["inv_mass"] * impulse[1]
        a["vz"] += a["inv_mass"] * impulse[2]
    if b is not None and b["inv_mass"] > 0.0:
        b["vx"] -= b["inv_mass"] * impulse[0]
        b["vy"] -= b["inv_mass"] * impulse[1]
        b["vz"] -= b["inv_mass"] * impulse[2]


def _rotate_euler_xyz(v, rx, ry, rz):
    x, y, z = v
    if abs(rx) > _EPS:
        cx, sx = math.cos(rx), math.sin(rx)
        y, z = cx * y - sx * z, sx * y + cx * z
    if abs(ry) > _EPS:
        cy, sy = math.cos(ry), math.sin(ry)
        x, z = cy * x + sy * z, -sy * x + cy * z
    if abs(rz) > _EPS:
        cz, sz = math.cos(rz), math.sin(rz)
        x, y = cz * x - sz * y, sz * x + cz * y
    return (x, y, z)


def _world_anchor(b, pivot):
    """Anchor point in world coordinates (body position + rotated local pivot)."""
    if pivot:
        rx, ry, rz = _rotate_euler_xyz(pivot, b.get("rx", 0.0), b.get("ry", 0.0), b.get("rz", 0.0))
        return (b["px"] + rx, b["py"] + ry, b["pz"] + rz)
    return _body_position(b)


def _normalize(v, fallback=(0.0, 0.0, 1.0)):
    mag = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if mag < _EPS:
        return fallback
    return (v[0] / mag, v[1] / mag, v[2] / mag)


def solve_distance(a, b, target_dist, pivot_a, pivot_b):
    """Solve a distance (rod) constraint between two anchored points."""
    if a is None and b is None:
        return
    pa = _world_anchor(a, pivot_a) if a else (pivot_a or (0.0, 0.0, 0.0))
    pb = _world_anchor(b, pivot_b) if b else (pivot_b or (0.0, 0.0, 0.0))

    dx = pb[0] - pa[0]
    dy = pb[1] - pa[1]
    dz = pb[2] - pa[2]
    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
    if dist < _EPS:
        return

    nx, ny, nz = dx / dist, dy / dist, dz / dist
    err = dist - target_dist

    inv_a = a["inv_mass"] if a else 0.0
    inv_b = b["inv_mass"] if b else 0.0
    inv_sum = inv_a + inv_b
    if inv_sum < _EPS:
        return

    movement = (err / inv_sum) * 0.8
    if a and inv_a > 0.0:
        _apply_position(a, (nx * movement * inv_a, ny * movement * inv_a, nz * movement * inv_a))
    if b and inv_b > 0.0:
        _apply_position(b, (-nx * movement * inv_b, -ny * movement * inv_b, -nz * movement * inv_b))

    rel_vx = (a["vx"] if a else 0.0) - (b["vx"] if b else 0.0)
    rel_vy = (a["vy"] if a else 0.0) - (b["vy"] if b else 0.0)
    rel_vz = (a["vz"] if a else 0.0) - (b["vz"] if b else 0.0)
    vel_along_n = rel_vx * nx + rel_vy * ny + rel_vz * nz
    impulse_mag = -vel_along_n / inv_sum
    _apply_impulse(a, b, (impulse_mag * nx, impulse_mag * ny, impulse_mag * nz))


def solve_hinge(a, b, pivot_a, pivot_b, axis=None, motor_enabled=False,
                target_velocity=0.0, max_force=1000.0, dt=0.01):
    """Revolute/hinge joint: keep anchors coincident and optionally drive axis motor."""
    if a is None and b is None:
        return
    # Coincident anchor position & relative linear velocity lock
    solve_fixed_point(a, b, pivot_a, pivot_b)

    ax = _normalize(axis or (0.0, 0.0, 1.0))

    # Project angular velocity onto the hinge axis (damp off-axis wobble)
    for body in (a, b):
        if body is None or body["inv_mass"] <= 0.0:
            continue
        w_along = body["wx"] * ax[0] + body["wy"] * ax[1] + body["wz"] * ax[2]
        body["wx"] = ax[0] * w_along
        body["wy"] = ax[1] * w_along
        body["wz"] = ax[2] * w_along

    if motor_enabled and a is not None and a["inv_mass"] > 0.0:
        w_a = a["wx"] * ax[0] + a["wy"] * ax[1] + a["wz"] * ax[2]
        w_b = (b["wx"] * ax[0] + b["wy"] * ax[1] + b["wz"] * ax[2]) if b else 0.0
        rel_w = w_a - w_b
        err_w = target_velocity - rel_w
        # Approximate scalar inertia I ~ 0.4 * m * r^2 (min 0.05)
        r = max(a.get("radius") or a.get("half_x") or 0.5, 0.1)
        inertia_a = max(0.05, 0.4 * a["mass"] * r * r)
        max_dw = (max_force * dt) / inertia_a
        dw = max(-max_dw, min(max_dw, err_w))
        a["wx"] += ax[0] * dw
        a["wy"] += ax[1] * dw
        a["wz"] += ax[2] * dw
        if b is not None and b["inv_mass"] > 0.0:
            rb = max(b.get("radius") or b.get("half_x") or 0.5, 0.1)
            inertia_b = max(0.05, 0.4 * b["mass"] * rb * rb)
            dw_b = dw * (inertia_a / inertia_b)
            b["wx"] -= ax[0] * dw_b
            b["wy"] -= ax[1] * dw_b
            b["wz"] -= ax[2] * dw_b


def solve_fixed_point(a, b, pivot_a, pivot_b):
    """Pin anchor_a and anchor_b to coincide in 3D space (handles d == 0)."""
    if a is None and b is None:
        return
    pa = _world_anchor(a, pivot_a) if a else (pivot_a or (0.0, 0.0, 0.0))
    pb = _world_anchor(b, pivot_b) if b else (pivot_b or (0.0, 0.0, 0.0))

    inv_a = a["inv_mass"] if a else 0.0
    inv_b = b["inv_mass"] if b else 0.0
    inv_sum = inv_a + inv_b
    if inv_sum < _EPS:
        return

    dx = pa[0] - pb[0]
    dy = pa[1] - pb[1]
    dz = pa[2] - pb[2]

    corr = 0.9
    m_a = (inv_a / inv_sum) * corr
    m_b = (inv_b / inv_sum) * corr
    if a and inv_a > 0.0:
        _apply_position(a, (-dx * m_a, -dy * m_a, -dz * m_a))
    if b and inv_b > 0.0:
        _apply_position(b, (dx * m_b, dy * m_b, dz * m_b))

    # Full 3D relative linear velocity cancellation (independent of displacement norm)
    rel_vx = (a["vx"] if a else 0.0) - (b["vx"] if b else 0.0)
    rel_vy = (a["vy"] if a else 0.0) - (b["vy"] if b else 0.0)
    rel_vz = (a["vz"] if a else 0.0) - (b["vz"] if b else 0.0)
    _apply_impulse(a, b, (-rel_vx / inv_sum, -rel_vy / inv_sum, -rel_vz / inv_sum))


def solve_fixed(a, b, pivot_a, pivot_b):
    """Fixed / weld joint: lock positions, linear velocities, and angular velocities."""
    solve_fixed_point(a, b, pivot_a, pivot_b)
    if a is not None and a["inv_mass"] > 0.0 and b is None:
        a["wx"], a["wy"], a["wz"] = 0.0, 0.0, 0.0
    elif a is not None and b is not None:
        if a["inv_mass"] > 0.0 and b["inv_mass"] == 0.0:
            a["wx"], a["wy"], a["wz"] = b["wx"], b["wy"], b["wz"]
        elif b["inv_mass"] > 0.0 and a["inv_mass"] == 0.0:
            b["wx"], b["wy"], b["wz"] = a["wx"], a["wy"], a["wz"]
        elif a["inv_mass"] > 0.0 and b["inv_mass"] > 0.0:
            avg_wx = 0.5 * (a["wx"] + b["wx"])
            avg_wy = 0.5 * (a["wy"] + b["wy"])
            avg_wz = 0.5 * (a["wz"] + b["wz"])
            a["wx"], a["wy"], a["wz"] = avg_wx, avg_wy, avg_wz
            b["wx"], b["wy"], b["wz"] = avg_wx, avg_wy, avg_wz


def solve_slider(a, b, pivot_a, pivot_b, axis=None, min_limit=None, max_limit=None,
                 motor_enabled=False, target_velocity=0.0, max_force=1000.0, dt=0.01):
    """Prismatic/slider joint: allow motion strictly along `axis`, zero transverse drift."""
    if a is None and b is None:
        return
    ax = _normalize(axis or (1.0, 0.0, 0.0), fallback=(1.0, 0.0, 0.0))

    pa = _world_anchor(a, pivot_a) if a else (pivot_a or (0.0, 0.0, 0.0))
    pb = _world_anchor(b, pivot_b) if b else (pivot_b or (0.0, 0.0, 0.0))

    inv_a = a["inv_mass"] if a else 0.0
    inv_b = b["inv_mass"] if b else 0.0
    inv_sum = inv_a + inv_b
    if inv_sum < _EPS:
        return

    dx = pa[0] - pb[0]
    dy = pa[1] - pb[1]
    dz = pa[2] - pb[2]
    along = dx * ax[0] + dy * ax[1] + dz * ax[2]

    # Transverse displacement perpendicular to slider axis must vanish.
    px_err = dx - along * ax[0]
    py_err = dy - along * ax[1]
    pz_err = dz - along * ax[2]

    corr = 0.9
    m_a = (inv_a / inv_sum) * corr
    m_b = (inv_b / inv_sum) * corr
    if a and inv_a > 0.0:
        _apply_position(a, (-px_err * m_a, -py_err * m_a, -pz_err * m_a))
    if b and inv_b > 0.0:
        _apply_position(b, (px_err * m_b, py_err * m_b, pz_err * m_b))

    # Remove transverse relative velocity perpendicular to slider axis.
    rel_vx = (a["vx"] if a else 0.0) - (b["vx"] if b else 0.0)
    rel_vy = (a["vy"] if a else 0.0) - (b["vy"] if b else 0.0)
    rel_vz = (a["vz"] if a else 0.0) - (b["vz"] if b else 0.0)
    v_along = rel_vx * ax[0] + rel_vy * ax[1] + rel_vz * ax[2]

    vt_x = rel_vx - v_along * ax[0]
    vt_y = rel_vy - v_along * ax[1]
    vt_z = rel_vz - v_along * ax[2]
    _apply_impulse(a, b, (-vt_x / inv_sum, -vt_y / inv_sum, -vt_z / inv_sum))

    # Optional axial travel limits
    if min_limit is not None and along < min_limit:
        over = min_limit - along
        if a and inv_a > 0.0:
            _apply_position(a, (ax[0] * over * m_a, ax[1] * over * m_a, ax[2] * over * m_a))
        if b and inv_b > 0.0:
            _apply_position(b, (-ax[0] * over * m_b, -ax[1] * over * m_b, -ax[2] * over * m_b))
        if v_along < 0.0:
            j = -v_along / inv_sum
            _apply_impulse(a, b, (ax[0] * j, ax[1] * j, ax[2] * j))
    elif max_limit is not None and along > max_limit:
        over = along - max_limit
        if a and inv_a > 0.0:
            _apply_position(a, (-ax[0] * over * m_a, -ax[1] * over * m_a, -ax[2] * over * m_a))
        if b and inv_b > 0.0:
            _apply_position(b, (ax[0] * over * m_b, ax[1] * over * m_b, ax[2] * over * m_b))
        if v_along > 0.0:
            j = -v_along / inv_sum
            _apply_impulse(a, b, (ax[0] * j, ax[1] * j, ax[2] * j))

    # Optional linear motor along slider axis (clamped to max_force * dt impulse)
    if motor_enabled:
        dv = target_velocity - v_along
        j = dv / inv_sum
        max_j = max_force * dt
        j = max(-max_j, min(max_j, j))
        _apply_impulse(a, b, (ax[0] * j, ax[1] * j, ax[2] * j))


def solve_spring(a, b, rest_length, pivot_a, pivot_b, stiffness=100.0, damping=5.0, dt=0.01):
    """Hooke's law spring-damper constraint applied as an impulse over dt."""
    if a is None and b is None:
        return
    pa = _world_anchor(a, pivot_a) if a else (pivot_a or (0.0, 0.0, 0.0))
    pb = _world_anchor(b, pivot_b) if b else (pivot_b or (0.0, 0.0, 0.0))

    dx = pb[0] - pa[0]
    dy = pb[1] - pa[1]
    dz = pb[2] - pa[2]
    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
    if dist < _EPS:
        return

    nx, ny, nz = dx / dist, dy / dist, dz / dist
    stretch = dist - rest_length
    rel_vx = (b["vx"] if b else 0.0) - (a["vx"] if a else 0.0)
    rel_vy = (b["vy"] if b else 0.0) - (a["vy"] if a else 0.0)
    rel_vz = (b["vz"] if b else 0.0) - (a["vz"] if a else 0.0)
    rel_v_n = rel_vx * nx + rel_vy * ny + rel_vz * nz

    force_mag = stiffness * stretch + damping * rel_v_n
    impulse_mag = force_mag * dt
    _apply_impulse(a, b, (impulse_mag * nx, impulse_mag * ny, impulse_mag * nz))


def solve_constraints(constraints, bodies, iterations=4, dt=0.01):
    """Solve all constraints iteratively for stability."""
    by_id = {b["id"]: b for b in bodies}
    iters = max(1, iterations)

    for iter_idx in range(iters):
        for con in constraints:
            a = by_id.get(con.get("target_a"))
            b = by_id.get(con["target_b"]) if con.get("target_b") else None
            if a is None and b is None:
                continue

            ctype = (con.get("type") or "distance").lower()
            pivot_a = con.get("pivot_a")
            pivot_b = con.get("pivot_b")
            axis = con.get("axis")
            motor_enabled = bool(con.get("motor_enabled", False))
            target_velocity = float(con.get("target_velocity") or 0.0)
            max_force = float(con.get("max_force") or 1000.0)

            if ctype in ("hinge", "revolute", "point"):
                solve_hinge(
                    a, b, pivot_a, pivot_b, axis,
                    motor_enabled=motor_enabled and (iter_idx == 0),
                    target_velocity=target_velocity,
                    max_force=max_force,
                    dt=dt,
                )
            elif ctype == "fixed":
                solve_fixed(a, b, pivot_a, pivot_b)
            elif ctype in ("slider", "prismatic"):
                solve_slider(
                    a, b, pivot_a, pivot_b, axis,
                    min_limit=con.get("min_limit"),
                    max_limit=con.get("max_limit"),
                    motor_enabled=motor_enabled and (iter_idx == 0),
                    target_velocity=target_velocity,
                    max_force=max_force,
                    dt=dt,
                )
            elif ctype == "spring":
                if iter_idx == 0:
                    solve_spring(a, b, float(con.get("distance") or 1.0), pivot_a, pivot_b, dt=dt)
            else:  # distance / stick
                solve_distance(a, b, float(con.get("distance") or 0.0), pivot_a, pivot_b)
