#pragma once
#include "constraint.hpp"
#include "../geometry/contact_generator.hpp"

namespace realis {

class ContactConstraint : public Constraint {
public:
    geometry::ContactPoint contact;

    ContactConstraint(RigidBody* a, RigidBody* b, const geometry::ContactPoint& cp);

    void pre_step(Real dt) override;
};

class FrictionConstraint : public Constraint {
public:
    geometry::ContactPoint contact;
    Vec3 tangent;
    Real friction_coeff;
    ContactConstraint* normal_constraint;

    FrictionConstraint(RigidBody* a, RigidBody* b, const geometry::ContactPoint& cp,
                       const Vec3& tan, Real mu, ContactConstraint* nc);

    void pre_step(Real dt) override;
    void update_limits() override;
};

} // namespace realis
