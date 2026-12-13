// Simple Pendulum Verification & Timestep Convergence Benchmark (Stage 2 Task 5).
// Checks analytical small-angle period T = 2*pi*sqrt(L/g), energy conservation,
// and monotonic convergence across dt, dt/2, dt/4.

#include "../../engine/simulation/rigid_body_simulation.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>
#include <vector>

using namespace realis;

struct PendulumRun {
    Real period = 0.0;
    Real max_energy_drift_rel = 0.0;
    Real max_length_err = 0.0;
};

static PendulumRun run_pendulum(Real dt, Real duration) {
    const Real L = 1.0;
    const Real theta0 = 0.1; // Small-angle regime [rad]

    RigidBodySimulation sim;
    SimulationConfig cfg;
    cfg.dt = dt;
    cfg.sub_steps = 1;
    cfg.gravity = Vec3(0.0, -9.81, 0.0);
    cfg.enable_collision = false;
    cfg.enable_constraints = true;
    cfg.constraint_iterations = 40;
    cfg.baumgarte_beta = 0.2;
    sim.initialize(cfg);

    BodyDef pivot;
    pivot.id = "pivot";
    pivot.is_static = true;
    pivot.shape_type = "sphere";
    pivot.radius = 0.05;
    sim.add_body(pivot);

    BodyDef bob;
    bob.id = "bob";
    bob.position = Vec3(L * std::sin(theta0), -L * std::cos(theta0), 0.0);
    bob.mass = 1.0;
    bob.shape_type = "sphere";
    bob.radius = 0.02; // Small radius -> closely approximates point-mass pendulum
    sim.add_body(bob);

    ConstraintDef rod;
    rod.id = "rod";
    rod.type = "distance";
    rod.body_a = "pivot";
    rod.body_b = "bob";
    rod.distance = L;
    sim.add_constraint(rod);

    const Real E0 = sim.compute_energy();
    const Real E_scale = 9.81 * L; // Characteristic energy scale mgL
    PendulumRun out;

    std::vector<Real> zero_crossings;
    Real prev_x = bob.position.x;
    const int steps = static_cast<int>(std::round(duration / dt));

    for (int i = 0; i < steps; ++i) {
        sim.step();
        const RigidBody* b = sim.get_body("bob");
        Real x = b->position.x;

        if (prev_x > 0.0 && x <= 0.0) {
            Real frac = prev_x / (prev_x - x);
            zero_crossings.push_back((i + frac) * dt);
        }
        prev_x = x;

        Real E = sim.compute_energy();
        out.max_energy_drift_rel = std::max(out.max_energy_drift_rel, std::abs(E - E0) / E_scale);
        out.max_length_err = std::max(out.max_length_err, std::abs(b->position.magnitude() - L));
    }

    if (zero_crossings.size() >= 2) {
        out.period = zero_crossings[1] - zero_crossings[0];
    }
    return out;
}

int main() {
    const Real T_analytical = 2.0 * REALIS_PI * std::sqrt(1.0 / 9.81);

    PendulumRun coarse = run_pendulum(0.004, 6.5);
    PendulumRun medium = run_pendulum(0.002, 6.5);
    PendulumRun fine = run_pendulum(0.001, 6.5);

    Real period_err_rel = std::abs(fine.period - T_analytical) / T_analytical;

    bool ok = period_err_rel < 0.01 &&
              fine.max_energy_drift_rel < 0.01 &&
              fine.max_length_err < 1e-3 &&
              fine.max_energy_drift_rel <= medium.max_energy_drift_rel + 1e-6 &&
              medium.max_energy_drift_rel <= coarse.max_energy_drift_rel + 1e-6;

    if (!ok) {
        std::cerr << "FAIL: pendulum verification failed:\n"
                  << "  T_sim=" << fine.period << " T_ana=" << T_analytical
                  << " rel_err=" << period_err_rel << "\n"
                  << "  energy_drift: coarse=" << coarse.max_energy_drift_rel
                  << " med=" << medium.max_energy_drift_rel
                  << " fine=" << fine.max_energy_drift_rel << "\n"
                  << "  length_err=" << fine.max_length_err << "\n";
        return 1;
    }

    std::cout << "PASS: Simple pendulum (T=" << fine.period << " s vs " << T_analytical
              << " s, drift=" << fine.max_energy_drift_rel << ")\n";
    return 0;
}
