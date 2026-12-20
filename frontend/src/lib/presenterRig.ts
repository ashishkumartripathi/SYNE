import * as THREE from 'three'
import {
  SIGN_SEQUENCES,
  VALIDATED_SIGN_SEQUENCES,
  type ArmAndHandPose,
  type FingerRigPose,
  type SignSequenceSpec,
} from './signAnimations'

/**
 * Core Mixamo humanoid bones required on any Signary 3D presenter GLB.
 * Every validated static sign pose drives the torso/head orientation, both
 * upper limbs (idle balance + signing posture), and 15 right-hand joints.
 */
export const REQUIRED_TORSO_AND_ARM_BONES = [
  'Hips',
  'Spine',
  'Spine1',
  'Spine2',
  'Neck',
  'Head',
  'LeftShoulder',
  'LeftArm',
  'LeftForeArm',
  'LeftHand',
  'RightShoulder',
  'RightArm',
  'RightForeArm',
  'RightHand',
] as const

export const REQUIRED_RIGHT_FINGER_BONES = [
  'RightHandThumb1',
  'RightHandThumb2',
  'RightHandThumb3',
  'RightHandIndex1',
  'RightHandIndex2',
  'RightHandIndex3',
  'RightHandMiddle1',
  'RightHandMiddle2',
  'RightHandMiddle3',
  'RightHandRing1',
  'RightHandRing2',
  'RightHandRing3',
  'RightHandPinky1',
  'RightHandPinky2',
  'RightHandPinky3',
] as const

export const REQUIRED_LEFT_FINGER_BONES = [
  'LeftHandThumb1',
  'LeftHandThumb2',
  'LeftHandThumb3',
  'LeftHandIndex1',
  'LeftHandIndex2',
  'LeftHandIndex3',
  'LeftHandMiddle1',
  'LeftHandMiddle2',
  'LeftHandMiddle3',
  'LeftHandRing1',
  'LeftHandRing2',
  'LeftHandRing3',
  'LeftHandPinky1',
  'LeftHandPinky2',
  'LeftHandPinky3',
] as const

export const REQUIRED_PRESENTER_BONES = [
  ...REQUIRED_TORSO_AND_ARM_BONES,
  ...REQUIRED_RIGHT_FINGER_BONES,
] as const

export interface RigCompletenessReport {
  totalNamedNodes: number
  mappedRequiredCount: number
  requiredCount: number
  missingRequired: string[]
  mappedLeftFingerCount: number
  leftFingerCount: number
  compatible: boolean
}

export interface IndexedRigResult {
  bones: Map<string, THREE.Object3D>
  restQuats: Map<string, THREE.Quaternion>
  report: RigCompletenessReport
}

export interface PoseAuditResult {
  id: string
  valid: boolean
  violations: string[]
  fingerprint: number[]
}

export interface DisposalSummary {
  geometriesDisposed: number
  materialsDisposed: number
  texturesDisposed: number
}

/**
 * Strips Mixamo namespace prefixes (`mixamorig:` or Blender-sanitized `mixamorig`)
 * so both colon-delimited and sanitized glTF exports map identically.
 */
export function normalizeMixamoBoneName(rawName: string): string {
  if (!rawName) return ''
  if (rawName.startsWith('mixamorig:')) {
    return rawName.slice('mixamorig:'.length)
  }
  const dotPrefix = rawName.indexOf('.')
  const stripped = dotPrefix >= 0 ? rawName.slice(0, dotPrefix) : rawName
  if (stripped.startsWith('mixamorig')) {
    return stripped.slice('mixamorig'.length).replace(/^[_:]/, '')
  }
  return stripped
}

/**
 * Indexes all named scene nodes / bones under both canonical `mixamorig:<Bone>`
 * and normalized `<Bone>` keys, records rest-pose quaternions, and verifies
 * skeletal completeness against REQUIRED_PRESENTER_BONES.
 */
