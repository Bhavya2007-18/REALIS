#include "rigid_body_simulation.hpp"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <sstream>

namespace realis {

RigidBodySimulation::RigidBodySimulation()
    : world(0.01f), initialized(false) {
    gravity_field = std::make_unique<UniformGravityField>(Vec3(0.0f, -9.81f, 0.0f));
    world.add_force_field(gravity_field.get());
}

RigidBodySimulation::~RigidBodySimulation() {
    clear_runtime_world();
}

void RigidBodySimulation::clear_runtime_world() {
    for (auto* b : world.bodies) {
        delete b;
    }
    world.bodies.clear();
    for (auto* c : world.constraints) {
        delete c;
    }
    world.constraints.clear();
    constraint_rows.clear();
    body_defs.clear();
    constraint_defs.clear();
    shapes.clear();
    last_contacts.clear();
}

bool RigidBodySimulation::initialize(const SimulationConfig& cfg) {
    config = cfg;
    gravity_field->set_gravity(config.gravity);
    world.set_dt(config.dt);
    world.get_constraint_solver().iterations = std::max(1, config.constraint_iterations);
    world.get_constraint_solver().baumgarte_beta = config.baumgarte_beta;
    setup_integrator();

    // Rebuild runtime world cleanly from any pre-registered initial bodies/constraints.
    std::vector<BodyDef> saved_bodies = initial_bodies;
    std::vector<ConstraintDef> saved_constraints = initial_constraints;
    clear_runtime_world();
    world.last_contacts.clear();
    world.force_fields.clear();
    world.add_force_field(gravity_field.get());
    world.reset_time();
    world.set_dt(config.dt);
    world.get_constraint_solver().iterations = std::max(1, config.constraint_iterations);
    world.get_constraint_solver().baumgarte_beta = config.baumgarte_beta;
    setup_integrator();

    for (const auto& def : saved_bodies) {
        add_body_internal(def, false);
    }
    for (const auto& def : saved_constraints) {
        add_constraint_internal(def, false);
    }

    state.time = 0.0f;
    state.step_count = 0;
    state.paused = false;
    state.system_state = world.get_state();
    state.warnings.clear();
    warnings.clear();
    initialized = true;

    return true;
}

void RigidBodySimulation::setup_integrator() {
    if (config.integrator == "rk4") {
        integrator = std::make_unique<RK4Integrator>();
    } else if (config.integrator == "forward_euler") {
        integrator = std::make_unique<ForwardEuler>();
    } else {
        integrator = std::make_unique<SemiImplicitEuler>();
    }
    world.set_integrator(integrator.get());
}

void RigidBodySimulation::setup_shape_for_body(RigidBody* body, const BodyDef& def) {
    if (!body) return;
    if (def.shape_type == "sphere") {
        auto sphere = std::make_unique<geometry::Sphere>(def.radius > 1e-4f ? def.radius : 0.5f);
        body->shape = sphere.get();
        shapes[def.id] = std::move(sphere);
    } else if (def.shape_type == "plane") {
        auto plane = std::make_unique<geometry::Plane>(Vec3(0.0f, 1.0f, 0.0f), def.position.y);
        body->shape = plane.get();
        shapes[def.id] = std::move(plane);
    } else {
        Vec3 he(
            def.half_extents.x > 1e-4f ? def.half_extents.x : 0.5f,
            def.half_extents.y > 1e-4f ? def.half_extents.y : 0.5f,
            def.half_extents.z > 1e-4f ? def.half_extents.z : 0.5f
        );
        auto box = std::make_unique<geometry::Box>(he);
        body->shape = box.get();
        shapes[def.id] = std::move(box);
    }
}

void RigidBodySimulation::step() {
    if (state.paused || !initialized) return;
    step_substeps(config.dt);
}

void RigidBodySimulation::step(float dt) {
    if (state.paused || !initialized) return;
    float clamped_dt = std::min(dt, config.max_dt);
    step_substeps(clamped_dt);
}

void RigidBodySimulation::step_substeps(float dt) {
    int sub = std::max(1, config.sub_steps);
    float sub_dt = dt / static_cast<float>(sub);

    world.get_constraint_solver().iterations = std::max(1, config.constraint_iterations);
    world.get_constraint_solver().baumgarte_beta = config.baumgarte_beta;

    for (int i = 0; i < sub; ++i) {
        world.set_dt(sub_dt);
        apply_gravity();

        if (integrator) {
            integrator->step(world, sub_dt);
        }

        if (config.enable_constraints && !world.constraints.empty()) {
            solve_constraints(sub_dt);
        }

        if (config.enable_collision) {
            detect_and_resolve_collisions();
        }

        update_sleeping(sub_dt);
        validate_bodies();

        world.advance_time();
    }

    state.time = world.get_time();
    state.step_count++;
    state.system_state = world.get_state();
    state.warnings = warnings;
}

void RigidBodySimulation::apply_gravity() {
    gravity_field->set_gravity(config.gravity);
}

void RigidBodySimulation::detect_and_resolve_collisions() {
    std::vector<Contact> contacts;
    std::vector<BroadPhasePair> pairs = BroadPhase::detect(world.bodies);

    for (const auto& pair : pairs) {
        Contact contact = NarrowPhase::generate_contact(pair.a, pair.b);
        if (contact.colliding) {
            contacts.push_back(contact);
        }
    }

    world.last_contacts = contacts;
    world.get_contact_solver().solve_contacts(contacts);

    last_contacts.clear();
    for (const auto& c : contacts) {
        last_contacts.push_back({
            c.body_a ? c.body_a->id : "",
            c.body_b ? c.body_b->id : "",
            c.point,
            c.normal,
            c.penetration,
            c.restitution,
            c.friction
        });
    }
}

void RigidBodySimulation::solve_constraints(float dt) {
    if (!world.constraints.empty()) {
        world.get_constraint_solver().solve(world.constraints, dt);
    }
}

void RigidBodySimulation::update_sleeping(float dt) {
    const float sleep_vel_threshold = 0.01f;
    const float sleep_ang_threshold = 0.01f;
    const float sleep_time_threshold = 0.5f;

    for (auto* body : world.bodies) {
        if (body->inv_mass <= 0.0f) continue;

        float v2 = body->velocity.dot(body->velocity);
        float w2 = body->angular_velocity.dot(body->angular_velocity);

        if (v2 < sleep_vel_threshold * sleep_vel_threshold &&
            w2 < sleep_ang_threshold * sleep_ang_threshold) {
            body->sleep_timer += dt;
            if (body->sleep_timer >= sleep_time_threshold) {
                body->sleeping = true;
            }
        } else {
            body->sleep_timer = 0.0f;
            body->sleeping = false;
        }
    }
}

static bool vec3_is_finite(const Vec3& v) {
    return std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z);
}

