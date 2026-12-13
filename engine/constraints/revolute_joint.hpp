#pragma once
#include "constraint.hpp"
#include "hinge_constraint.hpp"
#include "point_constraint.hpp"
#include <cmath>
#include <vector>

namespace realis {

/**
 * Single perpendicular angular alignment row for a 5-DOF revolute joint.
 * Enforces a_world . u_world = 0, where a_world is bodyA's hinge axis and
 * u_world is one of two orthonormal axes perpendicular to bodyB's hinge axis.
 */
class RevoluteAxisAlignmentRow : public Constraint {
public:
    Vec3 local_axis_a;
    Vec3 local_perp_b;

    RevoluteAxisAlignmentRow(RigidBody* a, RigidBody* b,
                             const Vec3& axis_a_local,
                             const Vec3& perp_b_local)
        : Constraint(a, b),
          local_axis_a(axis_a_local.normalized()),
          local_perp_b(perp_b_local.normalized()) {}

    void pre_step(Real dt) override {
        (void)dt;
        if (!bodyA) return;

        Vec3 a_w = bodyA->orientation.rotate(local_axis_a).normalized();
        Vec3 u_w = bodyB ? bodyB->orientation.rotate(local_perp_b).normalized() : local_perp_b;

        // C = a_w . u_w => dC/dt = (wA - wB) . (a_w x u_w)
        Vec3 j_ang = a_w.cross(u_w);
        linearA = Vec3(0.0, 0.0, 0.0);
        linearB = Vec3(0.0, 0.0, 0.0);
        angularA = j_ang;
        angularB = bodyB ? (j_ang * -1.0) : Vec3(0.0, 0.0, 0.0);

        C_val = a_w.dot(u_w);
        J_dot_v = 0.0;
        bias = 0.0;
    }
};

/**
 * 5-DOF Revolute Joint builder:
 *   - 3 point-coincidence rows (X, Y, Z)
 *   - 2 perpendicular angular alignment rows (locking tilting off the hinge axis)
 *   - Optional 6th row: rotational motor (max_torque_Nm * dt) or angular limit
 */
class RevoluteJoint {
public:
    static std::vector<Constraint*> create_rows(RigidBody* body_a,
                                                RigidBody* body_b,
                                                const Vec3& local_anchor_a,
                                                const Vec3& local_anchor_b,
                                                const Vec3& axis_local,
                                                bool motor_enabled = false,
                                                Real target_angular_velocity_rad_s = 0.0,
                                                Real max_torque_Nm = 100.0,
                                                Real min_angle = -1e20,
                                                Real max_angle = 1e20) {
        std::vector<Constraint*> rows;
        if (!body_a) return rows;

        Vec3 anchor_b_eff = body_b
            ? local_anchor_b
            : (body_a->position + body_a->orientation.rotate(local_anchor_a));

        // 3 translational rows
        for (int ax = 0; ax < 3; ++ax) {
            rows.push_back(new PointConstraint(body_a, body_b, local_anchor_a, anchor_b_eff, ax));
        }

        // Compute body-local hinge axes preserving initial relative alignment
        Vec3 axis_unit = axis_local.magnitude() > REALIS_EPS ? axis_local.normalized() : Vec3(0.0, 0.0, 1.0);
        Vec3 axis_b_local = axis_unit;
        Vec3 axis_world = body_b ? body_b->orientation.rotate(axis_b_local).normalized() : axis_unit;
        Vec3 axis_a_local = body_a->orientation.conjugate().rotate(axis_world).normalized();

        Vec3 u_b, v_b;
        orthonormal_basis(axis_b_local, u_b, v_b);

        // 2 perpendicular angular alignment rows -> 5 constrained DOFs total
        rows.push_back(new RevoluteAxisAlignmentRow(body_a, body_b, axis_a_local, u_b));
        rows.push_back(new RevoluteAxisAlignmentRow(body_a, body_b, axis_a_local, v_b));

        // Optional rotational motor or angle limit row
        bool has_limits = (min_angle > -1e10 || max_angle < 1e10);
        if (motor_enabled || has_limits) {
            auto* h = new HingeConstraint(body_a, body_b);
            h->anchor_a = local_anchor_a;
            h->anchor_b = anchor_b_eff;
            h->axis = axis_b_local;
            h->motorEnabled = motor_enabled;
            h->isAngularMotor = true;
            h->targetVelocity = target_angular_velocity_rad_s;
            h->maxTorque = max_torque_Nm;
            if (min_angle > -1e10) h->min_angle = min_angle;
            if (max_angle < 1e10) h->max_angle = max_angle;
            rows.push_back(h);
        }

        return rows;
    }

private:
    static void orthonormal_basis(const Vec3& n, Vec3& u, Vec3& v) {
        if (std::abs(n.x) >= 0.57735) {
            u = Vec3(n.y, -n.x, 0.0).normalized();
        } else {
            u = Vec3(0.0, n.z, -n.y).normalized();
        }
        v = n.cross(u).normalized();
    }
};

} // namespace realis
