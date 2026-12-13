#pragma once

#include <stdint.h>
#include <stddef.h>

/*
 * REALIS Hybrid C ABI v2 Contract
 * ===============================
 * Precision:
 *   - Internal solver state, RealisJointReaction, RealisBodyStateD, energy, time,
 *     RealisSimState, and RealisConstraintDef limits use IEEE-754 double (64-bit).
 *   - Per-body pose arrays inside RealisFrameOutput (RealisBodyState, RealisContactInfo)
 *     retain float32 for compact 60 FPS preview streaming.
 *
 * Memory Ownership & Pointer Lifetime:
 *   - Input structs and input `const char*` strings are owned by the caller and
 *     deep-copied by the engine before returning.
 *   - Output buffers allocated by `realis_sim_get_frame`, `realis_sim_get_state`,
 *     and `realis_sim_get_reactions` are owned by the caller and MUST be released
 *     using the matching `realis_sim_free_frame`, `realis_sim_free_state`, and
 *     `realis_sim_free_reactions` functions.
 *   - `realis_sim_get_body_state_d` writes into a caller-allocated struct with zero
 *     heap allocations.
 *
 * Thread Safety:
 *   - A single `RealisSim*` handle is NOT thread-safe across concurrent threads.
 *   - Distinct `RealisSim*` handles share no mutable global state and may execute
 *     concurrently on separate threads.
 */

#define REALIS_C_ABI_VERSION 2u

#if defined(_WIN32)
  #if defined(REALIS_BUILD_SHARED)
    #define REALIS_API __declspec(dllexport)
  #elif defined(REALIS_USE_SHARED)
    #define REALIS_API __declspec(dllimport)
  #else
    #define REALIS_API
  #endif
#elif defined(__GNUC__) || defined(__clang__)
  #define REALIS_API __attribute__((visibility("default")))
#else
  #define REALIS_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

typedef struct RealisSim RealisSim;

typedef enum {
    REALIS_OK = 0,
    REALIS_ERR_INVALID_ARG = 1,
    REALIS_ERR_NOT_INITIALIZED = 2,
    REALIS_ERR_SINGULAR = 3,
    REALIS_ERR_DIVERGED = 4,
    REALIS_ERR_OOM = 5
} RealisStatus;

typedef struct {
    uint32_t abi_version;
    uint32_t struct_size;
    uint32_t precision_bits;
} RealisApiInfo;

/* Compact float32 vectors retained strictly for RealisFrameOutput pose streaming */
typedef struct {
    float x, y, z;
} RealisVec3;

typedef struct {
    float x, y, z, w;
} RealisQuat;

/* Double-precision vectors for V&V queries, constraints, and joint reactions */
typedef struct {
    double x, y, z;
} RealisVec3d;

typedef struct {
    double x, y, z, w;
} RealisQuatd;

typedef struct {
    float dt;
    int sub_steps;
    int fixed_timestep;
    float max_dt;
    const char* integrator;
    RealisVec3 gravity;
    int enable_collision;
    int enable_constraints;
    int constraint_iterations;
    float baumgarte_beta;
    float penetration_slop;
    float max_correction;
} RealisSimConfig;

typedef struct {
    const char* id;
    RealisVec3 position;
    RealisVec3 velocity;
    RealisVec3 angular_velocity;
    RealisQuat orientation;
    float mass;
    float restitution;
    float friction;
    int is_static;
    const char* shape_type;
    RealisVec3 half_extents;
    float radius;
    const char* material_id;
} RealisBodyDef;

typedef struct {
    uint32_t struct_size;
    const char* id;
    const char* type;
    const char* body_a;
    const char* body_b;
    RealisVec3d anchor_a;
    RealisVec3d anchor_b;
    RealisVec3d axis;
    double distance;
    int motor_enabled;
    /* Linear actuator parameters (prismatic/slider): J_max = max_force_N * dt [N*s] */
    double target_linear_velocity_mps;
    double max_force_N;
    /* Rotational actuator parameters (revolute/hinge): L_max = max_torque_Nm * dt [N*m*s] */
    double target_angular_velocity_rad_s;
    double max_torque_Nm;
    double min_limit;
    double max_limit;
} RealisConstraintDef;

typedef struct {
    const char* body_a;
    const char* body_b;
    RealisVec3 point;
    RealisVec3 normal;
    float penetration;
    float restitution;
    float friction;
} RealisContactInfo;

