#include "solver.hpp"
#include "../dynamics/rigid_body.hpp"
#include <algorithm>
#include <cmath>
#include <vector>

namespace realis {

namespace {

Real directional_inv_mass(const RigidBody* a, const RigidBody* b,
                          const Vec3& rA, const Vec3& rB,
                          const Mat3& RA_T, const Mat3& RB_T,
                          const Vec3& dir) {
    Real inv_k = a->inv_mass + b->inv_mass;
    if (a->inv_mass > 0.0) {
        Vec3 rAxD_body = RA_T * rA.cross(dir);
        inv_k += rAxD_body.dot(a->inv_inertia_tensor * rAxD_body);
    }
    if (b->inv_mass > 0.0) {
        Vec3 rBxD_body = RB_T * rB.cross(dir);
        inv_k += rBxD_body.dot(b->inv_inertia_tensor * rBxD_body);
    }
    return inv_k;
}

Vec3 contact_point_velocity(const RigidBody* body, const Mat3& R, const Vec3& r) {
    Vec3 w_world = R * body->angular_velocity;
    return body->velocity + w_world.cross(r);
}

void apply_point_impulse(RigidBody* a, RigidBody* b,
                         const Vec3& rA, const Vec3& rB,
                         const Mat3& RA_T, const Mat3& RB_T,
                         const Vec3& impulse) {
    if (a->inv_mass > 0.0) {
        a->velocity = a->velocity - impulse * a->inv_mass;
        Vec3 tau_body = RA_T * rA.cross(impulse);
        a->angular_velocity = a->angular_velocity - (a->inv_inertia_tensor * tau_body);
    }
    if (b->inv_mass > 0.0) {
        b->velocity = b->velocity + impulse * b->inv_mass;
        Vec3 tau_body = RB_T * rB.cross(impulse);
        b->angular_velocity = b->angular_velocity + (b->inv_inertia_tensor * tau_body);
    }
}

} // namespace

void ContactSolver::solve_contacts(std::vector<Contact>& contacts) {
    if (contacts.empty()) return;

    // Precompute restitution velocity bias once per contact before PGS passes.
    std::vector<Real> restitution_bias(contacts.size(), 0.0);
    for (size_t i = 0; i < contacts.size(); ++i) {
        auto& contact = contacts[i];
        if (!contact.colliding || !contact.body_a || !contact.body_b) continue;
        Mat3 RA = contact.body_a->orientation.to_mat3();
        Mat3 RB = contact.body_b->orientation.to_mat3();
        Vec3 rA = contact.point - contact.body_a->position;
        Vec3 rB = contact.point - contact.body_b->position;
        Vec3 rv = contact_point_velocity(contact.body_b, RB, rB) -
                  contact_point_velocity(contact.body_a, RA, rA);
        Real velAlongNormal = rv.dot(contact.normal);
        if (velAlongNormal < -0.5) {
            restitution_bias[i] = contact.restitution * velAlongNormal;
        }
    }

    const int NUM_ITERATIONS = 10;

    for (int iter = 0; iter < NUM_ITERATIONS; ++iter) {
        for (size_t i = 0; i < contacts.size(); ++i) {
            auto& contact = contacts[i];
            if (!contact.colliding || !contact.body_a || !contact.body_b) continue;

            RigidBody* a = contact.body_a;
            RigidBody* b = contact.body_b;

            Mat3 RA = a->orientation.to_mat3();
            Mat3 RB = b->orientation.to_mat3();
            Mat3 RA_T = RA.transpose();
            Mat3 RB_T = RB.transpose();
            Vec3 rA = contact.point - a->position;
            Vec3 rB = contact.point - b->position;

            Real invK_n = directional_inv_mass(a, b, rA, rB, RA_T, RB_T, contact.normal);
            if (invK_n <= REALIS_EPS) continue;

            Vec3 rv = contact_point_velocity(b, RB, rB) - contact_point_velocity(a, RA, rA);
            Real velAlongNormal = rv.dot(contact.normal);

            Real normal_j = -(velAlongNormal + restitution_bias[i]) / invK_n;

            Real old_normal_impulse = contact.accumulated_normal_impulse;
            contact.accumulated_normal_impulse = std::max(old_normal_impulse + normal_j, 0.0);
            Real iter_normal_j = contact.accumulated_normal_impulse - old_normal_impulse;

            apply_point_impulse(a, b, rA, rB, RA_T, RB_T, contact.normal * iter_normal_j);

            rv = contact_point_velocity(b, RB, rB) - contact_point_velocity(a, RA, rA);

            Real invK_t1 = directional_inv_mass(a, b, rA, rB, RA_T, RB_T, contact.tangent1);
            Real invK_t2 = directional_inv_mass(a, b, rA, rB, RA_T, RB_T, contact.tangent2);

            Real jt1 = (invK_t1 > REALIS_EPS) ? (-rv.dot(contact.tangent1) / invK_t1) : 0.0;
            Real jt2 = (invK_t2 > REALIS_EPS) ? (-rv.dot(contact.tangent2) / invK_t2) : 0.0;

            Real max_friction = contact.friction * contact.accumulated_normal_impulse;

            Real old_t1 = contact.accumulated_tangent1_impulse;
            contact.accumulated_tangent1_impulse =
                std::max(-max_friction, std::min(old_t1 + jt1, max_friction));
            Real iter_jt1 = contact.accumulated_tangent1_impulse - old_t1;

            Real old_t2 = contact.accumulated_tangent2_impulse;
            contact.accumulated_tangent2_impulse =
                std::max(-max_friction, std::min(old_t2 + jt2, max_friction));
            Real iter_jt2 = contact.accumulated_tangent2_impulse - old_t2;

            Vec3 impulse_friction = contact.tangent1 * iter_jt1 + contact.tangent2 * iter_jt2;
            apply_point_impulse(a, b, rA, rB, RA_T, RB_T, impulse_friction);
        }
    }

    // Positional projection (Baumgarte-slop) to prevent resting/stacked bodies from sinking.
    const Real slop = 0.002;
    const Real percent = 0.5;
    for (auto& contact : contacts) {
        if (!contact.colliding || !contact.body_a || !contact.body_b) continue;
        RigidBody* a = contact.body_a;
        RigidBody* b = contact.body_b;
        Real invMassSum = a->inv_mass + b->inv_mass;
        if (invMassSum <= REALIS_EPS) continue;

        Real excess = std::max(contact.penetration - slop, 0.0);
        if (excess > 0.0) {
            Vec3 correction = contact.normal * ((excess / invMassSum) * percent);
            if (a->inv_mass > 0.0) a->position = a->position - correction * a->inv_mass;
            if (b->inv_mass > 0.0) b->position = b->position + correction * b->inv_mass;
        }
    }
}

} // namespace realis
