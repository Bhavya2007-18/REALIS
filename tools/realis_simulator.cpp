#include "../engine/constraints/angular_constraint.hpp"
#include "../engine/constraints/distance_constraint.hpp"
#include "../engine/constraints/linear_constraint.hpp"
#include "../engine/constraints/point_constraint.hpp"
#include "../engine/core/integrator.hpp"
#include "../engine/core/world.hpp"
#include "../engine/dynamics/rigid_body.hpp"
#include "../engine/geometry/box.hpp"
#include "../engine/geometry/convex_hull.hpp"
#include "../engine/geometry/sphere.hpp"
#include "../engine/dynamics/uniform_gravity.hpp"
#include "../engine/dynamics/point_gravity.hpp"
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>


using namespace realis;

int main() {
  float dt = 0.01f;
  float duration = 2.0f;
  int sub_steps = 1;
  World world(dt);

  SemiImplicitEuler integrator;
  world.set_integrator(&integrator);

  std::vector<std::string> objectIds;
  std::string line;

  while (std::getline(std::cin, line)) {
    if (line.empty())
      continue;
    std::stringstream ss(line);
    std::string cmd;
    ss >> cmd;

    if (cmd == "SET_DT") {
      ss >> dt;
      world.set_dt(dt);
    } else if (cmd == "SET_DURATION") {
      ss >> duration;
    } else if (cmd == "SET_SUBSTEPS") {
      ss >> sub_steps;
      if (sub_steps < 1) sub_steps = 1;
    } else if (cmd == "SET_GRAVITY") {
      float gx, gy, gz;
      ss >> gx >> gy >> gz;
      world.add_force_field(new UniformGravityField(Vec3(gx, gy, gz)));
    } else if (cmd == "ADD_POINT_GRAVITY") {
      float cx, cy, cz, strength;
      ss >> cx >> cy >> cz >> strength;
      world.add_force_field(new PointGravityField(Vec3(cx, cy, cz), strength));
    } else if (cmd == "ADD_BOX") {
      std::string id;
      float px, py, pz, rx, ry, rz, hx, hy, hz, mass, rest, fric;
      int is_static;
      ss >> id >> px >> py >> pz >> rx >> ry >> rz >> hx >> hy >> hz >> mass >>
          rest >> fric >> is_static;

      auto *body = new RigidBody();
      body->position = Vec3(px, py, pz);
      body->orientation = Quat::from_euler(rx, ry, rz);
      body->mass = mass;
      body->inv_mass = is_static ? 0.0f : (mass > 0 ? 1.0f / mass : 0.0f);
      body->restitution = rest;
      body->friction = fric;
      body->shape = new geometry::Box(Vec3(hx, hy, hz));

      world.add_body(body);
      objectIds.push_back(id);
    } else if (cmd == "ADD_SPHERE") {
      std::string id;
      float px, py, pz, rx, ry, rz, radius, mass, rest, fric;
      int is_static;
      ss >> id >> px >> py >> pz >> rx >> ry >> rz >> radius >> mass >> rest >>
          fric >> is_static;

      auto *body = new RigidBody();
      body->position = Vec3(px, py, pz);
      body->orientation = Quat::from_euler(rx, ry, rz);
      body->mass = mass;
      body->inv_mass = is_static ? 0.0f : (mass > 0 ? 1.0f / mass : 0.0f);
      body->restitution = rest;
      body->friction = fric;
      body->shape = new geometry::Sphere(radius);

      world.add_body(body);
      objectIds.push_back(id);
    } else if (cmd == "ADD_HULL") {
      std::string id;
      float px, py, pz, rx, ry, rz, mass, rest, fric;
      int is_static, num_verts;
      ss >> id >> px >> py >> pz >> rx >> ry >> rz >> mass >> rest >> fric >>
          is_static >> num_verts;
      std::vector<Vec3> verts;
      for (int i = 0; i < num_verts; ++i) {
        float vx, vy, vz;
        ss >> vx >> vy >> vz;
        verts.push_back(Vec3(vx, vy, vz));
      }
      auto *body = new RigidBody();
      body->position = Vec3(px, py, pz);
      body->orientation = Quat::from_euler(rx, ry, rz);
      body->mass = mass;
      body->inv_mass = is_static ? 0.0f : (mass > 0 ? 1.0f / mass : 0.0f);
      body->restitution = rest;
      body->friction = fric;
      body->shape = new geometry::ConvexHull(verts);
      world.add_body(body);
      objectIds.push_back(id);
    } else if (cmd == "ADD_DISTANCE") {
      std::string idA, idB;
      float dist;
      ss >> idA >> idB >> dist;
      RigidBody *bodyA = nullptr, *bodyB = nullptr;
      for (size_t i = 0; i < objectIds.size(); ++i) {
        if (objectIds[i] == idA)
          bodyA = world.bodies[i];
        if (objectIds[i] == idB)
          bodyB = world.bodies[i];
      }
      if (bodyA && bodyB)
        world.add_constraint(new DistanceConstraint(bodyA, bodyB, dist));
    } else if (cmd == "ADD_POINT_JOINT") {
      std::string idA, idB;
      float pax, pay, paz, pbx, pby, pbz;
      ss >> idA >> idB >> pax >> pay >> paz >> pbx >> pby >> pbz;
      RigidBody *bodyA = nullptr, *bodyB = nullptr;
      for (size_t i = 0; i < objectIds.size(); ++i) {
        if (objectIds[i] == idA)
          bodyA = world.bodies[i];
        if (objectIds[i] == idB)
          bodyB = world.bodies[i];
      }
      if (bodyA && bodyB) {
        world.add_constraint(new PointConstraint(
            bodyA, bodyB, Vec3(pax, pay, paz), Vec3(pbx, pby, pbz), 0));
        world.add_constraint(new PointConstraint(
            bodyA, bodyB, Vec3(pax, pay, paz), Vec3(pbx, pby, pbz), 1));
        world.add_constraint(new PointConstraint(
            bodyA, bodyB, Vec3(pax, pay, paz), Vec3(pbx, pby, pbz), 2));
      }
    } else if (cmd == "ADD_ANGULAR_JOINT") {
      std::string idA, idB;
      float ax, ay, az;
      ss >> idA >> idB >> ax >> ay >> az;
      RigidBody *bodyA = nullptr, *bodyB = nullptr;
      for (size_t i = 0; i < objectIds.size(); ++i) {
        if (objectIds[i] == idA)
          bodyA = world.bodies[i];
        if (objectIds[i] == idB)
          bodyB = world.bodies[i];
      }
      if (bodyA && bodyB)
        world.add_constraint(
            new AngularConstraint(bodyA, bodyB, Vec3(ax, ay, az)));
    } else if (cmd == "ADD_MOTOR_JOINT") {
      std::string idA, idB;
      float ax, ay, az, vel, torque;
      ss >> idA >> idB >> ax >> ay >> az >> vel >> torque;
      RigidBody *bodyA = nullptr, *bodyB = nullptr;
      for (size_t i = 0; i < objectIds.size(); ++i) {
        if (objectIds[i] == idA)
          bodyA = world.bodies[i];
        if (objectIds[i] == idB)
          bodyB = world.bodies[i];
      }
      if (bodyA && bodyB) {
        AngularConstraint *ac =
            new AngularConstraint(bodyA, bodyB, Vec3(ax, ay, az));
        ac->motorEnabled = true;
        ac->targetVelocity = vel;
        ac->maxForce = torque;
        world.add_constraint(ac);
      }
    } else if (cmd == "ADD_LINEAR_MOTOR") {
      std::string idA, idB;
      float ax, ay, az, vel, force;
      ss >> idA >> idB >> ax >> ay >> az >> vel >> force;
      RigidBody *bodyA = nullptr, *bodyB = nullptr;
      for (size_t i = 0; i < objectIds.size(); ++i) {
        if (objectIds[i] == idA)
          bodyA = world.bodies[i];
        if (objectIds[i] == idB)
          bodyB = world.bodies[i];
      }
      if (bodyA && bodyB) {
        LinearConstraint *lc = new LinearConstraint(
            bodyA, bodyB, Vec3(0, 0, 0), Vec3(0, 0, 0), Vec3(ax, ay, az));
        lc->motorEnabled = true;
        lc->targetVelocity = vel;
        lc->maxForce = force;
        world.add_constraint(lc);
      }
    } else if (cmd == "ADD_SLIDER_LOCK") {
      std::string idA, idB;
      float ax, ay, az;
      ss >> idA >> idB >> ax >> ay >> az;
      RigidBody *bodyA = nullptr, *bodyB = nullptr;
      for (size_t i = 0; i < objectIds.size(); ++i) {
        if (objectIds[i] == idA)
          bodyA = world.bodies[i];
        if (objectIds[i] == idB)
          bodyB = world.bodies[i];
      }
      if (bodyA && bodyB) {
        Vec3 axis = Vec3(ax, ay, az).normalized();
        Vec3 t1 = (std::abs(axis.x) >= 0.57735f)
                      ? Vec3(axis.y, -axis.x, 0.0f).normalized()
                      : Vec3(0.0f, axis.z, -axis.y).normalized();
        Vec3 t2 = axis.cross(t1).normalized();
        world.add_constraint(new LinearConstraint(bodyA, bodyB, Vec3(0, 0, 0), Vec3(0, 0, 0), t1));
        world.add_constraint(new LinearConstraint(bodyA, bodyB, Vec3(0, 0, 0), Vec3(0, 0, 0), t2));
      }
    } else if (cmd == "SET_VELOCITY") {
      std::string id;
      float vx, vy, vz, wax, way, waz;
      ss >> id >> vx >> vy >> vz >> wax >> way >> waz;
      for (size_t i = 0; i < objectIds.size(); ++i) {
        if (objectIds[i] == id) {
          world.bodies[i]->velocity = Vec3(vx, vy, vz);
          world.bodies[i]->angular_velocity = Vec3(wax, way, waz);
          break;
        }
      }
    } else if (cmd == "RUN") {
      std::cout << "START_SIMULATION" << std::endl;
      int steps = static_cast<int>(duration / dt);
      float sub_dt = dt / static_cast<float>(sub_steps);
      world.set_dt(sub_dt);
      for (int i = 0; i <= steps; ++i) {
        float t = i * dt;
        std::cout << "FRAME " << t << std::endl;
        for (size_t j = 0; j < world.bodies.size(); ++j) {
          RigidBody *b = world.bodies[j];
          std::cout << "OBJ " << objectIds[j] << " " << b->position.x << " "
                    << b->position.y << " " << b->position.z << " "
                    << b->orientation.w << " " << b->orientation.x << " "
                    << b->orientation.y << " " << b->orientation.z << " "
                    << b->velocity.x << " " << b->velocity.y << " "
                    << b->velocity.z << " " << b->angular_velocity.x << " "
                    << b->angular_velocity.y << " " << b->angular_velocity.z
                    << std::endl;
        }
        if (i < steps) {
          for (int s = 0; s < sub_steps; s++) {
            world.step();
            
            
            
          }
          
          for (const auto &contact : world.last_contacts) {
            
            std::string idA = "?", idB = "?";
            for (size_t k = 0; k < world.bodies.size(); k++) {
              if (world.bodies[k] == contact.body_a)
                idA = objectIds[k];
              if (world.bodies[k] == contact.body_b)
                idB = objectIds[k];
            }
            std::cout << "CONTACT " << idA << " " << idB << " "
                      << contact.point.x << " " << contact.point.y << " "
                      << contact.point.z << std::endl;
          }
        }
      }
      std::cout << "END_SIMULATION" << std::endl;
      break;
    }
  }
  return 0;
}