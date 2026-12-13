#pragma once
#include "../math/mat3.hpp"
#include "../math/real.hpp"

namespace realis {

class Inertia {
public:
    static Mat3 box(Real mass, Real width, Real height, Real depth);
    static Mat3 sphere(Real mass, Real radius);
    static Mat3 cylinder(Real mass, Real radius, Real height);
};

} // namespace realis
