#pragma once
#include "angular_constraint.hpp"
#include "constraint.hpp"
#include "slider_constraint.hpp"
#include <algorithm>
#include <cmath>
#include <vector>

namespace realis {

/**
 * Single transverse linear row for a 5-DOF prismatic joint.
 * Enforces (pA - pB) . u_world = 0 along one axis u perpendicular to the slide axis.
 */
class PrismaticTransverseRow : public Constraint {
public:
    Vec3 local_anchor_a;
    Vec3 local_anchor_b;
    Vec3 local_perp_b;

    PrismaticTransverseRow(RigidBody* a, RigidBody* b,
                           const Vec3& anc_a, const Vec3& anc_b,
                           const Vec3& perp_b)
        : Constraint(a, b),
          local_anchor_a(anc_a),
          local_anchor_b(anc_b),
          local_perp_b(perp_b.normalized()) {}

    void pre_step(Real dt) override {
        (void)dt;
        if (!bodyA) return;

        Vec3 rA = bodyA->orientation.rotate(local_anchor_a);
        Vec3 pA = bodyA->position + rA;

        Vec3 rB(0.0, 0.0, 0.0);
        Vec3 pB = local_anchor_b;
        Vec3 u = local_perp_b;
        if (bodyB) {
            rB = bodyB->orientation.rotate(local_anchor_b);
            pB = bodyB->position + rB;
            u = bodyB->orientation.rotate(local_perp_b).normalized();
        }

        Vec3 d = pA - pB;
        linearA = u;
        angularA = rA.cross(u);
        linearB = bodyB ? (u * -1.0) : Vec3(0.0, 0.0, 0.0);
        angularB = bodyB ? ((rB + d).cross(u) * -1.0) : Vec3(0.0, 0.0, 0.0);

        C_val = d.dot(u);
        J_dot_v = 0.0;
        bias = 0.0;
    }
};

/**
 * Optional axial travel limit row for a prismatic joint.
 */
class PrismaticLimitRow : public Constraint {
public:
    Vec3 local_anchor_a;
    Vec3 local_anchor_b;
    Vec3 local_axis_b;
    Real min_limit;
    Real max_limit;

    PrismaticLimitRow(RigidBody* a, RigidBody* b,
                      const Vec3& anc_a, const Vec3& anc_b,
                      const Vec3& axis_b, Real min_lim, Real max_lim)
        : Constraint(a, b),
          local_anchor_a(anc_a),
          local_anchor_b(anc_b),
          local_axis_b(axis_b.normalized()),
          min_limit(min_lim),
          max_limit(max_lim) {}

    void pre_step(Real dt) override {
        (void)dt;
        if (!bodyA) return;

        Vec3 rA = bodyA->orientation.rotate(local_anchor_a);
        Vec3 pA = bodyA->position + rA;
        Vec3 rB(0.0, 0.0, 0.0);
        Vec3 pB = local_anchor_b;
        Vec3 ax = local_axis_b;
        if (bodyB) {
            rB = bodyB->orientation.rotate(local_anchor_b);
            pB = bodyB->position + rB;
            ax = bodyB->orientation.rotate(local_axis_b).normalized();
        }

        Vec3 d = pA - pB;
        Real s = d.dot(ax);
        Real clamped = std::max(min_limit, std::min(max_limit, s));
        Real err = s - clamped;

        if (std::abs(err) > 1e-9) {
            linearA = ax;
            angularA = rA.cross(ax);
            linearB = bodyB ? (ax * -1.0) : Vec3(0.0, 0.0, 0.0);
            angularB = bodyB ? ((rB + d).cross(ax) * -1.0) : Vec3(0.0, 0.0, 0.0);
            C_val = err;
            minLambda = (err > 0.0) ? -1e20 : 0.0;
            maxLambda = (err > 0.0) ? 0.0 : 1e20;
        } else {
            linearA = Vec3(0.0, 0.0, 0.0);
            angularA = Vec3(0.0, 0.0, 0.0);
            linearB = Vec3(0.0, 0.0, 0.0);
            angularB = Vec3(0.0, 0.0, 0.0);
            C_val = 0.0;
        }
        bias = 0.0;
    }
};

/**
 * 5-DOF Prismatic Joint builder:
 *   - 2 transverse linear rows perpendicular to slide axis
 *   - 3 orientation-locked angular rows (X, Y, Z)
 *   - Optional axial travel limit row
 *   - Optional linear motor row clamped to +-max_force_N * dt
 */
class PrismaticJoint {
public:
    static std::vector<Constraint*> create_rows(RigidBody* body_a,
                                                RigidBody* body_b,
                                                const Vec3& local_anchor_a,
                                                const Vec3& local_anchor_b,
                                                const Vec3& axis_local,
                                                bool motor_enabled = false,
                                                Real target_linear_velocity_mps = 0.0,
                                                Real max_force_N = 1000.0,
                                                Real min_limit = -1e20,
                                                Real max_limit = 1e20) {
        std::vector<Constraint*> rows;
        if (!body_a) return rows;

        Vec3 axis_unit = axis_local.magnitude() > REALIS_EPS ? axis_local.normalized() : Vec3(1.0, 0.0, 0.0);
        Vec3 anchor_b_eff = body_b
            ? local_anchor_b
            : (body_a->position + body_a->orientation.rotate(local_anchor_a));

        Vec3 u_b, v_b;
        orthonormal_basis(axis_unit, u_b, v_b);

        // 2 transverse linear rows
        rows.push_back(new PrismaticTransverseRow(body_a, body_b, local_anchor_a, anchor_b_eff, u_b));
        rows.push_back(new PrismaticTransverseRow(body_a, body_b, local_anchor_a, anchor_b_eff, v_b));

        // 3 orientation-locked angular rows
        rows.push_back(new AngularConstraint(body_a, body_b, Vec3(1.0, 0.0, 0.0), true));
        rows.push_back(new AngularConstraint(body_a, body_b, Vec3(0.0, 1.0, 0.0), true));
        rows.push_back(new AngularConstraint(body_a, body_b, Vec3(0.0, 0.0, 1.0), true));

        // Optional axial limit row
        if (min_limit > -1e10 || max_limit < 1e10) {
            rows.push_back(new PrismaticLimitRow(
                body_a, body_b, local_anchor_a, anchor_b_eff, axis_unit, min_limit, max_limit));
        }

        // Optional linear motor row
        if (motor_enabled) {
            auto* sl = new SliderConstraint(body_a, body_b);
            sl->anchor_a = local_anchor_a;
            sl->anchor_b = anchor_b_eff;
            sl->axis = axis_unit;
            sl->motorEnabled = true;
            sl->isAngularMotor = false;
            sl->targetVelocity = target_linear_velocity_mps;
            sl->maxForce = max_force_N;
            rows.push_back(sl);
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
