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

bool verify_resting_block(Integrator *integrator, float dt) {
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

  // 1m cube (half-extents 0.5m) rests with center at y = 0.5m.
  geometry::Box box(Vec3(0.5f, 0.5f, 0.5f));
  RigidBody block;
  block.mass = 1.0f;
  block.inv_mass = 1.0f;
  block.position = Vec3(0, 5.0f, 0);
  block.velocity = Vec3(0, 0, 0);
  block.shape = &box;
  block.inertia_tensor = box.compute_inertia_tensor(block.mass);
  block.inv_inertia_tensor = block.inertia_tensor.inverse();
  block.restitution = 0.0f;
  block.friction = 0.5f;

  world.add_body(&ground_body);
  world.add_body(&block);

  UniformGravityField gravity(9.81f);
  world.add_force_field(&gravity);
  world.set_integrator(integrator);

  float initial_energy = world.compute_energy();
  float max_energy = initial_energy;
  bool energy_exploded = false;

  for (int i = 0; i < 600; ++i) {
    world.step();
    float current_energy = world.compute_energy();
    if (current_energy > initial_energy + 0.5f) {
      energy_exploded = true;
    }
    max_energy = std::max(max_energy, current_energy);
  }

  std::cout << "Resting Block: final_y=" << block.position.y
            << " (expected 0.5), final_vy=" << block.velocity.y
            << ", energy_exploded=" << (energy_exploded ? "Yes" : "No") << "\n";

  return !energy_exploded &&
         std::abs(block.position.y - 0.5f) < 0.05f &&
         std::abs(block.velocity.y) < 0.1f;
}

int main() {
  SemiImplicitEuler semi_euler;
  if (!verify_resting_block(&semi_euler, 0.01f)) {
    std::cerr << "FAIL: verify_resting_block\n";
    return 1;
  }
  std::cout << "PASS: verify_resting_block\n";
  return 0;
}
