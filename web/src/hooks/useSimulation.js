/**
 * useSimulation — centralized hook for triggering backend physics simulations.
 * Projects authoritative shapes3D, objects, constraints, and simulationSettings
 * into canonical SI payloads, POSTs to /simulate, stores frames + energy
 * telemetry + honest solver provenance, and auto-plays on completion.
 */
import { useState, useCallback } from 'react';
import useStore from '../store/useStore';
import { buildSimulationPayload } from '../scene/buildSimulationPayload.js';
import { buildCanonicalScene } from '../scene/buildCanonicalScene.js';
import { computeDependencyHashes, computeResultHash } from '../scene/versioning.js';
import { runWasmSimulation } from '../services/wasmBridge.js';

export { buildSimulationPayload };

const API_BASE = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8000';

export function useSimulation() {
  const [isSimulating, setIsSimulating] = useState(false);
  const [simError, setSimError] = useState(null);

  const setSimulationFrames = useStore(s => s.setSimulationFrames);
  const setCurrentFrameIndex = useStore(s => s.setCurrentFrameIndex);
  const setIsPlaying = useStore(s => s.setIsPlaying);
  const setSimulationState = useStore(s => s.setSimulationState);
  const addEnergySnapshot = useStore(s => s.addEnergySnapshot);
  const clearEnergyHistory = useStore(s => s.clearEnergyHistory);
  const recordDomainProvenance = useStore(s => s.recordDomainProvenance);

  const runSimulation = useCallback(async ({ duration = 3.0, autoPlay = true, injectShapes, injectConstraints, backend = 'auto' } = {}) => {
    const state = useStore.getState();
    const liveShapes3D = injectShapes ?? state.shapes3D ?? [];
    const liveObjects = state.objects ?? [];
    const liveConstraints = injectConstraints ?? state.constraints ?? [];
    const liveSettings = state.simulationSettings || {};

    const canonicalSnapshot = buildCanonicalScene({
      ...state,
      shapes3D: liveShapes3D,
      objects: liveObjects,
      constraints: liveConstraints,
      simulationSettings: liveSettings,
    });
    const runHashes = computeDependencyHashes(canonicalSnapshot, { femSettings: state.femSettings });
    const runRevision = state.projectRevision ?? 0;

    const request = buildSimulationPayload({
      shapes3D: liveShapes3D,
      objects: liveObjects,
      constraints: liveConstraints,
      simulationSettings: liveSettings,
      duration,
      backend,
    });

    if (request.objects.length === 0) {
      setSimError('No simulable objects in scene.');
      return;
    }

    setIsSimulating(true);
    setSimError(null);
    clearEnergyHistory();

    try {
      let data;
      if (backend === 'wasm' || backend === 'wasm_live') {
        data = await runWasmSimulation(request);
      } else {
        const res = await fetch(`${API_BASE}/simulate`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(request),
        });

        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || `Simulation failed: ${res.status}`);
        }

        data = await res.json();
      }
      const frames = data.frames ?? [];
      const engineUsed = data.engine_used || 'backend';
      const energyDrift = Number.isFinite(data.energy_drift) ? data.energy_drift : 0;
      const warnings = Array.isArray(data.warnings) ? data.warnings : [];

      setSimulationFrames(frames);
      setCurrentFrameIndex(0);

      // Build body lookup from request so both 3D & 2D dynamic bodies are accounted for.
      const bodyById = new Map(request.objects.map(o => [o.id, o]));
      let lastEnergy = { kinetic: 0, potential: 0, total: 0 };

      if (frames.length > 0) {
        const gx = request.gravity.x;
        const gy = request.gravity.y;
        const gz = request.gravity.z;
        const stride = Math.max(1, Math.floor(frames.length / 180));

        frames.forEach((frame, idx) => {
          const isLast = idx === frames.length - 1;
          if (idx % stride !== 0 && !isLast) return;

          let ke = 0;
          let pe = 0;
          if (frame.energy && Number.isFinite(frame.energy.total)) {
            ke = frame.energy.kinetic ?? 0;
            pe = frame.energy.potential ?? 0;
          } else {
            (frame.states || []).forEach(st => {
              const obj = bodyById.get(st.id);
              if (!obj || obj.physics.is_static) return;
              const m = obj.physics.mass ?? 1.0;
              const v2 = (st.linear_velocity?.x ?? 0) ** 2 +
                         (st.linear_velocity?.y ?? 0) ** 2 +
                         (st.linear_velocity?.z ?? 0) ** 2;
              ke += 0.5 * m * v2;
              pe += -m * (
                gx * (st.position?.x ?? 0) +
                gy * (st.position?.y ?? 0) +
                gz * (st.position?.z ?? 0)
              );
            });
          }
          const total = ke + pe;
          lastEnergy = { kinetic: ke, potential: pe, total };
          addEnergySnapshot({ time: frame.time, ke, pe, total });
        });
      }

      const lastFrame = frames[frames.length - 1];
      if (lastFrame) {
        const resultHash = computeResultHash('multibody', runHashes);
        setSimulationState({
          time: lastFrame.time,
          energy: data.energy
            ? {
                kinetic: data.energy.kinetic ?? lastEnergy.kinetic,
                potential: data.energy.potential ?? lastEnergy.potential,
                total: data.energy.total ?? lastEnergy.total,
              }
            : lastEnergy,
          energyDrift,
          engineUsed,
          warnings,
          dependencyHashes: runHashes,
          resultHash,
          projectRevision: runRevision,
        });
        recordDomainProvenance('multibody', {
          dependency_hashes: runHashes,
          result_hash: resultHash,
          project_revision: runRevision,
          engine_used: engineUsed,
        });
      }

      if (autoPlay && frames.length > 0) {
        setIsPlaying(true);
      }
    } catch (err) {
      // Honest offline fallback: warn visibly that results come from unverified client solver.
      console.warn('[useSimulation] Backend unreachable, running unverified client fallback:', err.message);
      try {
        const MechanicsSolver = (await import('../utils/solvers/mechanicsSolver.js')).default;
        const solver = new MechanicsSolver({
          gravity: liveSettings.gravity || { x: 0, y: 9.81, z: 0 },
          timeStep: liveSettings.timeStep ?? 0.016,
          subSteps: Math.max(4, liveSettings.subSteps ?? 4),
          mode: 'accurate',
          groundY: liveSettings.groundY ?? 0,
        });
        const allBodies = request.objects.map(o => ({
          id: o.id,
          type: o.geometry.type,
          position: o.geometry.position,
          velocity: o.physics.initial_velocity,
          mass: o.physics.mass,
          restitution: o.physics.restitution,
          friction: o.physics.friction,
          isStatic: o.physics.is_static,
        }));
        solver.setBodies(allBodies);
        solver.setConstraints(liveConstraints);

        const frames = [];
        const dt = liveSettings.timeStep ?? 0.016;
        const totalSteps = Math.ceil(duration / dt);
        for (let i = 0; i < totalSteps; i++) {
          const snap = solver.step();
          if (i % 3 === 0 || i === totalSteps - 1) {
            frames.push({
              time: snap.time,
              states: snap.bodies.map(b => ({
                id: b.id,
                position: b.position ?? { x: 0, y: 0, z: 0 },
                rotation: b.rotation ?? { x: 0, y: 0, z: 0 },
                linear_velocity: b.velocity ?? { x: 0, y: 0, z: 0 },
                angular_velocity: b.angularVelocity ?? { x: 0, y: 0, z: 0 },
              })),
            });
          }
        }
        setSimulationFrames(frames);
        setCurrentFrameIndex(0);
        setSimulationState({
          time: frames[frames.length - 1]?.time ?? 0,
          energy: { kinetic: 0, potential: 0, total: 0 },
          energyDrift: null,
          engineUsed: 'client_offline_fallback',
          warnings: [`Backend unreachable (${err.message}); showing unverified local fallback.`],
          dependencyHashes: runHashes,
          resultHash: computeResultHash('multibody', runHashes),
          projectRevision: runRevision,
        });
        recordDomainProvenance('multibody', {
          dependency_hashes: runHashes,
          result_hash: computeResultHash('multibody', runHashes),
          project_revision: runRevision,
          engine_used: 'client_offline_fallback',
        });
        setSimError(`Backend unreachable (${err.message}); running unverified local fallback.`);
        if (autoPlay && frames.length > 0) setIsPlaying(true);
      } catch (fallbackErr) {
        setSimError(`Backend offline & local fallback failed: ${fallbackErr.message}`);
        console.error('[useSimulation] Fallback error:', fallbackErr);
      }
    } finally {
      setIsSimulating(false);
    }
  }, [setSimulationFrames, setCurrentFrameIndex, setIsPlaying, setSimulationState,
      addEnergySnapshot, clearEnergyHistory, recordDomainProvenance]);

  return { runSimulation, isSimulating, simError };
}
