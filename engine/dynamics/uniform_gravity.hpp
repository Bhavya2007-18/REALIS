#pragma once
#include "force_field.hpp"
#include "rigid_body.hpp"

namespace realis {

class UniformGravityField : public ForceField {
public:
  Vec3 gravity;

  explicit UniformGravityField(float g = 9.81f) : gravity(0.0f, -g, 0.0f) {}
  explicit UniformGravityField(const Vec3 &g_vec) : gravity(g_vec) {}

  Vec3 compute_force(const RigidBody &body) const override {
    if (body.inv_mass <= 0.0f) {
      return Vec3(0.0f, 0.0f, 0.0f);
    }
    return gravity * body.mass;
  }

  float compute_potential_energy(const RigidBody &body) const override {
    if (body.inv_mass <= 0.0f) {
      return 0.0f;
    }
    return -body.mass * gravity.dot(body.position);
  }

  void set_gravity(const Vec3 &g_vec) { gravity = g_vec; }
  Vec3 get_gravity() const { return gravity; }
  float get_g() const { return -gravity.y; }
};

} // namespace realis
