// Conditioning & Scale-Normalized Residual Sweep (Stage 2 Task 3, Review Focus #3).
// Sweeps mass ratios {1, 10, 50, 100}, spring stiffness ratios {10, 100, 1000},
// and mechanism length scales {0.05 m, 0.5 m, 5.0 m}.

#include "../../engine/simulation/rigid_body_simulation.hpp"
#include "../../engine/verification/residuals.hpp"
#include <cmath>
#include <iostream>
#include <vector>

using namespace realis;
using namespace realis::verification;

int main() {
    // 1. Mass ratio & length scale conditioning sweep (two-body coupled chain under gravity)
    const std::vector<Real> mass_ratios = {1.0, 10.0, 50.0, 100.0};
    const std::vector<Real> length_scales = {0.05, 0.5, 5.0};

    for (Real scale : length_scales) {
        for (Real ratio : mass_ratios) {
            RigidBodySimulation sim;
            SimulationConfig cfg;
            cfg.dt = 0.0005;
            cfg.sub_steps = 1;
            cfg.gravity = Vec3(0.0, -9.81, 0.0);
            cfg.enable_collision = false;
            cfg.enable_constraints = true;
            cfg.constraint_iterations = 40;
            cfg.baumgarte_beta = 0.2;
            sim.initialize(cfg);

            BodyDef anchor;
            anchor.id = "anchor";
            anchor.position = Vec3(0.0, 0.0, 0.0);
            anchor.is_static = true;
            anchor.shape_type = "sphere";
            anchor.radius = scale * 0.1;
            sim.add_body(anchor);

            BodyDef b1;
            b1.id = "b1";
            b1.position = Vec3(0.0, -scale, 0.0);
            b1.mass = 1.0;
            b1.shape_type = "sphere";
            b1.radius = scale * 0.1;
            sim.add_body(b1);

            BodyDef b2;
            b2.id = "b2";
            b2.position = Vec3(0.0, -2.0 * scale, 0.0);
            b2.mass = ratio;
            b2.shape_type = "sphere";
            b2.radius = scale * 0.1;
            sim.add_body(b2);

            ConstraintDef c1;
            c1.id = "c1";
            c1.type = "distance";
            c1.body_a = "anchor";
            c1.body_b = "b1";
            c1.distance = scale;
            sim.add_constraint(c1);

            ConstraintDef c2;
            c2.id = "c2";
            c2.type = "distance";
            c2.body_a = "b1";
            c2.body_b = "b2";
            c2.distance = scale;
            sim.add_constraint(c2);

            for (int step = 0; step < 300; ++step) {
                sim.step();
                if (!sim.validate() || sim.has_diverged()) {
                    std::cerr << "FAIL: diverged at scale=" << scale << " ratio=" << ratio << "\n";
                    return 1;
                }
            }

            const RigidBody* rb1 = sim.get_body("b1");
            const RigidBody* rb2 = sim.get_body("b2");
            Real d1 = (rb1->position - Vec3(0.0, 0.0, 0.0)).magnitude();
            Real d2 = (rb2->position - rb1->position).magnitude();
            Real drift1 = std::abs(d1 - scale) / scale;
            Real drift2 = std::abs(d2 - scale) / scale;
            if (drift1 > 0.01 || drift2 > 0.01) {
                std::cerr << "FAIL: distance drift > 1% (scale=" << scale << ", ratio=" << ratio
                          << ", drift1=" << drift1 << ", drift2=" << drift2 << ")\n";
                return 1;
            }

            // Verify scale-normalized vertical equilibrium on hanging mass b2
            auto reactions = sim.get_joint_reactions();
            Vec3 f_on_b2(0.0, 0.0, 0.0);
            for (const auto& r : reactions) {
                if (r.id == "c2") {
                    f_on_b2 = Vec3(r.force_b_x, r.force_b_y, r.force_b_z);
                }
            }
            Vec3 v_prev = rb2->velocity;
            sim.step();
            Vec3 v_next = rb2->velocity;
            Vec3 a_b2 = (v_next - v_prev) * (1.0 / cfg.dt);
            reactions = sim.get_joint_reactions();
            for (const auto& r : reactions) {
                if (r.id == "c2") {
                    f_on_b2 = Vec3(r.force_b_x, r.force_b_y, r.force_b_z);
                }
            }
            Vec3 sum_F = f_on_b2 + cfg.gravity * rb2->mass;
            Real R_F = compute_force_residual(sum_F, a_b2 * rb2->mass, rb2->mass * 9.81);
            if (!std::isfinite(R_F) || R_F > 1e-2) {
                std::cerr << "FAIL: R_F too high at scale=" << scale << " ratio=" << ratio
                          << " R_F=" << R_F << "\n";
                return 1;
            }
        }
    }

    // 2. Stiff spring ratio sweep {10, 100, 1000} N/m
    const std::vector<Real> stiffness_ratios = {10.0, 100.0, 1000.0};
    for (Real k : stiffness_ratios) {
        World world(0.001);
        SemiImplicitEuler integrator;
        world.set_integrator(&integrator);
        UniformGravityField gravity(Vec3(0.0, -9.81, 0.0));
        world.add_force_field(&gravity);

        RigidBody anchor;
        anchor.mass = 0.0;
        anchor.inv_mass = 0.0;
        anchor.inertia_tensor = Mat3::zero();
        anchor.inv_inertia_tensor = Mat3::zero();

        RigidBody bob;
        bob.position = Vec3(0.0, -1.2, 0.0);
        bob.mass = 1.0;
        bob.inv_mass = 1.0;

        SpringConstraint sp(&bob, &anchor);
        sp.rest_length = 1.0;
        sp.stiffness = k;
        sp.damping = 2.0 * std::sqrt(k) * 0.2;

        world.add_body(&anchor);
        world.add_body(&bob);
        world.add_constraint(&sp);

        for (int step = 0; step < 500; ++step) {
            world.step();
            if (!std::isfinite(bob.position.y) || std::abs(bob.position.y) > 10.0) {
                std::cerr << "FAIL: spring diverged at k=" << k << "\n";
                return 1;
            }
        }
    }

    // 3. Unit check for moment residual helper across scales
    Real R_M = compute_moment_residual(Vec3(0.0, 0.0, 10.0), Vec3(0.0, 0.0, 10.001), 10.0);
    if (R_M >= 1e-3) {
        std::cerr << "FAIL: moment residual check unexpected: " << R_M << "\n";
        return 1;
    }

    std::cout << "PASS: Conditioning sweep across mass ratios, stiffness ratios, and length scales\n";
    return 0;
}
