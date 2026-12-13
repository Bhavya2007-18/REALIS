#pragma once
#include "../collision/solver.hpp"
#include "../constraints/constraint.hpp"
#include "../constraints/constraint_solver.hpp"
#include "../dynamics/force_field.hpp"
#include "../math/real.hpp"
#include "../math/vec3.hpp"
#include "system.hpp"
#include "timestep.hpp"
#include <vector>

namespace realis {

class RigidBody;
class Integrator;

class World : public System {
public:
    explicit World(Real dt = 0.01);
    ~World() override;

    void step();
    Real compute_energy() const;
    Vec3 compute_linear_momentum() const;
    Vec3 compute_angular_momentum() const;
    void log_state() const;

    void add_constraint(Constraint* c);
    void add_body(RigidBody* body);
    void remove_body(RigidBody* body);
    void add_force_field(ForceField* field);
    void set_integrator(Integrator* integrator);

    Real get_time() const;
    Real get_dt() const { return timestep.get_dt(); }
    void set_dt(Real dt) { timestep.dt = dt; }
    void advance_time() { timestep.advance(); }
    void reset_time() { timestep.reset(); }
    ConstraintSolver& get_constraint_solver() { return constraint_solver; }
    ContactSolver& get_contact_solver() { return contact_solver; }

    std::vector<Real> get_state() const override;
    void set_state(const std::vector<Real>& state) override;
    std::vector<Real> compute_derivatives(const std::vector<Real>& state, Real t) override;

    std::vector<RigidBody*> bodies;
    std::vector<Constraint*> constraints;
    std::vector<ForceField*> force_fields;
    std::vector<Contact> last_contacts;

private:
    Timestep timestep;
    ConstraintSolver constraint_solver;
    ContactSolver contact_solver;
    Integrator* integrator;
};

} // namespace realis
