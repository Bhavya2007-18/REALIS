import React, { useState } from 'react';
import { Cog, Play, RefreshCw } from 'lucide-react';
import useStore from '../store/useStore';
import { createCrankSliderAssembly } from '../scene/crankSliderAssembly.js';
import { MATERIAL_LIBRARY } from '../scene/materials.js';
import { useSimulation } from '../hooks/useSimulation.js';

export default function CrankSliderPreset() {
  const [crankRadiusMm, setCrankRadiusMm] = useState(50);
  const [rodLengthMm, setRodLengthMm] = useState(150);
  const [rodThicknessMm, setRodThicknessMm] = useState(12);
  const [crankSpeedRadS, setCrankSpeedRadS] = useState(10);
  const [maxTorqueNm, setMaxTorqueNm] = useState(50);
  const [materialId, setMaterialId] = useState('steel');

  const { runSimulation, isSimulating } = useSimulation();

  const applyAssembly = (runAfter = false) => {
    const assembly = createCrankSliderAssembly({
      crankRadiusM: crankRadiusMm / 1000,
      rodLengthM: rodLengthMm / 1000,
      rodThicknessM: rodThicknessMm / 1000,
      crankSpeedRadS,
      maxTorqueNm,
      materialId,
    });

    useStore.setState({
      objects: [],
      shapes3D: assembly.shapes3D,
      constraints: assembly.constraints,
      boundaryConditions: assembly.boundaryConditions,
      simulationSettings: {
        ...useStore.getState().simulationSettings,
        ...assembly.simulationSettings,
      },
      simulationPreset: 'crank_slider_v1',
      is3DView: true,
    });

    if (runAfter) {
      runSimulation({
        duration: 1.5,
        autoPlay: true,
        injectShapes: assembly.shapes3D,
        injectConstraints: assembly.constraints,
      });
    }
  };

  return (
    <div className="p-3 rounded-lg bg-slate-900/90 border border-slate-700/80 text-slate-200 text-xs space-y-2.5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 font-semibold text-sky-300">
          <Cog className="w-4 h-4" />
          <span>Crank–Slider v1 Mechanism</span>
        </div>
        <span className="text-[10px] font-mono text-slate-400">4-Body / 4-Joint</span>
      </div>

      <div className="grid grid-cols-2 gap-2 font-mono">
        <label className="flex flex-col gap-1">
          <span className="text-slate-400">Crank r (mm)</span>
          <input
            type="number" min={15} max={120} step={5} value={crankRadiusMm}
            onChange={(e) => setCrankRadiusMm(Number(e.target.value))}
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100"
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-slate-400">Rod L (mm)</span>
          <input
            type="number" min={60} max={400} step={5} value={rodLengthMm}
            onChange={(e) => setRodLengthMm(Number(e.target.value))}
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100"
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-slate-400">Rod Thick (mm)</span>
          <input
            type="number" min={4} max={40} step={1} value={rodThicknessMm}
            onChange={(e) => setRodThicknessMm(Number(e.target.value))}
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100"
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-slate-400">Material</span>
          <select
            value={materialId}
            onChange={(e) => setMaterialId(e.target.value)}
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100"
          >
            {['steel', 'structural_steel', 'stainless_steel', 'aluminum', 'titanium'].map((k) => (
              <option key={k} value={k}>{MATERIAL_LIBRARY[k]?.name || k}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-slate-400">Motor ω (rad/s)</span>
          <input
            type="number" min={1} max={100} step={1} value={crankSpeedRadS}
            onChange={(e) => setCrankSpeedRadS(Number(e.target.value))}
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100"
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-slate-400">Max Torque (N·m)</span>
          <input
            type="number" min={1} max={500} step={5} value={maxTorqueNm}
            onChange={(e) => setMaxTorqueNm(Number(e.target.value))}
            className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100"
          />
        </label>
      </div>

      <div className="flex gap-2 pt-1">
        <button
          type="button"
          onClick={() => applyAssembly(false)}
          className="flex-1 flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-slate-100 font-medium"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Load Assembly</span>
        </button>
        <button
          type="button"
          disabled={isSimulating}
          onClick={() => applyAssembly(true)}
          className="flex-1 flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white font-medium"
        >
          <Play className="w-3.5 h-3.5" />
          <span>{isSimulating ? 'Running…' : 'Simulate'}</span>
        </button>
      </div>
    </div>
  );
}
