#include "inertia.hpp"

namespace realis {

Mat3 Inertia::box(Real mass, Real width, Real height, Real depth) {
    Real ixx = (1.0 / 12.0) * mass * (height * height + depth * depth);
    Real iyy = (1.0 / 12.0) * mass * (width * width + depth * depth);
    Real izz = (1.0 / 12.0) * mass * (width * width + height * height);

    Mat3 m;
    m.data[0] = ixx;
    m.data[4] = iyy;
    m.data[8] = izz;
    return m;
}

Mat3 Inertia::sphere(Real mass, Real radius) {
    Real i = (2.0 / 5.0) * mass * radius * radius;
    Mat3 m;
    m.data[0] = i;
    m.data[4] = i;
    m.data[8] = i;
    return m;
}

Mat3 Inertia::cylinder(Real mass, Real radius, Real height) {
    Real i_axial = 0.5 * mass * radius * radius;
    Real i_trans = (1.0 / 12.0) * mass * (3.0 * radius * radius + height * height);

    Mat3 m;
    m.data[0] = i_trans;
    m.data[4] = i_axial;
    m.data[8] = i_trans;
    return m;
}

} // namespace realis