export function indexMixamoBones(root: THREE.Object3D): IndexedRigResult {
  const bones = new Map<string, THREE.Object3D>()
  const restQuats = new Map<string, THREE.Quaternion>()
  const seenNormalized = new Set<string>()
  let totalNamedNodes = 0

  root.traverse((obj) => {
    if (!obj.name) return
    totalNamedNodes += 1

    const normalized = normalizeMixamoBoneName(obj.name)
    const canonical = `mixamorig:${normalized}`
    const rest = obj.quaternion.clone()

    if (!bones.has(obj.name)) {
      bones.set(obj.name, obj)
      restQuats.set(obj.name, rest)
    }
    if (!bones.has(canonical)) {
      bones.set(canonical, obj)
      restQuats.set(canonical, rest.clone())
    }
    if (normalized && !bones.has(normalized)) {
      bones.set(normalized, obj)
      restQuats.set(normalized, rest.clone())
    }
    if (normalized) {
      seenNormalized.add(normalized)
    }
  })

  const missingRequired = REQUIRED_PRESENTER_BONES.filter((bone) => !seenNormalized.has(bone))
  const mappedLeftFingerCount = REQUIRED_LEFT_FINGER_BONES.filter((bone) =>
    seenNormalized.has(bone),
  ).length

  return {
    bones,
    restQuats,
    report: {
      totalNamedNodes,
      mappedRequiredCount: REQUIRED_PRESENTER_BONES.length - missingRequired.length,
      requiredCount: REQUIRED_PRESENTER_BONES.length,
      missingRequired: [...missingRequired],
      mappedLeftFingerCount,
      leftFingerCount: REQUIRED_LEFT_FINGER_BONES.length,
      compatible: missingRequired.length === 0,
    },
  }
}

/**
 * Canonical rest-pose world quaternions measured from the calibrated baseline Mixamo rig (`michelle.glb`)
 * for bones whose local coordinate frames vary across exporters (spine/head orientation and thumb roll).
 */
export const CANONICAL_MIXAMO_REST_QUATS: Readonly<Record<string, readonly [number, number, number, number]>> = {
  'mixamorig:Hips': [0, 0, 0, 1],
  'mixamorig:Spine': [-0.002828, 0, 0, 0.999996],
  'mixamorig:Spine1': [-0.002828, 0, 0, 0.999996],
  'mixamorig:Spine2': [-0.002828, 0, 0, 0.999996],
  'mixamorig:Neck': [0, 0, 0, 1],
  'mixamorig:Head': [0, 0, 0, 1],
  'mixamorig:RightHandThumb1': [0.746674, -0.300636, 0.367646, 0.46576],
  'mixamorig:RightHandThumb2': [0.728868, -0.314078, 0.356232, 0.493159],
  'mixamorig:RightHandThumb3': [0.72426, -0.31737, 0.353301, 0.499902],
}

/**
 * Computes per-bone change-of-basis quaternions `R = Q_avatar_world^-1 * Q_canonical_world`
 * when a compliant glTF rig has rotated rest axes relative to Mixamo (e.g., Autodesk/Maya exports).
 * Returns identity-omitted entries (`|dot| >= 0.991`, < ~15 deg) so baseline Mixamo rigs incur zero transform.
 */
export function computeBoneBasisAdjustments(
  scene: THREE.Object3D,
  bones: Map<string, THREE.Object3D>,
): Map<string, THREE.Quaternion> {
  scene.updateMatrixWorld(true)
  const adjustments = new Map<string, THREE.Quaternion>()
  const avatarWorldQuat = new THREE.Quaternion()
  const canonicalWorldQuat = new THREE.Quaternion()

  for (const [canonicalName, tuple] of Object.entries(CANONICAL_MIXAMO_REST_QUATS)) {
    const bone = bones.get(canonicalName)
    if (!bone) continue
    bone.getWorldQuaternion(avatarWorldQuat)
    canonicalWorldQuat.set(tuple[0], tuple[1], tuple[2], tuple[3]).normalize()
    const alignmentDot = Math.abs(avatarWorldQuat.dot(canonicalWorldQuat))
    if (alignmentDot < 0.991) {
      const basisDelta = avatarWorldQuat.clone().invert().multiply(canonicalWorldQuat).normalize()
      adjustments.set(canonicalName, basisDelta)
    }
  }

  return adjustments
}

const FINGER_KEYS = ['index', 'middle', 'ring', 'pinky'] as const

function checkFingerBounds(label: string, f: FingerRigPose, violations: string[]) {
  const checks: [string, number, number, number][] = [
    [`${label}.mcpCurl`, f.mcpCurl, -0.35, 1.85],
    [`${label}.pipCurl`, f.pipCurl, -0.25, 1.95],
    [`${label}.dipCurl`, f.dipCurl, -0.2, 1.85],
    [`${label}.splay`, f.splay ?? 0, -0.55, 0.55],
  ]
  for (const [name, val, min, max] of checks) {
    if (!Number.isFinite(val) || val < min || val > max) {
      violations.push(`${name}=${val} outside anatomical bounds [${min}, ${max}]`)
    }
  }
}

