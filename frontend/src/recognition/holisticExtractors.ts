export interface NormalizedLandmark {
  x: number
  y: number
  z?: number
  visibility?: number
}

export interface BlendshapeCategory {
  categoryName: string
  score: number
}

export interface PoseAnchorObservationPayload {
  shoulder_center: [number, number]
  shoulder_width: number
  chin: [number, number] | null
  chest: [number, number] | null
  forehead: [number, number] | null
  confidence: number
}

export interface NonManualSignalPayload {
  brow_raise: number
  head_nod_vel: number
  head_shake_vel: number
  mouth_open: number
  confidence: number
}

export interface HeadPoseSample {
  noseRelX: number
  noseRelY: number
  timestampMs: number
}

export interface HolisticModalityAudit {
  handsObserved: boolean
  poseObserved: boolean
  faceObserved: boolean
  handsLatencyMs: number
  poseLatencyMs: number
  faceLatencyMs: number
  combinedLatencyMs: number
  syncSkewMs: number
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v))
}

function isValidPt(pt: NormalizedLandmark | undefined): pt is NormalizedLandmark {
  return Boolean(pt && Number.isFinite(pt.x) && Number.isFinite(pt.y))
}

/**
 * Extract upper-body posture anchors matching backend `PoseAnchorObservation`.
 * Combines MediaPipe Pose (shoulders 11/12, hips 23/24, nose 0) with exact
 * FaceLandmarker chin (#152) and forehead (#10) landmarks when available.
 */
export function extractPoseAnchorsFromLandmarks(
  poseLandmarks: readonly NormalizedLandmark[] | null | undefined,
  faceLandmarks?: readonly NormalizedLandmark[] | null,
): PoseAnchorObservationPayload | null {
  if (!poseLandmarks || poseLandmarks.length < 25) return null
  const lShoulder = poseLandmarks[11]
  const rShoulder = poseLandmarks[12]
  if (!isValidPt(lShoulder) || !isValidPt(rShoulder)) return null

  const shoulderWidth = Math.hypot(lShoulder.x - rShoulder.x, lShoulder.y - rShoulder.y)
  if (!Number.isFinite(shoulderWidth) || shoulderWidth <= 0.02) return null

  const scX = 0.5 * (lShoulder.x + rShoulder.x)
  const scY = 0.5 * (lShoulder.y + rShoulder.y)

  const lHip = poseLandmarks[23]
  const rHip = poseLandmarks[24]
  const hipsValid = isValidPt(lHip) && isValidPt(rHip)
  const chest: [number, number] = hipsValid
    ? [
        Number((scX + 0.32 * (0.5 * (lHip.x + rHip.x) - scX)).toFixed(6)),
        Number((scY + 0.32 * (0.5 * (lHip.y + rHip.y) - scY)).toFixed(6)),
      ]
    : [Number(scX.toFixed(6)), Number(clamp(scY + 0.22 * shoulderWidth, 0, 1).toFixed(6))]

  const faceChin = faceLandmarks && faceLandmarks.length > 152 ? faceLandmarks[152] : undefined
  const faceForehead = faceLandmarks && faceLandmarks.length > 10 ? faceLandmarks[10] : undefined
  const nose = poseLandmarks[0]

  const chin: [number, number] | null = isValidPt(faceChin)
    ? [Number(faceChin.x.toFixed(6)), Number(faceChin.y.toFixed(6))]
    : isValidPt(nose)
      ? [Number(nose.x.toFixed(6)), Number(clamp(nose.y + 0.18 * shoulderWidth, 0, 1).toFixed(6))]
      : null

  const forehead: [number, number] | null = isValidPt(faceForehead)
    ? [Number(faceForehead.x.toFixed(6)), Number(faceForehead.y.toFixed(6))]
    : isValidPt(nose)
      ? [Number(nose.x.toFixed(6)), Number(clamp(nose.y - 0.28 * shoulderWidth, 0, 1).toFixed(6))]
      : null

  const visL = typeof lShoulder.visibility === 'number' && Number.isFinite(lShoulder.visibility) ? lShoulder.visibility : 0.85
  const visR = typeof rShoulder.visibility === 'number' && Number.isFinite(rShoulder.visibility) ? rShoulder.visibility : 0.85
  const confidence = Number(clamp(0.5 * (visL + visR), 0, 1).toFixed(4))

  return {
    shoulder_center: [Number(scX.toFixed(6)), Number(scY.toFixed(6))],
    shoulder_width: Number(shoulderWidth.toFixed(6)),
    chin,
    chest,
    forehead,
    confidence,
  }
}

