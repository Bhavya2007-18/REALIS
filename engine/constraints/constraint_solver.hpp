#pragma once
#include "constraint.hpp"
#include <vector>

namespace realis {

class ConstraintSolver {
public:
    int iterations;
    float baumgarte_beta;

    ConstraintSolver(int iters = 20, float beta = 0.2f)
        : iterations(iters), baumgarte_beta(beta) {}

    void solve(std::vector<Constraint*>& constraints, float dt);
};

} // namespace realis