export function poseFingerprint(pose: ArmAndHandPose): number[] {
  return [
    pose.shoulderDropX,
    pose.shoulderForwardZ,
    pose.shoulderTwistY,
    pose.elbowFlexZ,
    pose.forearmTwistY,
    pose.wristFlexX,
    pose.wristTiltZ,
    pose.wristTwistY,
    pose.thumb.cmcCurl,
    pose.thumb.opposition,
    pose.thumb.mcpCurl,
    pose.thumb.ipCurl,
    pose.index.mcpCurl,
    pose.index.pipCurl,
    pose.index.splay ?? 0,
    pose.middle.mcpCurl,
    pose.middle.pipCurl,
    pose.middle.splay ?? 0,
    pose.ring.mcpCurl,
    pose.ring.pipCurl,
    pose.pinky.mcpCurl,
    pose.pinky.pipCurl,
  ]
}

export function poseL2Distance(a: ArmAndHandPose, b: ArmAndHandPose): number {
  const va = poseFingerprint(a)
  const vb = poseFingerprint(b)
  let sumSq = 0
  for (let i = 0; i < va.length; i += 1) {
    const d = va[i] - vb[i]
    sumSq += d * d
  }
  return Math.sqrt(sumSq)
}

function fingerCurlTotal(f: FingerRigPose): number {
  return f.mcpCurl + f.pipCurl + f.dipCurl
}

/**
 * Verifies anatomical joint limits and basic hand-configuration congruence
 * (extended vs flexed finger patterns matching LandmarkCoreClassifier geometry).
 */
export function auditStaticPoseAnatomicalBounds(spec: SignSequenceSpec): PoseAuditResult {
  const violations: string[] = []
  if (!spec.available) {
    if (spec.pose !== undefined) {
      violations.push('Unavailable sequence must not carry a fabricated static pose')
    }
    return { id: spec.id, valid: violations.length === 0, violations, fingerprint: [] }
  }

  const p = spec.pose
  if (!p) {
    return {
      id: spec.id,
      valid: false,
      violations: ['Available static sequence is missing ArmAndHandPose'],
      fingerprint: [],
    }
  }

  const armChecks: [string, number, number, number][] = [
    ['shoulderDropX', p.shoulderDropX, -0.8, 1.4],
    ['shoulderForwardZ', p.shoulderForwardZ, -1.7, 0.8],
    ['shoulderTwistY', p.shoulderTwistY, -1.6, 1.6],
    ['elbowFlexZ', p.elbowFlexZ, -2.5, 2.5],
    ['forearmTwistY', p.forearmTwistY, -2.6, 2.6],
    ['wristFlexX', p.wristFlexX, -1.6, 1.6],
    ['wristTiltZ', p.wristTiltZ, -1.4, 1.4],
    ['wristTwistY', p.wristTwistY, -2.8, 2.8],
    ['thumb.cmcCurl', p.thumb.cmcCurl, -0.8, 1.6],
    ['thumb.opposition', p.thumb.opposition, -1.4, 1.4],
    ['thumb.mcpCurl', p.thumb.mcpCurl, -0.6, 1.6],
    ['thumb.ipCurl', p.thumb.ipCurl, -0.6, 1.6],
  ]
  for (const [name, val, min, max] of armChecks) {
    if (!Number.isFinite(val) || val < min || val > max) {
      violations.push(`${name}=${val} outside anatomical bounds [${min}, ${max}]`)
    }
  }

  for (const key of FINGER_KEYS) {
    checkFingerBounds(key, p[key], violations)
  }

  // Verify intended extended vs curled profile matches classifier taxonomy
  const ext = (k: (typeof FINGER_KEYS)[number]) => fingerCurlTotal(p[k]) <= 0.75
  const curled = (k: (typeof FINGER_KEYS)[number]) => fingerCurlTotal(p[k]) >= 2.2
  const thumbFlexed = p.thumb.cmcCurl + p.thumb.mcpCurl + p.thumb.ipCurl >= 0.8

  switch (spec.id) {
    case 'open_palm':
      if (!FINGER_KEYS.every(ext)) violations.push('open_palm requires all four fingers extended')
      break
    case 'closed_fist':
      if (!FINGER_KEYS.every(curled)) violations.push('closed_fist requires all four fingers curled')
      if (!thumbFlexed) violations.push('closed_fist requires thumb tucked/flexed')
      break
    case 'thumbs_up':
    case 'thumbs_down':
      if (!FINGER_KEYS.every(curled)) violations.push(`${spec.id} requires four fingers curled`)
      if (p.thumb.mcpCurl + p.thumb.ipCurl > 0.7) {
        violations.push(`${spec.id} requires thumb extended`)
      }
      break
    case 'ok_sign':
      if (fingerCurlTotal(p.index) <= 0.8) violations.push('ok_sign requires index curved into pinch')
      if (!ext('middle') || !ext('ring') || !ext('pinky')) {
        violations.push('ok_sign requires middle, ring, and pinky extended')
      }
      break
    case 'peace_sign':
      if (!ext('index') || !ext('middle') || !curled('ring') || !curled('pinky')) {
        violations.push('peace_sign requires index/middle extended and ring/pinky curled')
      }
      break
    case 'pointing_index':
      if (!ext('index') || !curled('middle') || !curled('ring') || !curled('pinky')) {
        violations.push('pointing_index requires only index extended')
      }
      break
    case 'three_fingers':
      if (!ext('index') || !ext('middle') || !ext('ring') || !curled('pinky')) {
        violations.push('three_fingers requires index/middle/ring extended and pinky curled')
      }
      break
    case 'four_fingers':
      if (!FINGER_KEYS.every(ext)) violations.push('four_fingers requires all four fingers extended')
      if (!thumbFlexed) violations.push('four_fingers requires thumb tucked across palm')
      break
    case 'i_love_you':
      if (!ext('index') || !curled('middle') || !curled('ring') || !ext('pinky')) {
        violations.push('i_love_you requires index & pinky extended and middle & ring curled')
      }
      break
    case 'call_me':
      if (!curled('index') || !curled('middle') || !curled('ring') || !ext('pinky')) {
        violations.push('call_me requires pinky extended and index/middle/ring curled')
      }
      break
    case 'l_sign':
      if (!ext('index') || !curled('middle') || !curled('ring') || !curled('pinky')) {
        violations.push('l_sign requires index extended and middle/ring/pinky curled')
      }
      break
    default:
      break
  }

  return {
    id: spec.id,
    valid: violations.length === 0,
    violations,
    fingerprint: poseFingerprint(p),
  }
}

