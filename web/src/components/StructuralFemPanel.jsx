import React, { useEffect, useRef, useState } from 'react';
import { Play, Square, Layers, Eye, AlertTriangle, CheckCircle2 } from 'lucide-react';
import useStore from '../store/useStore';
import { MATERIAL_LIBRARY } from '../scene/materials.js';
import { paToMPa, evaluateStaticYieldMargin } from '../scene/stressColorMap.js';

const API_BASE = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8000';

/**
 * Interactive Structural FEM Panel (Gmsh C3D10 + CalculiX ccx via Async JobQueue).
 * Mounted in AnalyzeWorkspace and VerifyWorkspace. Stores results in Zustand so
 * Viewport3D immediately renders <StressOverlay /> and <ColorbarLegend />.
 */
export default function StructuralFemPanel() {
  const shapes3D = useStore((s) => s.shapes3D);
  const constraints = useStore((s) => s.constraints);
  const materials = useStore((s) => s.materials);
  const dependencyHashes = useStore((s) => s.dependencyHashes);
  const recomputeVersioning = useStore((s) => s.recomputeVersioning);
  const recordDomainProvenance = useStore((s) => s.recordDomainProvenance);
  const femSettings = useStore((s) => s.femSettings);
  const setFemSettings = useStore((s) => s.setFemSettings);
  const femResult = useStore((s) => s.femResult);
  const femConvergence = useStore((s) => s.femConvergence);
  const setFemResult = useStore((s) => s.setFemResult);
  const setActiveWorkspace = useStore((s) => s.setActiveWorkspace);
  const setIs3DView = useStore((s) => s.setIs3DView);

  const [jobStatus, setJobStatus] = useState(null); // { job_id, state, progress, logs, error }
  const [submitting, setSubmitting] = useState(false);
  const pollRef = useRef(null);

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const stopPolling = () => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  };

  const extractAssemblyParams = () => {
    const crank = shapes3D.find((s) => s.id === 'crank');
    const rod = shapes3D.find((s) => s.id === 'conrod');
    const motor = constraints.find((c) => c.id === 'j_crank_ground' || c.motorEnabled);
    const matKey = rod?.material_id || 'steel';
    const mat = materials?.[matKey] || MATERIAL_LIBRARY[matKey] || MATERIAL_LIBRARY.steel;

    return {
      crank_radius_m: Number(crank?.params?.width ?? 0.05),
      rod_length_m: Number(rod?.params?.width ?? 0.15),
      rod_width_m: Number(rod?.params?.height ?? 0.022),
      rod_thickness_m: Number(rod?.params?.depth ?? 0.012),
      crank_speed_rad_s: Number(motor?.targetAngularVelocityRadS ?? motor?.target_angular_velocity_rad_s ?? 10.0),
      max_torque_Nm: Number(motor?.maxTorqueNm ?? motor?.max_torque_Nm ?? 50.0),
      load_transfer_mode: femSettings.loadTransferMode,
      characteristic_length_m: Math.max(0.002, Number(femSettings.characteristicLengthMm ?? 6.0) / 1000.0),
      run_convergence: Boolean(femSettings.runConvergence),
      material: {
        density: Number(mat.density ?? 7850),
        youngs_modulus_pa: Number(mat.youngs_modulus_pa ?? 205e9),
        poissons_ratio: Number(mat.poissons_ratio ?? 0.29),
        yield_strength_pa: Number(mat.yield_strength_pa ?? 310e6),
      },
    };
  };

  const handleRunFem = async () => {
    stopPolling();
    setSubmitting(true);
    setJobStatus({ state: 'queued', progress: 0, logs: ['Submitting async FEM job...'], error: null });

    try {
      const hashes = dependencyHashes || recomputeVersioning().dependencyHashes || {};
      const body = { ...extractAssemblyParams(), dependency_hashes: hashes };

      const res = await fetch(`${API_BASE}/api/fem/connecting_rod`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      const job = await res.json();
      setJobStatus(job);

      if (job.state === 'unavailable' || job.state === 'failed') {
        setSubmitting(false);
        return;
      }

      const fetchCompletedResult = async (jobId) => {
        const rRes = await fetch(`${API_BASE}/api/jobs/${jobId}/result`);
        if (!rRes.ok) throw new Error(`Result fetch failed (HTTP ${rRes.status})`);
        const resultBundle = await rRes.json();
        const fem = resultBundle?.payload?.fem || null;
        const conv = resultBundle?.payload?.convergence || null;
        if (fem) {
          setFemResult(fem, conv);
          recordDomainProvenance('mesh', { dependency_hashes: hashes, engine_used: 'gmsh_c3d10' });
          recordDomainProvenance('fem', { dependency_hashes: hashes, engine_used: resultBundle.solver_name || 'calculix_ccx' });
        }
      };

      if (job.state === 'completed') {
        await fetchCompletedResult(job.job_id);
        setSubmitting(false);
        return;
      }

      pollRef.current = setInterval(async () => {
        try {
          const sRes = await fetch(`${API_BASE}/api/jobs/${job.job_id}`);
          if (!sRes.ok) return;
          const st = await sRes.json();
          setJobStatus(st);
          if (st.state === 'completed') {
            stopPolling();
            await fetchCompletedResult(job.job_id);
            setSubmitting(false);
          } else if (st.state === 'failed' || st.state === 'cancelled' || st.state === 'unavailable') {
            stopPolling();
            setSubmitting(false);
          }
        } catch (pollErr) {
          stopPolling();
          setJobStatus((prev) => ({
            ...(prev || { progress: 0, logs: [] }),
            state: 'failed',
            error: pollErr?.message || 'Failed to poll or fetch FEM job result',
          }));
          setSubmitting(false);
        }
      }, 600);
    } catch (err) {
      setJobStatus({ state: 'failed', progress: 0, logs: [], error: err.message });
      setSubmitting(false);
    }
  };

  const handleCancel = async () => {
    if (!jobStatus?.job_id) return;
    stopPolling();
    try {
      await fetch(`${API_BASE}/api/jobs/${jobStatus.job_id}/cancel`, { method: 'POST' });
    } catch {
      // ignore cancel network error
    }
    setJobStatus((prev) => (prev ? { ...prev, state: 'cancelled' } : prev));
    setSubmitting(false);
  };

  const margin = femResult?.valid
    ? evaluateStaticYieldMargin(femResult.p99_von_mises_pa, femResult.yield_strength_pa, femSettings.targetSafetyRatio)
    : null;

  return (
    <section className="space-y-3 p-4 rounded-xl bg-slate-900/90 border border-slate-700/80 text-xs text-slate-200">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 font-semibold text-sky-300">
          <Layers className="w-4 h-4" />
          <span>Structural FEM (Gmsh C3D10 + CalculiX)</span>
        </div>
        {femResult?.valid && (
          <button
            type="button"
            onClick={() => {
              setFemSettings({ showStressOverlay: true });
              setIs3DView(true);
              setActiveWorkspace('design');
            }}
            className="flex items-center gap-1 px-2 py-0.5 rounded bg-sky-900/70 hover:bg-sky-800 border border-sky-500/50 text-sky-200 text-[10px] font-mono"
          >
            <Eye className="w-3 h-3" />
            <span>View 3D Stress</span>
          </button>
        )}
      </div>

      <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
        <label className="col-span-2 flex flex-col gap-1">
          <span className="text-slate-400">Load-Transfer Mode</span>
          <select
            value={femSettings.loadTransferMode}
            onChange={(e) => setFemSettings({ loadTransferMode: e.target.value })}
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100"
          >
            <option value="pinned_bore_quasistatic">Pinned-Bore Quasi-Static (Default)</option>
            <option value="self_equilibrated_inertia_relief">Self-Equilibrated Inertia-Relief (3-2-1)</option>
          </select>
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-slate-400">Mesh h (mm)</span>
          <input
            type="number" min={2} max={15} step={1}
            value={femSettings.characteristicLengthMm}
            onChange={(e) => setFemSettings({ characteristicLengthMm: Number(e.target.value) })}
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100"
          />
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-slate-400">Target Yield Ratio</span>
          <input
            type="number" min={1.0} max={10.0} step={0.25}
            value={femSettings.targetSafetyRatio}
            onChange={(e) => setFemSettings({ targetSafetyRatio: Number(e.target.value) })}
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100"
          />
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-slate-400">Deform Scale (×)</span>
          <input
            type="number" min={0} max={500} step={5}
            value={femSettings.deformationScale}
            onChange={(e) => setFemSettings({ deformationScale: Number(e.target.value) })}
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100"
          />
        </label>

        <label className="flex items-center gap-2 self-end pb-1 cursor-pointer">
          <input
            type="checkbox"
            checked={Boolean(femSettings.runConvergence)}
            onChange={(e) => setFemSettings({ runConvergence: e.target.checked })}
          />
          <span className="text-slate-300">3-Mesh GCI</span>
        </label>
      </div>

      <div className="flex gap-2">
        <button
          type="button"
          disabled={submitting}
          onClick={handleRunFem}
          className="flex-1 flex items-center justify-center gap-1.5 px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white font-medium"
        >
          <Play className="w-3.5 h-3.5" />
          <span>{submitting ? 'Running Async FEM…' : 'Run Structural FEM'}</span>
        </button>
        {submitting && (
          <button
            type="button"
            onClick={handleCancel}
            className="px-2.5 py-1.5 rounded bg-rose-900/80 hover:bg-rose-800 border border-rose-600/60 text-rose-100"
            title="Cancel running FEM job"
          >
            <Square className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {jobStatus && (
        <div className="p-2 rounded bg-slate-950/90 border border-slate-800 font-mono text-[10px] space-y-1">
          <div className="flex justify-between">
            <span className="text-slate-400">Job: {jobStatus.job_id || 'pending'}</span>
            <span className={
              jobStatus.state === 'completed' ? 'text-emerald-400'
              : jobStatus.state === 'running' || jobStatus.state === 'queued' ? 'text-sky-400'
              : 'text-amber-400'
            }>
              {jobStatus.state}{jobStatus.cache_hit ? ' (cached)' : ''} — {Math.round((jobStatus.progress || 0) * 100)}%
            </span>
          </div>
          {jobStatus.error && (
            <div className="text-amber-300 flex items-start gap-1">
              <AlertTriangle className="w-3 h-3 shrink-0 mt-0.5" />
              <span>{jobStatus.error}</span>
            </div>
          )}
          {jobStatus.logs?.length > 0 && (
            <div className="text-slate-400 truncate" title={jobStatus.logs.join('\n')}>
              {jobStatus.logs[jobStatus.logs.length - 1]}
            </div>
          )}
        </div>
      )}

      {femResult?.valid && (
        <div className="p-2.5 rounded bg-slate-950/80 border border-slate-700/80 font-mono text-[11px] space-y-1">
          <div className="flex items-center gap-1.5 text-emerald-300 font-semibold">
            <CheckCircle2 className="w-3.5 h-3.5" />
            <span>FEM Complete ({femResult.solver_version})</span>
          </div>
          <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 text-slate-300">
            <span>Max Disp:</span>
            <span>{(femResult.max_displacement_m * 1000).toFixed(4)} mm</span>
            <span>Strain Energy:</span>
            <span>{femResult.strain_energy_J.toFixed(4)} J</span>
            <span>p99 von Mises:</span>
            <span>{paToMPa(femResult.p99_von_mises_pa).toFixed(2)} MPa</span>
            <span>Peak Node:</span>
            <span>{paToMPa(femResult.max_von_mises_pa).toFixed(2)} MPa</span>
            <span>Eq. Residuals:</span>
            <span>R_F={femResult.reaction_residual_F.toExponential(1)}</span>
          </div>
          {margin && (
            <div className={margin.meetsUserTarget ? 'text-emerald-300 pt-1' : 'text-rose-300 pt-1'}>
              {margin.label}
            </div>
          )}
          {femConvergence?.metrics?.length > 0 && (
            <div className="pt-1 border-t border-slate-800 text-[10px] text-slate-400 space-y-0.5">
              <div className="text-sky-300">3-Mesh GCI Convergence:</div>
              {femConvergence.metrics.map((m) => (
                <div key={m.name} className="flex justify-between">
                  <span>{m.name}</span>
                  <span>GCI={m.gci_fine_percent != null ? `${m.gci_fine_percent.toFixed(2)}%` : 'n/a'}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
