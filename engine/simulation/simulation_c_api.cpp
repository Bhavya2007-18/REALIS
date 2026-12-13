#include "simulation_c_api.h"
#include "rigid_body_simulation.hpp"
#include <cstdlib>
#include <cstring>
#include <new>
#include <string>
#include <vector>

using namespace realis;

namespace {

char* realis_strdup(const std::string& s) {
    char* copy = static_cast<char*>(std::malloc(s.size() + 1));
    if (copy) {
        std::memcpy(copy, s.c_str(), s.size() + 1);
    }
    return copy;
}

RealisVec3 to_c_vec3(const Vec3& v) {
    return {static_cast<float>(v.x), static_cast<float>(v.y), static_cast<float>(v.z)};
}

RealisQuat to_c_quat(const Quat& q) {
    return {static_cast<float>(q.x), static_cast<float>(q.y), static_cast<float>(q.z), static_cast<float>(q.w)};
}

RealisVec3d to_c_vec3d(const Vec3& v) {
    return {static_cast<double>(v.x), static_cast<double>(v.y), static_cast<double>(v.z)};
}

RealisQuatd to_c_quatd(const Quat& q) {
    return {static_cast<double>(q.x), static_cast<double>(q.y), static_cast<double>(q.z), static_cast<double>(q.w)};
}

Vec3 from_c_vec3(const RealisVec3& v) {
    return {static_cast<Real>(v.x), static_cast<Real>(v.y), static_cast<Real>(v.z)};
}

Vec3 from_c_vec3d(const RealisVec3d& v) {
    return {v.x, v.y, v.z};
}

Quat from_c_quat(const RealisQuat& q) {
    return {static_cast<Real>(q.w), static_cast<Real>(q.x), static_cast<Real>(q.y), static_cast<Real>(q.z)};
}

} // namespace

extern "C" {

REALIS_API RealisApiInfo realis_sim_get_api_info(void) {
    RealisApiInfo info;
    info.abi_version = REALIS_C_ABI_VERSION;
    info.struct_size = static_cast<uint32_t>(sizeof(RealisApiInfo));
    info.precision_bits = REALIS_PRECISION_BITS;
    return info;
}

REALIS_API void realis_sim_get_api_info_out(RealisApiInfo* out) {
    if (out) {
        *out = realis_sim_get_api_info();
    }
}

REALIS_API size_t realis_sim_sizeof_constraint_def(void) {
    return sizeof(RealisConstraintDef);
}

REALIS_API size_t realis_sim_sizeof_body_state_d(void) {
    return sizeof(RealisBodyStateD);
}

REALIS_API RealisSim* realis_sim_create(void) {
    try {
        return reinterpret_cast<RealisSim*>(new RigidBodySimulation());
    } catch (...) {
        return nullptr;
    }
}

REALIS_API void realis_sim_destroy(RealisSim* sim) {
    if (sim) {
        delete reinterpret_cast<RigidBodySimulation*>(sim);
    }
}

REALIS_API int realis_sim_initialize(RealisSim* sim, const RealisSimConfig* config) {
    if (!sim || !config) return 0;

    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);

    SimulationConfig cfg;
    cfg.dt = config->dt;
    cfg.sub_steps = config->sub_steps;
    cfg.fixed_timestep = config->fixed_timestep != 0;
    cfg.max_dt = config->max_dt;
    cfg.integrator = config->integrator ? config->integrator : "semi_implicit_euler";
    cfg.gravity = from_c_vec3(config->gravity);
    cfg.enable_collision = config->enable_collision != 0;
    cfg.enable_constraints = config->enable_constraints != 0;
    cfg.constraint_iterations = config->constraint_iterations;
    cfg.baumgarte_beta = config->baumgarte_beta;
    cfg.penetration_slop = config->penetration_slop;
    cfg.max_correction = config->max_correction;

    return s->initialize(cfg) ? 1 : 0;
}

REALIS_API void realis_sim_step(RealisSim* sim) {
    if (sim) {
        reinterpret_cast<RigidBodySimulation*>(sim)->step();
    }
}

REALIS_API RealisStatus realis_sim_step_checked(RealisSim* sim) {
    if (!sim) return REALIS_ERR_INVALID_ARG;
    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);
    if (!s->is_initialized()) return REALIS_ERR_NOT_INITIALIZED;
    s->step();
    if (s->has_diverged() || !s->validate()) return REALIS_ERR_DIVERGED;
    return REALIS_OK;
}

