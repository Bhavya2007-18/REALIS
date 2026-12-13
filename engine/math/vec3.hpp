#pragma once
#include "real.hpp"

namespace realis {

struct Vec3 {
    Real x, y, z;

    Vec3() : x(0.0), y(0.0), z(0.0) {}
    Vec3(Real x_, Real y_, Real z_) : x(x_), y(y_), z(z_) {}

    Vec3 operator+(const Vec3& v) const { return Vec3(x + v.x, y + v.y, z + v.z); }
    Vec3 operator-(const Vec3& v) const { return Vec3(x - v.x, y - v.y, z - v.z); }
    Vec3 operator-() const { return Vec3(-x, -y, -z); }
    Vec3 operator*(Real s) const { return Vec3(x * s, y * s, z * s); }

    Real dot(const Vec3& v) const { return x * v.x + y * v.y + z * v.z; }
    Vec3 cross(const Vec3& v) const {
        return Vec3(y * v.z - z * v.y, z * v.x - x * v.z, x * v.y - y * v.x);
    }

    Real magnitude_sq() const { return x * x + y * y + z * z; }
    Real magnitude() const;
    Vec3 normalized() const;

    Real& operator[](int i) {
        if (i == 0) return x;
        if (i == 1) return y;
        return z;
    }
    Real operator[](int i) const {
        if (i == 0) return x;
        if (i == 1) return y;
        return z;
    }
};

} // namespace realis
