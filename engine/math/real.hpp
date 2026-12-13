#pragma once

#include <cstdint>

namespace realis {

using Real = double;

constexpr Real REALIS_PI = 3.14159265358979323846;
constexpr Real REALIS_TWO_PI = 6.28318530717958647692;
constexpr Real REALIS_EPS = 1e-12;
constexpr uint32_t REALIS_PRECISION_BITS = static_cast<uint32_t>(sizeof(Real) * 8u);

} // namespace realis