REALIS_API void realis_sim_step_dt(RealisSim* sim, double dt) {
    if (sim) {
        reinterpret_cast<RigidBodySimulation*>(sim)->step(dt);
    }
}

REALIS_API void realis_sim_reset(RealisSim* sim) {
    if (sim) {
        reinterpret_cast<RigidBodySimulation*>(sim)->reset();
    }
}

REALIS_API void realis_sim_pause(RealisSim* sim) {
    if (sim) {
        reinterpret_cast<RigidBodySimulation*>(sim)->pause();
    }
}

REALIS_API void realis_sim_resume(RealisSim* sim) {
    if (sim) {
        reinterpret_cast<RigidBodySimulation*>(sim)->resume();
    }
}

REALIS_API int realis_sim_is_paused(RealisSim* sim) {
    if (!sim) return 1;
    return reinterpret_cast<RigidBodySimulation*>(sim)->is_paused() ? 1 : 0;
}

REALIS_API RealisSimState realis_sim_get_state(RealisSim* sim) {
    RealisSimState result = {0.0, 0, 0, nullptr, 0, nullptr, 0};
    if (!sim) return result;

    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);
    SimulationState state = s->get_state();

    result.time = static_cast<double>(state.time);
    result.step_count = state.step_count;
    result.paused = state.paused ? 1 : 0;
    result.state_size = state.system_state.size();

    if (!state.system_state.empty()) {
        result.system_state = new (std::nothrow) double[state.system_state.size()];
        if (result.system_state) {
            for (size_t i = 0; i < state.system_state.size(); ++i) {
                result.system_state[i] = static_cast<double>(state.system_state[i]);
            }
        } else {
            result.state_size = 0;
        }
    }

    result.warning_count = state.warnings.size();
    if (!state.warnings.empty()) {
        result.warnings = new (std::nothrow) const char*[state.warnings.size()];
        if (result.warnings) {
            for (size_t i = 0; i < state.warnings.size(); ++i) {
                result.warnings[i] = realis_strdup(state.warnings[i]);
            }
        } else {
            result.warning_count = 0;
        }
    }

    return result;
}

REALIS_API void realis_sim_free_state(RealisSimState state) {
    if (state.system_state) {
        delete[] state.system_state;
    }
    if (state.warnings) {
        for (size_t i = 0; i < state.warning_count; ++i) {
            std::free(const_cast<char*>(state.warnings[i]));
        }
        delete[] state.warnings;
    }
}

REALIS_API void realis_sim_set_state(RealisSim* sim, const RealisSimState* state) {
    if (!sim || !state) return;

    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);
    SimulationState st;
    st.time = state->time;
    st.step_count = state->step_count;
    st.paused = state->paused != 0;

    if (state->system_state && state->state_size > 0) {
        st.system_state.assign(state->system_state, state->system_state + state->state_size);
    }

    s->set_state(st);
}

REALIS_API void realis_sim_add_body(RealisSim* sim, const RealisBodyDef* body) {
    if (!sim || !body) return;

    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);
    BodyDef def;
    def.id = body->id ? body->id : "";
    def.position = from_c_vec3(body->position);
    def.velocity = from_c_vec3(body->velocity);
    def.angular_velocity = from_c_vec3(body->angular_velocity);
    def.orientation = from_c_quat(body->orientation);
    def.mass = body->mass;
    def.restitution = body->restitution;
    def.friction = body->friction;
    def.is_static = body->is_static != 0;
    def.shape_type = body->shape_type ? body->shape_type : "sphere";
    def.half_extents = from_c_vec3(body->half_extents);
    def.radius = body->radius;
    def.material_id = body->material_id ? body->material_id : "";

    s->add_body(def);
}

REALIS_API void realis_sim_remove_body(RealisSim* sim, const char* id) {
    if (sim && id) {
        reinterpret_cast<RigidBodySimulation*>(sim)->remove_body(id);
    }
}

