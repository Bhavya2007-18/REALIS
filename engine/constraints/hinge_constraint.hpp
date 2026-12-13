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
    float angle;
    float min_angle;
    float max_angle;
    float stiffness;
    float damping;

    HingeConstraint(RigidBody* a, RigidBody* b = nullptr)
        : Constraint(a, b), anchor_a(0, 0, 0), anchor_b(0, 0, 0),
          axis(0, 0, 1), angle(0.0f), min_angle(-3.14159265f), max_angle(3.14159265f),
          stiffness(0.0f), damping(0.0f) {}

    void pre_step(float dt) override {
        (void)dt;
        if (!bodyA) return;

        Vec3 local_axis = axis.magnitude() > 1e-6f ? axis.normalized() : Vec3(0, 0, 1);
        Vec3 world_axis = bodyA->orientation.rotate(local_axis).normalized();

        // Compute twist angle between bodies about world_axis using an orthogonal reference.
        Vec3 ref_local = (std::abs(local_axis.x) < 0.9f)
            ? Vec3(1.0f, 0.0f, 0.0f).cross(local_axis).normalized()
            : Vec3(0.0f, 1.0f, 0.0f).cross(local_axis).normalized();
        Vec3 ref_a = bodyA->orientation.rotate(ref_local);
        Vec3 ref_b = bodyB ? bodyB->orientation.rotate(ref_local) : ref_local;

        float sin_a = ref_a.cross(ref_b).dot(world_axis);
        float cos_a = ref_a.dot(ref_b);
        angle = std::atan2(sin_a, cos_a);

        // Angular motor / limit row about the hinge axis.
        linearA = Vec3(0.0f, 0.0f, 0.0f);
        linearB = Vec3(0.0f, 0.0f, 0.0f);
        angularA = world_axis * -1.0f;
        angularB = bodyB ? world_axis : Vec3(0.0f, 0.0f, 0.0f);

        float clamped = std::max(min_angle, std::min(max_angle, angle));
        C_val = motorEnabled ? 0.0f : (angle - clamped);
        bias = 0.0f;
    }
};

} // namespace realis
