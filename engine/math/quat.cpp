#include "quat.hpp"
#include <cmath>

namespace realis {

Quat Quat::operator*(const Quat& other) const {
    return Quat(
        w * other.w - x * other.x - y * other.y - z * other.z,
        w * other.x + x * other.w + y * other.z - z * other.y,
        w * other.y - x * other.z + y * other.w + z * other.x,
        w * other.z + x * other.y - y * other.x + z * other.w
    );
}

void Quat::normalize() {
    Real magSq = w * w + x * x + y * y + z * z;
    if (magSq > 1e-24) {
        Real mag = std::sqrt(magSq);
        w /= mag;
        x /= mag;
        y /= mag;
        z /= mag;
    } else {
        w = 1.0;
        x = y = z = 0.0;
    }
}

Quat Quat::from_axis_angle(const Vec3& axis, Real angle) {
    Vec3 unitAxis = axis.normalized();
    Real halfAngle = angle * 0.5;
    Real s = std::sin(halfAngle);
    return Quat(std::cos(halfAngle), unitAxis.x * s, unitAxis.y * s, unitAxis.z * s);
}

Quat Quat::from_euler(Real x, Real y, Real z) {
    Real cx = std::cos(x * 0.5), sx = std::sin(x * 0.5);
    Real cy = std::cos(y * 0.5), sy = std::sin(y * 0.5);
    Real cz = std::cos(z * 0.5), sz = std::sin(z * 0.5);

    return Quat(
        cx * cy * cz + sx * sy * sz,
        sx * cy * cz - cx * sy * sz,
        cx * sy * cz + sx * cy * sz,
        cx * cy * sz - sx * sy * cz
    );
}

Vec3 Quat::rotate(const Vec3& v) const {
    Quat p(0.0, v.x, v.y, v.z);
    Quat result = (*this) * p * conjugate();
    return Vec3(result.x, result.y, result.z);
}

Mat3 Quat::to_mat3() const {
    Real x2 = x + x, y2 = y + y, z2 = z + z;
    Real xx = x * x2, xy = x * y2, xz = x * z2;
    Real yy = y * y2, yz = y * z2, zz = z * z2;
    Real wx = w * x2, wy = w * y2, wz = w * z2;

    Mat3 m;
    m.data[0] = 1.0 - (yy + zz);
    m.data[1] = xy - wz;
    m.data[2] = xz + wy;

    m.data[3] = xy + wz;
    m.data[4] = 1.0 - (xx + zz);
    m.data[5] = yz - wx;

    m.data[6] = xz - wy;
    m.data[7] = yz + wx;
    m.data[8] = 1.0 - (xx + yy);

    return m;
}

} // namespace realis
