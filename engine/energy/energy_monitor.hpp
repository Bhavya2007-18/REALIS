#pragma once
#include "../dynamics/rigid_body.hpp"
#include "../math/real.hpp"
#include <vector>

namespace realis {

class EnergyMonitor {
public:
    static Real compute_total_energy(const std::vector<RigidBody*>& bodies, const Vec3& gravity);
};

} // namespace realis
