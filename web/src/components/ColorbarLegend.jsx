import React from 'react';
import { paToMPa, evaluateStaticYieldMargin } from '../scene/stressColorMap.js';

export default function ColorbarLegend({
  femResult,
  userTargetSafetyRatio = 2.0,
  isStale = false,
}) {
  if (!femResult?.valid) return null;

  const p99MPa = paToMPa(femResult.p99_von_mises_pa);
  const maxMPa = paToMPa(femResult.max_von_mises_pa);
  const margin = evaluateStaticYieldMargin(
    femResult.p99_von_mises_pa,
    femResult.yield_strength_pa,
    userTargetSafetyRatio
  );

  return (
    <div className="p-2.5 rounded-lg bg-slate-950/90 border border-slate-700/80 text-slate-200 text-[11px] font-mono w-64 space-y-1.5">
      <div className="flex items-center justify-between">
        <span className="font-semibold text-slate-100">Von Mises Stress (MPa)</span>
        {isStale && <span className="text-amber-400 font-semibold">STALE</span>}
      </div>
      <div
        className="h-2.5 w-full rounded"
        style={{
          background:
            'linear-gradient(90deg, rgb(48,18,59) 0%, rgb(40,117,229) 25%, rgb(46,204,113) 50%, rgb(250,186,37) 75%, rgb(198,40,40) 100%)',
        }}
      />
      <div className="flex justify-between text-slate-400">
        <span>0.0</span>
        <span>{(p99MPa * 0.5).toFixed(1)}</span>
        <span>p99: {p99MPa.toFixed(1)}</span>
      </div>
      <div className="text-[10px] text-slate-400">
        Peak node (possible singularity): {maxMPa.toFixed(1)} MPa
      </div>
      <div className={margin.meetsUserTarget ? 'text-emerald-300' : 'text-rose-300'}>
        {margin.label}
      </div>
      <div className="text-[10px] text-slate-400 leading-tight">{margin.scopeNotice}</div>
    </div>
  );
}
