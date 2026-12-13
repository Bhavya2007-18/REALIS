#pragma once
#include "constraint.hpp"
#include <algorithm>
#include <cmath>

namespace realis {

class HingeConstraint : public Constraint {
public:
    Vec3 anchor_a;
    Vec3 anchor_b;
    Vec3 axis;
    Real angle;
    Real min_angle;
    Real max_angle;
    Real stiffness;
    Real damping;

    HingeConstraint(RigidBody* a, RigidBody* b = nullptr)
        : Constraint(a, b), anchor_a(0.0, 0.0, 0.0), anchor_b(0.0, 0.0, 0.0),
          axis(0.0, 0.0, 1.0), angle(0.0), min_angle(-REALIS_PI), max_angle(REALIS_PI),
          stiffness(0.0), damping(0.0) {
        isAngularMotor = true;
    }

    void pre_step(Real dt) override {
        (void)dt;
        if (!bodyA) return;

        Vec3 local_axis = axis.magnitude() > REALIS_EPS ? axis.normalized() : Vec3(0.0, 0.0, 1.0);
        Vec3 world_axis = bodyB
            ? bodyB->orientation.rotate(local_axis).normalized()
            : local_axis;

        // Compute twist angle of bodyA relative to bodyB about world_axis.
        Vec3 ref_local = (std::abs(local_axis.x) < 0.9)
            ? Vec3(1.0, 0.0, 0.0).cross(local_axis).normalized()
            : Vec3(0.0, 1.0, 0.0).cross(local_axis).normalized();
        Vec3 ref_a = bodyA->orientation.rotate(ref_local);
        Vec3 ref_b = bodyB ? bodyB->orientation.rotate(ref_local) : ref_local;

        Real sin_a = ref_b.cross(ref_a).dot(world_axis);
        Real cos_a = ref_b.dot(ref_a);
        angle = std::atan2(sin_a, cos_a);

        // Positive angular velocity convention: jv = (wA - wB) . world_axis = +targetVelocity.
        linearA = Vec3(0.0, 0.0, 0.0);
        linearB = Vec3(0.0, 0.0, 0.0);
        angularA = world_axis;
        angularB = bodyB ? (world_axis * -1.0) : Vec3(0.0, 0.0, 0.0);

        if (motorEnabled) {
            C_val = 0.0;
            bias = 0.0;
        } else {
            Real clamped = std::max(min_angle, std::min(max_angle, angle));
            Real err = angle - clamped;
            if (std::abs(err) > 1e-9) {
                C_val = err;
                minLambda = (err > 0.0) ? -1e20 : 0.0;
                maxLambda = (err > 0.0) ? 0.0 : 1e20;
            } else {
                // Free rotation within limits: deactivate row by zeroing Jacobian
                angularA = Vec3(0.0, 0.0, 0.0);
                angularB = Vec3(0.0, 0.0, 0.0);
                C_val = 0.0;
            }
            bias = 0.0;
        }
    }
};

} // namespace realis
