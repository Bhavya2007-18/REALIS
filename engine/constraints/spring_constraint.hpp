#pragma once
#include "constraint.hpp"
#include <algorithm>
#include <cmath>

namespace realis {

class SpringConstraint : public Constraint {
public:
    Real rest_length;
    Real stiffness;
    Real damping;
    Real min_length;
    Real max_length;
    Vec3 anchor_a;
    Vec3 anchor_b;

    SpringConstraint(RigidBody* a, RigidBody* b = nullptr)
        : Constraint(a, b), rest_length(1.0), stiffness(100.0),
          damping(5.0), min_length(0.0), max_length(1e20),
          anchor_a(0.0, 0.0, 0.0), anchor_b(0.0, 0.0, 0.0) {
        allowWarmStart = false;
    }

    void pre_step(Real dt) override {
        if (!bodyA || dt <= REALIS_EPS) return;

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

        Real target = std::max(min_length, std::min(max_length, rest_length));
        C_val = d - target;

        // Implicit spring-damper velocity bias: unconditionally stable across stiffness sweeps.
        Real alpha = (stiffness * dt) / (1.0 + damping * dt + stiffness * dt * dt);
        bias = alpha * C_val;
    }
};

} // namespace realis
