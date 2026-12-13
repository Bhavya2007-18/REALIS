// Pure Scientific Stress Colormap & Static Yield Safety Ratio Formatter (Stage 4 Task 11).
// Pure module (no Three.js / React imports) so Node unit tests verify all edge cases.

const TURBO_STOPS = [
  [0.0,  [0.189, 0.071, 0.232]],
  [0.25, [0.158, 0.459, 0.898]],
  [0.5,  [0.180, 0.800, 0.443]],
  [0.75, [0.980, 0.729, 0.145]],
  [1.0,  [0.776, 0.157, 0.157]],
];

/** Convert Pascals to Megapascals safely. */
export function paToMPa(pa) {
  return Number.isFinite(pa) ? pa * 1e-6 : 0;
}

/**
 * Map a scalar value in [minVal, maxVal] to normalized RGB [0..1, 0..1, 0..1].
 * Safely handles NaN, Infinity, and degenerate minVal === maxVal ranges.
 */
export function mapStressToRGB(value, minVal, maxVal) {
  if (!Number.isFinite(value) || !Number.isFinite(minVal) || !Number.isFinite(maxVal)) {
    return [0.5, 0.5, 0.5];
  }
  const span = maxVal - minVal;
  const t = span > 1e-12
    ? Math.max(0, Math.min(1, (value - minVal) / span))
    : 0.0;

  for (let i = 0; i < TURBO_STOPS.length - 1; i++) {
    const [t0, c0] = TURBO_STOPS[i];
    const [t1, c1] = TURBO_STOPS[i + 1];
    if (t >= t0 && t <= t1) {
      const f = (t - t0) / (t1 - t0);
      return [
        c0[0] + (c1[0] - c0[0]) * f,
        c0[1] + (c1[1] - c0[1]) * f,
        c0[2] + (c1[2] - c0[2]) * f,
      ];
    }
  }
  return [...TURBO_STOPS[TURBO_STOPS.length - 1][1]];
}

/**
 * Evaluate Static Yield Safety Ratio against a USER-CONFIGURABLE target criterion.
 * Explicitly avoids hardcoded universal safety verdicts.
 */
export function evaluateStaticYieldMargin(vonMisesPa, yieldStrengthPa, userTargetRatio = 2.0) {
  if (!Number.isFinite(vonMisesPa) || !Number.isFinite(yieldStrengthPa) || yieldStrengthPa <= 0) {
    return {
      ratio: null,
      meetsUserTarget: false,
      label: 'Static Yield Safety Ratio unavailable (invalid stress or yield strength)',
      scopeNotice: 'Isotropic ductile quasi-static yield ratio only — not a universal structural certification.',
    };
  }
  const safeStress = Math.max(vonMisesPa, 1e-6);
  const ratio = yieldStrengthPa / safeStress;
  const target = Number.isFinite(userTargetRatio) && userTargetRatio > 0 ? userTargetRatio : 2.0;
  const meetsUserTarget = ratio >= target;

  return {
    ratio,
    target,
    meetsUserTarget,
    label: `Static Yield Safety Ratio: ${ratio.toFixed(2)} (user target ≥ ${target.toFixed(2)})`,
    scopeNotice: 'Isotropic ductile quasi-static yield ratio only — does not evaluate fatigue, buckling, or manufacturing defects.',
  };
}
