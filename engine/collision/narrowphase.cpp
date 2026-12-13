#include "narrowphase.hpp"
#include "../geometry/box.hpp"
#include "../geometry/plane.hpp"
#include "../geometry/sphere.hpp"
#include <algorithm>
#include <cmath>
#include <utility>

namespace realis {

static Real get_radius(const RigidBody* b) {
    if (b && b->shape && b->shape->type == geometry::ShapeType::SPHERE) {
        return static_cast<const geometry::Sphere*>(b->shape)->radius;
    }
    return 0.5;
}

static void compute_tangents(const Vec3& normal, Vec3& t1, Vec3& t2) {
    if (std::abs(normal.x) >= 0.57735) {
        t1 = Vec3(normal.y, -normal.x, 0.0).normalized();
    } else {
        t1 = Vec3(0.0, normal.z, -normal.y).normalized();
    }
    t2 = normal.cross(t1).normalized();
}

static Contact generate_sphere_sphere(RigidBody* a, RigidBody* b) {
    Contact contact;
    contact.body_a = a;
    contact.body_b = b;
    contact.restitution = std::min(a->restitution, b->restitution);
    contact.friction = std::min(a->friction, b->friction);

    Real r1 = get_radius(a);
    Real r2 = get_radius(b);

    Vec3 relative = b->position - a->position;
    Real distSq = relative.dot(relative);
    Real minDist = r1 + r2;

    if (distSq <= minDist * minDist) {
        Real dist = std::sqrt(distSq);
        contact.colliding = true;

        if (dist > REALIS_EPS) {
            contact.normal = relative * (1.0 / dist);
            contact.penetration = minDist - dist;
            contact.point = a->position + contact.normal * r1;
        } else {
            contact.normal = Vec3(0.0, 1.0, 0.0);
            contact.penetration = minDist;
            contact.point = a->position;
        }

        compute_tangents(contact.normal, contact.tangent1, contact.tangent2);
    }

    return contact;
}

static Contact generate_sphere_plane(RigidBody* sphere_body, RigidBody* plane_body) {
    Contact contact;
    contact.body_a = sphere_body;
    contact.body_b = plane_body;
    contact.restitution = std::min(sphere_body->restitution, plane_body->restitution);
    contact.friction = std::min(sphere_body->friction, plane_body->friction);

    const auto* sphere = static_cast<const geometry::Sphere*>(sphere_body->shape);
    const auto* plane = static_cast<const geometry::Plane*>(plane_body->shape);

    Real dist = sphere_body->position.dot(plane->normal) - plane->d;

    if (dist <= sphere->radius) {
        contact.colliding = true;
        contact.normal = plane->normal * -1.0;
        contact.penetration = sphere->radius - dist;
        contact.point = sphere_body->position - plane->normal * sphere->radius;
        compute_tangents(contact.normal, contact.tangent1, contact.tangent2);
    }

    return contact;
}

static Contact generate_box_plane(RigidBody* box_body, RigidBody* plane_body) {
    Contact contact;
    contact.body_a = box_body;
    contact.body_b = plane_body;
    contact.restitution = std::min(box_body->restitution, plane_body->restitution);
    contact.friction = std::min(box_body->friction, plane_body->friction);

    const auto* box = static_cast<const geometry::Box*>(box_body->shape);
    const auto* plane = static_cast<const geometry::Plane*>(plane_body->shape);

    Mat3 R = box_body->orientation.to_mat3();

    Vec3 deepest_sum(0.0, 0.0, 0.0);
    int deepest_count = 0;
    Real min_dist = 1e18;

    Vec3 world_verts[8];
    Real dists[8];
    for (int i = 0; i < 8; ++i) {
        Vec3 local_v((i & 1) ? box->half_extents.x : -box->half_extents.x,
                     (i & 2) ? box->half_extents.y : -box->half_extents.y,
                     (i & 4) ? box->half_extents.z : -box->half_extents.z);
        world_verts[i] = box_body->position + (R * local_v);
        dists[i] = world_verts[i].dot(plane->normal) - plane->d;
        if (dists[i] < min_dist) {
            min_dist = dists[i];
        }
    }

    if (min_dist <= 0.0) {
        // Average coplanar deepest vertices so flat face contacts apply centered normal impulses
        // while tilted corner impacts apply exact corner lever arms (r x J).
        for (int i = 0; i < 8; ++i) {
            if (dists[i] <= min_dist + 1e-4) {
                deepest_sum = deepest_sum + world_verts[i];
                ++deepest_count;
            }
        }
        contact.colliding = true;
        contact.normal = plane->normal * -1.0;
        contact.penetration = -min_dist;
        contact.point = (deepest_count > 0) ? (deepest_sum * (1.0 / deepest_count)) : box_body->position;
        compute_tangents(contact.normal, contact.tangent1, contact.tangent2);
    }

    return contact;
}

static Real project_obb_half_extent(const Vec3 axes[3], const Vec3& half, const Vec3& axis) {
    return half.x * std::abs(axes[0].dot(axis)) +
           half.y * std::abs(axes[1].dot(axis)) +
           half.z * std::abs(axes[2].dot(axis));
}

// Average coplanar support vertices on an OBB along `dir`.
// When `axes[i].dot(dir) == 0`, the support face/edge spans [-half[i], +half[i]]
// symmetrically so its centroid along axis i is 0 (prevents spurious corner torque
// on flat face-face stacks while keeping exact lever arms on angled impacts).
static Vec3 support_point_obb(const Vec3& center, const Vec3 axes[3], const Vec3& half, const Vec3& dir) {
    Vec3 p = center;
    for (int i = 0; i < 3; ++i) {
        Real proj = axes[i].dot(dir);
        if (std::abs(proj) > 1e-4) {
            Real s = (proj > 0.0) ? half[i] : -half[i];
            p = p + axes[i] * s;
        }
    }
    return p;
}

static Vec3 clamp_point_to_obb(const Vec3& pt, const Vec3& center, const Vec3 axes[3], const Vec3& half) {
    Vec3 rel = pt - center;
    Vec3 out = center;
    for (int i = 0; i < 3; ++i) {
        Real coord = rel.dot(axes[i]);
        Real clamped = std::max(-half[i], std::min(half[i], coord));
        out = out + axes[i] * clamped;
    }
    return out;
}

// Oriented Box-Box Separating Axis Theorem (15 axes: 3 face A, 3 face B, 9 edge-edge)
static Contact generate_box_box_sat(RigidBody* a, RigidBody* b) {
    Contact contact;
    contact.body_a = a;
    contact.body_b = b;
    contact.restitution = std::min(a->restitution, b->restitution);
    contact.friction = std::min(a->friction, b->friction);

    const auto* boxA = static_cast<const geometry::Box*>(a->shape);
    const auto* boxB = static_cast<const geometry::Box*>(b->shape);
    Mat3 RA = a->orientation.to_mat3();
    Mat3 RB = b->orientation.to_mat3();

    Vec3 axesA[3] = {
        Vec3(RA.data[0], RA.data[3], RA.data[6]),
        Vec3(RA.data[1], RA.data[4], RA.data[7]),
        Vec3(RA.data[2], RA.data[5], RA.data[8])
    };
    Vec3 axesB[3] = {
        Vec3(RB.data[0], RB.data[3], RB.data[6]),
        Vec3(RB.data[1], RB.data[4], RB.data[7]),
        Vec3(RB.data[2], RB.data[5], RB.data[8])
    };

    Vec3 delta = b->position - a->position;
    Real min_overlap = 1e18;
    Vec3 best_axis(0.0, 1.0, 0.0);
    int best_code = -1;

    auto test_axis = [&](const Vec3& raw_axis, int code) -> bool {
        Real len_sq = raw_axis.magnitude_sq();
        if (len_sq < 1e-12) return true; // parallel edges, skip
        Vec3 axis = raw_axis * (1.0 / std::sqrt(len_sq));
        Real dist = std::abs(delta.dot(axis));
        Real rA = project_obb_half_extent(axesA, boxA->half_extents, axis);
        Real rB = project_obb_half_extent(axesB, boxB->half_extents, axis);
        Real overlap = (rA + rB) - dist;
        if (overlap <= 0.0) return false; // separated
        // Slight preference for face axes over edge-edge axes to avoid jitter
        Real biased = (code >= 6) ? overlap * 1.001 : overlap;
        if (biased < min_overlap) {
            min_overlap = overlap;
            best_axis = (delta.dot(axis) >= 0.0) ? axis : (axis * -1.0);
            best_code = code;
        }
        return true;
    };

    for (int i = 0; i < 3; ++i) {
        if (!test_axis(axesA[i], i)) return contact;
    }
    for (int i = 0; i < 3; ++i) {
        if (!test_axis(axesB[i], 3 + i)) return contact;
    }
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            if (!test_axis(axesA[i].cross(axesB[j]), 6 + i * 3 + j)) return contact;
        }
    }

    contact.colliding = true;
    contact.normal = best_axis; // points from A to B
    contact.penetration = min_overlap;

    // Estimate physically meaningful contact point inside the overlapping region
    if (best_code < 3) {
        // Face of A is reference; deepest feature of B along -normal clamped to A
        Vec3 pB = support_point_obb(b->position, axesB, boxB->half_extents, best_axis * -1.0);
        Vec3 pA = clamp_point_to_obb(pB, a->position, axesA, boxA->half_extents);
        contact.point = (pA + pB) * 0.5;
    } else if (best_code < 6) {
        // Face of B is reference; deepest feature of A along +normal clamped to B
        Vec3 pA = support_point_obb(a->position, axesA, boxA->half_extents, best_axis);
        Vec3 pB = clamp_point_to_obb(pA, b->position, axesB, boxB->half_extents);
        contact.point = (pA + pB) * 0.5;
    } else {
        Vec3 pA = support_point_obb(a->position, axesA, boxA->half_extents, best_axis);
        Vec3 pB = support_point_obb(b->position, axesB, boxB->half_extents, best_axis * -1.0);
        contact.point = (pA + pB) * 0.5;
    }

    compute_tangents(contact.normal, contact.tangent1, contact.tangent2);
    return contact;
}

