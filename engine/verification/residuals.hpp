#pragma once

#include "../math/real.hpp"
#include "../math/vec3.hpp"
#include <algorithm>
#include <cmath>

namespace realis {
namespace verification {

/**
 * Scale-normalized linear force equilibrium residual (ASME V&V 10-2019):
 *   R_F = || sum_F_ext - m * a || / max(F_ref, F_scale)
 */
inline Real compute_force_residual(const Vec3& sum_F_ext,
                                   const Vec3& ma,
                                   Real F_ref,
                                   Real F_scale = 1e-6) {
    Real denom = std::max(std::abs(F_ref), std::max(F_scale, 1e-15));
    return (sum_F_ext - ma).magnitude() / denom;
}

/**
 * Scale-normalized angular moment equilibrium residual (ASME V&V 10-2019):
 *   R_M = || sum_M_ext - (I * alpha + omega x (I * omega)) || / max(M_ref, M_scale)
 */
inline Real compute_moment_residual(const Vec3& sum_M_ext,
                                    const Vec3& I_alpha_plus_w_x_Iw,
                                    Real M_ref,
                                    Real M_scale = 1e-6) {
    Real denom = std::max(std::abs(M_ref), std::max(M_scale, 1e-15));
    return (sum_M_ext - I_alpha_plus_w_x_Iw).magnitude() / denom;
}

struct EquilibriumResiduals {
    Real force_residual = 0.0;
    Real moment_residual = 0.0;
    Real force_reference_N = 0.0;
    Real moment_reference_Nm = 0.0;

    bool within(Real tol_F, Real tol_M) const {
        return std::isfinite(force_residual) &&
               std::isfinite(moment_residual) &&
               force_residual <= tol_F &&
               moment_residual <= tol_M;
    }
};

} // namespace verification
} // namespace realis