REALIS_API RealisStatus realis_sim_add_constraint(RealisSim* sim, const RealisConstraintDef* constraint) {
    if (!sim || !constraint) return REALIS_ERR_INVALID_ARG;
    if (constraint->struct_size != static_cast<uint32_t>(sizeof(RealisConstraintDef))) {
        return REALIS_ERR_INVALID_ARG;
    }

    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);
    ConstraintDef def;
    def.id = constraint->id ? constraint->id : "";
    def.type = constraint->type ? constraint->type : "distance";
    def.body_a = constraint->body_a ? constraint->body_a : "";
    def.body_b = constraint->body_b ? constraint->body_b : "";
    def.anchor_a = from_c_vec3d(constraint->anchor_a);
    def.anchor_b = from_c_vec3d(constraint->anchor_b);
    def.axis = from_c_vec3d(constraint->axis);
    def.distance = constraint->distance;
    def.motor_enabled = constraint->motor_enabled != 0;
    def.target_linear_velocity_mps = constraint->target_linear_velocity_mps;
    def.max_force_N = constraint->max_force_N;
    def.target_angular_velocity_rad_s = constraint->target_angular_velocity_rad_s;
    def.max_torque_Nm = constraint->max_torque_Nm;
    def.min_limit = constraint->min_limit;
    def.max_limit = constraint->max_limit;

    if (!s->add_constraint(def)) {
        return REALIS_ERR_INVALID_ARG;
    }
    return REALIS_OK;
}

REALIS_API void realis_sim_remove_constraint(RealisSim* sim, const char* id) {
    if (sim && id) {
        reinterpret_cast<RigidBodySimulation*>(sim)->remove_constraint(id);
    }
}

REALIS_API void realis_sim_clear(RealisSim* sim) {
    if (sim) {
        reinterpret_cast<RigidBodySimulation*>(sim)->clear();
    }
}

REALIS_API RealisFrameOutput realis_sim_get_frame(RealisSim* sim) {
    RealisFrameOutput result = {0.0, nullptr, 0, nullptr, 0, 0.0, 0.0, 0.0};
    if (!sim) return result;

    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);
    FrameOutput frame = s->get_frame_output();

    result.time = static_cast<double>(frame.time);
    result.body_count = frame.bodies.size();
    result.contact_count = frame.contacts.size();
    result.energy = static_cast<double>(frame.energy);
    result.kinetic_energy = static_cast<double>(frame.kinetic_energy);
    result.potential_energy = static_cast<double>(frame.potential_energy);

    if (!frame.bodies.empty()) {
        result.bodies = new (std::nothrow) RealisBodyState[frame.bodies.size()];
        if (result.bodies) {
            for (size_t i = 0; i < frame.bodies.size(); ++i) {
                const auto& b = frame.bodies[i];
                result.bodies[i] = {
                    realis_strdup(b.id),
                    to_c_vec3(b.position),
                    to_c_quat(b.orientation),
                    to_c_vec3(b.linear_velocity),
                    to_c_vec3(b.angular_velocity),
                    to_c_vec3(b.force),
                    to_c_vec3(b.torque),
                    b.sleeping ? 1 : 0,
                    b.on_ground ? 1 : 0
                };
            }
        } else {
            result.body_count = 0;
        }
    }

    if (!frame.contacts.empty()) {
        result.contacts = new (std::nothrow) RealisContactInfo[frame.contacts.size()];
        if (result.contacts) {
            for (size_t i = 0; i < frame.contacts.size(); ++i) {
                const auto& c = frame.contacts[i];
                result.contacts[i] = {
                    realis_strdup(c.body_a),
                    realis_strdup(c.body_b),
                    to_c_vec3(c.point),
                    to_c_vec3(c.normal),
                    static_cast<float>(c.penetration),
                    static_cast<float>(c.restitution),
                    static_cast<float>(c.friction)
                };
            }
        } else {
            result.contact_count = 0;
        }
    }

    return result;
}

REALIS_API RealisStatus realis_sim_get_frame_out(RealisSim* sim, RealisFrameOutput* out) {
    if (!sim || !out) return REALIS_ERR_INVALID_ARG;
    *out = realis_sim_get_frame(sim);
    return REALIS_OK;
}

REALIS_API void realis_sim_free_frame(RealisFrameOutput frame) {
    if (frame.bodies) {
        for (size_t i = 0; i < frame.body_count; ++i) {
            std::free(const_cast<char*>(frame.bodies[i].id));
        }
        delete[] frame.bodies;
    }
    if (frame.contacts) {
        for (size_t i = 0; i < frame.contact_count; ++i) {
            std::free(const_cast<char*>(frame.contacts[i].body_a));
            std::free(const_cast<char*>(frame.contacts[i].body_b));
        }
        delete[] frame.contacts;
    }
}

REALIS_API void realis_sim_free_frame_ptr(RealisFrameOutput* frame) {
    if (!frame) return;
    realis_sim_free_frame(*frame);
    frame->bodies = nullptr;
    frame->body_count = 0;
    frame->contacts = nullptr;
    frame->contact_count = 0;
}

