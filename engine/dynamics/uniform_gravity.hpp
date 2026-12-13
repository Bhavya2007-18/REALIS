#pragma once
#include "force_field.hpp"
#include "rigid_body.hpp"

namespace realis {

class UniformGravityField : public ForceField {
public:
    Vec3 gravity;

    explicit UniformGravityField(Real g = 9.81) : gravity(0.0, -g, 0.0) {}
    explicit UniformGravityField(const Vec3& g_vec) : gravity(g_vec) {}

    Vec3 compute_force(const RigidBody& body) const override {
        if (body.inv_mass <= 0.0) {
            return Vec3(0.0, 0.0, 0.0);
        }
        return gravity * body.mass;
    }

    Real compute_potential_energy(const RigidBody& body) const override {
        if (body.inv_mass <= 0.0) {
            return 0.0;
        }
        return -body.mass * gravity.dot(body.position);
    }

    void set_gravity(const Vec3& g_vec) { gravity = g_vec; }
    Vec3 get_gravity() const { return gravity; }
    Real get_g() const { return -gravity.y; }
};

} // namespace realis
