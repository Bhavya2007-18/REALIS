// Off-Center Oriented Box-Box SAT & Angular Impulse Test (Stage 2 Task 5).
// Verifies oriented SAT contact detection, r x J spin induction, and exact linear
// and total angular momentum conservation.

#include "../../engine/collision/narrowphase.hpp"
#include "../../engine/collision/solver.hpp"
#include "../../engine/dynamics/rigid_body.hpp"
#include "../../engine/geometry/box.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>
#include <vector>

using namespace realis;

static Vec3 total_angular_momentum_about_origin(const RigidBody& a, const RigidBody& b) {
    auto body_L = [](const RigidBody& body) {
        Vec3 L_orb = body.position.cross(body.velocity * body.mass);
        Vec3 L_spin = body.orientation.rotate(body.inertia_tensor * body.angular_velocity);
        return L_orb + L_spin;
    };
    return body_L(a) + body_L(b);
}

int main() {
    geometry::Box boxA_shape(Vec3(0.5, 0.5, 0.5));
    geometry::Box boxB_shape(Vec3(0.5, 0.5, 0.5));

    RigidBody a;
    a.id = "striker";
    a.mass = 2.0;
    a.inv_mass = 0.5;
    a.restitution = 0.8;
    a.friction = 0.0;
    a.shape = &boxA_shape;
    a.inertia_tensor = boxA_shape.compute_inertia_tensor(a.mass);
    a.inv_inertia_tensor = a.inertia_tensor.inverse();
    a.position = Vec3(-0.95, 0.35, 0.0); // Off-center strike above box B's center
    a.velocity = Vec3(4.0, 0.0, 0.0);

    RigidBody b;
    b.id = "target";
    b.mass = 2.0;
    b.inv_mass = 0.5;
    b.restitution = 0.8;
    b.friction = 0.0;
    b.shape = &boxB_shape;
    b.inertia_tensor = boxB_shape.compute_inertia_tensor(b.mass);
    b.inv_inertia_tensor = b.inertia_tensor.inverse();
    b.position = Vec3(0.0, 0.0, 0.0);
    b.orientation = Quat::from_axis_angle(Vec3(0.0, 0.0, 1.0), 0.25); // Rotated OBB

    const Vec3 P0 = a.velocity * a.mass + b.velocity * b.mass;
    const Vec3 L0 = total_angular_momentum_about_origin(a, b);

    Contact c = NarrowPhase::generate_contact(&a, &b);
    if (!c.colliding || c.penetration <= 0.0) {
        std::cerr << "FAIL: oriented SAT did not detect colliding boxes\n";
        return 1;
    }

    std::vector<Contact> contacts = {c};
    ContactSolver solver;
    solver.solve_contacts(contacts);

    const Vec3 P1 = a.velocity * a.mass + b.velocity * b.mass;
    const Vec3 L1 = total_angular_momentum_about_origin(a, b);

    Real p_err = (P1 - P0).magnitude() / P0.magnitude();
    Real l_err = (L1 - L0).magnitude() / std::max(L0.magnitude(), 1e-6);

    bool spin_induced = std::abs(b.angular_velocity.z) > 0.1;

    if (!spin_induced || p_err > 1e-6 || l_err > 1e-6) {
        std::cerr << "FAIL: off-center SAT angular collision failed (wz_b="
                  << b.angular_velocity.z << ", p_err=" << p_err
                  << ", l_err=" << l_err << ")\n";
        return 1;
    }

    std::cout << "PASS: Oriented SAT & angular impulse (wz_b=" << b.angular_velocity.z
              << " rad/s, p_err=" << p_err << ", l_err=" << l_err << ")\n";
    return 0;
}
