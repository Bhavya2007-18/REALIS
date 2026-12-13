#include "../../engine/collision/narrowphase.hpp"
#include "../../engine/collision/solver.hpp"
#include "../../engine/dynamics/rigid_body.hpp"
#include "../../engine/geometry/box.hpp"
#include "../../engine/geometry/sphere.hpp"
#include <cmath>
#include <iostream>
#include <vector>

using namespace realis;

int main() {
    // 1. Elastic head-on equal-mass sphere collision: velocities must swap.
    geometry::Sphere s1(0.5f), s2(0.5f);
    RigidBody a, b;
    a.mass = 1.0f; a.inv_mass = 1.0f; a.restitution = 1.0f; a.friction = 0.0f;
    b.mass = 1.0f; b.inv_mass = 1.0f; b.restitution = 1.0f; b.friction = 0.0f;
    a.position = Vec3(-0.45f, 0.0f, 0.0f); a.velocity = Vec3(2.0f, 0.0f, 0.0f); a.shape = &s1;
    b.position = Vec3(0.45f, 0.0f, 0.0f);  b.velocity = Vec3(0.0f, 0.0f, 0.0f); b.shape = &s2;

    Contact c = NarrowPhase::generate_contact(&a, &b);
    if (!c.colliding) {
        std::cerr << "FAIL: Overlapping spheres not detected\n";
        return 1;
    }
    std::vector<Contact> contacts = {c};
    ContactSolver solver;
    solver.solve_contacts(contacts);

    float p_final = a.mass * a.velocity.x + b.mass * b.velocity.x;
    if (std::abs(p_final - 2.0f) > 1e-3f || std::abs(a.velocity.x) > 0.05f || std::abs(b.velocity.x - 2.0f) > 0.05f) {
        std::cerr << "FAIL: Elastic collision momentum/velocity mismatch: va="
                  << a.velocity.x << ", vb=" << b.velocity.x << "\n";
        return 1;
    }

    // 2. Box-vs-Box overlapping test using real half_extents (> 0.5 m)
    geometry::Box bx1(Vec3(2.0f, 1.0f, 1.0f)), bx2(Vec3(2.0f, 1.0f, 1.0f));
    RigidBody ba, bb;
    ba.position = Vec3(0.0f, 0.0f, 0.0f); ba.shape = &bx1;
    bb.position = Vec3(3.5f, 0.0f, 0.0f); bb.shape = &bx2;
    Contact cb = NarrowPhase::generate_contact(&ba, &bb);
    if (!cb.colliding || std::abs(cb.penetration - 0.5f) > 1e-3f) {
        std::cerr << "FAIL: Box-Box collision detection failed (penetration=" << cb.penetration << ")\n";
        return 1;
    }

    std::cout << "PASS: Collision narrowphase & elastic momentum conservation\n";
    return 0;
}
