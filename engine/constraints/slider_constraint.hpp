#pragma once
#include "constraint.hpp"
#include <algorithm>
#include <cmath>

namespace realis {

class SliderConstraint : public Constraint {
public:
    Vec3 anchor_a;
    Vec3 anchor_b;
    Vec3 axis;
    float min_limit;
    float max_limit;
    float stiffness;
    float damping;

    SliderConstraint(RigidBody* a, RigidBody* b = nullptr)
        : Constraint(a, b), anchor_a(0, 0, 0), anchor_b(0, 0, 0),
          axis(1, 0, 0), min_limit(-1e20f), max_limit(1e20f),
          stiffness(0.0f), damping(0.0f) {}

    void pre_step(float dt) override {
        (void)dt;
        if (!bodyA) return;

        Vec3 local_axis = axis.magnitude() > 1e-6f ? axis.normalized() : Vec3(1, 0, 0);
        Vec3 world_axis = bodyA->orientation.rotate(local_axis).normalized();

        Vec3 r_a = bodyA->orientation.rotate(anchor_a);
        Vec3 world_anchor_a = bodyA->position + r_a;

        Vec3 r_b(0.0f, 0.0f, 0.0f);
        Vec3 world_anchor_b = anchor_b;
        if (bodyB) {
            r_b = bodyB->orientation.rotate(anchor_b);
            world_anchor_b = bodyB->position + r_b;
        }

        Vec3 delta = world_anchor_b - world_anchor_a;

        if (motorEnabled) {
            // Motor drives relative translation along the slider axis.
            linearA = world_axis * -1.0f;
            angularA = r_a.cross(world_axis) * -1.0f;
            linearB = bodyB ? world_axis : Vec3(0.0f, 0.0f, 0.0f);
            angularB = bodyB ? r_b.cross(world_axis) : Vec3(0.0f, 0.0f, 0.0f);
            C_val = 0.0f;
            bias = 0.0f;
            return;
        }

        // Check axial limits first; otherwise constrain transverse drift off-axis.
        float pos_along_axis = delta.dot(world_axis);
        float clamped = std::max(min_limit, std::min(max_limit, pos_along_axis));
        float axial_err = pos_along_axis - clamped;
        if (std::abs(axial_err) > 1e-5f) {
            linearA = world_axis * -1.0f;
            angularA = r_a.cross(world_axis) * -1.0f;
            linearB = bodyB ? world_axis : Vec3(0.0f, 0.0f, 0.0f);
            angularB = bodyB ? r_b.cross(world_axis) : Vec3(0.0f, 0.0f, 0.0f);
            C_val = axial_err;
            bias = 0.0f;
            return;
        }

        Vec3 perp = delta - world_axis * pos_along_axis;
        float perp_mag = perp.magnitude();
        Vec3 perp_dir;
        if (perp_mag > 1e-6f) {
            perp_dir = perp * (1.0f / perp_mag);
        } else {
            Vec3 t1, t2;
            compute_tangents(world_axis, t1, t2);
            perp_dir = t1;
        }

        linearA = perp_dir * -1.0f;
        angularA = r_a.cross(perp_dir) * -1.0f;
        linearB = bodyB ? perp_dir : Vec3(0.0f, 0.0f, 0.0f);
        angularB = bodyB ? r_b.cross(perp_dir) : Vec3(0.0f, 0.0f, 0.0f);
        C_val = perp_mag;
        bias = 0.0f;
    }

private:
    static void compute_tangents(const Vec3& normal, Vec3& t1, Vec3& t2) {
        if (std::abs(normal.x) >= 0.57735f) {
            t1 = Vec3(normal.y, -normal.x, 0.0f).normalized();
        } else {
            t1 = Vec3(0.0f, normal.z, -normal.y).normalized();
        }
        t2 = normal.cross(t1).normalized();
    }
};

} // namespace realis
