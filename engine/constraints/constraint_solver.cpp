#include "constraint_solver.hpp"
#include "../math/matrix_solver.hpp"
#include <algorithm>
#include <cmath>

namespace realis {

void ConstraintSolver::solve(std::vector<Constraint *> &constraints, float dt) {
  if (constraints.empty() || dt <= 1e-6f)
    return;

  for (auto *c : constraints) {
    if (!c)
      continue;
    c->bias = 0.0f;
    c->C_val = 0.0f;
    c->pre_step(dt);

    float invMass = 0.0f;
    if (c->bodyA && c->bodyA->inv_mass > 0.0f) {
      invMass += c->linearA.dot(c->linearA) * c->bodyA->inv_mass;
      Mat3 rA_T = c->bodyA->orientation.to_mat3().transpose();
      Vec3 angA_body = rA_T * c->angularA;
      invMass += angA_body.dot(c->bodyA->inv_inertia_tensor * angA_body);
    }
    if (c->bodyB && c->bodyB->inv_mass > 0.0f) {
      invMass += c->linearB.dot(c->linearB) * c->bodyB->inv_mass;
      Mat3 rB_T = c->bodyB->orientation.to_mat3().transpose();
      Vec3 angB_body = rB_T * c->angularB;
      invMass += angB_body.dot(c->bodyB->inv_inertia_tensor * angB_body);
    }
    c->effectiveMass = (invMass > 1e-12f) ? 1.0f / invMass : 0.0f;

    // Apply bounded Baumgarte position stabilization unless constraint already
    // computed a custom bias (e.g., ContactConstraint or SpringConstraint).
    if (c->bias == 0.0f && std::abs(c->C_val) > 1e-9f) {
      c->bias = (baumgarte_beta / dt) * c->C_val;
    }

    c->lambda = 0.0f;
  }

  const int solver_iters = std::max(1, iterations);
  for (int iter = 0; iter < solver_iters; ++iter) {
    for (auto *c : constraints) {
      if (!c || c->effectiveMass <= 0.0f)
        continue;

      c->update_limits();

      float jv = 0.0f;
      Vec3 angA_body(0.0f, 0.0f, 0.0f);
      Vec3 angB_body(0.0f, 0.0f, 0.0f);

      if (c->bodyA) {
        Mat3 rA_T = c->bodyA->orientation.to_mat3().transpose();
        angA_body = rA_T * c->angularA;
        jv += c->linearA.dot(c->bodyA->velocity);
        jv += angA_body.dot(c->bodyA->angular_velocity);
      }
      if (c->bodyB) {
        Mat3 rB_T = c->bodyB->orientation.to_mat3().transpose();
        angB_body = rB_T * c->angularB;
        jv += c->linearB.dot(c->bodyB->velocity);
        jv += angB_body.dot(c->bodyB->angular_velocity);
      }

      float motorBias = c->motorEnabled ? -c->targetVelocity : 0.0f;
      float deltaLambda = c->effectiveMass * (-(jv + c->bias + motorBias));

      float oldLambda = c->lambda;
      c->lambda += deltaLambda;

      // Motor maxForce is in N or N*m; velocity-level impulse limit is maxForce * dt.
      float minL = c->motorEnabled ? -c->maxForce * dt : c->minLambda;
      float maxL = c->motorEnabled ? c->maxForce * dt : c->maxLambda;

      if (c->lambda < minL)
        c->lambda = minL;
      if (c->lambda > maxL)
        c->lambda = maxL;

      deltaLambda = c->lambda - oldLambda;

      if (c->bodyA && c->bodyA->inv_mass > 0.0f) {
        c->bodyA->velocity = c->bodyA->velocity +
                             c->linearA * (deltaLambda * c->bodyA->inv_mass);
        c->bodyA->angular_velocity =
            c->bodyA->angular_velocity +
            c->bodyA->inv_inertia_tensor * (angA_body * deltaLambda);
      }
      if (c->bodyB && c->bodyB->inv_mass > 0.0f) {
        c->bodyB->velocity = c->bodyB->velocity +
                             c->linearB * (deltaLambda * c->bodyB->inv_mass);
        c->bodyB->angular_velocity =
            c->bodyB->angular_velocity +
            c->bodyB->inv_inertia_tensor * (angB_body * deltaLambda);
      }
    }
  }
}

} // namespace realis
