#pragma once
#include "shape.hpp"

namespace realis {
namespace geometry {

class Plane : public Shape {
public:
    Vec3 normal;
    Real d;

    Plane(const Vec3& n = Vec3(0.0, 1.0, 0.0), Real dist = 0.0)
        : Shape(ShapeType::PLANE), normal(n.normalized()), d(dist) {
        aabb_min = Vec3(-1e8, -1e8, -1e8);
        aabb_max = Vec3(1e8, 1e8, 1e8);
    }

    Vec3 support(const Vec3& direction) const override {
        (void)direction;
        return normal * d;
    }

    Mat3 compute_inertia_tensor(Real mass) const override {
        (void)mass;
        return Mat3::identity();
    }
};

} // namespace geometry
} // namespace realis