static bool quat_is_finite(const Quat& q) {
    return std::isfinite(q.w) && std::isfinite(q.x) && std::isfinite(q.y) && std::isfinite(q.z);
}

void RigidBodySimulation::validate_bodies() {
    warnings.clear();
    for (auto* body : world.bodies) {
        if (!vec3_is_finite(body->position)) {
            warnings.push_back("Body " + body->id + ": NaN/Inf position");
            body->position = Vec3(0.0f, 0.0f, 0.0f);
            body->velocity = Vec3(0.0f, 0.0f, 0.0f);
        }
        if (!vec3_is_finite(body->velocity)) {
            warnings.push_back("Body " + body->id + ": NaN/Inf velocity");
            body->velocity = Vec3(0.0f, 0.0f, 0.0f);
        }
        if (!vec3_is_finite(body->angular_velocity)) {
            warnings.push_back("Body " + body->id + ": NaN/Inf angular velocity");
            body->angular_velocity = Vec3(0.0f, 0.0f, 0.0f);
        }
        if (!quat_is_finite(body->orientation)) {
            warnings.push_back("Body " + body->id + ": NaN/Inf orientation");
            body->orientation = Quat(1.0f, 0.0f, 0.0f, 0.0f);
        } else {
            body->orientation.normalize();
        }

        float vmax = 500.0f;
        float v2 = body->velocity.dot(body->velocity);
        if (v2 > vmax * vmax) {
            body->velocity = body->velocity.normalized() * vmax;
            warnings.push_back("Body " + body->id + ": velocity clamped");
        }
    }
}

