#pragma once
#include "shape.hpp"
#include <limits>
#include <vector>

namespace realis {
namespace geometry {

class ConvexHull : public Shape {
public:
    std::vector<Vec3> vertices;

    explicit ConvexHull(const std::vector<Vec3>& verts)
        : Shape(ShapeType::CONVEX_HULL), vertices(verts) {
        Real hi = std::numeric_limits<Real>::max();
        Real lo = std::numeric_limits<Real>::lowest();
        aabb_min = Vec3(hi, hi, hi);
        aabb_max = Vec3(lo, lo, lo);

        for (const auto& v : vertices) {
            if (v.x < aabb_min.x) aabb_min.x = v.x;
            if (v.y < aabb_min.y) aabb_min.y = v.y;
            if (v.z < aabb_min.z) aabb_min.z = v.z;

            if (v.x > aabb_max.x) aabb_max.x = v.x;
            if (v.y > aabb_max.y) aabb_max.y = v.y;
            if (v.z > aabb_max.z) aabb_max.z = v.z;
        }
    }

    Vec3 support(const Vec3& direction) const override {
        Real max_dot = -std::numeric_limits<Real>::max();
        Vec3 distinct_point(0.0, 0.0, 0.0);

        for (const auto& v : vertices) {
            Real dot = v.dot(direction);
            if (dot > max_dot) {
                max_dot = dot;
                distinct_point = v;
            }
        }
        return distinct_point;
    }

    Mat3 compute_inertia_tensor(Real) const override {
        return Mat3::identity();
    }
};

} // namespace geometry
} // namespace realis
