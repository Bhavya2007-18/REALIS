#include "../../engine/core/integrator.hpp"
#include "../../engine/core/world.hpp"
#include "../../engine/dynamics/rigid_body.hpp"
#include "../../engine/dynamics/uniform_gravity.hpp"
#include "../../engine/geometry/box.hpp"
#include "../../engine/geometry/plane.hpp"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <vector>

using namespace realis;

bool verify_stacking(Integrator *integrator, float dt) {
  World world(dt);

  geometry::Plane ground(Vec3(0, 1, 0), 0.0f);
  RigidBody ground_body;
  ground_body.mass = 0.0f;
  ground_body.inv_mass = 0.0f;
  ground_body.inv_inertia_tensor = Mat3::zero();
  ground_body.position = Vec3(0, 0, 0);
  ground_body.shape = &ground;
  ground_body.restitution = 0.0f;
  ground_body.friction = 0.5f;
  world.add_body(&ground_body);

  geometry::Box box(Vec3(0.5f, 0.5f, 0.5f));
  std::vector<RigidBody> blocks(3);
  for (int i = 0; i < 3; ++i) {
    blocks[i].mass = 1.0f;
    blocks[i].inv_mass = 1.0f;
    blocks[i].position = Vec3(0, 0.55f + i * 1.1f, 0);
    blocks[i].velocity = Vec3(0, 0, 0);
    blocks[i].shape = &box;
    blocks[i].inertia_tensor = box.compute_inertia_tensor(blocks[i].mass);
    blocks[i].inv_inertia_tensor = blocks[i].inertia_tensor.inverse();
    blocks[i].restitution = 0.0f;
    blocks[i].friction = 0.5f;
    world.add_body(&blocks[i]);
  }

  UniformGravityField gravity(9.81f);
  world.add_force_field(&gravity);
  world.set_integrator(integrator);

  float initial_energy = world.compute_energy();
  bool energy_exploded = false;

  for (int step = 0; step < 800; ++step) {
    world.step();
    if (world.compute_energy() > initial_energy + 2.0f) {
      energy_exploded = true;
    }
  }

  std::cout << "Stacking: Y1=" << blocks[0].position.y
            << " (0.5), Y2=" << blocks[1].position.y
            << " (1.5), Y3=" << blocks[2].position.y << " (2.5)\n";

  return !energy_exploded &&
         std::abs(blocks[0].position.y - 0.5f) < 0.15f &&
         std::abs(blocks[1].position.y - 1.5f) < 0.25f &&
         std::abs(blocks[2].position.y - 2.5f) < 0.35f;
}

int main() {
  SemiImplicitEuler semi_euler;
  if (!verify_stacking(&semi_euler, 0.01f)) {
    std::cerr << "FAIL: verify_stacking\n";
    return 1;
  }
  std::cout << "PASS: verify_stacking\n";
  return 0;
}
