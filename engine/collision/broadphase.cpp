#include "broadphase.hpp"
#include "../dynamics/rigid_body.hpp"
#include "../geometry/box.hpp"
#include "../geometry/plane.hpp"
#include "../geometry/sphere.hpp"
#include <cstddef>

namespace realis {

static Real get_bounding_radius(const RigidBody* b) {
    if (!b || !b->shape) {
        return 0.5;
    }
    if (b->shape->type == geometry::ShapeType::SPHERE) {
        return static_cast<const geometry::Sphere*>(b->shape)->radius;
    }
    if (b->shape->type == geometry::ShapeType::BOX) {
        const auto* box = static_cast<const geometry::Box*>(b->shape);
        return box->half_extents.magnitude();
    }
    Vec3 half = (b->shape->aabb_max - b->shape->aabb_min) * 0.5;
    Real r = half.magnitude();
    return r > 1e-6 ? r : 0.5;
}

std::vector<BroadPhasePair> BroadPhase::detect(const std::vector<RigidBody*>& bodies) {
    std::vector<BroadPhasePair> pairs;

    for (size_t i = 0; i < bodies.size(); ++i) {
        for (size_t j = i + 1; j < bodies.size(); ++j) {
            RigidBody* a = bodies[i];
            RigidBody* b = bodies[j];

            if (a->inv_mass == 0.0 && b->inv_mass == 0.0) continue;

            if ((a->shape && a->shape->type == geometry::ShapeType::PLANE) ||
                (b->shape && b->shape->type == geometry::ShapeType::PLANE)) {
                pairs.emplace_back(a, b);
                continue;
            }

            Real r1 = get_bounding_radius(a);
            Real r2 = get_bounding_radius(b);

            Vec3 delta = a->position - b->position;
            Real distSq = delta.dot(delta);
            Real sumR = r1 + r2;
            if (distSq <= sumR * sumR) {
                pairs.emplace_back(a, b);
            }
        }
    }

    return pairs;
}

} // namespace realis
