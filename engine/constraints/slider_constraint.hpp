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
    Real min_limit;
    Real max_limit;
    Real stiffness;
    Real damping;

    SliderConstraint(RigidBody* a, RigidBody* b = nullptr)
        : Constraint(a, b), anchor_a(0.0, 0.0, 0.0), anchor_b(0.0, 0.0, 0.0),
          axis(1.0, 0.0, 0.0), min_limit(-1e20), max_limit(1e20),
          stiffness(0.0), damping(0.0) {}

    void pre_step(Real dt) override {
        (void)dt;
        if (!bodyA) return;

        Vec3 local_axis = axis.magnitude() > REALIS_EPS ? axis.normalized() : Vec3(1.0, 0.0, 0.0);
        Vec3 world_axis = bodyB ? bodyB->orientation.rotate(local_axis).normalized() : local_axis;

        Vec3 r_a = bodyA->orientation.rotate(anchor_a);
        Vec3 world_anchor_a = bodyA->position + r_a;

        Vec3 r_b(0.0, 0.0, 0.0);
        Vec3 world_anchor_b = anchor_b;
        if (bodyB) {
            r_b = bodyB->orientation.rotate(anchor_b);
            world_anchor_b = bodyB->position + r_b;
        }

        Vec3 delta = world_anchor_a - world_anchor_b;

        if (motorEnabled) {
            // Positive linear motor: (vA - vB) . world_axis = +targetVelocity
            linearA = world_axis;
            angularA = r_a.cross(world_axis);
            linearB = bodyB ? (world_axis * -1.0) : Vec3(0.0, 0.0, 0.0);
            angularB = bodyB ? ((r_b + delta).cross(world_axis) * -1.0) : Vec3(0.0, 0.0, 0.0);
            C_val = 0.0;
            bias = 0.0;
            return;
        }

        Real pos_along_axis = delta.dot(world_axis);
        Real clamped = std::max(min_limit, std::min(max_limit, pos_along_axis));
        Real axial_err = pos_along_axis - clamped;
        if (std::abs(axial_err) > 1e-8) {
            linearA = world_axis;
            angularA = r_a.cross(world_axis);
            linearB = bodyB ? (world_axis * -1.0) : Vec3(0.0, 0.0, 0.0);
            angularB = bodyB ? ((r_b + delta).cross(world_axis) * -1.0) : Vec3(0.0, 0.0, 0.0);
            C_val = axial_err;
            minLambda = (axial_err > 0.0) ? -1e20 : 0.0;
            maxLambda = (axial_err > 0.0) ? 0.0 : 1e20;
            bias = 0.0;
            return;
        }

        Vec3 perp = delta - world_axis * pos_along_axis;
        Real perp_mag = perp.magnitude();
        Vec3 perp_dir;
        if (perp_mag > REALIS_EPS) {
            perp_dir = perp * (1.0 / perp_mag);
        } else {
            Vec3 t1, t2;
            compute_tangents(world_axis, t1, t2);
            perp_dir = t1;
        }

        linearA = perp_dir;
        angularA = r_a.cross(perp_dir);
        linearB = bodyB ? (perp_dir * -1.0) : Vec3(0.0, 0.0, 0.0);
        angularB = bodyB ? ((r_b + delta).cross(perp_dir) * -1.0) : Vec3(0.0, 0.0, 0.0);
        C_val = perp_mag;
        minLambda = -1e20;
        maxLambda = 1e20;
        bias = 0.0;
    }

private:
    static void compute_tangents(const Vec3& normal, Vec3& t1, Vec3& t2) {
        if (std::abs(normal.x) >= 0.57735) {
            t1 = Vec3(normal.y, -normal.x, 0.0).normalized();
        } else {
            t1 = Vec3(0.0, normal.z, -normal.y).normalized();
        }
        t2 = normal.cross(t1).normalized();
    }
};

} // namespace realis
