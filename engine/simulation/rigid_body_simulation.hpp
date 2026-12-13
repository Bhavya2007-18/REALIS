#pragma once

#include "../core/simulation.hpp"
#include "../core/world.hpp"
#include "../core/integrator.hpp"
#include "../collision/solver.hpp"
#include "../collision/broadphase.hpp"
#include "../collision/narrowphase.hpp"
#include "../constraints/constraint_solver.hpp"
#include "../constraints/distance_constraint.hpp"
#include "../constraints/fixed_constraint.hpp"
#include "../constraints/gear_constraint.hpp"
#include "../constraints/hinge_constraint.hpp"
#include "../constraints/prismatic_joint.hpp"
#include "../constraints/revolute_joint.hpp"
#include "../constraints/slider_constraint.hpp"
#include "../constraints/spring_constraint.hpp"
#include "../constraints/point_constraint.hpp"
#include "../constraints/angular_constraint.hpp"
#include "../dynamics/rigid_body.hpp"
#include "../dynamics/force_field.hpp"
#include "../dynamics/uniform_gravity.hpp"
#include "../geometry/sphere.hpp"
#include "../geometry/box.hpp"
#include "../geometry/plane.hpp"
#include "../math/real.hpp"
#include <vector>
#include <memory>
#include <string>
#include <unordered_map>
#include <cmath>

namespace realis {

struct BodyDef {
    std::string id;
    Vec3 position = {0.0, 0.0, 0.0};
    Vec3 velocity = {0.0, 0.0, 0.0};
    Vec3 angular_velocity = {0.0, 0.0, 0.0};
    Quat orientation = {1.0, 0.0, 0.0, 0.0};
    Real mass = 1.0;
    Real restitution = 0.5;
    Real friction = 0.3;
    bool is_static = false;
    std::string shape_type = "sphere";
    Vec3 half_extents = {0.5, 0.5, 0.5};
    Real radius = 0.5;
    std::string material_id = "";
};

struct ConstraintDef {
    std::string id;
    std::string type = "distance";
    std::string body_a;
    std::string body_b;
    Vec3 anchor_a = {0.0, 0.0, 0.0};
    Vec3 anchor_b = {0.0, 0.0, 0.0};
    Vec3 axis = {0.0, 0.0, 1.0};
    Real distance = 1.0;
    bool motor_enabled = false;
    Real target_linear_velocity_mps = 0.0;
    Real max_force_N = 1000.0;
    Real target_angular_velocity_rad_s = 0.0;
    Real max_torque_Nm = 100.0;
    Real min_limit = -1e20;
    Real max_limit = 1e20;
};

struct ContactInfo {
    std::string body_a;
    std::string body_b;
    Vec3 point;
    Vec3 normal;
    Real penetration = 0.0;
    Real restitution = 0.5;
    Real friction = 0.3;
};

struct BodyState {
    std::string id;
    Vec3 position;
    Quat orientation;
    Vec3 linear_velocity;
    Vec3 angular_velocity;
    Vec3 force;
    Vec3 torque;
    bool sleeping = false;
    bool on_ground = false;
};

struct JointReaction {
    uint64_t joint_id = 0;
    std::string id;
    Real force_x = 0.0;
    Real force_y = 0.0;
    Real force_z = 0.0;
    Real torque_x = 0.0;
    Real torque_y = 0.0;
    Real torque_z = 0.0;
    Real force_b_x = 0.0;
    Real force_b_y = 0.0;
    Real force_b_z = 0.0;
    Real torque_b_x = 0.0;
    Real torque_b_y = 0.0;
    Real torque_b_z = 0.0;
    Real constraint_error = 0.0;
};

struct FrameOutput {
    Real time = 0.0;
    std::vector<BodyState> bodies;
    std::vector<ContactInfo> contacts;
    Real energy = 0.0;
    Real kinetic_energy = 0.0;
    Real potential_energy = 0.0;
};

class RigidBodySimulation : public ISimulation {
public:
    RigidBodySimulation();
    ~RigidBodySimulation() override;

    bool initialize(const SimulationConfig& config) override;
    void step() override;
    void step(Real dt) override;
    void reset() override;
    void pause() override;
    void resume() override;
    bool is_paused() const override;

    SimulationState get_state() const override;
    void set_state(const SimulationState& state) override;

    SimulationSnapshot serialize() const override;
    bool deserialize(const SimulationSnapshot& snap) override;

    void set_config(const SimulationConfig& config) override;
    SimulationConfig get_config() const override;

    Real compute_energy() const override;
    bool validate() const override;
    std::vector<std::string> get_warnings() const override;

    void add_body(const BodyDef& def);
    void remove_body(const std::string& id);
    bool add_constraint(const ConstraintDef& def);
    void remove_constraint(const std::string& id);
    void clear();

    FrameOutput get_frame_output() const;
    std::vector<BodyState> get_body_states() const;
    std::vector<ContactInfo> get_contacts() const;
    std::vector<JointReaction> get_joint_reactions() const;
    bool is_initialized() const { return initialized; }
    bool has_diverged() const { return diverged; }

    void apply_force(const std::string& body_id, const Vec3& force);
    void apply_torque(const std::string& body_id, const Vec3& torque);
    void set_body_velocity(const std::string& body_id, const Vec3& vel);
    void set_body_angular_velocity(const std::string& body_id, const Vec3& ang_vel);

    bool has_body(const std::string& id) const;
    RigidBody* get_body(const std::string& id);
    const RigidBody* get_body(const std::string& id) const;

private:
    void setup_integrator();
    void setup_shape_for_body(RigidBody* body, const BodyDef& def);
    void add_body_internal(const BodyDef& def, bool record_initial);
    bool add_constraint_internal(const ConstraintDef& def, bool record_initial);
    void clear_runtime_world();
    void step_substeps(Real dt);
    void detect_and_resolve_collisions();
    void solve_constraints(Real dt);
    void apply_gravity();
    void update_sleeping(Real dt);
    void validate_bodies();

    World world;
    SimulationConfig config;
    SimulationState state;
    std::vector<std::string> warnings;
    std::unique_ptr<Integrator> integrator;
    std::unique_ptr<UniformGravityField> gravity_field;
    std::unordered_map<std::string, std::unique_ptr<geometry::Shape>> shapes;
    std::unordered_map<std::string, BodyDef> body_defs;
    std::unordered_map<std::string, ConstraintDef> constraint_defs;
    std::unordered_map<std::string, std::vector<Constraint*>> constraint_rows;
    std::unordered_map<std::string, uint64_t> constraint_ids;
    std::vector<std::string> constraint_order;
    std::unordered_map<std::string, Vec3> pending_forces;
    std::unordered_map<std::string, Vec3> pending_torques;
    uint64_t next_joint_id = 1;
    std::vector<ContactInfo> last_contacts;
    std::vector<BodyDef> initial_bodies;
    std::vector<ConstraintDef> initial_constraints;
    bool initialized = false;
    bool diverged = false;
};

} // namespace realis
