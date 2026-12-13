#include "../../engine/constraints/distance_constraint.hpp"
#include "../../engine/core/integrator.hpp"
#include "../../engine/core/world.hpp"
#include "../../engine/dynamics/rigid_body.hpp"
#include "../../engine/dynamics/uniform_gravity.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>

using namespace realis;

int main() {
    // 2000-step simple pendulum regression: check bounded constraint drift & finite state.
    const float dt = 0.005f;
    const float L = 2.0f;

    World world(dt);
    SemiImplicitEuler integrator;
    world.set_integrator(&integrator);

    UniformGravityField gravity(9.81f);
    world.add_force_field(&gravity);

    RigidBody pivot;
    pivot.mass = 0.0f;
    pivot.inv_mass = 0.0f;
    pivot.inv_inertia_tensor = Mat3::zero();
    pivot.position = Vec3(0.0f, 5.0f, 0.0f);

    RigidBody bob;
    bob.mass = 1.0f;
    bob.inv_mass = 1.0f;
    bob.position = Vec3(L * std::sin(0.2f), 5.0f - L * std::cos(0.2f), 0.0f);
    bob.velocity = Vec3(0.0f, 0.0f, 0.0f);

    world.add_body(&pivot);
    world.add_body(&bob);

    DistanceConstraint rod(&pivot, &bob, L);
    world.add_constraint(&rod);

    float initial_energy = world.compute_energy();
    float max_len_err = 0.0f;

    for (int i = 0; i < 2000; ++i) {
        world.step();
        if (!std::isfinite(bob.position.x) || !std::isfinite(bob.position.y)) {
            std::cerr << "FAIL: NaN/Inf encountered at step " << i << "\n";
            return 1;
        }
        float cur_len = (bob.position - pivot.position).magnitude();
        float err = std::abs(cur_len - L);
        if (err > max_len_err) max_len_err = err;
    }

    float final_energy = world.compute_energy();
    float drift_pct = std::abs(final_energy - initial_energy) / std::max(std::abs(initial_energy), 1e-4f) * 100.0f;
    std::cout << "Long-run pendulum: max_len_err=" << max_len_err << "m, energy_drift=" << drift_pct << "%\n";

    if (max_len_err > 0.05f || drift_pct > 5.0f) {
        std::cerr << "FAIL: Pendulum stability regression exceeded bounds\n";
        return 1;
    }

    std::cout << "PASS: Long-run stability test\n";
    return 0;
}
