#pragma once
#include "constraint.hpp"
#include <cmath>
#include <vector>

namespace realis {

class FixedConstraint1D : public Constraint {
public:
    Vec3 anchor;
    Vec3 axis;

    FixedConstraint1D(RigidBody* a, const Vec3& anchor_point, const Vec3& constraint_axis)
        : Constraint(a, nullptr), anchor(anchor_point), axis(constraint_axis) {}

    void pre_step(Real dt) override {
        (void)dt;
        if (!bodyA) return;

        linearA = axis;
        linearB = Vec3(0.0, 0.0, 0.0);
        angularA = Vec3(0.0, 0.0, 0.0);
        angularB = Vec3(0.0, 0.0, 0.0);

        Vec3 error = bodyA->position - anchor;
        C_val = error.dot(axis);
        J_dot_v = 0.0;
        bias = 0.0;
    }
};

class FixedConstraint : public Constraint {
public:
    Vec3 anchor_a;
    Vec3 anchor_b;

    FixedConstraint(RigidBody* a, RigidBody* b = nullptr)
        : Constraint(a, b), anchor_a(0.0, 0.0, 0.0), anchor_b(0.0, 0.0, 0.0) {}

    void pre_step(Real dt) override {
        (void)dt;
        if (!bodyA) return;

        Vec3 rA = bodyA->orientation.rotate(anchor_a);
        Vec3 pA = bodyA->position + rA;
        Vec3 rB(0.0, 0.0, 0.0);
        Vec3 pB = anchor_b;
        if (bodyB) {
            rB = bodyB->orientation.rotate(anchor_b);
            pB = bodyB->position + rB;
        }

        Vec3 delta = pB - pA;
        Real d = delta.magnitude();
        Vec3 n = (d > 1e-8) ? delta * (1.0 / d) : Vec3(0.0, 1.0, 0.0);

        linearA = n * -1.0;
        angularA = rA.cross(n) * -1.0;
        linearB = bodyB ? n : Vec3(0.0, 0.0, 0.0);
        angularB = bodyB ? rB.cross(n) : Vec3(0.0, 0.0, 0.0);

        C_val = d;
        J_dot_v = 0.0;
        bias = 0.0;
    }
};

} // namespace realis
