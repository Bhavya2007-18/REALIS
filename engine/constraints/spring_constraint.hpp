#pragma once
#include "constraint.hpp"
#include <algorithm>
#include <cmath>

namespace realis {

class SpringConstraint : public Constraint {
public:
    float rest_length;
    float stiffness;
    float damping;
    float min_length;
    float max_length;
    Vec3 anchor_a;
    Vec3 anchor_b;

    SpringConstraint(RigidBody* a, RigidBody* b = nullptr)
        : Constraint(a, b), rest_length(1.0f), stiffness(100.0f),
          damping(5.0f), min_length(0.0f), max_length(1e20f),
          anchor_a(0, 0, 0), anchor_b(0, 0, 0) {}

    void pre_step(float dt) override {
        if (!bodyA || dt <= 1e-6f) return;

        Vec3 rA = bodyA->orientation.rotate(anchor_a);
        Vec3 pA = bodyA->position + rA;
        Vec3 rB(0.0f, 0.0f, 0.0f);
        Vec3 pB = anchor_b;
        if (bodyB) {
            rB = bodyB->orientation.rotate(anchor_b);
            pB = bodyB->position + rB;
        }

        Vec3 n = pB - pA;
        float d = n.magnitude();
        if (d > 1e-4f) {
            n = n * (1.0f / d);
        } else {
            n = Vec3(0.0f, 1.0f, 0.0f);
        }

        linearA = n * -1.0f;
        angularA = rA.cross(n) * -1.0f;
        linearB = bodyB ? n : Vec3(0.0f, 0.0f, 0.0f);
        angularB = bodyB ? rB.cross(n) : Vec3(0.0f, 0.0f, 0.0f);

        float target = std::max(min_length, std::min(max_length, rest_length));
        C_val = d - target;

        // Soft spring velocity bias bounded to stay numerically stable.
        float alpha = (stiffness * dt) / (1.0f + damping * dt + stiffness * dt * dt);
        bias = alpha * C_val;
    }
};

} // namespace realis
