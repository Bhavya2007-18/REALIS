#pragma once
#include "constraint.hpp"

namespace realis {

class PointConstraint : public Constraint {
public:
    Vec3 localA;
    Vec3 localB;
    int axis;

    PointConstraint(RigidBody* a, RigidBody* b, const Vec3& pA, const Vec3& pB, int ax)
        : Constraint(a, b), localA(pA), localB(pB), axis(ax) {}

    void pre_step(Real dt) override {
        (void)dt;
        if (!bodyA) return;

        Vec3 rA = bodyA->orientation.rotate(localA);
        Vec3 pA = bodyA->position + rA;

        Vec3 rB(0.0, 0.0, 0.0);
        Vec3 pB = localB;
        if (bodyB) {
            rB = bodyB->orientation.rotate(localB);
            pB = bodyB->position + rB;
        }

        // C = (pB - pA) . n => dC/dt = (vB + wB x rB - vA - wA x rA) . n
        Vec3 error = pB - pA;

        Vec3 n(0.0, 0.0, 0.0);
        if (axis == 0) n.x = 1.0;
        else if (axis == 1) n.y = 1.0;
        else if (axis == 2) n.z = 1.0;

        linearA = n * -1.0;
        angularA = rA.cross(n) * -1.0;
        linearB = bodyB ? n : Vec3(0.0, 0.0, 0.0);
        angularB = bodyB ? rB.cross(n) : Vec3(0.0, 0.0, 0.0);

        C_val = error.dot(n);
        J_dot_v = 0.0;
        bias = 0.0;
    }
};

} // namespace realis
