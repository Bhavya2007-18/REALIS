#pragma once
#include "../math/real.hpp"
#include <vector>

namespace realis {

class System {
public:
    virtual ~System() = default;

    virtual std::vector<Real> get_state() const = 0;
    virtual void set_state(const std::vector<Real>& state) = 0;

    virtual std::vector<Real> compute_derivatives(const std::vector<Real>& state, Real t) = 0;
};

} // namespace realis
