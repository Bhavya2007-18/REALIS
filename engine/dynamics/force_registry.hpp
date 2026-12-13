#pragma once
#include "../math/real.hpp"
#include "rigid_body.hpp"
#include <vector>

namespace realis {

class ForceGenerator {
public:
    virtual void update_force(RigidBody* body, Real dt) = 0;
    virtual ~ForceGenerator() = default;
};

class ForceRegistry {
protected:
    struct ForceRegistration {
        RigidBody* body;
        ForceGenerator* fg;
    };
    std::vector<ForceRegistration> registrations;

public:
    void add(RigidBody* body, ForceGenerator* fg);
    void remove(RigidBody* body, ForceGenerator* fg);
    void clear();
    void update_forces(Real dt);
};

} // namespace realis