export function auditAllValidatedPoses(): {
  allValid: boolean
  results: PoseAuditResult[]
  minPairwiseDistance: number
} {
  const results = SIGN_SEQUENCES.map(auditStaticPoseAnatomicalBounds)
  let minPairwiseDistance = Infinity
  for (let i = 0; i < VALIDATED_SIGN_SEQUENCES.length; i += 1) {
    for (let j = i + 1; j < VALIDATED_SIGN_SEQUENCES.length; j += 1) {
      const pi = VALIDATED_SIGN_SEQUENCES[i].pose
      const pj = VALIDATED_SIGN_SEQUENCES[j].pose
      if (pi && pj) {
        minPairwiseDistance = Math.min(minPairwiseDistance, poseL2Distance(pi, pj))
      }
    }
  }
  return {
    allValid: results.every((r) => r.valid) && minPairwiseDistance > 0.25,
    results,
    minPairwiseDistance: Number.isFinite(minPairwiseDistance) ? minPairwiseDistance : 0,
  }
}

const TEXTURE_SLOTS = [
  'map',
  'normalMap',
  'roughnessMap',
  'metalnessMap',
  'emissiveMap',
  'aoMap',
  'alphaMap',
  'bumpMap',
  'lightMap',
] as const

/**
 * Disposes unique BufferGeometries, Materials, and bound Texture maps inside a Three.js
 * Object3D subtree so unmounted custom scenes or dynamic helpers release GPU VRAM cleanly.
 */
export function disposeObject3DResources(root: THREE.Object3D): DisposalSummary {
  const geometries = new Set<THREE.BufferGeometry>()
  const materials = new Set<THREE.Material>()
  const textures = new Set<THREE.Texture>()

  root.traverse((obj) => {
    const withGeo = obj as THREE.Object3D & { geometry?: unknown; material?: unknown }
    if (withGeo.geometry && typeof (withGeo.geometry as THREE.BufferGeometry).dispose === 'function') {
      geometries.add(withGeo.geometry as THREE.BufferGeometry)
    }
    const rawMat = withGeo.material
    const matList = Array.isArray(rawMat) ? rawMat : rawMat ? [rawMat] : []
    for (const m of matList) {
      if (!m || typeof (m as THREE.Material).dispose !== 'function') continue
      const mat = m as THREE.Material & Record<string, unknown>
      materials.add(mat)
      for (const slot of TEXTURE_SLOTS) {
        const tex = mat[slot]
        if (tex && typeof (tex as THREE.Texture).dispose === 'function') {
          textures.add(tex as THREE.Texture)
        }
      }
    }
  })

  textures.forEach((tex) => tex.dispose())
  materials.forEach((mat) => mat.dispose())
  geometries.forEach((geo) => geo.dispose())

  return {
    geometriesDisposed: geometries.size,
    materialsDisposed: materials.size,
    texturesDisposed: textures.size,
  }
}
