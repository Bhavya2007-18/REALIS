#pragma once
#include "constraint.hpp"

namespace realis {

/**
 * Velocity-level gear constraint coupling two rotating shafts:
 *   (omega_A . axis_A) + ratio * (omega_B . axis_B) = 0
 *
 * With ratio = r_B / r_A = N_B / N_A (e.g. ratio = 2.0 for a 2:1 reduction):
 *   - omega_B / omega_A = -1 / ratio = -0.5 (meshing external gears counter-rotate)
 *   - |tau_B / tau_A| = ratio = 2.0 (lossless power transmission: tau_A * w_A + tau_B * w_B = 0)
 */
class GearConstraint : public Constraint {
public:
    Vec3 local_axis_a;
    Vec3 local_axis_b;
    Real ratio;

    GearConstraint(RigidBody* a, RigidBody* b,
                   const Vec3& axis_a = Vec3(0.0, 0.0, 1.0),
                   const Vec3& axis_b = Vec3(0.0, 0.0, 1.0),
                   Real gear_ratio = 1.0)
        : Constraint(a, b),
          local_axis_a(axis_a.magnitude() > REALIS_EPS ? axis_a.normalized() : Vec3(0.0, 0.0, 1.0)),
          local_axis_b(axis_b.magnitude() > REALIS_EPS ? axis_b.normalized() : Vec3(0.0, 0.0, 1.0)),
          ratio(gear_ratio) {}

    void pre_step(Real dt) override {
        (void)dt;
        if (!bodyA || !bodyB) return;

        Vec3 ax_a = bodyA->orientation.rotate(local_axis_a).normalized();
        Vec3 ax_b = bodyB->orientation.rotate(local_axis_b).normalized();

        linearA = Vec3(0.0, 0.0, 0.0);
        linearB = Vec3(0.0, 0.0, 0.0);
        angularA = ax_a;
        angularB = ax_b * ratio;

        C_val = 0.0;
        J_dot_v = 0.0;
        bias = 0.0;
    }
};

} // namespace realis
