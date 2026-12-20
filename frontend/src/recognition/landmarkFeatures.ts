/**
 * Scale-, translation-, aspect-, and chirality-invariant MediaPipe 21-landmark
 * feature extraction for Syne's local on-device runtime.
 *
 * Parity target: `backend/app/vision/landmark_features.py` & `LandmarkFeatures.kt`.
 */

export const WRIST = 0
export const THUMB_CMC = 1
export const THUMB_MCP = 2
export const THUMB_IP = 3
export const THUMB_TIP = 4
export const INDEX_MCP = 5
export const INDEX_PIP = 6
export const INDEX_DIP = 7
export const INDEX_TIP = 8
export const MIDDLE_MCP = 9
export const MIDDLE_PIP = 10
export const MIDDLE_DIP = 11
export const MIDDLE_TIP = 12
export const RING_MCP = 13
export const RING_PIP = 14
export const RING_DIP = 15
export const RING_TIP = 16
export const PINKY_MCP = 17
export const PINKY_PIP = 18
export const PINKY_DIP = 19
export const PINKY_TIP = 20

export type LandmarkTuple = readonly [number, number, number]

export class LandmarkValidationError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'LandmarkValidationError'
  }
}

export interface FingerScores {
  thumb: number
  index: number
  middle: number
  ring: number
  pinky: number
}

export interface NormalizedHandFeatures {
  rawLandmarks: number[][]
  canonicalCoords: number[][]
  palmSize: number
  handedness: 'Left' | 'Right'
  bboxNorm: [number, number, number, number]
  bboxArea: number
  edgeClipped: boolean
  tiltCos: number
  tiltSin: number
  fingerExtension: FingerScores
  fingerStraightness: FingerScores
  thumbVerticalScore: number
  thumbOutRatio: number
  thumbIndexPinchRatio: number
  indexMiddleSepRatio: number
  fingerSpreadRatio: number
  featureVector: number[]
  palmNormal: [number, number, number]
}

function clip01(value: number): number {
  return Math.max(0, Math.min(1, value))
}

function norm3(a: readonly number[]): number {
  return Math.hypot(a[0], a[1], a[2])
}

function dist3(a: readonly number[], b: readonly number[]): number {
  return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])
}

function safeUnit3(v: readonly number[]): [number, number, number] {
  const n = norm3(v)
  if (n < 1e-6) return [0, 0, 0]
  return [v[0] / n, v[1] / n, v[2] / n]
}

