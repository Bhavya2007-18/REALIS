#include "narrowphase.hpp"
#include "../geometry/box.hpp"
#include "../geometry/plane.hpp"
#include "../geometry/sphere.hpp"
#include <algorithm>
#include <cmath>
#include <utility>

namespace realis {

static float get_radius(const RigidBody *b) {
  if (b && b->shape && b->shape->type == geometry::ShapeType::SPHERE) {
    return static_cast<const geometry::Sphere *>(b->shape)->radius;
  }
  return 0.5f;
}

static void compute_tangents(const Vec3 &normal, Vec3 &t1, Vec3 &t2) {
  if (std::abs(normal.x) >= 0.57735f) {
    t1 = Vec3(normal.y, -normal.x, 0.0f).normalized();
  } else {
    t1 = Vec3(0.0f, normal.z, -normal.y).normalized();
  }
  t2 = normal.cross(t1).normalized();
}

static Contact generate_sphere_sphere(RigidBody *a, RigidBody *b) {
  Contact contact;
  contact.body_a = a;
  contact.body_b = b;
  contact.restitution = std::min(a->restitution, b->restitution);
  contact.friction = std::min(a->friction, b->friction);

  float r1 = get_radius(a);
  float r2 = get_radius(b);

  Vec3 relative = b->position - a->position;
  float distSq = relative.dot(relative);
  float minDist = r1 + r2;

  if (distSq <= minDist * minDist) {
    float dist = std::sqrt(distSq);
    contact.colliding = true;

    if (dist > 1e-6f) {
      contact.normal = relative * (1.0f / dist);
      contact.penetration = minDist - dist;
      contact.point = a->position + contact.normal * r1;
    } else {
      contact.normal = Vec3(0, 1, 0);
      contact.penetration = minDist;
      contact.point = a->position;
    }

    compute_tangents(contact.normal, contact.tangent1, contact.tangent2);
  }

  return contact;
}

static Contact generate_sphere_plane(RigidBody *sphere_body,
                                     RigidBody *plane_body) {
  Contact contact;
  contact.body_a = sphere_body;
  contact.body_b = plane_body;
  contact.restitution =
      std::min(sphere_body->restitution, plane_body->restitution);
  contact.friction = std::min(sphere_body->friction, plane_body->friction);

  const auto *sphere =
      static_cast<const geometry::Sphere *>(sphere_body->shape);
  const auto *plane = static_cast<const geometry::Plane *>(plane_body->shape);

  float dist = sphere_body->position.dot(plane->normal) - plane->d;

  if (dist <= sphere->radius) {
    contact.colliding = true;
    contact.normal = plane->normal * -1.0f;
    contact.penetration = sphere->radius - dist;
    contact.point = sphere_body->position - plane->normal * sphere->radius;
    compute_tangents(contact.normal, contact.tangent1, contact.tangent2);
  }

  return contact;
}

static Contact generate_box_plane(RigidBody *box_body, RigidBody *plane_body) {
  Contact contact;
  contact.body_a = box_body;
  contact.body_b = plane_body;
  contact.restitution =
      std::min(box_body->restitution, plane_body->restitution);
  contact.friction = std::min(box_body->friction, plane_body->friction);

  const auto *box = static_cast<const geometry::Box *>(box_body->shape);
  const auto *plane = static_cast<const geometry::Plane *>(plane_body->shape);

  Mat3 R = box_body->orientation.to_mat3();

  Vec3 deepest_point;
  float min_dist = 1e9f;

  for (int i = 0; i < 8; ++i) {
    Vec3 local_v((i & 1) ? box->half_extents.x : -box->half_extents.x,
                 (i & 2) ? box->half_extents.y : -box->half_extents.y,
                 (i & 4) ? box->half_extents.z : -box->half_extents.z);

    Vec3 world_v = box_body->position + (R * local_v);
    float d = world_v.dot(plane->normal) - plane->d;

    if (d < min_dist) {
      min_dist = d;
      deepest_point = world_v;
    }
  }

  if (min_dist <= 0.0f) {
    contact.colliding = true;
    contact.normal = plane->normal * -1.0f;
    contact.penetration = -min_dist;
    contact.point = deepest_point;
    compute_tangents(contact.normal, contact.tangent1, contact.tangent2);
  }

  return contact;
}

static Vec3 world_aabb_half_extents(const RigidBody *b) {
  const auto *box = static_cast<const geometry::Box *>(b->shape);
  Mat3 R = b->orientation.to_mat3();
  const Vec3 &h = box->half_extents;
  return Vec3(
      std::abs(R.data[0]) * h.x + std::abs(R.data[1]) * h.y + std::abs(R.data[2]) * h.z,
      std::abs(R.data[3]) * h.x + std::abs(R.data[4]) * h.y + std::abs(R.data[5]) * h.z,
      std::abs(R.data[6]) * h.x + std::abs(R.data[7]) * h.y + std::abs(R.data[8]) * h.z);
}

static Contact generate_box_box(RigidBody *a, RigidBody *b) {
  Contact contact;
  contact.body_a = a;
  contact.body_b = b;
  contact.restitution = std::min(a->restitution, b->restitution);
  contact.friction = std::min(a->friction, b->friction);

  Vec3 ha = world_aabb_half_extents(a);
  Vec3 hb = world_aabb_half_extents(b);
  Vec3 delta = b->position - a->position;

  float ox = (ha.x + hb.x) - std::abs(delta.x);
  float oy = (ha.y + hb.y) - std::abs(delta.y);
  float oz = (ha.z + hb.z) - std::abs(delta.z);

  if (ox <= 0.0f || oy <= 0.0f || oz <= 0.0f) {
    return contact;
  }

  contact.colliding = true;
  if (ox <= oy && ox <= oz) {
    float sign = (delta.x >= 0.0f) ? 1.0f : -1.0f;
    contact.normal = Vec3(sign, 0.0f, 0.0f);
    contact.penetration = ox;
    contact.point = Vec3(a->position.x + sign * ha.x,
                         0.5f * (a->position.y + b->position.y),
                         0.5f * (a->position.z + b->position.z));
  } else if (oy <= oz) {
    float sign = (delta.y >= 0.0f) ? 1.0f : -1.0f;
    contact.normal = Vec3(0.0f, sign, 0.0f);
    contact.penetration = oy;
    contact.point = Vec3(0.5f * (a->position.x + b->position.x),
                         a->position.y + sign * ha.y,
                         0.5f * (a->position.z + b->position.z));
  } else {
    float sign = (delta.z >= 0.0f) ? 1.0f : -1.0f;
    contact.normal = Vec3(0.0f, 0.0f, sign);
    contact.penetration = oz;
    contact.point = Vec3(0.5f * (a->position.x + b->position.x),
                         0.5f * (a->position.y + b->position.y),
                         a->position.z + sign * ha.z);
  }

  compute_tangents(contact.normal, contact.tangent1, contact.tangent2);
  return contact;
}

static Contact generate_sphere_box(RigidBody *sphere_body, RigidBody *box_body) {
  Contact contact;
  contact.body_a = sphere_body;
  contact.body_b = box_body;
  contact.restitution = std::min(sphere_body->restitution, box_body->restitution);
  contact.friction = std::min(sphere_body->friction, box_body->friction);

  const auto *sphere = static_cast<const geometry::Sphere *>(sphere_body->shape);
  const auto *box = static_cast<const geometry::Box *>(box_body->shape);

  Mat3 R = box_body->orientation.to_mat3();
  Vec3 local_center = R.transpose() * (sphere_body->position - box_body->position);

  Vec3 closest_local(
      std::max(-box->half_extents.x, std::min(local_center.x, box->half_extents.x)),
      std::max(-box->half_extents.y, std::min(local_center.y, box->half_extents.y)),
      std::max(-box->half_extents.z, std::min(local_center.z, box->half_extents.z)));

  Vec3 diff_local = closest_local - local_center;
  float distSq = diff_local.dot(diff_local);

  if (distSq > sphere->radius * sphere->radius) {
    return contact;
  }

  contact.colliding = true;
  float dist = std::sqrt(distSq);
  Vec3 closest_world = box_body->position + (R * closest_local);
  contact.point = closest_world;

  if (dist > 1e-6f) {
    // Normal points from body_a (sphere) toward body_b (box).
    Vec3 normal_local = diff_local * (1.0f / dist);
    contact.normal = (R * normal_local).normalized();
    contact.penetration = sphere->radius - dist;
  } else {
    // Sphere center is inside box: push out along closest box face.
    float dx = box->half_extents.x - std::abs(local_center.x);
    float dy = box->half_extents.y - std::abs(local_center.y);
    float dz = box->half_extents.z - std::abs(local_center.z);
    Vec3 normal_local;
    if (dx <= dy && dx <= dz) {
      normal_local = Vec3(local_center.x >= 0.0f ? -1.0f : 1.0f, 0.0f, 0.0f);
      contact.penetration = dx + sphere->radius;
    } else if (dy <= dz) {
      normal_local = Vec3(0.0f, local_center.y >= 0.0f ? -1.0f : 1.0f, 0.0f);
      contact.penetration = dy + sphere->radius;
    } else {
      normal_local = Vec3(0.0f, 0.0f, local_center.z >= 0.0f ? -1.0f : 1.0f);
      contact.penetration = dz + sphere->radius;
    }
    contact.normal = (R * normal_local).normalized();
  }

  compute_tangents(contact.normal, contact.tangent1, contact.tangent2);
  return contact;
}

Contact NarrowPhase::generate_contact(RigidBody *a, RigidBody *b) {
  if (!a || !b || !a->shape || !b->shape)
    return Contact();

  auto type_a = a->shape->type;
  auto type_b = b->shape->type;

  if (type_a == geometry::ShapeType::SPHERE &&
      type_b == geometry::ShapeType::SPHERE) {
    return generate_sphere_sphere(a, b);
  }

  if (type_a == geometry::ShapeType::SPHERE &&
      type_b == geometry::ShapeType::PLANE) {
    return generate_sphere_plane(a, b);
  }
  if (type_a == geometry::ShapeType::PLANE &&
      type_b == geometry::ShapeType::SPHERE) {
    Contact c = generate_sphere_plane(b, a);
    std::swap(c.body_a, c.body_b);
    c.normal = c.normal * -1.0f;
    compute_tangents(c.normal, c.tangent1, c.tangent2);
    return c;
  }

  if (type_a == geometry::ShapeType::BOX &&
      type_b == geometry::ShapeType::PLANE) {
    return generate_box_plane(a, b);
  }
  if (type_a == geometry::ShapeType::PLANE &&
      type_b == geometry::ShapeType::BOX) {
    Contact c = generate_box_plane(b, a);
    std::swap(c.body_a, c.body_b);
    c.normal = c.normal * -1.0f;
    compute_tangents(c.normal, c.tangent1, c.tangent2);
    return c;
  }

  if (type_a == geometry::ShapeType::BOX &&
      type_b == geometry::ShapeType::BOX) {
    return generate_box_box(a, b);
  }

  if (type_a == geometry::ShapeType::SPHERE &&
      type_b == geometry::ShapeType::BOX) {
    return generate_sphere_box(a, b);
  }
  if (type_a == geometry::ShapeType::BOX &&
      type_b == geometry::ShapeType::SPHERE) {
    Contact c = generate_sphere_box(b, a);
    std::swap(c.body_a, c.body_b);
    c.normal = c.normal * -1.0f;
    compute_tangents(c.normal, c.tangent1, c.tangent2);
    return c;
  }

  return Contact();
}

} // namespace realis
