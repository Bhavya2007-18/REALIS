#pragma once
#include "real.hpp"
#include "vec3.hpp"

namespace realis {

struct Mat3 {
    Real data[9];

    Mat3();

    static Mat3 identity();
    static Mat3 zero();
    static Mat3 diagonal(Real x, Real y, Real z);

    Mat3 operator*(const Mat3& other) const;
    Vec3 operator*(const Vec3& v) const;
    Mat3 operator*(Real s) const;
    Mat3 operator+(const Mat3& other) const;
    Mat3 transpose() const;

    Real determinant() const;
    Mat3 inverse() const;

    void set_column(int col, const Vec3& v);
    Vec3 row(int r) const;
};

} // namespace realis
