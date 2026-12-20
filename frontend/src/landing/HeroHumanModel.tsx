import { useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { clone as cloneSkinnedScene } from 'three/examples/jsm/utils/SkeletonUtils.js'
import {
  computeBoneBasisAdjustments,
  disposeObject3DResources,
  indexMixamoBones,
} from '../lib/presenterRig'
import { RELAXED_RIGHT_POSE, getSignSequence, type ArmAndHandPose } from '../lib/signAnimations'

export const HUMAN_MODEL_URL = '/models/michelle.glb'

const activeModelUsers = new Map<string, number>()

export interface HeroHumanModelProps {
  pointerRef: React.MutableRefObject<{ x: number; y: number; active: boolean }>
  activeSignId: string | null
  playing: boolean
  slowMode: boolean
  replayNonce: number
  reducedMotion: boolean
  speaking?: boolean
  modelUrl?: string
  onCycleComplete?: () => void
}

const TEMP_EULER = new THREE.Euler(0, 0, 0, 'XYZ')
const TEMP_QUAT = new THREE.Quaternion()
const TEMP_BASIS_INV = new THREE.Quaternion()
const TARGET_QUAT = new THREE.Quaternion()

function applyLocalEulerDelta(
  bone: THREE.Object3D | undefined,
  rest: THREE.Quaternion | undefined,
  rx: number,
  ry: number,
  rz: number,
  slerpAlpha: number,
  basisDelta?: THREE.Quaternion,
) {
  if (!bone || !rest) return
  TEMP_EULER.set(rx, ry, rz, 'XYZ')
  TEMP_QUAT.setFromEuler(TEMP_EULER)
  if (basisDelta) {
    TEMP_BASIS_INV.copy(basisDelta).invert()
    TEMP_QUAT.premultiply(basisDelta).multiply(TEMP_BASIS_INV)
  }
  TARGET_QUAT.copy(rest).multiply(TEMP_QUAT)
  bone.quaternion.slerp(TARGET_QUAT, slerpAlpha)
}

function interpolatePose(a: ArmAndHandPose, b: ArmAndHandPose, t: number, out: ArmAndHandPose) {
  const k = Math.max(0, Math.min(1, t))
  const lerp = (u: number, v: number) => u + (v - u) * k

  out.shoulderDropX = lerp(a.shoulderDropX, b.shoulderDropX)
  out.shoulderForwardZ = lerp(a.shoulderForwardZ, b.shoulderForwardZ)
  out.shoulderTwistY = lerp(a.shoulderTwistY, b.shoulderTwistY)
  out.elbowFlexZ = lerp(a.elbowFlexZ, b.elbowFlexZ)
  out.forearmTwistY = lerp(a.forearmTwistY, b.forearmTwistY)
  out.wristFlexX = lerp(a.wristFlexX, b.wristFlexX)
  out.wristTiltZ = lerp(a.wristTiltZ, b.wristTiltZ)
  out.wristTwistY = lerp(a.wristTwistY, b.wristTwistY)

  out.thumb.cmcCurl = lerp(a.thumb.cmcCurl, b.thumb.cmcCurl)
  out.thumb.opposition = lerp(a.thumb.opposition, b.thumb.opposition)
  out.thumb.mcpCurl = lerp(a.thumb.mcpCurl, b.thumb.mcpCurl)
  out.thumb.ipCurl = lerp(a.thumb.ipCurl, b.thumb.ipCurl)

  const fingers = ['index', 'middle', 'ring', 'pinky'] as const
  for (const f of fingers) {
    out[f].mcpCurl = lerp(a[f].mcpCurl, b[f].mcpCurl)
    out[f].pipCurl = lerp(a[f].pipCurl, b[f].pipCurl)
    out[f].dipCurl = lerp(a[f].dipCurl, b[f].dipCurl)
    out[f].splay = lerp(a[f].splay ?? 0, b[f].splay ?? 0)
  }
}

function clonePose(src: ArmAndHandPose): ArmAndHandPose {
  return {
    ...src,
    thumb: { ...src.thumb },
    index: { ...src.index },
    middle: { ...src.middle },
    ring: { ...src.ring },
    pinky: { ...src.pinky },
  }
}

/**
 * Loads the rigged CC0/MIT Mixamo human character (`Michelle.glb`, white top,
 * dark trousers, natural proportions, 42-bone hand hierarchy) and animates:
 *  - Natural standing posture (arms lowered softly from bind T-pose)
 *  - Subtle chest breathing, micro gaze sway, and pointer body-turn response
 *  - Validated static gesture demonstrations on the right arm & 15 finger joints
 *
 * Note: `Michelle.glb` carries zero facial morph targets (`morphs: 0`), so eye
 * blinking and speech mouth visemes are omitted cleanly rather than fabricated.
 */
export default function HeroHumanModel({
  pointerRef,
  activeSignId,
  playing,
  slowMode,
  replayNonce,
  reducedMotion,
  speaking = false,
  modelUrl = HUMAN_MODEL_URL,
  onCycleComplete,
}: HeroHumanModelProps) {
  const gltf = useGLTF(modelUrl)
  const rootRef = useRef<THREE.Group>(null)
  const plinthRef = useRef<THREE.Group>(null)
  const animClockRef = useRef(0)
  const completedSignRef = useRef(false)
  const blendedPoseRef = useRef<ArmAndHandPose>(clonePose(RELAXED_RIGHT_POSE))

  const { sceneClone, bones, restQuats, basisAdjustments, rigReport } = useMemo(() => {
    // Clone per mount so cached `useGLTF` source bones remain in immutable bind T-Pose
    // across presenter toggles, React StrictMode double-mounts, and SPA `<Canvas>` swaps.
    const cloned = cloneSkinnedScene(gltf.scene)
    const indexed = indexMixamoBones(cloned)

    cloned.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh
        mesh.castShadow = true
        mesh.receiveShadow = true
        const mat = mesh.material as THREE.MeshStandardMaterial & { specularIntensity?: number } | undefined
        if (mat && mat.isMeshStandardMaterial) {
          mat.roughness = Math.max(0.68, mat.roughness)
          mat.metalness = Math.min(0.05, mat.metalness)
          if (typeof mat.specularIntensity === 'number') {
            mat.specularIntensity = Math.min(0.28, mat.specularIntensity)
          }
        }
      }
    })

    const basis = computeBoneBasisAdjustments(cloned, indexed.bones)
    return {
      sceneClone: cloned,
      bones: indexed.bones,
      restQuats: indexed.restQuats,
      basisAdjustments: basis,
      rigReport: indexed.report,
    }
  }, [gltf.scene])

  useEffect(() => {
    if (!rigReport.compatible && typeof console !== 'undefined') {
      console.warn(
        `[SynePresenter] Incomplete rig on ${modelUrl}: missing ${rigReport.missingRequired.join(', ')}`,
      )
    }
    const prevCount = activeModelUsers.get(modelUrl) ?? 0
    activeModelUsers.set(modelUrl, prevCount + 1)

    const plinthNode = plinthRef.current
    return () => {
      sceneClone.traverse((obj) => {
        const skinned = obj as THREE.SkinnedMesh
        if (skinned.isSkinnedMesh && skinned.skeleton) {
          skinned.skeleton.dispose()
        }
      })
      if (plinthNode) {
        disposeObject3DResources(plinthNode)
      }
      const remaining = (activeModelUsers.get(modelUrl) ?? 1) - 1
      if (remaining <= 0) {
        activeModelUsers.delete(modelUrl)
        // Release GPU buffers and drei cache for dynamically loaded non-primary presenter GLBs
        if (modelUrl !== HUMAN_MODEL_URL) {
          disposeObject3DResources(gltf.scene)
          useGLTF.clear?.(modelUrl)
        }
      } else {
        activeModelUsers.set(modelUrl, remaining)
      }
    }
  }, [gltf.scene, modelUrl, rigReport, sceneClone])

  // Snap to natural relaxed posture immediately on mount instead of showing bind T-Pose
  useEffect(() => {
    applyLocalEulerDelta(bones.get('mixamorig:Hips'), restQuats.get('mixamorig:Hips'), 0, -0.055, 0, 1, basisAdjustments.get('mixamorig:Hips'))
    applyLocalEulerDelta(bones.get('mixamorig:Spine'), restQuats.get('mixamorig:Spine'), 0.012, 0.026, 0.012, 1, basisAdjustments.get('mixamorig:Spine'))
    applyLocalEulerDelta(bones.get('mixamorig:Spine2'), restQuats.get('mixamorig:Spine2'), -0.012, 0.024, -0.012, 1, basisAdjustments.get('mixamorig:Spine2'))
    applyLocalEulerDelta(bones.get('mixamorig:LeftShoulder'), restQuats.get('mixamorig:LeftShoulder'), 0, 0, -0.03, 1)
    applyLocalEulerDelta(bones.get('mixamorig:RightShoulder'), restQuats.get('mixamorig:RightShoulder'), 0, 0, 0.02, 1)
    applyLocalEulerDelta(
      bones.get('mixamorig:LeftArm'),
      restQuats.get('mixamorig:LeftArm'),
      1.28,
      -0.1,
      0.08,
      1,
    )
    applyLocalEulerDelta(bones.get('mixamorig:LeftForeArm'), restQuats.get('mixamorig:LeftForeArm'), 0, -0.15, 0.24, 1)
    applyLocalEulerDelta(bones.get('mixamorig:RightArm'), restQuats.get('mixamorig:RightArm'), RELAXED_RIGHT_POSE.shoulderDropX, RELAXED_RIGHT_POSE.shoulderTwistY, RELAXED_RIGHT_POSE.shoulderForwardZ, 1)
    applyLocalEulerDelta(
      bones.get('mixamorig:RightForeArm'),
      restQuats.get('mixamorig:RightForeArm'),
      0,
      RELAXED_RIGHT_POSE.forearmTwistY,
      RELAXED_RIGHT_POSE.elbowFlexZ,
      1,
    )
  }, [bones, restQuats, basisAdjustments])

  useEffect(() => {
    animClockRef.current = 0
    completedSignRef.current = false
  }, [activeSignId, replayNonce])

  useFrame((state, delta) => {
    const dt = Math.min(0.05, delta)
    const speed = slowMode ? 0.5 : 1
    const elapsed = state.clock.elapsedTime
    const slerpFast = reducedMotion ? 1 : Math.min(1, dt * 8.5 * speed)
    const slerpGentle = reducedMotion ? 1 : Math.min(1, dt * 3.8)

    // Natural standing vitality + restrained conversational speaking cadence (no fabricated lip sync)
    const breath = reducedMotion ? 0 : Math.sin(elapsed * 1.45) * 0.018
    const weightShift = reducedMotion ? 0 : Math.sin(elapsed * 0.68) * 0.014
    const speakPulse = speaking && !reducedMotion ? Math.sin(elapsed * 5.2) : 0
    const speakNod = speaking && !reducedMotion ? Math.sin(elapsed * 2.6 + 0.4) * 0.042 : 0
    const microHeadYaw = reducedMotion ? 0 : Math.sin(elapsed * 0.55) * 0.045 + speakPulse * 0.015
    const microHeadPitch = reducedMotion ? 0 : Math.sin(elapsed * 0.42 + 1.1) * 0.022 + speakNod

    const ptrYaw = !reducedMotion && pointerRef.current.active ? pointerRef.current.x * 0.14 : 0
    const ptrPitch = !reducedMotion && pointerRef.current.active ? pointerRef.current.y * 0.06 : 0

    if (rootRef.current) {
      const targetRootY = -0.055 + ptrYaw * 0.42 + weightShift * 0.5
      rootRef.current.rotation.y += (targetRootY - rootRef.current.rotation.y) * slerpGentle
    }

    applyLocalEulerDelta(
      bones.get('mixamorig:Hips'),
      restQuats.get('mixamorig:Hips'),
      0,
      -0.02 + ptrYaw * 0.08 + weightShift * 0.45,
      weightShift * 0.35,
      slerpGentle,
      basisAdjustments.get('mixamorig:Hips'),
    )
    applyLocalEulerDelta(
      bones.get('mixamorig:Spine'),
      restQuats.get('mixamorig:Spine'),
      0.012 + breath * 0.5 + (speaking && !reducedMotion ? 0.022 : 0),
      0.026 + ptrYaw * 0.1 - weightShift * 0.35,
      0.012 - weightShift * 0.25,
      slerpGentle,
      basisAdjustments.get('mixamorig:Spine'),
    )
    applyLocalEulerDelta(
      bones.get('mixamorig:Spine1'),
      restQuats.get('mixamorig:Spine1'),
      breath,
      ptrYaw * 0.16,
      0,
      slerpGentle,
      basisAdjustments.get('mixamorig:Spine1'),
    )
    applyLocalEulerDelta(
      bones.get('mixamorig:Spine2'),
      restQuats.get('mixamorig:Spine2'),
      -0.012 - breath * 0.7 + speakNod * 0.28,
      0.024 + ptrYaw * 0.18,
      -0.012,
      slerpGentle,
      basisAdjustments.get('mixamorig:Spine2'),
    )
    applyLocalEulerDelta(
      bones.get('mixamorig:Head'),
      restQuats.get('mixamorig:Head'),
      microHeadPitch + ptrPitch,
      microHeadYaw + ptrYaw * 0.35,
      0,
      slerpGentle,
      basisAdjustments.get('mixamorig:Head'),
    )

    // Left arm stays comfortably relaxed with subtle speaking conversational poise when active
    const leftSwing = reducedMotion ? 0 : Math.sin(elapsed * 0.9) * 0.018
    const speakLeftLift = speaking && !reducedMotion ? -0.14 + speakPulse * 0.025 : 0
    applyLocalEulerDelta(
      bones.get('mixamorig:LeftArm'),
      restQuats.get('mixamorig:LeftArm'),
      1.28 + speakLeftLift,
      -0.12,
      0.06 + leftSwing + (speaking && !reducedMotion ? 0.08 : 0),
      slerpGentle,
    )
    applyLocalEulerDelta(
      bones.get('mixamorig:LeftForeArm'),
      restQuats.get('mixamorig:LeftForeArm'),
      0,
      -0.15,
      0.22 + (speaking && !reducedMotion ? 0.28 + speakPulse * 0.04 : 0),
      slerpGentle,
    )
    applyLocalEulerDelta(bones.get('mixamorig:LeftHand'), restQuats.get('mixamorig:LeftHand'), 0.06, -0.1, 0, slerpGentle)
    for (const f of ['Index', 'Middle', 'Ring', 'Pinky'] as const) {
      applyLocalEulerDelta(bones.get(`mixamorig:LeftHand${f}1`), restQuats.get(`mixamorig:LeftHand${f}1`), 0.25, 0, 0, slerpGentle)
      applyLocalEulerDelta(bones.get(`mixamorig:LeftHand${f}2`), restQuats.get(`mixamorig:LeftHand${f}2`), 0.36, 0, 0, slerpGentle)
    }

    // Right arm & fingers: smoothly blend between relaxed idle and validated signing sequence
    const seq = activeSignId ? getSignSequence(activeSignId) : null
    let blendFactor = 0

    if (seq && seq.available && seq.pose) {
      if (reducedMotion) {
        blendFactor = 1
      } else {
        if (playing) {
          animClockRef.current += dt * speed
        }
        const t = animClockRef.current
        const total = seq.durationSec
        const riseEnd = 0.65
        const holdEnd = Math.max(riseEnd + 0.5, total - 0.65)
        if (t <= riseEnd) {
          // Smoothstep ease in
          const u = t / riseEnd
          blendFactor = u * u * (3 - 2 * u)
        } else if (t <= holdEnd) {
          blendFactor = 1
        } else if (t <= total) {
          const u = (total - t) / (total - holdEnd)
          blendFactor = u * u * (3 - 2 * u)
        } else {
          blendFactor = 0
          if (!completedSignRef.current && playing) {
            completedSignRef.current = true
            onCycleComplete?.()
          }
        }
      }
      interpolatePose(RELAXED_RIGHT_POSE, seq.pose, blendFactor, blendedPoseRef.current)
    } else {
      interpolatePose(RELAXED_RIGHT_POSE, RELAXED_RIGHT_POSE, 1, blendedPoseRef.current)
    }

    const p = blendedPoseRef.current
    const idleArmBob = reducedMotion ? 0 : Math.sin(elapsed * 0.9 + 0.7) * 0.015 * (1 - blendFactor)

    applyLocalEulerDelta(
      bones.get('mixamorig:RightArm'),
      restQuats.get('mixamorig:RightArm'),
      p.shoulderDropX,
      p.shoulderTwistY,
      p.shoulderForwardZ + idleArmBob,
      slerpFast,
    )
    applyLocalEulerDelta(
      bones.get('mixamorig:RightForeArm'),
      restQuats.get('mixamorig:RightForeArm'),
      0,
      p.forearmTwistY,
      p.elbowFlexZ,
      slerpFast,
    )
    applyLocalEulerDelta(
      bones.get('mixamorig:RightHand'),
      restQuats.get('mixamorig:RightHand'),
      p.wristFlexX,
      p.wristTwistY,
      p.wristTiltZ,
      slerpFast,
    )

    applyLocalEulerDelta(
      bones.get('mixamorig:RightHandThumb1'),
      restQuats.get('mixamorig:RightHandThumb1'),
      p.thumb.cmcCurl,
      p.thumb.opposition,
      0,
      slerpFast,
      basisAdjustments.get('mixamorig:RightHandThumb1'),
    )
    applyLocalEulerDelta(
      bones.get('mixamorig:RightHandThumb2'),
      restQuats.get('mixamorig:RightHandThumb2'),
      p.thumb.mcpCurl,
      0,
      0,
      slerpFast,
      basisAdjustments.get('mixamorig:RightHandThumb2'),
    )
    applyLocalEulerDelta(
      bones.get('mixamorig:RightHandThumb3'),
      restQuats.get('mixamorig:RightHandThumb3'),
      p.thumb.ipCurl,
      0,
      0,
      slerpFast,
      basisAdjustments.get('mixamorig:RightHandThumb3'),
    )

    const fingerMap = [
      ['Index', p.index],
      ['Middle', p.middle],
      ['Ring', p.ring],
      ['Pinky', p.pinky],
    ] as const
    for (const [name, fPose] of fingerMap) {
      applyLocalEulerDelta(
        bones.get(`mixamorig:RightHand${name}1`),
        restQuats.get(`mixamorig:RightHand${name}1`),
        fPose.mcpCurl,
        0,
        fPose.splay ?? 0,
        slerpFast,
      )
      applyLocalEulerDelta(
        bones.get(`mixamorig:RightHand${name}2`),
        restQuats.get(`mixamorig:RightHand${name}2`),
        fPose.pipCurl,
        0,
        0,
        slerpFast,
      )
      applyLocalEulerDelta(
        bones.get(`mixamorig:RightHand${name}3`),
        restQuats.get(`mixamorig:RightHand${name}3`),
        fPose.dipCurl,
        0,
        0,
        slerpFast,
      )
    }
  })

  return (
    <group>
      <group ref={rootRef} position={[0, 0.003, 0]}>
        <primitive object={sceneClone} />
      </group>
      {/* Grounded studio plinth ring + directional shadow catcher so feet anchor naturally */}
      <group ref={plinthRef}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.001, 0]}>
          <circleGeometry args={[0.64, 64]} />
          <meshBasicMaterial color="#F2EAE0" transparent opacity={0.55} />
        </mesh>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.002, 0]}>
          <ringGeometry args={[0.61, 0.64, 64]} />
          <meshBasicMaterial color="#E69B75" transparent opacity={0.7} />
        </mesh>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.003, 0]} receiveShadow>
          <circleGeometry args={[0.85, 64]} />
          <shadowMaterial opacity={0.18} />
        </mesh>
      </group>
    </group>
  )
}

useGLTF.preload(HUMAN_MODEL_URL)
