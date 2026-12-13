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
    return {v.x, v.y, v.z};
}

RealisQuat to_c_quat(const Quat& q) {
    return {q.x, q.y, q.z, q.w};
}

Vec3 from_c_vec3(const RealisVec3& v) {
    return {v.x, v.y, v.z};
}

Quat from_c_quat(const RealisQuat& q) {
    return {q.w, q.x, q.y, q.z};
}

} // namespace

extern "C" {

REALIS_API RealisSim* realis_sim_create() {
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

REALIS_API void realis_sim_step_dt(RealisSim* sim, float dt) {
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
    RealisSimState result = {0, 0, 0, nullptr, 0, nullptr, 0};
    if (!sim) return result;

    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);
    SimulationState state = s->get_state();

    result.time = state.time;
    result.step_count = state.step_count;
    result.paused = state.paused ? 1 : 0;
    result.state_size = state.system_state.size();

    if (!state.system_state.empty()) {
        result.system_state = new float[state.system_state.size()];
        std::memcpy(result.system_state, state.system_state.data(),
                    state.system_state.size() * sizeof(float));
    }

    result.warning_count = state.warnings.size();
    if (!state.warnings.empty()) {
        result.warnings = new const char*[state.warnings.size()];
        for (size_t i = 0; i < state.warnings.size(); ++i) {
            result.warnings[i] = realis_strdup(state.warnings[i]);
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

REALIS_API void realis_sim_add_constraint(RealisSim* sim, const RealisConstraintDef* constraint) {
    if (!sim || !constraint) return;

    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);
    ConstraintDef def;
    def.id = constraint->id ? constraint->id : "";
    def.type = constraint->type ? constraint->type : "distance";
    def.body_a = constraint->body_a ? constraint->body_a : "";
    def.body_b = constraint->body_b ? constraint->body_b : "";
    def.anchor_a = from_c_vec3(constraint->anchor_a);
    def.anchor_b = from_c_vec3(constraint->anchor_b);
    def.axis = from_c_vec3(constraint->axis);
    def.distance = constraint->distance;
    def.motor_enabled = constraint->motor_enabled != 0;
    def.target_velocity = constraint->target_velocity;
    def.max_force = constraint->max_force;
    def.min_limit = constraint->min_limit;
    def.max_limit = constraint->max_limit;

    s->add_constraint(def);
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
    RealisFrameOutput result = {0, nullptr, 0, nullptr, 0, 0, 0, 0};
    if (!sim) return result;

    RigidBodySimulation* s = reinterpret_cast<RigidBodySimulation*>(sim);
    FrameOutput frame = s->get_frame_output();

    result.time = frame.time;
    result.body_count = frame.bodies.size();
    result.contact_count = frame.contacts.size();
    result.energy = frame.energy;
    result.kinetic_energy = frame.kinetic_energy;
    result.potential_energy = frame.potential_energy;

    if (!frame.bodies.empty()) {
        result.bodies = new RealisBodyState[frame.bodies.size()];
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
    }

    if (!frame.contacts.empty()) {
        result.contacts = new RealisContactInfo[frame.contacts.size()];
        for (size_t i = 0; i < frame.contacts.size(); ++i) {
            const auto& c = frame.contacts[i];
            result.contacts[i] = {
                realis_strdup(c.body_a),
                realis_strdup(c.body_b),
                to_c_vec3(c.point),
                to_c_vec3(c.normal),
                c.penetration,
                c.restitution,
                c.friction
            };
        }
    }

    return result;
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

REALIS_API float realis_sim_compute_energy(RealisSim* sim) {
    if (!sim) return 0.0f;
    return reinterpret_cast<RigidBodySimulation*>(sim)->compute_energy();
}

REALIS_API int realis_sim_validate(RealisSim* sim) {
    if (!sim) return 0;
    return reinterpret_cast<RigidBodySimulation*>(sim)->validate() ? 1 : 0;
}

} // extern "C"
