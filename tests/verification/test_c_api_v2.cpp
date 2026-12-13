// Hybrid C ABI v2 Contract Verification Test (Stage 1 Task 2, Review Focus #2).
// Verifies ABI version & precision metadata, strict struct_size / null guards,
// separated linear max_force_N vs rotational max_torque_Nm motor limits,
// double-precision single-body V&V queries, and joint reaction round-trip.

#include "../../engine/simulation/simulation_c_api.h"
#include <cmath>
#include <cstring>
#include <iostream>

int main() {
    // 1. Verify API info contract
    RealisApiInfo info = realis_sim_get_api_info();
    if (info.abi_version != 2u || info.precision_bits != 64u ||
        info.struct_size != sizeof(RealisApiInfo)) {
        std::cerr << "FAIL: invalid RealisApiInfo (abi=" << info.abi_version
                  << ", bits=" << info.precision_bits
                  << ", size=" << info.struct_size << ")\n";
        return 1;
    }

    // 2. Verify null & uninitialized guards
    if (realis_sim_step_checked(nullptr) != REALIS_ERR_INVALID_ARG) {
        std::cerr << "FAIL: null step_checked must return REALIS_ERR_INVALID_ARG\n";
        return 1;
    }

    RealisSim* sim = realis_sim_create();
    if (!sim) {
        std::cerr << "FAIL: realis_sim_create returned null\n";
        return 1;
    }

    if (realis_sim_step_checked(sim) != REALIS_ERR_NOT_INITIALIZED) {
        std::cerr << "FAIL: uninitialized step_checked must return REALIS_ERR_NOT_INITIALIZED\n";
        realis_sim_destroy(sim);
        return 1;
    }

    RealisJointReaction* r_out = nullptr;
    size_t r_count = 0;
    if (realis_sim_get_reactions(sim, &r_out, &r_count) != REALIS_ERR_NOT_INITIALIZED) {
        std::cerr << "FAIL: uninitialized get_reactions must return REALIS_ERR_NOT_INITIALIZED\n";
        realis_sim_destroy(sim);
        return 1;
    }

    // 3. Initialize simulation
    RealisSimConfig cfg = {};
    cfg.dt = 0.005f;
    cfg.sub_steps = 2;
    cfg.fixed_timestep = 1;
    cfg.max_dt = 0.05f;
    cfg.integrator = "semi_implicit_euler";
    cfg.gravity = {0.0f, -9.81f, 0.0f};
    cfg.enable_collision = 0;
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

    // 4. Add ground + rotor body
    RealisBodyDef ground = {};
    ground.id = "ground";
    ground.orientation = {0.0f, 0.0f, 0.0f, 1.0f};
    ground.is_static = 1;
    ground.shape_type = "box";
    ground.half_extents = {0.5f, 0.1f, 0.5f};
    realis_sim_add_body(sim, &ground);

    RealisBodyDef crank = {};
    crank.id = "crank";
    crank.position = {0.0f, 0.0f, 0.0f};
    crank.orientation = {0.0f, 0.0f, 0.0f, 1.0f};
    crank.mass = 2.0f;
    crank.restitution = 0.2f;
    crank.friction = 0.3f;
    crank.is_static = 0;
    crank.shape_type = "box";
    crank.half_extents = {0.1f, 0.02f, 0.02f};
    realis_sim_add_body(sim, &crank);

    // 5. Reject wrong struct_size on RealisConstraintDef and RealisBodyStateD
    RealisConstraintDef bad_con = {};
    bad_con.struct_size = 4u;
    if (realis_sim_add_constraint(sim, &bad_con) != REALIS_ERR_INVALID_ARG) {
        std::cerr << "FAIL: bad RealisConstraintDef.struct_size must return REALIS_ERR_INVALID_ARG\n";
        realis_sim_destroy(sim);
        return 1;
    }

    RealisBodyStateD bad_state = {};
    bad_state.struct_size = 8u;
    if (realis_sim_get_body_state_d(sim, "crank", &bad_state) != REALIS_ERR_INVALID_ARG) {
        std::cerr << "FAIL: bad RealisBodyStateD.struct_size must return REALIS_ERR_INVALID_ARG\n";
        realis_sim_destroy(sim);
        return 1;
    }

    // 6. Add revolute motor with explicit max_torque_Nm (separate from max_force_N)
    RealisConstraintDef rev = {};
    rev.struct_size = static_cast<uint32_t>(sizeof(RealisConstraintDef));
    rev.id = "crank_motor";
    rev.type = "revolute";
    rev.body_a = "crank";
    rev.body_b = "ground";
    rev.anchor_a = {0.0, 0.0, 0.0};
    rev.anchor_b = {0.0, 0.0, 0.0};
    rev.axis = {0.0, 0.0, 1.0};
    rev.motor_enabled = 1;
    rev.target_angular_velocity_rad_s = 10.0;
    rev.max_torque_Nm = 5.0;
    rev.max_force_N = 0.0; // Must NOT affect rotational motor clamp!
    rev.min_limit = -1e20;
    rev.max_limit = 1e20;

    if (realis_sim_add_constraint(sim, &rev) != REALIS_OK) {
        std::cerr << "FAIL: valid realis_sim_add_constraint failed\n";
        realis_sim_destroy(sim);
        return 1;
    }

    for (int i = 0; i < 40; ++i) {
        if (realis_sim_step_checked(sim) != REALIS_OK) {
            std::cerr << "FAIL: realis_sim_step_checked failed at step " << i << "\n";
            realis_sim_destroy(sim);
            return 1;
        }
    }

    // 7. Double-precision single-body V&V query
    RealisBodyStateD st_d = {};
    st_d.struct_size = static_cast<uint32_t>(sizeof(RealisBodyStateD));
    if (realis_sim_get_body_state_d(sim, "crank", &st_d) != REALIS_OK) {
        std::cerr << "FAIL: realis_sim_get_body_state_d failed\n";
        realis_sim_destroy(sim);
        return 1;
    }

    if (!std::isfinite(st_d.angular_velocity.z) || std::abs(st_d.angular_velocity.z) < 0.5) {
        std::cerr << "FAIL: revolute motor did not spin crank (wz=" << st_d.angular_velocity.z << ")\n";
        realis_sim_destroy(sim);
        return 1;
    }

    // 8. Joint reactions round-trip & torque limit bound
    if (realis_sim_get_reactions(sim, &r_out, &r_count) != REALIS_OK || r_count != 1u || !r_out) {
        std::cerr << "FAIL: realis_sim_get_reactions failed (count=" << r_count << ")\n";
        realis_sim_destroy(sim);
        return 1;
    }

    bool reaction_ok = r_out[0].joint_id == 1ULL &&
                       r_out[0].id != nullptr &&
                       std::strcmp(r_out[0].id, "crank_motor") == 0 &&
                       std::isfinite(r_out[0].force_N.y) &&
                       std::isfinite(r_out[0].torque_Nm.z) &&
                       std::abs(r_out[0].torque_Nm.z) <= 5.05; // Clamped to max_torque_Nm = 5.0

    realis_sim_free_reactions(r_out, r_count);
    realis_sim_destroy(sim);

    if (!reaction_ok) {
        std::cerr << "FAIL: joint reaction validation failed\n";
        return 1;
    }

    std::cout << "PASS: Hybrid C ABI v2 contract, struct_size checks, force/torque separation, and reactions\n";
    return 0;
}
