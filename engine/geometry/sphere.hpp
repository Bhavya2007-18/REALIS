#pragma once
#include "shape.hpp"
#include "../dynamics/inertia.hpp"

namespace realis {
namespace geometry {

class Sphere : public Shape {
public:
    Real radius;

    explicit Sphere(Real r = 0.5) : Shape(ShapeType::SPHERE), radius(r) {
        aabb_min = Vec3(-r, -r, -r);
        aabb_max = Vec3(r, r, r);
    }

    Vec3 support(const Vec3& direction) const override {
        Real len = direction.magnitude();
        if (len > REALIS_EPS) {
            return direction * (radius / len);
        }
        return Vec3(radius, 0.0, 0.0);
    }

    Mat3 compute_inertia_tensor(Real mass) const override {
        Real i = (2.0 / 5.0) * mass * radius * radius;
        return Mat3::diagonal(i, i, i);
    }
};

} // namespace geometry
} // namespace realis
