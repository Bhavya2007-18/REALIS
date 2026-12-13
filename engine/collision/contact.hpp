#pragma once
#include "../math/real.hpp"
#include "../math/vec3.hpp"

namespace realis {

class RigidBody;

struct Contact {
    RigidBody* body_a;
    RigidBody* body_b;

    Vec3 normal;
    Real penetration;
    Vec3 point;

    Real restitution;

    Vec3 tangent1;
    Vec3 tangent2;
    Real friction;

    Real accumulated_normal_impulse;
    Real accumulated_tangent1_impulse;
    Real accumulated_tangent2_impulse;

    bool colliding;

    Contact()
        : body_a(nullptr), body_b(nullptr), penetration(0.0), restitution(1.0),
          friction(0.5), accumulated_normal_impulse(0.0),
          accumulated_tangent1_impulse(0.0), accumulated_tangent2_impulse(0.0),
          colliding(false) {}
};

} // namespace realis
