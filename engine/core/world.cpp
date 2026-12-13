#include "world.hpp"
#include "../collision/broadphase.hpp"
#include "../collision/narrowphase.hpp"
#include "../dynamics/rigid_body.hpp"
#include "integrator.hpp"
#include <cmath>
#include <iostream>
#include <vector>

namespace realis {

World::World(Real dt) : timestep(dt), integrator(nullptr) {}

World::~World() {}

void World::step() {
    Real dt = timestep.get_dt();
    last_contacts.clear();

    for (auto* b : bodies) {
        b->clear_forces();
    }

    for (auto* b : bodies) {
        if (b->inv_mass > 0.0) {
            for (auto* f : force_fields) {
                b->apply_force(f->compute_force(*b));
            }
        }
    }

    if (integrator) {
        integrator->step(*this, dt);
    }

    if (!constraints.empty()) {
        constraint_solver.solve(constraints, dt);
    }

    std::vector<BroadPhasePair> potential_pairs = BroadPhase::detect(bodies);

    for (const auto& pair : potential_pairs) {
        Contact contact = NarrowPhase::generate_contact(pair.a, pair.b);
        if (contact.colliding) {
            last_contacts.push_back(contact);
        }
    }
    contact_solver.solve_contacts(last_contacts);

    timestep.advance();
}

void World::add_constraint(Constraint* c) { constraints.push_back(c); }

void World::add_body(RigidBody* body) { bodies.push_back(body); }

void World::remove_body(RigidBody* body) {
    for (auto it = bodies.begin(); it != bodies.end(); ++it) {
        if (*it == body) {
            bodies.erase(it);
            break;
        }
    }
}

void World::add_force_field(ForceField* field) { force_fields.push_back(field); }

void World::set_integrator(Integrator* integ) { integrator = integ; }

Real World::compute_energy() const {
    Real kinetic = 0.0;
    Real potential = 0.0;

    for (const auto* b : bodies) {
        if (b->inv_mass > 0.0) {
            kinetic += 0.5 * b->mass * b->velocity.dot(b->velocity);
            Vec3 Iw = b->inertia_tensor * b->angular_velocity;
            kinetic += 0.5 * b->angular_velocity.dot(Iw);

            for (const auto* f : force_fields) {
                potential += f->compute_potential_energy(*b);
            }
        }
    }

    return kinetic + potential;
}

Vec3 World::compute_linear_momentum() const {
    Vec3 p(0.0, 0.0, 0.0);
    for (const auto* b : bodies) {
        if (b->inv_mass > 0.0) {
            p = p + b->velocity * b->mass;
        }
    }
    return p;
}

Vec3 World::compute_angular_momentum() const {
    Vec3 L_total(0.0, 0.0, 0.0);
    for (const auto* b : bodies) {
        if (b->inv_mass > 0.0) {
            Vec3 L_body = b->inertia_tensor * b->angular_velocity;
            Vec3 L_world = b->orientation.rotate(L_body);
            L_total = L_total + L_world;
        }
    }
    return L_total;
}

std::vector<Real> World::get_state() const {
    std::vector<Real> state(bodies.size() * 13);

    for (size_t i = 0; i < bodies.size(); ++i) {
        const auto* b = bodies[i];
        size_t offset = i * 13;

        state[offset + 0] = b->position.x;
        state[offset + 1] = b->position.y;
        state[offset + 2] = b->position.z;
        state[offset + 3] = b->velocity.x;
        state[offset + 4] = b->velocity.y;
        state[offset + 5] = b->velocity.z;

        state[offset + 6] = b->orientation.w;
        state[offset + 7] = b->orientation.x;
        state[offset + 8] = b->orientation.y;
        state[offset + 9] = b->orientation.z;
        state[offset + 10] = b->angular_velocity.x;
        state[offset + 11] = b->angular_velocity.y;
        state[offset + 12] = b->angular_velocity.z;
    }
    return state;
}

void World::set_state(const std::vector<Real>& state) {
    if (state.size() != bodies.size() * 13) return;

    for (size_t i = 0; i < bodies.size(); ++i) {
        auto* b = bodies[i];
        size_t offset = i * 13;

        b->position.x = state[offset + 0];
        b->position.y = state[offset + 1];
        b->position.z = state[offset + 2];
        b->velocity.x = state[offset + 3];
        b->velocity.y = state[offset + 4];
        b->velocity.z = state[offset + 5];

        b->orientation.w = state[offset + 6];
        b->orientation.x = state[offset + 7];
        b->orientation.y = state[offset + 8];
        b->orientation.z = state[offset + 9];
        b->orientation.normalize();

        b->angular_velocity.x = state[offset + 10];
        b->angular_velocity.y = state[offset + 11];
        b->angular_velocity.z = state[offset + 12];
    }
}

std::vector<Real> World::compute_derivatives(const std::vector<Real>& state, Real t) {
    (void)t;
    std::vector<Real> current_state = get_state();
    set_state(state);

    for (auto* b : bodies) {
        b->clear_forces();
        if (b->inv_mass > 0.0) {
            for (auto* f : force_fields) {
                b->apply_force(f->compute_force(*b));
            }
        }
    }

    std::vector<Real> derivs(bodies.size() * 13, 0.0);
    for (size_t i = 0; i < bodies.size(); ++i) {
        auto* b = bodies[i];
        size_t offset = i * 13;

        derivs[offset + 0] = b->velocity.x;
        derivs[offset + 1] = b->velocity.y;
        derivs[offset + 2] = b->velocity.z;

        if (b->inv_mass > 0.0) {
            Vec3 accel = b->force * b->inv_mass;
            derivs[offset + 3] = accel.x;
            derivs[offset + 4] = accel.y;
            derivs[offset + 5] = accel.z;
        }

        Quat w_pure(0.0, b->angular_velocity.x, b->angular_velocity.y, b->angular_velocity.z);
        Quat q_dot = b->orientation * w_pure;

        derivs[offset + 6] = 0.5 * q_dot.w;
        derivs[offset + 7] = 0.5 * q_dot.x;
        derivs[offset + 8] = 0.5 * q_dot.y;
        derivs[offset + 9] = 0.5 * q_dot.z;

        if (b->inv_mass > 0.0) {
            Vec3 Iw = b->inertia_tensor * b->angular_velocity;
            Vec3 w_x_Iw = b->angular_velocity.cross(Iw);
            Vec3 tau_effective = b->torque - w_x_Iw;
            Vec3 alpha = b->inv_inertia_tensor * tau_effective;

            derivs[offset + 10] = alpha.x;
            derivs[offset + 11] = alpha.y;
            derivs[offset + 12] = alpha.z;
        }
    }

    set_state(current_state);
    return derivs;
}

void World::log_state() const {
    std::cout << "t=" << timestep.get_current_time() << " E=" << compute_energy() << std::endl;
}

Real World::get_time() const { return timestep.get_current_time(); }

} // namespace realis
