#include "energy_monitor.hpp"

namespace realis {

float EnergyMonitor::compute_total_energy(const std::vector<RigidBody*>& bodies, const Vec3& gravity) {
    float total_ke = 0.0f;
    float total_pe = 0.0f;

    for (const auto* body : bodies) {
        if (!body || body->inv_mass <= 0.0f) {
            continue;
        }
        float v_sq = body->velocity.dot(body->velocity);
        total_ke += 0.5f * body->mass * v_sq;

        Vec3 Iw = body->inertia_tensor * body->angular_velocity;
        total_ke += 0.5f * body->angular_velocity.dot(Iw);

        total_pe += -body->mass * gravity.dot(body->position);
    }

    return total_ke + total_pe;
}

} // namespace realis