/**
 * Extract grammatical facial non-manual features (`brow_raise`, `head_nod_vel`, `head_shake_vel`, `mouth_open`)
 * from MediaPipe FaceLandmarker landmarks + blendshapes. Returns `null` when no face is observed.
 */
export function extractNonManualFromFace(input: {
  faceLandmarks: readonly NormalizedLandmark[] | null | undefined
  blendshapes?: readonly BlendshapeCategory[] | null
  timestampMs: number
  prevHead?: HeadPoseSample | null
}): { nms: NonManualSignalPayload | null; nextHead: HeadPoseSample | null } {
  const pts = input.faceLandmarks
  if (!pts || pts.length < 264) {
    return { nms: null, nextHead: null }
  }
  const noseTip = pts[1]
  const leftEye = pts[33]
  const rightEye = pts[263]
  if (!isValidPt(noseTip) || !isValidPt(leftEye) || !isValidPt(rightEye)) {
    return { nms: null, nextHead: null }
  }
  const eyeDist = Math.max(0.02, Math.hypot(rightEye.x - leftEye.x, rightEye.y - leftEye.y))
  const eyeMidX = 0.5 * (leftEye.x + rightEye.x)
  const eyeMidY = 0.5 * (leftEye.y + rightEye.y)

  const noseRelX = (noseTip.x - eyeMidX) / eyeDist
  const noseRelY = (noseTip.y - eyeMidY) / eyeDist
  const currentHead: HeadPoseSample = {
    noseRelX,
    noseRelY,
    timestampMs: input.timestampMs,
  }

  let headNodVel = 0
  let headShakeVel = 0
  if (input.prevHead && input.timestampMs > input.prevHead.timestampMs) {
    const dtSec = Math.max(0.01, (input.timestampMs - input.prevHead.timestampMs) / 1000)
    headNodVel = clamp((noseRelY - input.prevHead.noseRelY) / dtSec, -3, 3)
    headShakeVel = clamp((noseRelX - input.prevHead.noseRelX) / dtSec, -3, 3)
  }

  const bsMap = new Map<string, number>()
  for (const cat of input.blendshapes ?? []) {
    if (cat?.categoryName && Number.isFinite(cat.score)) {
      bsMap.set(cat.categoryName, cat.score)
    }
  }

  let browRaise = 0
  if (bsMap.has('browInnerUp') || bsMap.has('browDownLeft')) {
    const up =
      (bsMap.get('browInnerUp') ?? 0) * 0.5 +
      (bsMap.get('browOuterUpLeft') ?? 0) * 0.25 +
      (bsMap.get('browOuterUpRight') ?? 0) * 0.25
    const down = ((bsMap.get('browDownLeft') ?? 0) + (bsMap.get('browDownRight') ?? 0)) * 0.5
    browRaise = clamp((up - down) * 1.4, -1, 1)
  } else if (isValidPt(pts[65]) && isValidPt(pts[159])) {
    const span = Math.abs(pts[159].y - pts[65].y) / eyeDist
    browRaise = clamp((span - 0.19) * 6.0, -1, 1)
  }

  let mouthOpen = 0
  if (bsMap.has('jawOpen')) {
    mouthOpen = clamp(bsMap.get('jawOpen') ?? 0, 0, 1)
  } else if (isValidPt(pts[13]) && isValidPt(pts[14])) {
    const lipGap = Math.hypot(pts[14].x - pts[13].x, pts[14].y - pts[13].y) / eyeDist
    mouthOpen = clamp(lipGap * 2.5, 0, 1)
  }

  return {
    nms: {
      brow_raise: Number(browRaise.toFixed(4)),
      head_nod_vel: Number(headNodVel.toFixed(4)),
      head_shake_vel: Number(headShakeVel.toFixed(4)),
      mouth_open: Number(mouthOpen.toFixed(4)),
      confidence: 0.9,
    },
    nextHead: currentHead,
  }
}
