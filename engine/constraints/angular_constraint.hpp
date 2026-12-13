#pragma once
#include "constraint.hpp"

namespace realis {

class AngularConstraint : public Constraint {
public:
    Vec3 axis;
    Quat initial_rel_q;
    bool track_orientation;

    AngularConstraint(RigidBody* a, RigidBody* b, const Vec3& ax, bool track_orient = false)
        : Constraint(a, b), axis(ax.normalized()), initial_rel_q(1.0, 0.0, 0.0, 0.0),
          track_orientation(track_orient) {
        if (bodyA) {
            Quat qB = bodyB ? bodyB->orientation : Quat(1.0, 0.0, 0.0, 0.0);
            initial_rel_q = qB.conjugate() * bodyA->orientation;
            initial_rel_q.normalize();
        }
    }

    void pre_step(Real dt) override {
        (void)dt;
        if (!bodyA) return;

        linearA = Vec3(0.0, 0.0, 0.0);
        linearB = Vec3(0.0, 0.0, 0.0);

        // Jv = (wA - wB) . axis
        angularA = axis;
        angularB = bodyB ? (axis * -1.0) : Vec3(0.0, 0.0, 0.0);

        if (track_orientation) {
            Quat qB = bodyB ? bodyB->orientation : Quat(1.0, 0.0, 0.0, 0.0);
            Quat q_target = qB * initial_rel_q;
            Quat q_err = bodyA->orientation * q_target.conjugate();
            if (q_err.w < 0.0) {
                q_err.w = -q_err.w; q_err.x = -q_err.x;
                q_err.y = -q_err.y; q_err.z = -q_err.z;
            }
            Vec3 rot_err(2.0 * q_err.x, 2.0 * q_err.y, 2.0 * q_err.z);
            C_val = rot_err.dot(axis);
        } else {
            C_val = 0.0;
        }
        J_dot_v = 0.0;
        bias = 0.0;
    }
};

} // namespace realis
