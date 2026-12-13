#pragma once
#include "force_field.hpp"
#include "rigid_body.hpp"
#include <cmath>

namespace realis {

class PointGravityField : public ForceField {
public:
    PointGravityField(Vec3 center, Real strength = 1000.0)
        : center(center), strength(strength) {}

    Vec3 compute_force(const RigidBody& body) const override {
        Vec3 r = center - body.position;
        Real distSq = r.dot(r);
        Real dist = std::sqrt(distSq);
        if (dist < 0.1) return Vec3(0.0, 0.0, 0.0);

        return r * (strength * body.mass / (distSq * dist));
    }

    Real compute_potential_energy(const RigidBody& body) const override {
        Vec3 r = center - body.position;
        Real dist = std::sqrt(r.dot(r));
        if (dist < 0.1) return 0.0;

        return -strength * body.mass / dist;
    }

private:
    Vec3 center;
    Real strength;
};

} // namespace realis
