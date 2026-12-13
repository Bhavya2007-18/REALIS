#include "contact_resolver.hpp"
#include <algorithm>
#include <cmath>

namespace realis {

void ContactResolver::resolve_contact(RigidBody& a, RigidBody& b, const Contact& contact) {
    Real inv_mass_sum = a.inv_mass + b.inv_mass;
    if (inv_mass_sum <= 1e-12) return;

    const Real percent = 0.2;
    const Real slop = 0.01;

    Vec3 correction = contact.normal * (std::max(contact.penetration - slop, 0.0) / inv_mass_sum * percent);
    a.position = a.position - correction * a.inv_mass;
    b.position = b.position + correction * b.inv_mass;

    Vec3 relative_velocity = b.velocity - a.velocity;
    Real velocity_along_normal = relative_velocity.dot(contact.normal);
    if (velocity_along_normal > 0.0) return;

    Real e = 0.5;
    Real j = -(1.0 + e) * velocity_along_normal / inv_mass_sum;

    Vec3 impulse = contact.normal * j;
    a.velocity = a.velocity - impulse * a.inv_mass;
    b.velocity = b.velocity + impulse * b.inv_mass;
}

} // namespace realis
