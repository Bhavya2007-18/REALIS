#pragma once
#include "shape.hpp"
#include <algorithm>
#include <cmath>

namespace realis {
namespace geometry {

class Box : public Shape {
public:
    Vec3 half_extents;

    explicit Box(const Vec3& half_dims = Vec3(0.5, 0.5, 0.5))
        : Shape(ShapeType::BOX), half_extents(half_dims) {
        aabb_min = half_extents * -1.0;
        aabb_max = half_extents;
    }

    Vec3 support(const Vec3& direction) const override {
        return Vec3(
            (direction.x > 0.0) ? half_extents.x : -half_extents.x,
            (direction.y > 0.0) ? half_extents.y : -half_extents.y,
            (direction.z > 0.0) ? half_extents.z : -half_extents.z
        );
    }

    Mat3 compute_inertia_tensor(Real mass) const override {
        Real w = 2.0 * half_extents.x;
        Real h = 2.0 * half_extents.y;
        Real d = 2.0 * half_extents.z;

        Real ixx = (1.0 / 12.0) * mass * (h * h + d * d);
        Real iyy = (1.0 / 12.0) * mass * (w * w + d * d);
        Real izz = (1.0 / 12.0) * mass * (w * w + h * h);

        return Mat3::diagonal(ixx, iyy, izz);
    }
};

} // namespace geometry
} // namespace realis
