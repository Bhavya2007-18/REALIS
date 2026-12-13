import React from 'react';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import useStore from '../store/useStore';

/**
 * Selective Engineering Staleness Banner (Stage 3 Task 8).
 * Surfaces exact dependency-graph invalidation (`mesh`, `multibody`, `fem`) so
 * stale post-edit results are never presented as current engineering truth.
 */
export default function StaleBanner({ className = '' }) {
  const staleDomains = useStore((s) => s.staleDomains);
  const projectRevision = useStore((s) => s.projectRevision ?? 0);
  const lastProvenance = useStore((s) => s.lastProvenance);

  const hasAnyCachedResult = Object.keys(lastProvenance?.domains || {}).length > 0;
  if (!hasAnyCachedResult) return null;

  const { mesh, multibody, fem, reasons = [] } = staleDomains || {};
  const anyStale = Boolean(mesh || multibody || fem);

  if (!anyStale) {
    return (
      <div
        className={`flex items-center gap-2 px-3 py-1.5 rounded-md bg-emerald-950/80 border border-emerald-700/60 text-emerald-200 text-xs font-mono ${className}`}
      >
        <CheckCircle2 className="w-3.5 h-3.5 shrink-0 text-emerald-400" />
        <span>Rev {projectRevision} — Results in sync with current engineering hashes</span>
      </div>
    );
  }

  const staleList = [
    mesh ? 'Mesh' : null,
    multibody ? 'Dynamics' : null,
    fem ? 'FEM' : null,
  ].filter(Boolean);

  const validList = [
    !mesh ? 'Mesh' : null,
    !multibody ? 'Dynamics' : null,
    !fem ? 'FEM' : null,
  ].filter(Boolean);

  return (
    <div
      role="status"
      className={`flex flex-col gap-0.5 px-3 py-1.5 rounded-md bg-amber-950/90 border border-amber-500/70 text-amber-100 text-xs font-mono shadow-lg ${className}`}
    >
      <div className="flex items-center gap-2">
        <AlertTriangle className="w-3.5 h-3.5 shrink-0 text-amber-400" />
        <span className="font-semibold">
          Rev {projectRevision} — Stale: {staleList.join(', ')}
        </span>
        {validList.length > 0 && (
          <span className="text-amber-300/80">(Still valid: {validList.join(', ')})</span>
        )}
      </div>
      {reasons.length > 0 && (
        <div className="text-[11px] text-amber-200/80 pl-5 truncate" title={reasons.join(' | ')}>
          {reasons[0]}
        </div>
      )}
    </div>
  );
}
