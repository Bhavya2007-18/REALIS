#pragma once
#include "../math/real.hpp"
#include "../math/vec3.hpp"

namespace realis {

class RigidBody;

class ForceField {
public:
    virtual ~ForceField() = default;

    virtual Vec3 compute_force(const RigidBody& body) const = 0;
    virtual Real compute_potential_energy(const RigidBody& body) const = 0;
};

} // namespace realis