void RigidBodySimulation::reset() {
    initialize(config);
}

void RigidBodySimulation::pause() {
    state.paused = true;
}

void RigidBodySimulation::resume() {
    state.paused = false;
}

bool RigidBodySimulation::is_paused() const {
    return state.paused;
}

SimulationState RigidBodySimulation::get_state() const {
    return state;
}

void RigidBodySimulation::set_state(const SimulationState& s) {
    state = s;
    world.set_state(s.system_state);
    state.time = world.get_time();
}

SimulationSnapshot RigidBodySimulation::serialize() const {
    SimulationSnapshot snap;
    snap.state = state;

    std::ostringstream meta;
    meta << "{\"version\":1,\"config_hash\":\"" << std::hash<std::string>{}(config.integrator)
         << "\",\"body_count\":" << body_defs.size()
         << ",\"constraint_count\":" << constraint_defs.size() << "}";
    snap.metadata = meta.str();

    snap.binary_blob.assign(
        reinterpret_cast<const uint8_t*>(state.system_state.data()),
        reinterpret_cast<const uint8_t*>(state.system_state.data()) + state.system_state.size() * sizeof(float)
    );

    return snap;
}

bool RigidBodySimulation::deserialize(const SimulationSnapshot& snap) {
    if (snap.binary_blob.size() != state.system_state.size() * sizeof(float)) {
        warnings.push_back("Snapshot size mismatch");
        return false;
    }

    std::vector<float> restored_state(state.system_state.size());
    std::memcpy(restored_state.data(), snap.binary_blob.data(), snap.binary_blob.size());
    world.set_state(restored_state);
    state = snap.state;
    state.system_state = restored_state;

    return true;
}

void RigidBodySimulation::set_config(const SimulationConfig& cfg) {
    config = cfg;
    gravity_field->set_gravity(config.gravity);
    world.set_dt(config.dt);
    world.get_constraint_solver().iterations = std::max(1, config.constraint_iterations);
    world.get_constraint_solver().baumgarte_beta = config.baumgarte_beta;
    setup_integrator();
}

SimulationConfig RigidBodySimulation::get_config() const {
    return config;
}

float RigidBodySimulation::compute_energy() const {
    return world.compute_energy();
}

bool RigidBodySimulation::validate() const {
    for (const auto* body : world.bodies) {
        if (!vec3_is_finite(body->position) ||
            !vec3_is_finite(body->velocity) ||
            !vec3_is_finite(body->angular_velocity) ||
            !quat_is_finite(body->orientation)) {
            return false;
        }
    }
    return true;
}

std::vector<std::string> RigidBodySimulation::get_warnings() const {
    return warnings;
}

void RigidBodySimulation::add_body(const BodyDef& def) {
    add_body_internal(def, true);
}

void RigidBodySimulation::add_body_internal(const BodyDef& def, bool record_initial) {
    if (has_body(def.id)) return;

    auto* body = new RigidBody();
    body->id = def.id;
    body->position = def.position;
    body->velocity = def.velocity;
    body->angular_velocity = def.angular_velocity;
    body->orientation = def.orientation;
    body->orientation.normalize();
    body->mass = def.is_static ? 0.0f : def.mass;
    body->inv_mass = (def.is_static || def.mass <= 1e-4f) ? 0.0f : 1.0f / def.mass;
    body->restitution = def.restitution;
    body->friction = def.friction;

    if (body->inv_mass <= 0.0f) {
        body->inertia_tensor = Mat3::zero();
        body->inv_inertia_tensor = Mat3::zero();
    } else if (def.shape_type == "sphere") {
        float r = def.radius > 1e-4f ? def.radius : 0.5f;
        float i = 0.4f * def.mass * r * r;
        body->inertia_tensor = Mat3::diagonal(i, i, i);
        body->inv_inertia_tensor = body->inertia_tensor.inverse();
    } else if (def.shape_type == "box") {
        Vec3 h = def.half_extents;
        float m = def.mass;
        float ixx = (m / 3.0f) * (h.y * h.y + h.z * h.z);
        float iyy = (m / 3.0f) * (h.x * h.x + h.z * h.z);
        float izz = (m / 3.0f) * (h.x * h.x + h.y * h.y);
        body->inertia_tensor = Mat3::diagonal(ixx, iyy, izz);
        body->inv_inertia_tensor = body->inertia_tensor.inverse();
    } else {
        float i = def.mass * 0.1f;
        body->inertia_tensor = Mat3::diagonal(i, i, i);
        body->inv_inertia_tensor = body->inertia_tensor.inverse();
    }

    setup_shape_for_body(body, def);
    world.add_body(body);
    body_defs[def.id] = def;
    if (record_initial) {
        initial_bodies.push_back(def);
    }
}