static Contact generate_sphere_box(RigidBody* sphere_body, RigidBody* box_body, bool flipped) {
    Contact contact;
    contact.body_a = flipped ? box_body : sphere_body;
    contact.body_b = flipped ? sphere_body : box_body;
    contact.restitution = std::min(sphere_body->restitution, box_body->restitution);
    contact.friction = std::min(sphere_body->friction, box_body->friction);

    const auto* sphere = static_cast<const geometry::Sphere*>(sphere_body->shape);
    const auto* box = static_cast<const geometry::Box*>(box_body->shape);

    Mat3 R = box_body->orientation.to_mat3();
    Mat3 RT = R.transpose();
    Vec3 local_center = RT * (sphere_body->position - box_body->position);

    Vec3 closest_local(
        std::max(-box->half_extents.x, std::min(local_center.x, box->half_extents.x)),
        std::max(-box->half_extents.y, std::min(local_center.y, box->half_extents.y)),
        std::max(-box->half_extents.z, std::min(local_center.z, box->half_extents.z))
    );

    Vec3 diff_local = local_center - closest_local;
    Real distSq = diff_local.dot(diff_local);

    if (distSq <= sphere->radius * sphere->radius) {
        contact.colliding = true;
        Real dist = std::sqrt(distSq);
        Vec3 normal_box_to_sphere;
        if (dist > REALIS_EPS) {
            normal_box_to_sphere = (R * (diff_local * (1.0 / dist))).normalized();
            contact.penetration = sphere->radius - dist;
        } else {
            Real dx = box->half_extents.x - std::abs(local_center.x);
            Real dy = box->half_extents.y - std::abs(local_center.y);
            Real dz = box->half_extents.z - std::abs(local_center.z);
            Vec3 local_n(0.0, 1.0, 0.0);
            if (dx <= dy && dx <= dz) {
                local_n = Vec3(local_center.x >= 0.0 ? 1.0 : -1.0, 0.0, 0.0);
                contact.penetration = sphere->radius + dx;
            } else if (dy <= dz) {
                local_n = Vec3(0.0, local_center.y >= 0.0 ? 1.0 : -1.0, 0.0);
                contact.penetration = sphere->radius + dy;
            } else {
                local_n = Vec3(0.0, 0.0, local_center.z >= 0.0 ? 1.0 : -1.0);
                contact.penetration = sphere->radius + dz;
            }
            normal_box_to_sphere = (R * local_n).normalized();
        }

        contact.normal = flipped ? normal_box_to_sphere : (normal_box_to_sphere * -1.0);
        contact.point = box_body->position + (R * closest_local);
        compute_tangents(contact.normal, contact.tangent1, contact.tangent2);
    }

    return contact;
}

