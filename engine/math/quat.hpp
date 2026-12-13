#pragma once
#include "mat3.hpp"
#include "real.hpp"
#include "vec3.hpp"

namespace realis {

struct Quat {
    Real w, x, y, z;

    Quat(Real w_ = 1.0, Real x_ = 0.0, Real y_ = 0.0, Real z_ = 0.0)
        : w(w_), x(x_), y(y_), z(z_) {}

    Quat operator*(const Quat& other) const;
    void normalize();

    Quat conjugate() const { return Quat(w, -x, -y, -z); }

    static Quat from_axis_angle(const Vec3& axis, Real angle);
    static Quat from_euler(Real x, Real y, Real z);
    Vec3 rotate(const Vec3& v) const;
    Mat3 to_mat3() const;
};

} // namespace realis
