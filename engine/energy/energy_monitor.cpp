#include "energy_monitor.hpp"

namespace realis {

Real EnergyMonitor::compute_total_energy(const std::vector<RigidBody*>& bodies, const Vec3& gravity) {
    Real total_ke = 0.0;
    Real total_pe = 0.0;

    for (const auto* body : bodies) {
        if (!body || body->inv_mass <= 0.0) {
            continue;
        }
        Real v_sq = body->velocity.dot(body->velocity);
        total_ke += 0.5 * body->mass * v_sq;

        Vec3 Iw = body->inertia_tensor * body->angular_velocity;
        total_ke += 0.5 * body->angular_velocity.dot(Iw);

        total_pe += -body->mass * gravity.dot(body->position);
    }

    return total_ke + total_pe;
}

} // namespace realis
