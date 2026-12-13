// Flagship REALIS v1.0 Mechanism Benchmark: Motor-Driven Crank-Slider (Stage 2 Task 5).
// Exact 4-body / 4-joint canonical topology:
//   - Ground (fixed)
//   - Crank (r = 0.05 m) connected to Ground via motorized Revolute (w = 10 rad/s, max_torque = 50 N*m)
//   - Connecting Rod (l = 0.15 m) connected to Crank via Revolute
//   - Piston connected to Connecting Rod via Revolute and to Ground via Prismatic (X-axis)

#include "../../engine/simulation/rigid_body_simulation.hpp"
#include "../../engine/verification/residuals.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>

using namespace realis;
using namespace realis::verification;

int main() {
    const Real r = 0.05;   // Crank radius [m]
    const Real l = 0.15;   // Connecting rod length [m]
    const Real omega_target = 10.0; // [rad/s]

    RigidBodySimulation sim;
    SimulationConfig cfg;
    cfg.dt = 0.0005;
    cfg.sub_steps = 1;
    cfg.gravity = Vec3(0.0, -9.81, 0.0);
    cfg.enable_collision = false;
    cfg.enable_constraints = true;
    cfg.constraint_iterations = 60;
    cfg.baumgarte_beta = 0.25;
    sim.initialize(cfg);

    BodyDef ground;
    ground.id = "ground";
    ground.is_static = true;
    ground.shape_type = "box";
    ground.half_extents = Vec3(0.25, 0.02, 0.05);
    sim.add_body(ground);

    BodyDef crank;
    crank.id = "crank";
    crank.position = Vec3(0.5 * r, 0.0, 0.0);
    crank.mass = 0.20;
    crank.shape_type = "box";
    crank.half_extents = Vec3(0.5 * r, 0.008, 0.008);
    sim.add_body(crank);

    BodyDef conrod;
    conrod.id = "conrod";
    conrod.position = Vec3(r + 0.5 * l, 0.0, 0.0);
    conrod.mass = 0.30;
    conrod.shape_type = "box";
    conrod.half_extents = Vec3(0.5 * l, 0.006, 0.006);
    sim.add_body(conrod);

    BodyDef piston;
    piston.id = "piston";
    piston.position = Vec3(r + l, 0.0, 0.0);
    piston.mass = 0.25;
    piston.shape_type = "box";
    piston.half_extents = Vec3(0.015, 0.015, 0.015);
    sim.add_body(piston);

    // Joint 1: Crank-Ground motorized revolute at origin
    ConstraintDef j_crank_ground;
    j_crank_ground.id = "j_crank_ground";
    j_crank_ground.type = "revolute";
    j_crank_ground.body_a = "crank";
    j_crank_ground.body_b = "ground";
    j_crank_ground.anchor_a = Vec3(-0.5 * r, 0.0, 0.0);
    j_crank_ground.anchor_b = Vec3(0.0, 0.0, 0.0);
    j_crank_ground.axis = Vec3(0.0, 0.0, 1.0);
    j_crank_ground.motor_enabled = true;
    j_crank_ground.target_angular_velocity_rad_s = omega_target;
    j_crank_ground.max_torque_Nm = 50.0;
    sim.add_constraint(j_crank_ground);

    // Joint 2: Crankpin revolute (conrod <-> crank)
    ConstraintDef j_crank_rod;
    j_crank_rod.id = "j_crank_rod";
    j_crank_rod.type = "revolute";
    j_crank_rod.body_a = "conrod";
    j_crank_rod.body_b = "crank";
    j_crank_rod.anchor_a = Vec3(-0.5 * l, 0.0, 0.0);
    j_crank_rod.anchor_b = Vec3(0.5 * r, 0.0, 0.0);
    j_crank_rod.axis = Vec3(0.0, 0.0, 1.0);
    sim.add_constraint(j_crank_rod);

    // Joint 3: Wristpin revolute (piston <-> conrod)
    ConstraintDef j_rod_piston;
    j_rod_piston.id = "j_rod_piston";
    j_rod_piston.type = "revolute";
    j_rod_piston.body_a = "piston";
    j_rod_piston.body_b = "conrod";
    j_rod_piston.anchor_a = Vec3(0.0, 0.0, 0.0);
    j_rod_piston.anchor_b = Vec3(0.5 * l, 0.0, 0.0);
    j_rod_piston.axis = Vec3(0.0, 0.0, 1.0);
    sim.add_constraint(j_rod_piston);

    // Joint 4: Piston-Ground prismatic along +X
    ConstraintDef j_piston_ground;
    j_piston_ground.id = "j_piston_ground";
    j_piston_ground.type = "prismatic";
    j_piston_ground.body_a = "piston";
    j_piston_ground.body_b = "ground";
    j_piston_ground.anchor_a = Vec3(0.0, 0.0, 0.0);
    j_piston_ground.anchor_b = Vec3(0.0, 0.0, 0.0);
    j_piston_ground.axis = Vec3(1.0, 0.0, 0.0);
    sim.add_constraint(j_piston_ground);

    const int total_steps = 4400; // 2.2 s -> ~3.5 full revolutions at 10 rad/s
    Real max_pos_err = 0.0;
    Real max_vel_err = 0.0;
    Real max_acc_err = 0.0;
    Real max_transverse_drift = 0.0;
    Real max_joint_err = 0.0;
    Real max_RF = 0.0;
    Real max_RM = 0.0;
    Real x_min = 1e9;
    Real x_max = -1e9;
    Real peak_vel_ana = r * omega_target * 1.1;
    Real peak_acc_ana = r * omega_target * omega_target * (1.0 + r / l);

    Vec3 prev_piston_v(0.0, 0.0, 0.0);
    Vec3 prev_rod_v(0.0, 0.0, 0.0);
    Vec3 prev_rod_w(0.0, 0.0, 0.0);
    Quat prev_rod_q(1.0, 0.0, 0.0, 0.0);

    for (int step = 0; step < total_steps; ++step) {
        const RigidBody* b_crank = sim.get_body("crank");
        const RigidBody* b_rod = sim.get_body("conrod");
        const RigidBody* b_piston = sim.get_body("piston");

        prev_piston_v = b_piston->velocity;
        prev_rod_v = b_rod->velocity;
        prev_rod_w = b_rod->angular_velocity;
        prev_rod_q = b_rod->orientation;

        sim.step();

        if (!sim.validate() || sim.has_diverged()) {
            std::cerr << "FAIL: crank-slider diverged at step " << step << "\n";
            return 1;
        }

        // Measure crank angle from crankpin position relative to origin
        Vec3 crank_pin = b_crank->position + b_crank->orientation.rotate(Vec3(0.5 * r, 0.0, 0.0));
        Real theta = std::atan2(crank_pin.y, crank_pin.x);
        Real s = std::sin(theta);
        Real c = std::cos(theta);
        Real rad = std::sqrt(std::max(1e-12, l * l - r * r * s * s));

        Real x_ana = r * c + rad;
        Real x_sim = b_piston->position.x;

        max_pos_err = std::max(max_pos_err, std::abs(x_sim - x_ana));
        max_transverse_drift = std::max(max_transverse_drift,
            std::max(std::abs(b_piston->position.y), std::abs(b_piston->position.z)));

        if (step >= 400) { // After startup ramp (0.2 s)
            x_min = std::min(x_min, x_sim);
            x_max = std::max(x_max, x_sim);

            Real w = b_crank->angular_velocity.z;
            Real xdot_ana = -r * w * s - (r * r * w * s * c) / rad;
            Real xdot_sim = b_piston->velocity.x;
            max_vel_err = std::max(max_vel_err, std::abs(xdot_sim - xdot_ana) / peak_vel_ana);

            Real xddot_ana = -r * w * w * c -
                (r * r * w * w * (std::cos(2.0 * theta) * (l * l - r * r * s * s) + r * r * s * s * c * c)) /
                (rad * rad * rad);
            Real xddot_sim = (b_piston->velocity.x - prev_piston_v.x) / cfg.dt;
            if (std::abs(w - omega_target) < 0.05) {
                max_acc_err = std::max(max_acc_err, std::abs(xddot_sim - xddot_ana) / peak_acc_ana);
            }

            // Check joint position errors and connecting-rod dynamic equilibrium every 20 steps
            if (step % 20 == 0) {
                auto reactions = sim.get_joint_reactions();
                Vec3 f_rod_total = cfg.gravity * b_rod->mass;
                Vec3 m_rod_total(0.0, 0.0, 0.0);

                for (const auto& rx : reactions) {
                    max_joint_err = std::max(max_joint_err, rx.constraint_error);
                    if (rx.id == "j_crank_rod") {
                        // conrod is body_a
                        f_rod_total = f_rod_total + Vec3(rx.force_x, rx.force_y, rx.force_z);
                        m_rod_total = m_rod_total + Vec3(rx.torque_x, rx.torque_y, rx.torque_z);
                    } else if (rx.id == "j_rod_piston") {
                        // conrod is body_b
                        f_rod_total = f_rod_total + Vec3(rx.force_b_x, rx.force_b_y, rx.force_b_z);
                        m_rod_total = m_rod_total + Vec3(rx.torque_b_x, rx.torque_b_y, rx.torque_b_z);
                    }
                }

                Vec3 a_rod = (b_rod->velocity - prev_rod_v) * (1.0 / cfg.dt);
                Vec3 alpha_rod_body = (b_rod->angular_velocity - prev_rod_w) * (1.0 / cfg.dt);
                Mat3 R_rod = prev_rod_q.to_mat3();
                Vec3 Iw_body = b_rod->inertia_tensor * prev_rod_w;
                Vec3 Ialpha_plus_wxIw_world = R_rod * (b_rod->inertia_tensor * alpha_rod_body +
                                                       prev_rod_w.cross(Iw_body));

                Real F_ref = std::max(b_rod->mass * 9.81, (a_rod * b_rod->mass).magnitude());
                Real M_ref = std::max(F_ref * (0.5 * l), Ialpha_plus_wxIw_world.magnitude());

                Real R_F = compute_force_residual(f_rod_total, a_rod * b_rod->mass, F_ref);
                Real R_M = compute_moment_residual(m_rod_total, Ialpha_plus_wxIw_world, M_ref);
                max_RF = std::max(max_RF, R_F);
                max_RM = std::max(max_RM, R_M);
            }
        }
    }

    Real stroke = x_max - x_min;
    Real stroke_err = std::abs(stroke - 2.0 * r);

    bool ok = max_pos_err < 1e-3 &&
              stroke_err < 1e-3 &&
              max_vel_err < 0.02 &&
              max_acc_err < 0.02 &&
              max_transverse_drift < 1e-4 &&
              max_joint_err < 1e-4 &&
              max_RF < 1e-2 &&
              max_RM < 1e-2;

    if (!ok) {
        std::cerr << "FAIL: crank-slider benchmark failed:\n"
                  << "  max_pos_err=" << max_pos_err << " m (tol 1e-3)\n"
                  << "  stroke=" << stroke << " m (expected " << 2.0 * r << ", err=" << stroke_err << ")\n"
                  << "  max_vel_err_rel=" << max_vel_err << " (tol 0.02)\n"
                  << "  max_acc_err_rel=" << max_acc_err << " (tol 0.02)\n"
                  << "  max_transverse_drift=" << max_transverse_drift << " m (tol 1e-4)\n"
                  << "  max_joint_err=" << max_joint_err << " m (tol 1e-4)\n"
                  << "  max_R_F=" << max_RF << " max_R_M=" << max_RM << " (tol 1e-2)\n";
        return 1;
    }

    std::cout << "PASS: Crank-Slider flagship benchmark (pos_err=" << max_pos_err
              << " m, stroke=" << stroke << " m, vel_rel=" << max_vel_err
              << ", acc_rel=" << max_acc_err << ", R_F=" << max_RF << ", R_M=" << max_RM << ")\n";
    return 0;
}
