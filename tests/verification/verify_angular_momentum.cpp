// Torque-Free Asymmetric Rigid-Body Angular Momentum Benchmark (Stage 2 Task 5).
// Verifies world-frame angular momentum L = R * (I * omega) and rotational KE conservation
// under Euler gyroscopic precession (w x (I * w) != 0).

#include "../../engine/core/integrator.hpp"
#include "../../engine/core/world.hpp"
#include "../../engine/dynamics/rigid_body.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>

using namespace realis;

int main() {
    World world(0.001);
    RK4Integrator rk4;
    world.set_integrator(&rk4);

    RigidBody body;
    body.id = "asymmetric_rotor";
    body.mass = 2.0;
    body.inv_mass = 0.5;
    body.inertia_tensor = Mat3::diagonal(1.0, 2.0, 3.0);
    body.inv_inertia_tensor = body.inertia_tensor.inverse();
    body.angular_velocity = Vec3(1.0, 2.0, 3.0); // Non-principal axis -> full gyroscopic coupling

    world.add_body(&body);

    const Vec3 L0 = world.compute_angular_momentum();
    const Real T0 = world.compute_energy();
    Real max_L_err = 0.0;
    Real max_T_err = 0.0;

    for (int step = 0; step < 5000; ++step) {
        world.step();
        Vec3 L = world.compute_angular_momentum();
        Real T = world.compute_energy();
        max_L_err = std::max(max_L_err, (L - L0).magnitude() / L0.magnitude());
        max_T_err = std::max(max_T_err, std::abs(T - T0) / T0);
    }

    if (max_L_err >= 1e-3 || max_T_err >= 1e-3) {
        std::cerr << "FAIL: angular momentum/KE conservation failed (L_err="
                  << max_L_err << ", T_err=" << max_T_err << ")\n";
        return 1;
    }

    std::cout << "PASS: Torque-free asymmetric rigid body (L_err=" << max_L_err
              << ", T_err=" << max_T_err << ")\n";
    return 0;
}
