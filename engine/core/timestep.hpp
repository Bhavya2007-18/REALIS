#pragma once
#include "../math/real.hpp"

namespace realis {

class Timestep {
public:
    Real dt;
    Real current_time;

    explicit Timestep(Real dt = 0.01);

    void advance();
    Real get_dt() const;
    Real get_current_time() const;
    void reset();
};

} // namespace realis
