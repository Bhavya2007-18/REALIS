#include "../../engine/core/integrator.hpp"
#include "../../engine/core/world.hpp"
#include "../../engine/dynamics/rigid_body.hpp"
#include "../../engine/dynamics/uniform_gravity.hpp"
#include <cmath>
#include <iostream>

using namespace realis;

int main() {
    const float dt = 0.005f;
    const float g = 9.81f;
    const float duration = 1.0f;
    const int steps = static_cast<int>(duration / dt);

    World world(dt);
    SemiImplicitEuler integrator;
    world.set_integrator(&integrator);

    UniformGravityField gravity(g);
    world.add_force_field(&gravity);

    RigidBody body;
    body.mass = 2.0f;
    body.inv_mass = 0.5f;
    body.position = Vec3(0.0f, 10.0f, 0.0f);
    body.velocity = Vec3(0.0f, 0.0f, 0.0f);
    world.add_body(&body);

    float initial_energy = world.compute_energy();
    for (int i = 0; i < steps; ++i) {
        world.step();
    }

    float expected_y = 10.0f - 0.5f * g * duration * duration;
    float expected_vy = -g * duration;
    float final_energy = world.compute_energy();
    float drift_pct = std::abs(final_energy - initial_energy) / std::abs(initial_energy) * 100.0f;

    std::cout << "Free fall y=" << body.position.y << " (expected " << expected_y
              << "), vy=" << body.velocity.y << " (expected " << expected_vy
              << "), drift=" << drift_pct << "%\n";

    if (std::abs(body.position.y - expected_y) > 0.05f ||
        std::abs(body.velocity.y - expected_vy) > 0.02f ||
        drift_pct > 1.0f) {
        std::cerr << "FAIL: Free fall analytical or energy check exceeded tolerance\n";
        return 1;
    }

    std::cout << "PASS: Free fall verification\n";
    return 0;
}
