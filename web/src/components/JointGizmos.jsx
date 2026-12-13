import React, { useMemo } from 'react';
import * as THREE from 'three';
import useStore from '../store/useStore';

function axisQuaternion(axis) {
  const dir = new THREE.Vector3(axis?.x ?? 0, axis?.y ?? 0, axis?.z ?? 1);
  if (dir.lengthSq() < 1e-10) dir.set(0, 0, 1);
  dir.normalize();
  return new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
}

function resolveBodyPose(bodyId, shapes3D, frameStates) {
  const frameSt = frameStates?.find((s) => s.id === bodyId);
  if (frameSt?.position) {
    const pos = new THREE.Vector3(frameSt.position.x, frameSt.position.y, frameSt.position.z);
    const r = frameSt.rotation || { x: 0, y: 0, z: 0 };
    const rot = new THREE.Euler(r.x || 0, r.y || 0, r.z || 0, 'XYZ');
    return { pos, quat: new THREE.Quaternion().setFromEuler(rot) };
  }
  const shape = shapes3D.find((s) => s.id === bodyId);
  if (shape?.position) {
    const pos = Array.isArray(shape.position)
      ? new THREE.Vector3(shape.position[0], shape.position[1], shape.position[2])
      : new THREE.Vector3(shape.position.x || 0, shape.position.y || 0, shape.position.z || 0);
    const r = shape.rotation || [0, 0, 0];
    const rot = Array.isArray(r)
      ? new THREE.Euler(r[0] || 0, r[1] || 0, r[2] || 0, 'XYZ')
      : new THREE.Euler(r.x || 0, r.y || 0, r.z || 0, 'XYZ');
    return { pos, quat: new THREE.Quaternion().setFromEuler(rot) };
  }
  return { pos: new THREE.Vector3(0, 0, 0), quat: new THREE.Quaternion() };
}

export default function JointGizmos() {
  const constraints = useStore((s) => s.constraints || []);
  const shapes3D = useStore((s) => s.shapes3D || []);
  const simulationFrames = useStore((s) => s.simulationFrames || []);
  const currentFrameIndex = useStore((s) => s.currentFrameIndex || 0);
  const showJoints = useStore((s) => s.analysisSettings?.showJoints ?? true);

  const frameStates = simulationFrames[currentFrameIndex]?.states;

  const gizmos = useMemo(() => {
    return constraints.map((c) => {
      const targetA = c.targetA ?? c.objectA ?? c.bodyA;
      const { pos: bodyPos, quat: bodyQuat } = resolveBodyPose(targetA, shapes3D, frameStates);
      const pivot = c.pivotA ?? c.anchorA ?? { x: 0, y: 0, z: 0 };
      const localPivot = new THREE.Vector3(pivot.x || 0, pivot.y || 0, pivot.z || 0).applyQuaternion(bodyQuat);
      const anchorWorld = bodyPos.clone().add(localPivot);
      const quat = bodyQuat.clone().multiply(axisQuaternion(c.axis));
      const kind = String(c.type || '').toLowerCase();
      return { id: c.id, kind, anchorWorld, quat, motorEnabled: Boolean(c.motorEnabled) };
    });
  }, [constraints, shapes3D, frameStates]);

  if (!showJoints || gizmos.length === 0) return null;

  return (
    <group name="realis-joint-gizmos">
      {gizmos.map((g) => (
        <group key={g.id} position={g.anchorWorld} quaternion={g.quat}>
          {(g.kind === 'revolute' || g.kind === 'hinge') && (
            <>
              <mesh>
                <cylinderGeometry args={[0.004, 0.004, 0.045, 16]} />
                <meshStandardMaterial
                  color={g.motorEnabled ? '#f59e0b' : '#38bdf8'}
                  emissive={g.motorEnabled ? '#b45309' : '#0284c7'}
                  emissiveIntensity={0.4}
                />
              </mesh>
              {g.motorEnabled && (
                <mesh rotation={[Math.PI / 2, 0, 0]}>
                  <torusGeometry args={[0.018, 0.0022, 10, 24]} />
                  <meshStandardMaterial color="#fbbf24" emissive="#d97706" emissiveIntensity={0.6} />
                </mesh>
              )}
            </>
          )}
          {(g.kind === 'prismatic' || g.kind === 'slider') && (
            <>
              <mesh>
                <boxGeometry args={[0.004, 0.12, 0.004]} />
                <meshStandardMaterial color="#34d399" emissive="#059669" emissiveIntensity={0.35} />
              </mesh>
              <mesh>
                <boxGeometry args={[0.016, 0.016, 0.016]} />
                <meshStandardMaterial color="#10b981" wireframe />
              </mesh>
            </>
          )}
        </group>
      ))}
    </group>
  );
}