Contact NarrowPhase::generate_contact(RigidBody* a, RigidBody* b) {
    if (!a || !b) return Contact();

    if (!a->shape || !b->shape) {
        return generate_sphere_sphere(a, b);
    }

    auto typeA = a->shape->type;
    auto typeB = b->shape->type;

    if (typeA == geometry::ShapeType::SPHERE && typeB == geometry::ShapeType::SPHERE) {
        return generate_sphere_sphere(a, b);
    }

    if (typeA == geometry::ShapeType::SPHERE && typeB == geometry::ShapeType::PLANE) {
        return generate_sphere_plane(a, b);
    }
    if (typeA == geometry::ShapeType::PLANE && typeB == geometry::ShapeType::SPHERE) {
        Contact c = generate_sphere_plane(b, a);
        if (c.colliding) {
            std::swap(c.body_a, c.body_b);
            c.normal = c.normal * -1.0;
            compute_tangents(c.normal, c.tangent1, c.tangent2);
        }
        return c;
    }

    if (typeA == geometry::ShapeType::BOX && typeB == geometry::ShapeType::PLANE) {
        return generate_box_plane(a, b);
    }
    if (typeA == geometry::ShapeType::PLANE && typeB == geometry::ShapeType::BOX) {
        Contact c = generate_box_plane(b, a);
        if (c.colliding) {
            std::swap(c.body_a, c.body_b);
            c.normal = c.normal * -1.0;
            compute_tangents(c.normal, c.tangent1, c.tangent2);
        }
        return c;
    }

    if (typeA == geometry::ShapeType::BOX && typeB == geometry::ShapeType::BOX) {
        return generate_box_box_sat(a, b);
    }

    if (typeA == geometry::ShapeType::SPHERE && typeB == geometry::ShapeType::BOX) {
        return generate_sphere_box(a, b, false);
    }
    if (typeA == geometry::ShapeType::BOX && typeB == geometry::ShapeType::SPHERE) {
        return generate_sphere_box(b, a, true);
    }

    return generate_sphere_sphere(a, b);
}

} // namespace realis
