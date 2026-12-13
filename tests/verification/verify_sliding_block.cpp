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

using namespace realis;

bool verify_sliding_block(Integrator *integrator, float dt) {
  World world(dt);

  geometry::Plane ground(Vec3(0, 1, 0), 0.0f);
  RigidBody ground_body;
  ground_body.mass = 0.0f;
  ground_body.inv_mass = 0.0f;
  ground_body.inv_inertia_tensor = Mat3::zero();
  ground_body.position = Vec3(0, 0, 0);
  ground_body.shape = &ground;
  ground_body.restitution = 0.0f;
  ground_body.friction = 0.3f;

  geometry::Box box(Vec3(0.5f, 0.5f, 0.5f));
  RigidBody block;
  block.mass = 2.0f;
  block.inv_mass = 0.5f;
  block.position = Vec3(0, 0.501f, 0);
  block.velocity = Vec3(5.0f, 0, 0);
  block.shape = &box;
  block.inertia_tensor = box.compute_inertia_tensor(block.mass);
  block.inv_inertia_tensor = block.inertia_tensor.inverse();
  block.restitution = 0.0f;
  block.friction = 0.3f;

  world.add_body(&ground_body);
  world.add_body(&block);

  UniformGravityField gravity(9.81f);
  world.add_force_field(&gravity);
  world.set_integrator(integrator);

  float initial_energy = world.compute_energy();
  bool energy_exploded = false;
  bool stopped = false;
  float actual_stop_time = 0.0f;

  for (int i = 0; i < 300; ++i) {
    world.step();
    float current_energy = world.compute_energy();
    if (current_energy > initial_energy + 0.5f) {
      energy_exploded = true;
    }
    if (!stopped && block.velocity.x <= 1e-3f) {
      stopped = true;
      actual_stop_time = world.get_time();
    }
  }

  float expected_stop_time = 5.0f / (0.3f * 9.81f);
  std::cout << "Sliding Block: stop_t=" << actual_stop_time
            << "s (expected ~" << expected_stop_time
            << "s), final_vx=" << block.velocity.x << "\n";

  return !energy_exploded && stopped &&
         std::abs(actual_stop_time - expected_stop_time) < 0.35f &&
         std::abs(block.velocity.x) < 0.05f;
}

int main() {
  SemiImplicitEuler semi_euler;
  if (!verify_sliding_block(&semi_euler, 0.01f)) {
    std::cerr << "FAIL: verify_sliding_block\n";
    return 1;
  }
  std::cout << "PASS: verify_sliding_block\n";
  return 0;
}
