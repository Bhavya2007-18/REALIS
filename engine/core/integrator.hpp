#pragma once
#include "../dynamics/rigid_body.hpp"
#include "../math/real.hpp"
#include "../math/vec3.hpp"
#include "system.hpp"
#include <vector>

namespace realis {

class Integrator {
public:
    virtual ~Integrator() = default;
    virtual void step(System& sys, Real dt) = 0;
};

class SemiImplicitEuler : public Integrator {
public:
    void step(System& sys, Real dt) override;
};

class ForwardEuler : public Integrator {
public:
    void step(System& sys, Real dt) override;
};

class RK4Integrator : public Integrator {
public:
    void step(System& sys, Real dt) override;
};

} // namespace realis
