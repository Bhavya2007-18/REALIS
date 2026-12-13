// Double Pendulum Coupled Multibody Benchmark (Stage 2 Task 5).
// Verifies coupled 2-link energy boundedness, finite dynamics, and constraint drift.

#include "../../engine/simulation/rigid_body_simulation.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>

using namespace realis;

int main() {
    const Real L1 = 0.5;
    const Real L2 = 0.5;
    const Real th1 = 30.0 * REALIS_PI / 180.0;
    const Real th2 = 45.0 * REALIS_PI / 180.0;

    RigidBodySimulation sim;
    SimulationConfig cfg;
    cfg.dt = 0.0005;
    cfg.sub_steps = 2;
    cfg.gravity = Vec3(0.0, -9.81, 0.0);
    cfg.enable_collision = false;
    cfg.enable_constraints = true;
    cfg.constraint_iterations = 50;
    cfg.baumgarte_beta = 0.2;
    sim.initialize(cfg);

    BodyDef pivot;
    pivot.id = "pivot";
    pivot.is_static = true;
    pivot.shape_type = "sphere";
    pivot.radius = 0.02;
    sim.add_body(pivot);

    Vec3 p1(L1 * std::sin(th1), -L1 * std::cos(th1), 0.0);
    Vec3 p2 = p1 + Vec3(L2 * std::sin(th2), -L2 * std::cos(th2), 0.0);

    BodyDef bob1;
    bob1.id = "bob1";
    bob1.position = p1;
    bob1.mass = 1.0;
    bob1.shape_type = "sphere";
    bob1.radius = 0.03;
    sim.add_body(bob1);

    BodyDef bob2;
    bob2.id = "bob2";
    bob2.position = p2;
    bob2.mass = 1.0;
    bob2.shape_type = "sphere";
    bob2.radius = 0.03;
    sim.add_body(bob2);

    ConstraintDef link1;
    link1.id = "link1";
    link1.type = "distance";
    link1.body_a = "pivot";
    link1.body_b = "bob1";
    link1.distance = L1;
    sim.add_constraint(link1);

    ConstraintDef link2;
    link2.id = "link2";
    link2.type = "distance";
    link2.body_a = "bob1";
    link2.body_b = "bob2";
    link2.distance = L2;
    sim.add_constraint(link2);

    const Real E0 = sim.compute_energy();
    const Real E_scale = 9.81 * (L1 + L2) * 2.0;
    Real max_drift = 0.0;
    Real max_len_err = 0.0;

    for (int step = 0; step < 4000; ++step) {
        sim.step();
        if (!sim.validate() || sim.has_diverged()) {
            std::cerr << "FAIL: double pendulum diverged at step " << step << "\n";
            return 1;
        }
        const RigidBody* b1 = sim.get_body("bob1");
        const RigidBody* b2 = sim.get_body("bob2");
        max_len_err = std::max(max_len_err, std::abs(b1->position.magnitude() - L1));
        max_len_err = std::max(max_len_err, std::abs((b2->position - b1->position).magnitude() - L2));
        max_drift = std::max(max_drift, std::abs(sim.compute_energy() - E0) / E_scale);
    }

    if (max_len_err >= 5e-4 || max_drift >= 0.02) {
        std::cerr << "FAIL: double pendulum bounds exceeded (len_err=" << max_len_err
                  << ", energy_drift=" << max_drift << ")\n";
        return 1;
    }

    std::cout << "PASS: Double pendulum (max_len_err=" << max_len_err
              << " m, max_energy_drift=" << max_drift << ")\n";
    return 0;
}
