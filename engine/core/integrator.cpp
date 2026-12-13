#include "integrator.hpp"
#include <cstddef>
#include <vector>

namespace realis {

void ForwardEuler::step(System& sys, Real dt) {
    std::vector<Real> y_n = sys.get_state();
    std::vector<Real> k1 = sys.compute_derivatives(y_n, 0.0);

    std::vector<Real> y_np1(y_n.size());
    for (size_t i = 0; i < y_n.size(); ++i) {
        y_np1[i] = y_n[i] + dt * k1[i];
    }
    sys.set_state(y_np1);
}

void SemiImplicitEuler::step(System& sys, Real dt) {
    std::vector<Real> y_n = sys.get_state();
    std::vector<Real> k1 = sys.compute_derivatives(y_n, 0.0);

    std::vector<Real> y_np1 = y_n;

    for (size_t i = 0; i + 12 < y_n.size(); i += 13) {
        // Linear velocity then position (symplectic)
        y_np1[i + 3] = y_n[i + 3] + dt * k1[i + 3];
        y_np1[i + 4] = y_n[i + 4] + dt * k1[i + 4];
        y_np1[i + 5] = y_n[i + 5] + dt * k1[i + 5];

        y_np1[i + 0] = y_n[i + 0] + dt * y_np1[i + 3];
        y_np1[i + 1] = y_n[i + 1] + dt * y_np1[i + 4];
        y_np1[i + 2] = y_n[i + 2] + dt * y_np1[i + 5];

        // Angular velocity (body frame) then quaternion using updated omega (symplectic)
        y_np1[i + 10] = y_n[i + 10] + dt * k1[i + 10];
        y_np1[i + 11] = y_n[i + 11] + dt * k1[i + 11];
        y_np1[i + 12] = y_n[i + 12] + dt * k1[i + 12];

        Quat q_n(y_n[i + 6], y_n[i + 7], y_n[i + 8], y_n[i + 9]);
        Quat w_pure(0.0, y_np1[i + 10], y_np1[i + 11], y_np1[i + 12]);
        Quat q_dot = q_n * w_pure;

        y_np1[i + 6] = y_n[i + 6] + 0.5 * dt * q_dot.w;
        y_np1[i + 7] = y_n[i + 7] + 0.5 * dt * q_dot.x;
        y_np1[i + 8] = y_n[i + 8] + 0.5 * dt * q_dot.y;
        y_np1[i + 9] = y_n[i + 9] + 0.5 * dt * q_dot.z;
    }

    sys.set_state(y_np1);
}

void RK4Integrator::step(System& sys, Real dt) {
    std::vector<Real> y_n = sys.get_state();
    size_t N = y_n.size();

    std::vector<Real> f1 = sys.compute_derivatives(y_n, 0.0);
    std::vector<Real> k1(N);
    std::vector<Real> y_tmp(N);
    for (size_t i = 0; i < N; ++i) {
        k1[i] = dt * f1[i];
        y_tmp[i] = y_n[i] + 0.5 * k1[i];
    }

    std::vector<Real> f2 = sys.compute_derivatives(y_tmp, 0.5 * dt);
    std::vector<Real> k2(N);
    for (size_t i = 0; i < N; ++i) {
        k2[i] = dt * f2[i];
        y_tmp[i] = y_n[i] + 0.5 * k2[i];
    }

    std::vector<Real> f3 = sys.compute_derivatives(y_tmp, 0.5 * dt);
    std::vector<Real> k3(N);
    for (size_t i = 0; i < N; ++i) {
        k3[i] = dt * f3[i];
        y_tmp[i] = y_n[i] + k3[i];
    }

    std::vector<Real> f4 = sys.compute_derivatives(y_tmp, dt);
    std::vector<Real> k4(N);
    std::vector<Real> y_np1(N);
    for (size_t i = 0; i < N; ++i) {
        k4[i] = dt * f4[i];
        y_np1[i] = y_n[i] + (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i]) / 6.0;
    }

    sys.set_state(y_np1);
}

} // namespace realis
