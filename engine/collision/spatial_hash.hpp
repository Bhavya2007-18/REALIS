#pragma once
#include "../dynamics/rigid_body.hpp"
#include "../geometry/box.hpp"
#include "../geometry/plane.hpp"
#include "../geometry/sphere.hpp"
#include "../math/real.hpp"
#include "broadphase.hpp"
#include <cmath>
#include <cstdint>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace realis {

class SpatialHashBroadPhase {
public:
    Real cell_size;

    explicit SpatialHashBroadPhase(Real cell = 1.0) : cell_size(cell > 1e-4 ? cell : 1.0) {}

    std::vector<BroadPhasePair> detect(const std::vector<RigidBody*>& bodies) const {
        std::vector<BroadPhasePair> pairs;
        if (bodies.size() < 2) return pairs;

        std::unordered_map<int64_t, std::vector<size_t>> grid;
        std::vector<size_t> planes;
        std::vector<Real> radii(bodies.size(), 0.5);

        const Real inv_cell = 1.0 / cell_size;

        for (size_t i = 0; i < bodies.size(); ++i) {
            const RigidBody* b = bodies[i];
            if (!b) continue;
            if (b->shape && b->shape->type == geometry::ShapeType::PLANE) {
                planes.push_back(i);
                continue;
            }
            Real r = bounding_radius(b);
            radii[i] = r;

            int min_x = static_cast<int>(std::floor((b->position.x - r) * inv_cell));
            int max_x = static_cast<int>(std::floor((b->position.x + r) * inv_cell));
            int min_y = static_cast<int>(std::floor((b->position.y - r) * inv_cell));
            int max_y = static_cast<int>(std::floor((b->position.y + r) * inv_cell));
            int min_z = static_cast<int>(std::floor((b->position.z - r) * inv_cell));
            int max_z = static_cast<int>(std::floor((b->position.z + r) * inv_cell));

            // Guard against huge bodies flooding grid cells
            if ((max_x - min_x) > 16 || (max_y - min_y) > 16 || (max_z - min_z) > 16) {
                planes.push_back(i);
                continue;
            }

            for (int x = min_x; x <= max_x; ++x) {
                for (int y = min_y; y <= max_y; ++y) {
                    for (int z = min_z; z <= max_z; ++z) {
                        grid[hash_cell(x, y, z)].push_back(i);
                    }
                }
            }
        }

        std::unordered_set<uint64_t> seen;
        auto try_add = [&](size_t i, size_t j, bool force_plane) {
            if (i == j) return;
            size_t lo = i < j ? i : j;
            size_t hi = i < j ? j : i;
            uint64_t key = (static_cast<uint64_t>(lo) << 32) | static_cast<uint64_t>(hi);
            if (!seen.insert(key).second) return;

            RigidBody* a = bodies[lo];
            RigidBody* b = bodies[hi];
            if (!a || !b) return;
            if (a->inv_mass == 0.0 && b->inv_mass == 0.0) return;

            if (!force_plane) {
                Vec3 d = a->position - b->position;
                Real sumR = radii[lo] + radii[hi];
                if (d.dot(d) > sumR * sumR) return;
            }
            pairs.emplace_back(a, b);
        };

        for (const auto& kv : grid) {
            const auto& bucket = kv.second;
            for (size_t a = 0; a < bucket.size(); ++a) {
                for (size_t b = a + 1; b < bucket.size(); ++b) {
                    try_add(bucket[a], bucket[b], false);
                }
            }
        }

        for (size_t p : planes) {
            for (size_t i = 0; i < bodies.size(); ++i) {
                try_add(p, i, true);
            }
        }

        return pairs;
    }

private:
    static int64_t hash_cell(int x, int y, int z) {
        return (static_cast<int64_t>(x) * 73856093LL) ^
               (static_cast<int64_t>(y) * 19349663LL) ^
               (static_cast<int64_t>(z) * 83492791LL);
    }

    static Real bounding_radius(const RigidBody* b) {
        if (!b || !b->shape) return 0.5;
        if (b->shape->type == geometry::ShapeType::SPHERE) {
            return static_cast<const geometry::Sphere*>(b->shape)->radius;
        }
        if (b->shape->type == geometry::ShapeType::BOX) {
            return static_cast<const geometry::Box*>(b->shape)->half_extents.magnitude();
        }
        return 0.5;
    }
};

} // namespace realis