REALIS_API RealisStatus realis_sim_get_body_state_d(RealisSim* sim, const char* id, RealisBodyStateD* out) {
    if (!sim || !id || !out) return REALIS_ERR_INVALID_ARG;
    if (out->struct_size != static_cast<uint32_t>(sizeof(RealisBodyStateD))) {
        return REALIS_ERR_INVALID_ARG;
    }

    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);
    if (!s->is_initialized()) return REALIS_ERR_NOT_INITIALIZED;

    const RigidBody* body = s->get_body(id);
    if (!body) return REALIS_ERR_INVALID_ARG;

    out->position = to_c_vec3d(body->position);
    out->orientation = to_c_quatd(body->orientation);
    out->linear_velocity = to_c_vec3d(body->velocity);
    out->angular_velocity = to_c_vec3d(body->angular_velocity);
    out->force = to_c_vec3d(body->force);
    out->torque = to_c_vec3d(body->torque);
    out->sleeping = body->sleeping ? 1 : 0;
    out->on_ground = 0;
    return REALIS_OK;
}

REALIS_API RealisStatus realis_sim_get_reactions(RealisSim* sim, RealisJointReaction** out, size_t* count) {
    if (!sim || !out || !count) return REALIS_ERR_INVALID_ARG;
    *out = nullptr;
    *count = 0;

    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);
    if (!s->is_initialized()) return REALIS_ERR_NOT_INITIALIZED;

    std::vector<JointReaction> reactions = s->get_joint_reactions();
    if (reactions.empty()) {
        return REALIS_OK;
    }

    RealisJointReaction* arr = new (std::nothrow) RealisJointReaction[reactions.size()];
    if (!arr) return REALIS_ERR_OOM;

    for (size_t i = 0; i < reactions.size(); ++i) {
        const auto& r = reactions[i];
        arr[i].joint_id = r.joint_id;
        arr[i].id = realis_strdup(r.id);
        arr[i].force_N = {r.force_x, r.force_y, r.force_z};
        arr[i].torque_Nm = {r.torque_x, r.torque_y, r.torque_z};
        arr[i].constraint_error = r.constraint_error;
    }

    *out = arr;
    *count = reactions.size();
    return REALIS_OK;
}

REALIS_API void realis_sim_free_reactions(RealisJointReaction* arr, size_t count) {
    if (!arr) return;
    for (size_t i = 0; i < count; ++i) {
        std::free(const_cast<char*>(arr[i].id));
    }
    delete[] arr;
}

REALIS_API void realis_sim_apply_force(RealisSim* sim, const char* body_id, RealisVec3 force) {
    if (sim && body_id) {
        reinterpret_cast<RigidBodySimulation*>(sim)->apply_force(body_id, from_c_vec3(force));
    }
}

REALIS_API void realis_sim_apply_torque(RealisSim* sim, const char* body_id, RealisVec3 torque) {
    if (sim && body_id) {
        reinterpret_cast<RigidBodySimulation*>(sim)->apply_torque(body_id, from_c_vec3(torque));
    }
}

REALIS_API void realis_sim_set_velocity(RealisSim* sim, const char* body_id, RealisVec3 vel) {
    if (sim && body_id) {
        reinterpret_cast<RigidBodySimulation*>(sim)->set_body_velocity(body_id, from_c_vec3(vel));
    }
}

REALIS_API void realis_sim_set_angular_velocity(RealisSim* sim, const char* body_id, RealisVec3 ang_vel) {
    if (sim && body_id) {
        reinterpret_cast<RigidBodySimulation*>(sim)->set_body_angular_velocity(body_id, from_c_vec3(ang_vel));
    }
}

REALIS_API int realis_sim_has_body(RealisSim* sim, const char* id) {
    if (!sim || !id) return 0;
    return reinterpret_cast<RigidBodySimulation*>(sim)->has_body(id) ? 1 : 0;
}

REALIS_API double realis_sim_compute_energy(RealisSim* sim) {
    if (!sim) return 0.0;
    return static_cast<double>(reinterpret_cast<RigidBodySimulation*>(sim)->compute_energy());
}

REALIS_API int realis_sim_validate(RealisSim* sim) {
    if (!sim) return 0;
    return reinterpret_cast<RigidBodySimulation*>(sim)->validate() ? 1 : 0;
}

} // extern "C"
