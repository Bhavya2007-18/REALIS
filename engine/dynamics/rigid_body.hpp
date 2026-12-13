#pragma once
#include "../math/mat3.hpp"
#include "../math/quat.hpp"
#include "../math/real.hpp"
#include "../math/vec3.hpp"
#include <string>

namespace realis {
namespace geometry {
class Shape;
}
} // namespace realis

namespace realis {

class RigidBody {
public:
    std::string id;
    bool sleeping = false;
    Real sleep_timer = 0.0;

    Real restitution = 1.0;
    Real friction = 0.5;

    Vec3 position;
    Vec3 velocity;
    Vec3 force;
    Real mass;
    Real inv_mass;

    Quat orientation;
    Vec3 angular_velocity;
    Vec3 torque;

    geometry::Shape* shape;
    Mat3 inertia_tensor;
    Mat3 inv_inertia_tensor;

    RigidBody();

    void apply_force(const Vec3& f);
    void apply_torque(const Vec3& t);
    void clear_forces();
};

} // namespace realis
