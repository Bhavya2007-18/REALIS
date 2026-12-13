#include "timestep.hpp"

namespace realis {

Timestep::Timestep(Real dt) : dt(dt), current_time(0.0) {}

void Timestep::advance() {
    current_time += dt;
}

Real Timestep::get_dt() const {
    return dt;
}

Real Timestep::get_current_time() const {
    return current_time;
}

void Timestep::reset() {
    current_time = 0.0;
}

} // namespace realis
