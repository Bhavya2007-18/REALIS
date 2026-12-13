#pragma once
#include "../math/real.hpp"
#include "constraint.hpp"
#include <vector>

namespace realis {

class ConstraintSolver {
public:
    int iterations;
    Real baumgarte_beta;
    Real warm_start_factor;

    explicit ConstraintSolver(int iters = 20, Real beta = 0.2, Real warm_start = 0.85)
        : iterations(iters), baumgarte_beta(beta), warm_start_factor(warm_start) {}

    void solve(std::vector<Constraint*>& constraints, Real dt);
};

} // namespace realis
