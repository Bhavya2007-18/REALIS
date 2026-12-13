#include "../../engine/simulation/simulation_c_api.h"
#include <cmath>
#include <iostream>

int main() {
    RealisSim* sim = realis_sim_create();
    if (!sim) {
        std::cerr << "FAIL: realis_sim_create returned null\n";
        return 1;
    }

    RealisSimConfig cfg = {};
    cfg.dt = 0.01f;
    cfg.sub_steps = 2;
    cfg.fixed_timestep = 1;
    cfg.max_dt = 0.1f;
    cfg.integrator = "semi_implicit_euler";
    cfg.gravity = {0.0f, -9.81f, 0.0f};
    cfg.enable_collision = 1;
    cfg.enable_constraints = 1;
    cfg.constraint_iterations = 20;
    cfg.baumgarte_beta = 0.2f;
    cfg.penetration_slop = 0.005f;
    cfg.max_correction = 0.1f;

    if (!realis_sim_initialize(sim, &cfg)) {
        std::cerr << "FAIL: realis_sim_initialize failed\n";
        realis_sim_destroy(sim);
        return 1;
    }

    RealisBodyDef ball = {};
    ball.id = "ball";
    ball.position = {0.0f, 10.0f, 0.0f};
    ball.velocity = {0.0f, 0.0f, 0.0f};
    ball.angular_velocity = {0.0f, 0.0f, 0.0f};
    ball.orientation = {0.0f, 0.0f, 0.0f, 1.0f};
    ball.mass = 1.0f;
    ball.restitution = 0.5f;
    ball.friction = 0.3f;
    ball.is_static = 0;
    ball.shape_type = "sphere";
    ball.half_extents = {0.5f, 0.5f, 0.5f};
    ball.radius = 0.5f;
    realis_sim_add_body(sim, &ball);

    for (int i = 0; i < 100; ++i) {
        realis_sim_step(sim);
    }

    RealisFrameOutput frame = realis_sim_get_frame(sim);
    float expected_y = 10.0f - 0.5f * 9.81f * 1.0f * 1.0f;
    bool ok = frame.body_count == 1u &&
              std::abs(frame.bodies[0].position.y - expected_y) < 0.08f &&
              realis_sim_validate(sim) == 1;
    realis_sim_free_frame(frame);

    RealisSimState st = realis_sim_get_state(sim);
    bool state_ok = st.step_count == 100ULL && st.state_size == 13u;
    realis_sim_free_state(st);

    // Verify reset does not duplicate bodies
    realis_sim_reset(sim);
    RealisFrameOutput reset_frame = realis_sim_get_frame(sim);
    bool reset_ok = reset_frame.body_count == 1u &&
                    std::abs(reset_frame.bodies[0].position.y - 10.0f) < 1e-4f;
    realis_sim_free_frame(reset_frame);

    realis_sim_destroy(sim);

    if (!ok || !state_ok || !reset_ok) {
        std::cerr << "FAIL: test_c_api checks failed (ok=" << ok
                  << ", state_ok=" << state_ok << ", reset_ok=" << reset_ok << ")\n";
        return 1;
    }

    std::cout << "PASS: C ABI lifecycle, free-fall accuracy, state free, and reset\n";
    return 0;
}
