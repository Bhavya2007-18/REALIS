import React, { useEffect, useMemo } from 'react';
import * as THREE from 'three';
import useStore from '../store/useStore';
import { mapStressToRGB } from '../scene/stressColorMap.js';

/**
 * Three.js FEM Von Mises Stress & Deformed-Shape Overlay (Stage 4 Task 11).
 * Renders per-vertex colored surface triangles from CalculiX `.frd` results.
 * Dimmed with explicit warning when `staleDomains.fem === true`.
 */
export default function StressOverlay({ femResult, deformationScale = 10.0 }) {
  const femStale = useStore((s) => Boolean(s.staleDomains?.fem));

  const geometry = useMemo(() => {
    if (!femResult?.valid || !femResult.surface_triangles?.length) return null;
    const nodes = femResult.nodal_positions || {};
    const disps = femResult.nodal_displacements || {};
    const vm = femResult.nodal_von_mises || {};

    let minVm = Infinity;
    let maxRawVm = -Infinity;
    for (const v of Object.values(vm)) {
      if (Number.isFinite(v)) {
        if (v < minVm) minVm = v;
        if (v > maxRawVm) maxRawVm = v;
      }
    }
    if (!Number.isFinite(minVm)) minVm = 0;
    const maxVm = Number.isFinite(femResult.p99_von_mises_pa) && femResult.p99_von_mises_pa > minVm
      ? femResult.p99_von_mises_pa
      : (Number.isFinite(maxRawVm) ? maxRawVm : 1);

    const tris = femResult.surface_triangles;
    const positions = new Float32Array(tris.length * 9);
    const colors = new Float32Array(tris.length * 9);

    let pOff = 0;
    let cOff = 0;
    for (const tri of tris) {
      for (let k = 0; k < 3; k++) {
        const nid = tri[k];
        const p = nodes[nid] || nodes[String(nid)] || [0, 0, 0];
        const u = disps[nid] || disps[String(nid)] || [0, 0, 0];
        const s = vm[nid] ?? vm[String(nid)] ?? 0;

        positions[pOff++] = p[0] + u[0] * deformationScale;
        positions[pOff++] = p[1] + u[1] * deformationScale;
        positions[pOff++] = p[2] + u[2] * deformationScale;

        const [r, g, b] = mapStressToRGB(s, minVm, maxVm);
        colors[cOff++] = r;
        colors[cOff++] = g;
        colors[cOff++] = b;
      }
    }

    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
    geo.computeVertexNormals();
    return geo;
  }, [femResult, deformationScale]);

  useEffect(() => {
    return () => {
      if (geometry) geometry.dispose();
    };
  }, [geometry]);

  if (!geometry) return null;

  return (
    <mesh geometry={geometry} name="realis-fem-stress-overlay">
      <meshStandardMaterial
        vertexColors
        roughness={0.45}
        metalness={0.15}
        transparent={femStale}
        opacity={femStale ? 0.45 : 1.0}
        side={THREE.DoubleSide}
      />
    </mesh>
  );
}
