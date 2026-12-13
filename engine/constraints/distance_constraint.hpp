#pragma once
#include "constraint.hpp"
#include <cmath>

namespace realis {

class DistanceConstraint : public Constraint {
public:
  float distance;
  Vec3 anchor_a;
  Vec3 anchor_b;
  float frequency;
  float damping;

  DistanceConstraint(RigidBody *a, RigidBody *b, float dist = 1.0f)
      : Constraint(a, b), distance(dist), anchor_a(0, 0, 0), anchor_b(0, 0, 0),
        frequency(0.0f), damping(0.0f) {}

  void pre_step(float dt) override {
    (void)dt;
    if (!bodyA)
      return;

    Vec3 rA = bodyA->orientation.rotate(anchor_a);
    Vec3 pA = bodyA->position + rA;

    Vec3 rB(0.0f, 0.0f, 0.0f);
    Vec3 pB = anchor_b;
    if (bodyB) {
      rB = bodyB->orientation.rotate(anchor_b);
      pB = bodyB->position + rB;
    }

    Vec3 n = pB - pA;
    float d = n.magnitude();

    if (d > 1e-4f) {
      n = n * (1.0f / d);
    } else {
      n = Vec3(0.0f, 1.0f, 0.0f);
    }

    linearA = n * -1.0f;
    angularA = rA.cross(n) * -1.0f;
    linearB = bodyB ? n : Vec3(0.0f, 0.0f, 0.0f);
    angularB = bodyB ? rB.cross(n) : Vec3(0.0f, 0.0f, 0.0f);

    C_val = d - distance;

    if (d > 1e-4f) {
      Vec3 vA = bodyA->velocity;
      Vec3 vB = bodyB ? bodyB->velocity : Vec3(0.0f, 0.0f, 0.0f);
      Vec3 rel_v = vB - vA;
      Vec3 n_dot = (rel_v - n * n.dot(rel_v)) * (1.0f / d);
      J_dot_v = n_dot.dot(rel_v);
    } else {
      J_dot_v = 0.0f;
    }

    bias = 0.0f;
  }
};

} // namespace realis
