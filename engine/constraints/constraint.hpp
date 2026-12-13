#pragma once
#include "../dynamics/rigid_body.hpp"
#include "../math/real.hpp"
#include "../math/vec3.hpp"

namespace realis {

class Constraint {
public:
    RigidBody* bodyA;
    RigidBody* bodyB;

    Vec3 linearA;
    Vec3 angularA;
    Vec3 linearB;
    Vec3 angularB;

    Real bias;
    Real effectiveMass;
    Real lambda;
    Real prev_lambda; // Warm-start cache from previous substep

    Real C_val;
    Real J_dot_v;

    Real minLambda;
    Real maxLambda;

    bool motorEnabled;
    bool isAngularMotor;
    bool allowWarmStart;
    Real targetVelocity;
    Real maxForce;   // Linear actuator force limit [N] (J_max = maxForce * dt)
    Real maxTorque;  // Rotational actuator torque limit [N*m] (L_max = maxTorque * dt)
    Real last_dt;    // Timestep used during last solve (for reaction = lambda / dt)

    Constraint(RigidBody* a, RigidBody* b)
        : bodyA(a), bodyB(b), bias(0.0), effectiveMass(0.0), lambda(0.0),
          prev_lambda(0.0), C_val(0.0), J_dot_v(0.0), minLambda(-1e20),
          maxLambda(1e20), motorEnabled(false), isAngularMotor(false),
          allowWarmStart(true), targetVelocity(0.0), maxForce(0.0),
          maxTorque(0.0), last_dt(0.0) {}

    virtual ~Constraint() = default;

    virtual void pre_step(Real dt) = 0;
    virtual void update_limits() {}

    void apply_constraint_force(Real lambda_val) {
        if (bodyA && bodyA->inv_mass > 0.0) {
            bodyA->apply_force(linearA * lambda_val);
            bodyA->apply_torque(angularA * lambda_val);
        }
        if (bodyB && bodyB->inv_mass > 0.0) {
            bodyB->apply_force(linearB * lambda_val);
            bodyB->apply_torque(angularB * lambda_val);
        }
    }
};

} // namespace realis
