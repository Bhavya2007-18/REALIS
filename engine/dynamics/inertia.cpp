#include "inertia.hpp"

namespace realis {

Mat3 Inertia::box(float mass, float width, float height, float depth) {
  float ixx = (1.0f / 12.0f) * mass * (height * height + depth * depth);
  float iyy = (1.0f / 12.0f) * mass * (width * width + depth * depth);
  float izz = (1.0f / 12.0f) * mass * (width * width + height * height);

  Mat3 m;
  m.data[0] = ixx;
  m.data[4] = iyy;
  m.data[8] = izz;
  return m;
}

Mat3 Inertia::sphere(float mass, float radius) {
  float i = (2.0f / 5.0f) * mass * radius * radius;
  Mat3 m;
  m.data[0] = i;
  m.data[4] = i;
  m.data[8] = i;
  return m;
}

Mat3 Inertia::cylinder(float mass, float radius, float height) {
  float i_axial = 0.5f * mass * radius * radius;
  float i_trans =
      (1.0f / 12.0f) * mass * (3.0f * radius * radius + height * height);

  Mat3 m;
  m.data[0] = i_trans;
  m.data[4] = i_axial;
  m.data[8] = i_trans;
  return m;
}

} // namespace realis
