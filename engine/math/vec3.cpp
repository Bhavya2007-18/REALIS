#include "vec3.hpp"
#include <cmath>

namespace realis {

Real Vec3::magnitude() const {
    return std::sqrt(x * x + y * y + z * z);
}

Vec3 Vec3::normalized() const {
    Real mag = magnitude();
    if (mag < REALIS_EPS) {
        return Vec3(0.0, 0.0, 0.0);
    }
    return Vec3(x / mag, y / mag, z / mag);
}

} // namespace realis
