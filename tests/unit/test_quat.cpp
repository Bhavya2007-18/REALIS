#include "../../engine/math/quat.hpp"
#include <cassert>
#include <cmath>
#include <iostream>

using namespace realis;

void test_quat_identity_and_rotation() {
    Quat q;
    Vec3 v(1.0f, 0.0f, 0.0f);
    Vec3 r = q.rotate(v);
    assert(std::abs(r.x - 1.0f) < 1e-5f && std::abs(r.y) < 1e-5f && std::abs(r.z) < 1e-5f);

    // 90 deg rotation about Z sends +X to +Y
    Quat qz = Quat::from_axis_angle(Vec3(0.0f, 0.0f, 1.0f), 1.5707963f);
    Vec3 rz = qz.rotate(v);
    assert(std::abs(rz.x) < 1e-4f);
    assert(std::abs(rz.y - 1.0f) < 1e-4f);
    assert(std::abs(rz.z) < 1e-4f);

    std::cout << "PASS: Quat identity & 90-deg Z rotation\n";
}

int main() {
    test_quat_identity_and_rotation();
    return 0;
}