function dot3(a: readonly number[], b: readonly number[]): number {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

function sub3(a: readonly number[], b: readonly number[]): [number, number, number] {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}

export function extractLandmarkFeatures(
  landmarks: readonly (readonly number[])[],
  handedness: string = 'Right',
  aspectRatio: number = 1.0,
): NormalizedHandFeatures {
  if (!Array.isArray(landmarks) || landmarks.length !== 21) {
    throw new LandmarkValidationError(`Expected 21 hand landmarks, got ${landmarks?.length ?? 0}.`)
  }
  if (!Number.isFinite(aspectRatio) || aspectRatio <= 0) {
    throw new LandmarkValidationError('Frame aspectRatio must be a finite positive number.')
  }

  let xMin = Infinity
  let yMin = Infinity
  let xMax = -Infinity
  let yMax = -Infinity
  let maxAbsZ = 0

  const pts: number[][] = []
  for (let i = 0; i < 21; i += 1) {
    const pt = landmarks[i]
    if (!pt || pt.length < 3) {
      throw new LandmarkValidationError(`Expected (x, y, z) tuple at landmark ${i}.`)
    }
    const x = Number(pt[0])
    const y = Number(pt[1])
    const z = Number(pt[2])
    if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) {
      throw new LandmarkValidationError('Hand landmarks contain NaN or infinite values.')
    }
    if (x < xMin) xMin = x
    if (x > xMax) xMax = x
    if (y < yMin) yMin = y
    if (y > yMax) yMax = y
    if (Math.abs(z) > maxAbsZ) maxAbsZ = Math.abs(z)
    pts.push([x, y, z])
  }

  if (xMin < -0.5 || xMax > 1.5 || yMin < -0.5 || yMax > 1.5 || maxAbsZ > 2.0) {
    throw new LandmarkValidationError(
      'Hand landmarks fall outside plausible normalized image coordinate bounds [-0.5, 1.5].',
    )
  }

  const bboxArea = Math.max(0, xMax - xMin) * Math.max(0, yMax - yMin)
  if (bboxArea < 1e-4) {
    throw new LandmarkValidationError('Hand bounding box area is too small or collapsed.')
  }

  const edgeClipped = xMin < 0.012 || yMin < 0.012 || xMax > 0.988 || yMax > 0.988

  const iso: number[][] = pts.map(([x, y, z]) =>
    Math.abs(aspectRatio - 1.0) > 1e-6 ? [x * aspectRatio, y, z * aspectRatio] : [x, y, z],
  )

  const palmAxis2x = iso[MIDDLE_MCP][0] - iso[WRIST][0]
  const palmAxis2y = iso[MIDDLE_MCP][1] - iso[WRIST][1]
  const palmLen2d = Math.hypot(palmAxis2x, palmAxis2y)
  const palmLen3d = dist3(iso[MIDDLE_MCP], iso[WRIST])
  const palmWidth3d = dist3(iso[INDEX_MCP], iso[PINKY_MCP])
  const palmSize = Math.max(palmLen3d, palmWidth3d, 1e-4)
  if (palmLen2d < 1e-4 && palmLen3d < 1e-4) {
    throw new LandmarkValidationError('Degenerate palm scale detected.')
  }

  const wrist = iso[WRIST]
  const centered = iso.map((p) => [
    (p[0] - wrist[0]) / palmSize,
    (p[1] - wrist[1]) / palmSize,
    (p[2] - wrist[2]) / palmSize,
  ])

  let cosA = 1.0
  let sinA = 0.0
  let tiltCos = 1.0
  let tiltSin = 0.0
  if (palmLen2d >= 1e-4) {
    const ux = palmAxis2x / palmLen2d
    const uy = palmAxis2y / palmLen2d
    cosA = -uy
    sinA = -ux
    tiltCos = -uy
    tiltSin = ux
  }

  const normHandedness: 'Left' | 'Right' = String(handedness).toLowerCase().startsWith('l') ? 'Left' : 'Right'
  const canonicalCoords = centered.map(([cx, cy, cz]) => {
    let rx = cx * cosA - cy * sinA
    const ry = cx * sinA + cy * cosA
    if (normHandedness === 'Left') rx = -rx
    return [rx, ry, cz]
  })

  const vIndex = sub3(iso[INDEX_MCP], iso[WRIST])
  const vPinky = sub3(iso[PINKY_MCP], iso[WRIST])
  let cross: [number, number, number] = [
    vIndex[1] * vPinky[2] - vIndex[2] * vPinky[1],
    vIndex[2] * vPinky[0] - vIndex[0] * vPinky[2],
    vIndex[0] * vPinky[1] - vIndex[1] * vPinky[0],
  ]
  if (normHandedness === 'Left') {
    cross = [-cross[0], -cross[1], -cross[2]]
  }
  const palmNormal = safeUnit3(cross)

  const fingerSpecs = [
    ['index', INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP],
    ['middle', MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP],
    ['ring', RING_MCP, RING_PIP, RING_DIP, RING_TIP],
    ['pinky', PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP],
  ] as const

  const fingerExtension: Partial<FingerScores> = {}
  const fingerStraightness: Partial<FingerScores> = {}

  for (const [name, mcp, pip, _dip, tip] of fingerSpecs) {
    const dTipWrist = dist3(iso[tip], iso[WRIST])
    const dPipWrist = dist3(iso[pip], iso[WRIST])
    const dMcpWrist = Math.max(dist3(iso[mcp], iso[WRIST]), 1e-5)

    const ratioTipMcp = dTipWrist / dMcpWrist
    const extFromRatio = clip01((ratioTipMcp - 1.1) / 0.65)
    const tipBeyondPip = clip01(((dTipWrist - dPipWrist) / palmSize + 0.1) / 0.45)

    const v1 = safeUnit3(sub3(iso[pip], iso[mcp]))
    const v2 = safeUnit3(sub3(iso[tip], iso[pip]))
    const straight = dot3(v1, v2)
    const extFromAngle = clip01((straight - 0.15) / 0.7)

    fingerExtension[name] = 0.45 * extFromRatio + 0.3 * extFromAngle + 0.25 * tipBeyondPip
    fingerStraightness[name] = straight
  }

  const thumbV1 = safeUnit3(sub3(iso[THUMB_IP], iso[THUMB_MCP]))
  const thumbV2 = safeUnit3(sub3(iso[THUMB_TIP], iso[THUMB_IP]))
  const thumbStraight = dot3(thumbV1, thumbV2)
  const thumbOutPinky = dist3(iso[THUMB_TIP], iso[PINKY_MCP]) / palmSize
  const thumbOutIndex = dist3(iso[THUMB_TIP], iso[INDEX_MCP]) / palmSize
  const thumbTipWrist = dist3(iso[THUMB_TIP], iso[WRIST]) / palmSize
  const thumbExtScore =
    0.35 * clip01((thumbOutIndex - 0.38) / 0.45) +
    0.3 * clip01((thumbOutPinky - 0.8) / 0.55) +
    0.2 * clip01((thumbTipWrist - 0.85) / 0.55) +
    0.15 * clip01((thumbStraight - 0.2) / 0.65)

  const extScores: FingerScores = {
    thumb: thumbExtScore,
    index: fingerExtension.index ?? 0,
    middle: fingerExtension.middle ?? 0,
    ring: fingerExtension.ring ?? 0,
    pinky: fingerExtension.pinky ?? 0,
  }
  const straightScores: FingerScores = {
    thumb: thumbStraight,
    index: fingerStraightness.index ?? 0,
    middle: fingerStraightness.middle ?? 0,
    ring: fingerStraightness.ring ?? 0,
    pinky: fingerStraightness.pinky ?? 0,
  }

  const thumbVecImgX = iso[THUMB_TIP][0] - iso[THUMB_MCP][0]
  const thumbVecImgY = iso[THUMB_TIP][1] - iso[THUMB_MCP][1]
  const thumbLenImg = Math.hypot(thumbVecImgX, thumbVecImgY)
  const thumbVerticalScore = thumbLenImg > 1e-4 ? -thumbVecImgY / thumbLenImg : 0

  const thumbIndexPinchRatio = dist3(iso[THUMB_TIP], iso[INDEX_TIP]) / palmSize
  const indexMiddleSepRatio = dist3(iso[INDEX_TIP], iso[MIDDLE_TIP]) / palmSize
  const midRingSep = dist3(iso[MIDDLE_TIP], iso[RING_TIP]) / palmSize
  const ringPkySep = dist3(iso[RING_TIP], iso[PINKY_TIP]) / palmSize
  const fingerSpreadRatio = (indexMiddleSepRatio + midRingSep + ringPkySep) / 3.0

  const extra = [
    extScores.thumb,
    extScores.index,
    extScores.middle,
    extScores.ring,
    extScores.pinky,
    straightScores.thumb,
    straightScores.index,
    straightScores.middle,
    straightScores.ring,
    straightScores.pinky,
    thumbVerticalScore,
    thumbOutPinky,
    thumbIndexPinchRatio,
    indexMiddleSepRatio,
    fingerSpreadRatio,
    tiltCos,
  ]

  const featureVector: number[] = []
  for (const c of canonicalCoords) {
    featureVector.push(c[0], c[1], c[2])
  }
  featureVector.push(...extra)

  return {
    rawLandmarks: pts,
    canonicalCoords,
    palmSize,
    handedness: normHandedness,
    bboxNorm: [xMin, yMin, xMax, yMax],
    bboxArea,
    edgeClipped,
    tiltCos,
    tiltSin,
    fingerExtension: extScores,
    fingerStraightness: straightScores,
    thumbVerticalScore,
    thumbOutRatio: thumbOutPinky,
    thumbIndexPinchRatio,
    indexMiddleSepRatio,
    fingerSpreadRatio,
    featureVector,
    palmNormal,
  }
}

export function landmarkBoundingBox(landmarks: readonly (readonly number[])[]): {
  x: number
  y: number
  w: number
  h: number
} {
  let xMin = 1
  let yMin = 1
  let xMax = 0
  let yMax = 0
  for (const pt of landmarks) {
    if (pt[0] < xMin) xMin = pt[0]
    if (pt[0] > xMax) xMax = pt[0]
    if (pt[1] < yMin) yMin = pt[1]
    if (pt[1] > yMax) yMax = pt[1]
  }
  const x = Math.max(0, Math.min(1, xMin))
  const y = Math.max(0, Math.min(1, yMin))
  return {
    x,
    y,
    w: Math.max(0, Math.min(1, xMax) - x),
    h: Math.max(0, Math.min(1, yMax) - y),
  }
}

export function isHandTooSmall(
  landmarks: readonly (readonly number[])[],
  minHandFraction = 0.04,
): boolean {
  const box = landmarkBoundingBox(landmarks)
  return box.w * box.h < minHandFraction * 0.25
}
