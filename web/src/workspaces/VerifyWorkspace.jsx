import React, { useEffect, useState } from 'react';
import { ShieldCheck, FileDown, AlertTriangle, Cpu } from 'lucide-react';
import useStore from '../store/useStore';
import StaleBanner from '../components/StaleBanner';
import CrankSliderPreset from '../components/CrankSliderPreset';
import StructuralFemPanel from '../components/StructuralFemPanel';

const API_BASE = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8000';

export default function VerifyWorkspace({ mode = 'verify' }) {
  const projectRevision = useStore((s) => s.projectRevision ?? 0);
  const dependencyHashes = useStore((s) => s.dependencyHashes);
  const simulationState = useStore((s) => s.simulationState);
  const boundaryConditions = useStore((s) => s.boundaryConditions);
  const femResult = useStore((s) => s.femResult);
  const femConvergence = useStore((s) => s.femConvergence);
  const femSettings = useStore((s) => s.femSettings);
  const recomputeVersioning = useStore((s) => s.recomputeVersioning);

  const [capabilities, setCapabilities] = useState([]);
  const [reportMd, setReportMd] = useState('');
  const [exportErr, setExportErr] = useState(null);

  useEffect(() => {
    if (!dependencyHashes) {
      recomputeVersioning();
    }
  }, [dependencyHashes, recomputeVersioning]);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${API_BASE}/api/solvers/capabilities`, { signal: controller.signal })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.solvers) setCapabilities(d.solvers);
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);

  const handleExportReport = async () => {
    setExportErr(null);
    try {
      const hashes = dependencyHashes || recomputeVersioning().dependencyHashes;
      const res = await fetch(`${API_BASE}/api/vv/report/export`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          bundle: {
            project_name: 'REALIS v1 Mechanical Assembly',
            project_revision: projectRevision,
            dependency_hashes: hashes,
            solvers: {
              multibody: simulationState?.engineUsed || 'not_run',
              ...(femResult?.valid ? { fem: femResult.solver_version || 'calculix_ccx' } : {}),
            },
            load_transfer: { mode: femSettings?.loadTransferMode || boundaryConditions?.[0]?.mode || 'pinned_bore_quasistatic' },
            ...(femResult?.valid ? { fem_summary: femResult } : {}),
            ...(femConvergence ? { mesh_convergence: femConvergence } : {}),
            assumptions: [
              'SI units (m, kg, s, rad, N, N*m, J, Pa), right-handed Y-up.',
              'Quasi-static isotropic ductile yield ratio only; non-certified.',
            ],
          },
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setReportMd(data.markdown || '');
    } catch (err) {
      setExportErr(err.message);
    }
  };

  return (
    <div className="h-full overflow-y-auto bg-slate-950 text-slate-200 p-6 space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-sky-400" />
          <h1 className="text-lg font-semibold">
            {mode === 'limit' ? 'REALIS Validity Envelope & Limitations' : 'REALIS ASME V&V 10 Verification & Provenance'}
          </h1>
        </div>
        <button
          type="button"
          onClick={handleExportReport}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
        >
          <FileDown className="w-3.5 h-3.5" />
          <span>Export ASME V&V 10 Report</span>
        </button>
      </div>

      <StaleBanner />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <CrankSliderPreset />
        <StructuralFemPanel />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">

        <div className="p-4 rounded-lg bg-slate-900/90 border border-slate-800 space-y-2 text-xs">
          <div className="flex items-center gap-1.5 font-semibold text-slate-100">
            <Cpu className="w-4 h-4 text-emerald-400" />
            <span>Installed Solver Capabilities</span>
          </div>
          {capabilities.length === 0 ? (
            <p className="text-slate-400 font-mono">
              Backend offline or no external CAE solvers queried yet.
            </p>
          ) : (
            <ul className="space-y-1.5 font-mono">
              {capabilities.map((cap) => (
                <li key={cap.name} className="flex items-center justify-between border-b border-slate-800 pb-1">
                  <span>{cap.name} ({cap.domain})</span>
                  <span className={cap.available ? 'text-emerald-400' : 'text-amber-400'}>
                    {cap.available ? (cap.version || 'ready') : 'unavailable'}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="p-4 rounded-lg bg-slate-900/90 border border-amber-800/60 space-y-2 text-xs">
          <div className="flex items-center gap-1.5 font-semibold text-amber-300">
            <AlertTriangle className="w-4 h-4" />
            <span>Validation Envelope & Non-Certification Policy</span>
          </div>
          <p className="text-slate-300 leading-relaxed">
            Experimental validation in REALIS v1.0 is bound strictly to exact SHA-256 geometry,
            material, operating-condition, and solver hashes. Any modified user design outside a
            registered benchtop test-rig envelope is labeled <strong>unvalidated</strong>.
          </p>
          <p className="text-slate-400 leading-relaxed">
            Static Yield Safety Ratios (σ_yield / σ_p99) apply strictly to isotropic ductile
            quasi-static loading and do not evaluate fatigue, buckling, thermal shock, or
            manufacturing tolerances.
          </p>
        </div>
      </div>

      <div className="p-4 rounded-lg bg-slate-900/90 border border-slate-800 space-y-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Dependency-Graph SHA-256 Hashes (Rev {projectRevision})
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-1.5 font-mono text-[11px]">
          {Object.entries(dependencyHashes || {}).map(([key, val]) => (
            <div key={key} className="flex justify-between gap-2 bg-slate-950/80 px-2.5 py-1 rounded border border-slate-800/80">
              <span className="text-sky-300">{key}</span>
              <span className="text-slate-400 truncate" title={val}>{val}</span>
            </div>
          ))}
        </div>
      </div>

      {exportErr && (
        <div className="p-3 rounded bg-rose-950/80 border border-rose-700 text-rose-200 text-xs font-mono">
          Failed to export report: {exportErr}
        </div>
      )}

      {reportMd && (
        <div className="p-4 rounded-lg bg-slate-900 border border-slate-700 space-y-2">
          <h2 className="text-xs font-semibold text-emerald-300">Generated Reproducible Report (Markdown)</h2>
          <pre className="text-[11px] font-mono text-slate-300 whitespace-pre-wrap overflow-x-auto max-h-96">
            {reportMd}
          </pre>
        </div>
      )}
    </div>
  );
}
