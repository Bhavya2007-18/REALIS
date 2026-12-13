#include "rigid_body_simulation.hpp"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <sstream>

namespace realis {

RigidBodySimulation::RigidBodySimulation()
    : world(0.01), initialized(false), diverged(false) {
    gravity_field = std::make_unique<UniformGravityField>(Vec3(0.0, -9.81, 0.0));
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
    constraint_ids.clear();
    constraint_order.clear();
    pending_forces.clear();
    pending_torques.clear();
    next_joint_id = 1;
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

    state.time = 0.0;
    state.step_count = 0;
    state.paused = false;
    state.system_state = world.get_state();
    state.warnings.clear();
    warnings.clear();
    diverged = false;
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
        auto sphere = std::make_unique<geometry::Sphere>(def.radius > 1e-6 ? def.radius : 0.5);
        body->shape = sphere.get();
        shapes[def.id] = std::move(sphere);
    } else if (def.shape_type == "plane") {
        auto plane = std::make_unique<geometry::Plane>(Vec3(0.0, 1.0, 0.0), def.position.y);
        body->shape = plane.get();
        shapes[def.id] = std::move(plane);
    } else {
        Vec3 he(
            def.half_extents.x > 1e-6 ? def.half_extents.x : 0.5,
            def.half_extents.y > 1e-6 ? def.half_extents.y : 0.5,
            def.half_extents.z > 1e-6 ? def.half_extents.z : 0.5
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

void RigidBodySimulation::step(Real dt) {
    if (state.paused || !initialized) return;
    Real clamped_dt = std::min(dt, config.max_dt);
    step_substeps(clamped_dt);
}

void RigidBodySimulation::step_substeps(Real dt) {
    int sub = std::max(1, config.sub_steps);
    Real sub_dt = dt / static_cast<Real>(sub);

    world.get_constraint_solver().iterations = std::max(1, config.constraint_iterations);
    world.get_constraint_solver().baumgarte_beta = config.baumgarte_beta;

    const bool use_symplectic_constrained =
        (config.integrator != "rk4" && config.integrator != "forward_euler");

    for (int i = 0; i < sub; ++i) {
        world.set_dt(sub_dt);
        apply_gravity();

        if (use_symplectic_constrained) {
            // 1. Accumulate external forces (gravity + user-applied forces/torques)
            for (auto* body : world.bodies) {
                body->clear_forces();
                if (body->inv_mass > 0.0) {
                    for (auto* f : world.force_fields) {
                        body->apply_force(f->compute_force(*body));
                    }
                    auto fit = pending_forces.find(body->id);
                    if (fit != pending_forces.end()) {
                        body->apply_force(fit->second);
                    }
                    auto tit = pending_torques.find(body->id);
                    if (tit != pending_torques.end()) {
                        // Pending user torques are specified in world frame -> rotate to body frame
                        Mat3 RT = body->orientation.to_mat3().transpose();
                        body->apply_torque(RT * tit->second);
                    }
                }
            }

            // 2. Integrate linear & angular velocities from external forces/torques
            for (auto* body : world.bodies) {
                if (body->inv_mass <= 0.0) continue;
                body->velocity = body->velocity + (body->force * body->inv_mass) * sub_dt;

                Vec3 Iw = body->inertia_tensor * body->angular_velocity;
                Vec3 w_x_Iw = body->angular_velocity.cross(Iw);
                Vec3 alpha = body->inv_inertia_tensor * (body->torque - w_x_Iw);
                body->angular_velocity = body->angular_velocity + alpha * sub_dt;
            }

            // 3. Solve constraints BEFORE position integration (eliminates 1-step manifold lag)
            if (config.enable_constraints && !world.constraints.empty()) {
                solve_constraints(sub_dt);
            }

            // 4. Resolve contacts (velocity impulses + positional slop projection)
            if (config.enable_collision) {
                detect_and_resolve_collisions();
            }

            // 5. Symplectic position & orientation update using constraint-satisfied velocities
            for (auto* body : world.bodies) {
                if (body->inv_mass <= 0.0) continue;
                body->position = body->position + body->velocity * sub_dt;

                Quat w_pure(0.0, body->angular_velocity.x, body->angular_velocity.y, body->angular_velocity.z);
                Quat q_dot = body->orientation * w_pure;
                body->orientation.w += 0.5 * sub_dt * q_dot.w;
                body->orientation.x += 0.5 * sub_dt * q_dot.x;
                body->orientation.y += 0.5 * sub_dt * q_dot.y;
                body->orientation.z += 0.5 * sub_dt * q_dot.z;
                body->orientation.normalize();
            }
        } else {
            if (integrator) {
                integrator->step(world, sub_dt);
            }
            if (config.enable_constraints && !world.constraints.empty()) {
                solve_constraints(sub_dt);
            }
            if (config.enable_collision) {
                detect_and_resolve_collisions();
            }
        }

        update_sleeping(sub_dt);
        validate_bodies();
        world.advance_time();
    }

    pending_forces.clear();
    pending_torques.clear();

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

void RigidBodySimulation::solve_constraints(Real dt) {
    if (!world.constraints.empty()) {
        world.get_constraint_solver().solve(world.constraints, dt);
    }
}

void RigidBodySimulation::update_sleeping(Real dt) {
    const Real sleep_vel_threshold = 0.01;
    const Real sleep_ang_threshold = 0.01;
    const Real sleep_time_threshold = 0.5;

    for (auto* body : world.bodies) {
        if (body->inv_mass <= 0.0) continue;

        Real v2 = body->velocity.dot(body->velocity);
        Real w2 = body->angular_velocity.dot(body->angular_velocity);

        if (v2 < sleep_vel_threshold * sleep_vel_threshold &&
            w2 < sleep_ang_threshold * sleep_ang_threshold) {
            body->sleep_timer += dt;
            if (body->sleep_timer >= sleep_time_threshold) {
                body->sleeping = true;
            }
        } else {
            body->sleep_timer = 0.0;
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
            diverged = true;
            warnings.push_back("Body " + body->id + ": NaN/Inf position");
            body->position = Vec3(0.0, 0.0, 0.0);
            body->velocity = Vec3(0.0, 0.0, 0.0);
        }
        if (!vec3_is_finite(body->velocity)) {
            diverged = true;
            warnings.push_back("Body " + body->id + ": NaN/Inf velocity");
            body->velocity = Vec3(0.0, 0.0, 0.0);
        }
        if (!vec3_is_finite(body->angular_velocity)) {
            diverged = true;
            warnings.push_back("Body " + body->id + ": NaN/Inf angular velocity");
            body->angular_velocity = Vec3(0.0, 0.0, 0.0);
        }
        if (!quat_is_finite(body->orientation)) {
            diverged = true;
            warnings.push_back("Body " + body->id + ": NaN/Inf orientation");
            body->orientation = Quat(1.0, 0.0, 0.0, 0.0);
        } else {
            body->orientation.normalize();
        }

        Real vmax = 500.0;
        Real v2 = body->velocity.dot(body->velocity);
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
    meta << "{\"version\":2,\"precision_bits\":" << REALIS_PRECISION_BITS
         << ",\"config_hash\":\"" << std::hash<std::string>{}(config.integrator)
         << "\",\"body_count\":" << body_defs.size()
         << ",\"constraint_count\":" << constraint_defs.size() << "}";
    snap.metadata = meta.str();

    snap.binary_blob.assign(
        reinterpret_cast<const uint8_t*>(state.system_state.data()),
        reinterpret_cast<const uint8_t*>(state.system_state.data()) + state.system_state.size() * sizeof(Real)
    );

    return snap;
}

bool RigidBodySimulation::deserialize(const SimulationSnapshot& snap) {
    if (snap.binary_blob.size() != state.system_state.size() * sizeof(Real)) {
        warnings.push_back("Snapshot size mismatch");
        return false;
    }

    std::vector<Real> restored_state(state.system_state.size());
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

Real RigidBodySimulation::compute_energy() const {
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
    body->mass = def.is_static ? 0.0 : def.mass;
    body->inv_mass = (def.is_static || def.mass <= 1e-12) ? 0.0 : 1.0 / def.mass;
    body->restitution = def.restitution;
    body->friction = def.friction;

    if (body->inv_mass <= 0.0) {
        body->inertia_tensor = Mat3::zero();
        body->inv_inertia_tensor = Mat3::zero();
    } else if (def.shape_type == "sphere") {
        Real r = def.radius > 1e-6 ? def.radius : 0.5;
        Real i = 0.4 * def.mass * r * r;
        body->inertia_tensor = Mat3::diagonal(i, i, i);
        body->inv_inertia_tensor = body->inertia_tensor.inverse();
    } else if (def.shape_type == "box") {
        Vec3 h = def.half_extents;
        Real m = def.mass;
        Real ixx = (m / 3.0) * (h.y * h.y + h.z * h.z);
        Real iyy = (m / 3.0) * (h.x * h.x + h.z * h.z);
        Real izz = (m / 3.0) * (h.x * h.x + h.y * h.y);
        body->inertia_tensor = Mat3::diagonal(ixx, iyy, izz);
        body->inv_inertia_tensor = body->inertia_tensor.inverse();
    } else {
        Real i = def.mass * 0.1;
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
        std::vector<std::string> dependent_constraints;
        for (const auto& kv : constraint_defs) {
            if (kv.second.body_a == id || kv.second.body_b == id) {
                dependent_constraints.push_back(kv.first);
            }
        }
        for (const auto& cid : dependent_constraints) {
            remove_constraint(cid);
        }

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

bool RigidBodySimulation::add_constraint(const ConstraintDef& def) {
    return add_constraint_internal(def, true);
}

bool RigidBodySimulation::add_constraint_internal(const ConstraintDef& def, bool record_initial) {
    if (def.max_force_N < 0.0 || def.max_torque_Nm < 0.0) return false;
    RigidBody* body_a = get_body(def.body_a);
    RigidBody* body_b = def.body_b.empty() ? nullptr : get_body(def.body_b);
    if (!body_a || (!def.body_b.empty() && !body_b)) return false;

    ConstraintDef effective_def = def;
    if (effective_def.id.empty()) {
        effective_def.id = "joint_" + std::to_string(next_joint_id);
    }
    if (constraint_rows.find(effective_def.id) != constraint_rows.end()) {
        remove_constraint(effective_def.id);
    }

    std::vector<Constraint*> created;

    if (effective_def.type == "distance" || effective_def.type == "stick") {
        auto* c = new DistanceConstraint(body_a, body_b, effective_def.distance);
        c->anchor_a = effective_def.anchor_a;
        c->anchor_b = effective_def.anchor_b;
        c->minLambda = effective_def.min_limit;
        c->maxLambda = effective_def.max_limit;
        created.push_back(c);
    } else if (effective_def.type == "fixed") {
        Vec3 world_b = body_b
            ? effective_def.anchor_b
            : (body_a->position + body_a->orientation.rotate(effective_def.anchor_a));
        for (int ax = 0; ax < 3; ++ax) {
            created.push_back(new PointConstraint(body_a, body_b, effective_def.anchor_a, world_b, ax));
        }
        created.push_back(new AngularConstraint(body_a, body_b, Vec3(1.0, 0.0, 0.0), true));
        created.push_back(new AngularConstraint(body_a, body_b, Vec3(0.0, 1.0, 0.0), true));
        created.push_back(new AngularConstraint(body_a, body_b, Vec3(0.0, 0.0, 1.0), true));
    } else if (effective_def.type == "hinge" || effective_def.type == "revolute") {
        created = RevoluteJoint::create_rows(
            body_a,
            body_b,
            effective_def.anchor_a,
            effective_def.anchor_b,
            effective_def.axis,
            effective_def.motor_enabled,
            effective_def.target_angular_velocity_rad_s,
            effective_def.max_torque_Nm,
            effective_def.min_limit,
            effective_def.max_limit
        );
    } else if (effective_def.type == "slider" || effective_def.type == "prismatic") {
        created = PrismaticJoint::create_rows(
            body_a,
            body_b,
            effective_def.anchor_a,
            effective_def.anchor_b,
            effective_def.axis,
            effective_def.motor_enabled,
            effective_def.target_linear_velocity_mps,
            effective_def.max_force_N,
            effective_def.min_limit,
            effective_def.max_limit
        );
    } else if (effective_def.type == "gear") {
        if (!body_b) return false;
        Real ratio = (std::abs(effective_def.distance) > REALIS_EPS) ? effective_def.distance : 1.0;
        created.push_back(new GearConstraint(body_a, body_b, effective_def.axis, effective_def.axis, ratio));
    } else if (effective_def.type == "spring") {
        auto* sp = new SpringConstraint(body_a, body_b);
        sp->anchor_a = effective_def.anchor_a;
        sp->anchor_b = effective_def.anchor_b;
        sp->stiffness = 100.0;
        sp->damping = 5.0;
        sp->rest_length = effective_def.distance;
        created.push_back(sp);
    }

    if (created.empty()) {
        return false;
    }

    for (auto* c : created) {
        world.add_constraint(c);
    }
    constraint_rows[effective_def.id] = created;
    constraint_defs[effective_def.id] = effective_def;
    if (constraint_ids.find(effective_def.id) == constraint_ids.end()) {
        constraint_ids[effective_def.id] = next_joint_id++;
        constraint_order.push_back(effective_def.id);
    }
    if (record_initial) {
        initial_constraints.push_back(effective_def);
    }
    return true;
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
    constraint_ids.erase(id);
    constraint_order.erase(
        std::remove(constraint_order.begin(), constraint_order.end(), id),
        constraint_order.end());
    auto init_it = std::find_if(initial_constraints.begin(), initial_constraints.end(),
        [&id](const ConstraintDef& d) { return d.id == id; });
    if (init_it != initial_constraints.end()) initial_constraints.erase(init_it);
}

void RigidBodySimulation::clear() {
    clear_runtime_world();
    initial_bodies.clear();
    initial_constraints.clear();
    state.time = 0.0;
    state.step_count = 0;
    state.system_state.clear();
    state.warnings.clear();
    warnings.clear();
    diverged = false;
}

FrameOutput RigidBodySimulation::get_frame_output() const {
    FrameOutput frame;
    frame.time = state.time;
    frame.bodies = get_body_states();
    frame.contacts = last_contacts;

    Real ke = 0.0;
    Real pe = 0.0;
    for (const auto* body : world.bodies) {
        if (body->inv_mass > 0.0) {
            ke += 0.5 * body->mass * body->velocity.dot(body->velocity);
            Vec3 Iw = body->inertia_tensor * body->angular_velocity;
            ke += 0.5 * body->angular_velocity.dot(Iw);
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

std::vector<JointReaction> RigidBodySimulation::get_joint_reactions() const {
    std::vector<JointReaction> reactions;
    reactions.reserve(constraint_order.size());

    for (const auto& cid : constraint_order) {
        auto row_it = constraint_rows.find(cid);
        if (row_it == constraint_rows.end()) continue;

        JointReaction jr;
        auto id_it = constraint_ids.find(cid);
        jr.joint_id = (id_it != constraint_ids.end()) ? id_it->second : 0;
        jr.id = cid;

        for (const Constraint* row : row_it->second) {
            if (!row) continue;
            Real dt = row->last_dt;
            if (dt > REALIS_EPS) {
                Real force_scale = row->lambda / dt;
                jr.force_x += force_scale * row->linearA.x;
                jr.force_y += force_scale * row->linearA.y;
                jr.force_z += force_scale * row->linearA.z;
                jr.torque_x += force_scale * row->angularA.x;
                jr.torque_y += force_scale * row->angularA.y;
                jr.torque_z += force_scale * row->angularA.z;

                jr.force_b_x += force_scale * row->linearB.x;
                jr.force_b_y += force_scale * row->linearB.y;
                jr.force_b_z += force_scale * row->linearB.z;
                jr.torque_b_x += force_scale * row->angularB.x;
                jr.torque_b_y += force_scale * row->angularB.y;
                jr.torque_b_z += force_scale * row->angularB.z;
            }
            Real err = std::abs(row->C_val);
            if (err > jr.constraint_error) {
                jr.constraint_error = err;
            }
        }
        reactions.push_back(jr);
    }

    return reactions;
}

void RigidBodySimulation::apply_force(const std::string& body_id, const Vec3& force) {
    RigidBody* body = get_body(body_id);
    if (body) {
        body->apply_force(force);
        pending_forces[body_id] = pending_forces[body_id] + force;
    }
}

void RigidBodySimulation::apply_torque(const std::string& body_id, const Vec3& torque) {
    RigidBody* body = get_body(body_id);
    if (body) {
        Mat3 RT = body->orientation.to_mat3().transpose();
        body->apply_torque(RT * torque);
        pending_torques[body_id] = pending_torques[body_id] + torque;
    }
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