typedef struct {
    const char* id;
    RealisVec3 position;
    RealisQuat orientation;
    RealisVec3 linear_velocity;
    RealisVec3 angular_velocity;
    RealisVec3 force;
    RealisVec3 torque;
    int sleeping;
    int on_ground;
} RealisBodyState;

typedef struct {
    uint32_t struct_size;
    RealisVec3d position;
    RealisQuatd orientation;
    RealisVec3d linear_velocity;
    RealisVec3d angular_velocity;
    RealisVec3d force;
    RealisVec3d torque;
    int sleeping;
    int on_ground;
} RealisBodyStateD;

typedef struct {
    uint64_t joint_id;
    const char* id;
    RealisVec3d force_N;
    RealisVec3d torque_Nm;
    double constraint_error;
} RealisJointReaction;

typedef struct {
    double time;
    RealisBodyState* bodies;
    size_t body_count;
    RealisContactInfo* contacts;
    size_t contact_count;
    double energy;
    double kinetic_energy;
    double potential_energy;
} RealisFrameOutput;

typedef struct {
    double time;
    uint64_t step_count;
    int paused;
    double* system_state;
    size_t state_size;
    const char** warnings;
    size_t warning_count;
} RealisSimState;

REALIS_API RealisApiInfo realis_sim_get_api_info(void);
REALIS_API void realis_sim_get_api_info_out(RealisApiInfo* out);
REALIS_API size_t realis_sim_sizeof_constraint_def(void);
REALIS_API size_t realis_sim_sizeof_body_state_d(void);

REALIS_API RealisSim* realis_sim_create(void);
REALIS_API void realis_sim_destroy(RealisSim* sim);
REALIS_API int realis_sim_initialize(RealisSim* sim, const RealisSimConfig* config);
REALIS_API void realis_sim_step(RealisSim* sim);
REALIS_API RealisStatus realis_sim_step_checked(RealisSim* sim);
REALIS_API void realis_sim_step_dt(RealisSim* sim, double dt);
REALIS_API void realis_sim_reset(RealisSim* sim);
REALIS_API void realis_sim_pause(RealisSim* sim);
REALIS_API void realis_sim_resume(RealisSim* sim);
REALIS_API int realis_sim_is_paused(RealisSim* sim);

REALIS_API RealisSimState realis_sim_get_state(RealisSim* sim);
REALIS_API void realis_sim_free_state(RealisSimState state);
REALIS_API void realis_sim_set_state(RealisSim* sim, const RealisSimState* state);

REALIS_API void realis_sim_add_body(RealisSim* sim, const RealisBodyDef* body);
REALIS_API void realis_sim_remove_body(RealisSim* sim, const char* id);
REALIS_API RealisStatus realis_sim_add_constraint(RealisSim* sim, const RealisConstraintDef* constraint);
REALIS_API void realis_sim_remove_constraint(RealisSim* sim, const char* id);
REALIS_API void realis_sim_clear(RealisSim* sim);

REALIS_API RealisFrameOutput realis_sim_get_frame(RealisSim* sim);
REALIS_API RealisStatus realis_sim_get_frame_out(RealisSim* sim, RealisFrameOutput* out);
REALIS_API void realis_sim_free_frame(RealisFrameOutput frame);
REALIS_API void realis_sim_free_frame_ptr(RealisFrameOutput* frame);

REALIS_API RealisStatus realis_sim_get_body_state_d(RealisSim* sim, const char* id, RealisBodyStateD* out);
REALIS_API RealisStatus realis_sim_get_reactions(RealisSim* sim, RealisJointReaction** out, size_t* count);
REALIS_API void realis_sim_free_reactions(RealisJointReaction* arr, size_t count);

REALIS_API void realis_sim_apply_force(RealisSim* sim, const char* body_id, RealisVec3 force);
REALIS_API void realis_sim_apply_torque(RealisSim* sim, const char* body_id, RealisVec3 torque);
REALIS_API void realis_sim_set_velocity(RealisSim* sim, const char* body_id, RealisVec3 vel);
REALIS_API void realis_sim_set_angular_velocity(RealisSim* sim, const char* body_id, RealisVec3 ang_vel);
REALIS_API int realis_sim_has_body(RealisSim* sim, const char* id);

REALIS_API double realis_sim_compute_energy(RealisSim* sim);
REALIS_API int realis_sim_validate(RealisSim* sim);

#ifdef __cplusplus
}
#endif
