// 2:1 Gear Train Verification Benchmark (Stage 2 Task 4).
// Verifies angular velocity ratio (w2/w1 = -0.5), reaction torque ratio (|tau2/tau1| = 2.0),
// motor torque clamping (<= 20.0 N*m), and scale-normalized moment residual (R_M < 1e-2).

#include "../../engine/simulation/rigid_body_simulation.hpp"
#include "../../engine/verification/residuals.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>

using namespace realis;
using namespace realis::verification;

int main() {
    RigidBodySimulation sim;
    SimulationConfig cfg;
    cfg.dt = 0.0005;
    cfg.sub_steps = 1;
    cfg.gravity = Vec3(0.0, 0.0, 0.0);
    cfg.enable_collision = false;
    cfg.enable_constraints = true;
    cfg.constraint_iterations = 40;
    cfg.baumgarte_beta = 0.2;
    sim.initialize(cfg);

    BodyDef ground;
    ground.id = "ground";
    ground.is_static = true;
    ground.shape_type = "box";
    ground.half_extents = Vec3(0.5, 0.1, 0.5);
    sim.add_body(ground);

    BodyDef gear1;
    gear1.id = "gear1";
    gear1.position = Vec3(0.0, 0.0, 0.0);
    gear1.mass = 1.0;
    gear1.shape_type = "sphere";
    gear1.radius = 0.2; // I_z = 0.4 * 1 * 0.04 = 0.016
    sim.add_body(gear1);

    BodyDef gear2;
    gear2.id = "gear2";
    gear2.position = Vec3(0.6, 0.0, 0.0);
    gear2.mass = 2.0;
    gear2.shape_type = "sphere";
    gear2.radius = 0.4; // I_z = 0.4 * 2 * 0.16 = 0.128
    sim.add_body(gear2);

    // Gear 1 driven by revolute motor on ground (10 rad/s, max 20 N*m)
    ConstraintDef rev1;
    rev1.id = "rev1";
    rev1.type = "revolute";
    rev1.body_a = "gear1";
    rev1.body_b = "ground";
    rev1.anchor_a = Vec3(0.0, 0.0, 0.0);
    rev1.anchor_b = Vec3(0.0, 0.0, 0.0);
    rev1.axis = Vec3(0.0, 0.0, 1.0);
    rev1.motor_enabled = true;
    rev1.target_angular_velocity_rad_s = 10.0;
    rev1.max_torque_Nm = 20.0;
    sim.add_constraint(rev1);

    // Gear 2 mounted freely on ground
    ConstraintDef rev2;
    rev2.id = "rev2";
    rev2.type = "revolute";
    rev2.body_a = "gear2";
    rev2.body_b = "ground";
    rev2.anchor_a = Vec3(0.0, 0.0, 0.0);
    rev2.anchor_b = Vec3(0.6, 0.0, 0.0);
    rev2.axis = Vec3(0.0, 0.0, 1.0);
    sim.add_constraint(rev2);

    // 2:1 Gear reduction: w1 + 2 * w2 = 0 => w2/w1 = -0.5, |tau2/tau1| = 2.0
    ConstraintDef gear;
    gear.id = "gear_mesh";
    gear.type = "gear";
    gear.body_a = "gear1";
    gear.body_b = "gear2";
    gear.axis = Vec3(0.0, 0.0, 1.0);
    gear.distance = 2.0;
    sim.add_constraint(gear);

    const Vec3 load_torque_g2(0.0, 0.0, 4.0); // Opposes negative w2

    Real max_motor_torque = 0.0;
    for (int step = 0; step < 1000; ++step) {
        sim.apply_torque("gear2", load_torque_g2);
        sim.step();

        auto reactions = sim.get_joint_reactions();
        for (const auto& r : reactions) {
            if (r.id == "rev1") {
                max_motor_torque = std::max(max_motor_torque, std::abs(r.torque_z));
            }
        }
    }

    // Measure final step acceleration & equilibrium on gear2
    const RigidBody* g1 = sim.get_body("gear1");
    const RigidBody* g2 = sim.get_body("gear2");
    Vec3 w2_prev = g2->angular_velocity;
    sim.apply_torque("gear2", load_torque_g2);
    sim.step();
    Vec3 w2_next = g2->angular_velocity;
    Vec3 alpha2 = (w2_next - w2_prev) * (1.0 / cfg.dt);

    Real w1_z = g1->angular_velocity.z;
    Real w2_z = g2->angular_velocity.z;
    Real speed_ratio = w2_z / w1_z;

    Real tau_gear_1 = 0.0;
    Real tau_gear_2 = 0.0;
    auto reactions = sim.get_joint_reactions();
    for (const auto& r : reactions) {
        if (r.id == "gear_mesh") {
            tau_gear_1 = r.torque_z;
            tau_gear_2 = r.torque_b_z;
        }
    }

    Real torque_ratio = (std::abs(tau_gear_1) > 1e-9) ? std::abs(tau_gear_2 / tau_gear_1) : 0.0;
    Vec3 I_alpha2 = g2->inertia_tensor * alpha2;
    Real R_M = compute_moment_residual(
        Vec3(0.0, 0.0, tau_gear_2) + load_torque_g2,
        I_alpha2,
        load_torque_g2.magnitude()
    );

    bool ok = std::abs(w1_z - 10.0) < 0.05 &&
              std::abs(speed_ratio + 0.5) < 1e-2 &&
              std::abs(torque_ratio - 2.0) < 0.05 &&
              max_motor_torque <= 20.05 &&
              R_M < 1e-2;

    if (!ok) {
        std::cerr << "FAIL: gear train verification failed:\n"
                  << "  w1=" << w1_z << " w2=" << w2_z << " ratio=" << speed_ratio << "\n"
                  << "  tau1=" << tau_gear_1 << " tau2=" << tau_gear_2
                  << " |tau2/tau1|=" << torque_ratio << "\n"
                  << "  max_motor_torque=" << max_motor_torque << " R_M=" << R_M << "\n";
        return 1;
    }

    std::cout << "PASS: 2:1 Gear train (w2/w1=" << speed_ratio
              << ", |tau2/tau1|=" << torque_ratio
              << ", max_tau_motor=" << max_motor_torque
              << " N*m, R_M=" << R_M << ")\n";
    return 0;
}
