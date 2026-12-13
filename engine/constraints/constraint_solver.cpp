#include "constraint_solver.hpp"
#include <algorithm>
#include <cmath>

namespace realis {

namespace {

inline void apply_row_impulse(Constraint* c,
                              const Vec3& angA_body,
                              const Vec3& angB_body,
                              Real deltaLambda) {
    if (c->bodyA && c->bodyA->inv_mass > 0.0) {
        c->bodyA->velocity = c->bodyA->velocity + c->linearA * (deltaLambda * c->bodyA->inv_mass);
        c->bodyA->angular_velocity =
            c->bodyA->angular_velocity + (c->bodyA->inv_inertia_tensor * (angA_body * deltaLambda));
    }
    if (c->bodyB && c->bodyB->inv_mass > 0.0) {
        c->bodyB->velocity = c->bodyB->velocity + c->linearB * (deltaLambda * c->bodyB->inv_mass);
        c->bodyB->angular_velocity =
            c->bodyB->angular_velocity + (c->bodyB->inv_inertia_tensor * (angB_body * deltaLambda));
    }
}

} // namespace

void ConstraintSolver::solve(std::vector<Constraint*>& constraints, Real dt) {
    if (constraints.empty() || dt <= REALIS_EPS) return;

    const size_t n = constraints.size();
    std::vector<Vec3> cached_angA_body(n);
    std::vector<Vec3> cached_angB_body(n);

    for (size_t i = 0; i < n; ++i) {
        Constraint* c = constraints[i];
        if (!c) continue;
        c->bias = 0.0;
        c->C_val = 0.0;
        c->pre_step(dt);

        Real invMass = 0.0;
        if (c->bodyA && c->bodyA->inv_mass > 0.0) {
            invMass += c->linearA.dot(c->linearA) * c->bodyA->inv_mass;
            Mat3 rA_T = c->bodyA->orientation.to_mat3().transpose();
            cached_angA_body[i] = rA_T * c->angularA;
            invMass += cached_angA_body[i].dot(c->bodyA->inv_inertia_tensor * cached_angA_body[i]);
        } else if (c->bodyA) {
            cached_angA_body[i] = c->bodyA->orientation.to_mat3().transpose() * c->angularA;
        }
        if (c->bodyB && c->bodyB->inv_mass > 0.0) {
            invMass += c->linearB.dot(c->linearB) * c->bodyB->inv_mass;
            Mat3 rB_T = c->bodyB->orientation.to_mat3().transpose();
            cached_angB_body[i] = rB_T * c->angularB;
            invMass += cached_angB_body[i].dot(c->bodyB->inv_inertia_tensor * cached_angB_body[i]);
        } else if (c->bodyB) {
            cached_angB_body[i] = c->bodyB->orientation.to_mat3().transpose() * c->angularB;
        }
        c->effectiveMass = (invMass > 1e-18) ? (1.0 / invMass) : 0.0;

        // Bounded Baumgarte position stabilization unless constraint set custom bias.
        if (c->bias == 0.0 && std::abs(c->C_val) > 1e-12) {
            c->bias = (baumgarte_beta / dt) * c->C_val;
        }

        c->last_dt = dt;

        // Warm-start from cached previous substep impulse for fast closed-loop convergence.
        if (c->allowWarmStart && warm_start_factor > 0.0 && c->effectiveMass > 0.0) {
            Real motorLimit = std::max(0.0, c->isAngularMotor ? c->maxTorque : c->maxForce);
            Real minL = c->motorEnabled ? -motorLimit * dt : c->minLambda;
            Real maxL = c->motorEnabled ? motorLimit * dt : c->maxLambda;
            Real warm = std::max(minL, std::min(maxL, c->prev_lambda * warm_start_factor));
            c->lambda = warm;
            if (std::abs(warm) > 0.0) {
                apply_row_impulse(c, cached_angA_body[i], cached_angB_body[i], warm);
            }
        } else {
            c->lambda = 0.0;
        }
    }

    const int solver_iters = std::max(1, iterations);
    for (int iter = 0; iter < solver_iters; ++iter) {
        for (size_t i = 0; i < n; ++i) {
            Constraint* c = constraints[i];
            if (!c || c->effectiveMass <= 0.0) continue;

            c->update_limits();

            Real jv = 0.0;
            if (c->bodyA) {
                jv += c->linearA.dot(c->bodyA->velocity);
                jv += cached_angA_body[i].dot(c->bodyA->angular_velocity);
            }
            if (c->bodyB) {
                jv += c->linearB.dot(c->bodyB->velocity);
                jv += cached_angB_body[i].dot(c->bodyB->angular_velocity);
            }

            Real motorBias = c->motorEnabled ? -c->targetVelocity : 0.0;
            Real deltaLambda = c->effectiveMass * (-(jv + c->bias + motorBias));

            Real oldLambda = c->lambda;
            c->lambda += deltaLambda;

            // Separate linear actuator impulse clamp (maxForce [N] * dt) from rotational
            // actuator angular impulse clamp (maxTorque [N*m] * dt).
            Real motorLimit = std::max(0.0, c->isAngularMotor ? c->maxTorque : c->maxForce);
            Real minL = c->motorEnabled ? -motorLimit * dt : c->minLambda;
            Real maxL = c->motorEnabled ? motorLimit * dt : c->maxLambda;

            if (c->lambda < minL) c->lambda = minL;
            if (c->lambda > maxL) c->lambda = maxL;

            deltaLambda = c->lambda - oldLambda;
            apply_row_impulse(c, cached_angA_body[i], cached_angB_body[i], deltaLambda);
        }
    }

    for (size_t i = 0; i < n; ++i) {
        if (constraints[i]) {
            constraints[i]->prev_lambda = constraints[i]->lambda;
        }
    }
}

} // namespace realis
