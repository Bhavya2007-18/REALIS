#pragma once
#include "constraint.hpp"
#include <cmath>

namespace realis {

class DistanceConstraint : public Constraint {
public:
    Real distance;
    Vec3 anchor_a;
    Vec3 anchor_b;
    Real frequency;
    Real damping;

    DistanceConstraint(RigidBody* a, RigidBody* b, Real dist = 1.0)
        : Constraint(a, b), distance(dist), anchor_a(0.0, 0.0, 0.0),
          anchor_b(0.0, 0.0, 0.0), frequency(0.0), damping(0.0) {}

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

        Vec3 n = pB - pA;
        Real d = n.magnitude();

        if (d > 1e-8) {
            n = n * (1.0 / d);
        } else {
            n = Vec3(0.0, 1.0, 0.0);
        }

        linearA = n * -1.0;
        angularA = rA.cross(n) * -1.0;
        linearB = bodyB ? n : Vec3(0.0, 0.0, 0.0);
        angularB = bodyB ? rB.cross(n) : Vec3(0.0, 0.0, 0.0);

        C_val = d - distance;
        J_dot_v = 0.0;
        bias = 0.0;
    }
};

} // namespace realis
