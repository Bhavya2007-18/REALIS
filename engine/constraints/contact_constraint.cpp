#include "contact_constraint.hpp"
#include <algorithm>
#include <cmath>

namespace realis {

ContactConstraint::ContactConstraint(RigidBody* a, RigidBody* b, const geometry::ContactPoint& cp)
    : Constraint(a, b), contact(cp) {
    minLambda = 0.0;
    maxLambda = 1e20;
    allowWarmStart = false;
}

void ContactConstraint::pre_step(Real dt) {
    if (!bodyA || !bodyB) return;

    Vec3 rA = contact.position - bodyA->position;
    Vec3 rB = contact.position - bodyB->position;
    Vec3 n = contact.normal;

    linearA = n * -1.0;
    linearB = n;
    angularA = rA.cross(n) * -1.0;
    angularB = rB.cross(n);

    Real invMassSum = bodyA->inv_mass + bodyB->inv_mass;
    effectiveMass = (invMassSum > 0.0) ? 1.0 / invMassSum : 0.0;

    Real beta = 0.2;
    Real slop = 0.005;
    Real penetration = contact.penetration;

    bias = 0.0;
    if (penetration > slop && dt > REALIS_EPS) {
        bias = -(beta / dt) * (penetration - slop);
    }

    Real vy = (bodyB->velocity - bodyA->velocity).dot(n);
    Real e = 0.0;
    if (vy < -1.0) {
        bias += e * vy;
    }
}

FrictionConstraint::FrictionConstraint(RigidBody* a, RigidBody* b, const geometry::ContactPoint& cp,
                                       const Vec3& tan, Real mu, ContactConstraint* nc)
    : Constraint(a, b), contact(cp), tangent(tan), friction_coeff(mu), normal_constraint(nc) {
    minLambda = -1000.0;
    maxLambda = 1000.0;
    allowWarmStart = false;
}

void FrictionConstraint::pre_step(Real dt) {
    (void)dt;
    if (!bodyA || !bodyB) return;
    Vec3 rA = contact.position - bodyA->position;
    Vec3 rB = contact.position - bodyB->position;

    linearA = tangent * -1.0;
    linearB = tangent;
    angularA = rA.cross(tangent) * -1.0;
    angularB = rB.cross(tangent);

    Real invMassSum = bodyA->inv_mass + bodyB->inv_mass;
    effectiveMass = (invMassSum > 0.0) ? 1.0 / invMassSum : 0.0;

    bias = 0.0;
    update_limits();
}

void FrictionConstraint::update_limits() {
    if (normal_constraint) {
        Real limit = friction_coeff * std::max(0.0, normal_constraint->lambda);
        minLambda = -limit;
        maxLambda = limit;
    }
}

} // namespace realis