void RigidBodySimulation::remove_body(const std::string& id) {
    auto it = body_defs.find(id);
    if (it != body_defs.end()) {
        RigidBody* body = get_body(id);
        if (body) {
            world.remove_body(body);
            delete body;
        }
        shapes.erase(id);
        body_defs.erase(it);

        auto init_it = std::find_if(initial_bodies.begin(), initial_bodies.end(),
            [&id](const BodyDef& d) { return d.id == id; });
        if (init_it != initial_bodies.end()) initial_bodies.erase(init_it);
    }
}

void RigidBodySimulation::add_constraint(const ConstraintDef& def) {
    add_constraint_internal(def, true);
}

void RigidBodySimulation::add_constraint_internal(const ConstraintDef& def, bool record_initial) {
    RigidBody* body_a = get_body(def.body_a);
    RigidBody* body_b = def.body_b.empty() ? nullptr : get_body(def.body_b);
    if (!body_a || (!def.body_b.empty() && !body_b)) return;

    std::vector<Constraint*> created;

    if (def.type == "distance" || def.type == "stick") {
        auto* c = new DistanceConstraint(body_a, body_b, def.distance);
        c->anchor_a = def.anchor_a;
        c->anchor_b = def.anchor_b;
        c->minLambda = def.min_limit;
        c->maxLambda = def.max_limit;
        created.push_back(c);
    } else if (def.type == "fixed") {
        Vec3 world_b = body_b ? def.anchor_b : (body_a->position + body_a->orientation.rotate(def.anchor_a));
        for (int ax = 0; ax < 3; ++ax) {
            created.push_back(new PointConstraint(body_a, body_b, def.anchor_a, world_b, ax));
        }
        if (body_b) {
            created.push_back(new AngularConstraint(body_a, body_b, Vec3(1, 0, 0)));
            created.push_back(new AngularConstraint(body_a, body_b, Vec3(0, 1, 0)));
            created.push_back(new AngularConstraint(body_a, body_b, Vec3(0, 0, 1)));
        }
    } else if (def.type == "hinge" || def.type == "revolute") {
        Vec3 world_b = body_b ? def.anchor_b : (body_a->position + body_a->orientation.rotate(def.anchor_a));
        for (int ax = 0; ax < 3; ++ax) {
            created.push_back(new PointConstraint(body_a, body_b, def.anchor_a, world_b, ax));
        }
        auto* h = new HingeConstraint(body_a, body_b);
        h->anchor_a = def.anchor_a;
        h->anchor_b = world_b;
        h->axis = def.axis.magnitude() > 1e-6f ? def.axis.normalized() : Vec3(0, 0, 1);
        h->motorEnabled = def.motor_enabled;
        h->targetVelocity = def.target_velocity;
        h->maxForce = def.max_force;
        if (def.min_limit > -1e10f) h->min_angle = def.min_limit;
        if (def.max_limit < 1e10f) h->max_angle = def.max_limit;
        created.push_back(h);
    } else if (def.type == "slider" || def.type == "prismatic") {
        auto* sl = new SliderConstraint(body_a, body_b);
        sl->anchor_a = def.anchor_a;
        sl->anchor_b = body_b ? def.anchor_b : body_a->position;
        sl->axis = def.axis.magnitude() > 1e-6f ? def.axis.normalized() : Vec3(1, 0, 0);
        sl->min_limit = def.min_limit;
        sl->max_limit = def.max_limit;
        sl->motorEnabled = def.motor_enabled;
        sl->targetVelocity = def.target_velocity;
        sl->maxForce = def.max_force;
        created.push_back(sl);
    } else if (def.type == "spring") {
        auto* sp = new SpringConstraint(body_a, body_b);
        sp->anchor_a = def.anchor_a;
        sp->anchor_b = def.anchor_b;
        sp->stiffness = 100.0f;
        sp->damping = 5.0f;
        sp->rest_length = def.distance;
        created.push_back(sp);
    }

    if (!created.empty()) {
        for (auto* c : created) {
            world.add_constraint(c);
        }
        constraint_rows[def.id] = created;
        constraint_defs[def.id] = def;
        if (record_initial) {
            initial_constraints.push_back(def);
        }
    }
}

