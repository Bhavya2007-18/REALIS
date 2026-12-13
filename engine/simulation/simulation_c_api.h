#pragma once

#include <stdint.h>
#include <stddef.h>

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

typedef struct {
    float x, y, z;
} RealisVec3;

typedef struct {
    float x, y, z, w;
} RealisQuat;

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
    const char* id;
    const char* type;
    const char* body_a;
    const char* body_b;
    RealisVec3 anchor_a;
    RealisVec3 anchor_b;
    RealisVec3 axis;
    float distance;
    int motor_enabled;
    float target_velocity;
    float max_force;
    float min_limit;
    float max_limit;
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
    float time;
    RealisBodyState* bodies;
    size_t body_count;
    RealisContactInfo* contacts;
    size_t contact_count;
    float energy;
    float kinetic_energy;
    float potential_energy;
} RealisFrameOutput;

typedef struct {
    float time;
    uint64_t step_count;
    int paused;
    float* system_state;
    size_t state_size;
    const char** warnings;
    size_t warning_count;
} RealisSimState;

REALIS_API RealisSim* realis_sim_create();
REALIS_API void realis_sim_destroy(RealisSim* sim);
REALIS_API int realis_sim_initialize(RealisSim* sim, const RealisSimConfig* config);
REALIS_API void realis_sim_step(RealisSim* sim);
REALIS_API void realis_sim_step_dt(RealisSim* sim, float dt);
REALIS_API void realis_sim_reset(RealisSim* sim);
REALIS_API void realis_sim_pause(RealisSim* sim);
REALIS_API void realis_sim_resume(RealisSim* sim);
REALIS_API int realis_sim_is_paused(RealisSim* sim);

REALIS_API RealisSimState realis_sim_get_state(RealisSim* sim);
REALIS_API void realis_sim_free_state(RealisSimState state);
REALIS_API void realis_sim_set_state(RealisSim* sim, const RealisSimState* state);

REALIS_API void realis_sim_add_body(RealisSim* sim, const RealisBodyDef* body);
REALIS_API void realis_sim_remove_body(RealisSim* sim, const char* id);
REALIS_API void realis_sim_add_constraint(RealisSim* sim, const RealisConstraintDef* constraint);
REALIS_API void realis_sim_remove_constraint(RealisSim* sim, const char* id);
REALIS_API void realis_sim_clear(RealisSim* sim);

REALIS_API RealisFrameOutput realis_sim_get_frame(RealisSim* sim);
REALIS_API void realis_sim_free_frame(RealisFrameOutput frame);

REALIS_API void realis_sim_apply_force(RealisSim* sim, const char* body_id, RealisVec3 force);
REALIS_API void realis_sim_apply_torque(RealisSim* sim, const char* body_id, RealisVec3 torque);
REALIS_API void realis_sim_set_velocity(RealisSim* sim, const char* body_id, RealisVec3 vel);
REALIS_API void realis_sim_set_angular_velocity(RealisSim* sim, const char* body_id, RealisVec3 ang_vel);
REALIS_API int realis_sim_has_body(RealisSim* sim, const char* id);

REALIS_API float realis_sim_compute_energy(RealisSim* sim);
REALIS_API int realis_sim_validate(RealisSim* sim);

#ifdef __cplusplus
}
#endif