void RigidBodySimulation::remove_constraint(const std::string& id) {
    auto row_it = constraint_rows.find(id);
    if (row_it != constraint_rows.end()) {
        for (auto* ptr : row_it->second) {
            auto cit = std::find(world.constraints.begin(), world.constraints.end(), ptr);
            if (cit != world.constraints.end()) {
                world.constraints.erase(cit);
            }
            delete ptr;
        }
        constraint_rows.erase(row_it);
    }

    constraint_defs.erase(id);
    auto init_it = std::find_if(initial_constraints.begin(), initial_constraints.end(),
        [&id](const ConstraintDef& d) { return d.id == id; });
    if (init_it != initial_constraints.end()) initial_constraints.erase(init_it);
}

void RigidBodySimulation::clear() {
    clear_runtime_world();
    initial_bodies.clear();
    initial_constraints.clear();
    state.time = 0.0f;
    state.step_count = 0;
    state.system_state.clear();
    state.warnings.clear();
    warnings.clear();
}

FrameOutput RigidBodySimulation::get_frame_output() const {
    FrameOutput frame;
    frame.time = state.time;
    frame.bodies = get_body_states();
    frame.contacts = last_contacts;

    float ke = 0.0f;
    float pe = 0.0f;
    for (const auto* body : world.bodies) {
        if (body->inv_mass > 0.0f) {
            ke += 0.5f * body->mass * body->velocity.dot(body->velocity);
            Vec3 Iw = body->inertia_tensor * body->angular_velocity;
            ke += 0.5f * body->angular_velocity.dot(Iw);
            for (const auto* f : world.force_fields) {
                pe += f->compute_potential_energy(*body);
            }
        }
    }
    frame.kinetic_energy = ke;
    frame.potential_energy = pe;
    frame.energy = ke + pe;

    return frame;
}

std::vector<BodyState> RigidBodySimulation::get_body_states() const {
    std::vector<BodyState> states;
    states.reserve(world.bodies.size());
    for (const auto* body : world.bodies) {
        states.push_back({
            body->id,
            body->position,
            body->orientation,
            body->velocity,
            body->angular_velocity,
            body->force,
            body->torque,
            body->sleeping,
            false
        });
    }
    return states;
}

std::vector<ContactInfo> RigidBodySimulation::get_contacts() const {
    return last_contacts;
}

void RigidBodySimulation::apply_force(const std::string& body_id, const Vec3& force) {
    RigidBody* body = get_body(body_id);
    if (body) body->apply_force(force);
}

void RigidBodySimulation::apply_torque(const std::string& body_id, const Vec3& torque) {
    RigidBody* body = get_body(body_id);
    if (body) body->apply_torque(torque);
}

void RigidBodySimulation::set_body_velocity(const std::string& body_id, const Vec3& vel) {
    RigidBody* body = get_body(body_id);
    if (body) body->velocity = vel;
}

void RigidBodySimulation::set_body_angular_velocity(const std::string& body_id, const Vec3& ang_vel) {
    RigidBody* body = get_body(body_id);
    if (body) body->angular_velocity = ang_vel;
}

bool RigidBodySimulation::has_body(const std::string& id) const {
    return body_defs.find(id) != body_defs.end();
}

RigidBody* RigidBodySimulation::get_body(const std::string& id) {
    for (auto* body : world.bodies) {
        if (body->id == id) return body;
    }
    return nullptr;
}

const RigidBody* RigidBodySimulation::get_body(const std::string& id) const {
    for (const auto* body : world.bodies) {
        if (body->id == id) return body;
    }
    return nullptr;
}

} // namespace realis
