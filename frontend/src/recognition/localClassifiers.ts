import type { Alternative, DetectedHandPublic, GestureRef, HandInfo, Prediction, RecognitionEngineName } from '../lib/types'
import {
  extractLandmarkFeatures,
  isHandTooSmall,
  landmarkBoundingBox,
  LandmarkValidationError,
  type NormalizedHandFeatures,
} from './landmarkFeatures'

export interface CoreGestureSpec extends GestureRef {
  limitations: string
}

export const CORE_LANDMARK_SPECS: Record<string, CoreGestureSpec> = {
  open_palm: {
    id: 'open_palm',
    label: 'Open Palm',
    display: 'HELLO',
    kind: 'word',
    meaning: 'HELLO',
    limitations: 'Fingers must be visibly separated; pressed fingers lower spread confidence.',
  },
  closed_fist: {
    id: 'closed_fist',
    label: 'Closed Fist',
    display: 'STOP',
    kind: 'word',
    meaning: 'STOP',
    limitations: 'Extreme side-on angles that hide curled fingertips reduce landmark stability.',
  },
  thumbs_up: {
    id: 'thumbs_up',
    label: 'Thumbs Up',
    display: 'YES',
    kind: 'word',
    meaning: 'YES',
    limitations: 'Orientation-dependent: thumb must point clearly upward in image coordinates.',
  },
  thumbs_down: {
    id: 'thumbs_down',
    label: 'Thumbs Down',
    display: 'NO',
    kind: 'word',
    meaning: 'NO',
    limitations: 'Orientation-dependent: thumb must point clearly downward in image coordinates.',
  },
  ok_sign: {
    id: 'ok_sign',
    label: 'OK Sign',
    display: 'OK',
    kind: 'word',
    meaning: 'OK',
    limitations: 'Requires visible thumb-index tip proximity.',
  },
  peace_sign: {
    id: 'peace_sign',
    label: 'Peace / Two',
    display: 'PEACE',
    kind: 'word',
    meaning: 'PEACE',
    limitations: 'Keeping index and middle pressed together lowers separation score.',
  },
  pointing_index: {
    id: 'pointing_index',
    label: 'Pointing Index',
    display: 'ATTENTION',
    kind: 'word',
    meaning: 'ATTENTION',
    limitations: 'Pointing straight into the lens foreshortens the index finger.',
  },
  three_fingers: {
    id: 'three_fingers',
    label: 'Three Fingers',
    display: 'THREE',
    kind: 'word',
    meaning: 'THREE',
    limitations: 'Requires thumb tucked to stay distinct from OK Sign.',
  },
  four_fingers: {
    id: 'four_fingers',
    label: 'Four Fingers',
    display: 'FOUR',
    kind: 'word',
    meaning: 'FOUR',
    limitations: 'Thumb must be tucked inward to distinguish from Open Palm.',
  },
  i_love_you: {
    id: 'i_love_you',
    label: 'ILY Sign',
    display: 'I LOVE YOU',
    kind: 'word',
    meaning: 'I LOVE YOU',
    limitations: 'Middle and ring fingers must stay visibly curled.',
  },
  call_me: {
    id: 'call_me',
    label: 'Call / Shaka',
    display: 'CALL',
    kind: 'word',
    meaning: 'CALL',
    limitations: 'Partially curled pinky may overlap with closed fist.',
  },
  l_sign: {
    id: 'l_sign',
    label: 'L Shape',
    display: ' ',
    kind: 'control',
    meaning: 'Insert a space',
    limitations: 'Acts as a word separator when composing phrases.',
  },
}

export interface ClassificationOutput {
  gestureId: string | null
  confidence: number
  margin: number
  topCandidates: Array<{
    gestureId: string
    displayName: string
    meaning: string
    score: number
    probability: number
  }>
  rejected: boolean
  rejectionReason: string | null
}

function extMatch(val: number, targetExtended: boolean): number {
  if (targetExtended) {
    return Math.max(0, Math.min(1, (val - 0.32) / 0.42))
  }
  return Math.max(0, Math.min(1, (0.68 - val) / 0.42))
}

function rangeScore(val: number, low: number, high: number): number {
  if (low <= val && val <= high) return 1.0
  const span = Math.max(0.15, (high - low) * 0.5)
  if (val < low) return Math.max(0, 1.0 - (low - val) / span)
  return Math.max(0, 1.0 - (val - high) / span)
}

function conjunctive(terms: readonly number[]): number {
  let sum = 0
  let minVal = Infinity
  for (const t of terms) {
    sum += t
    if (t < minVal) minVal = t
  }
  return 0.55 * (sum / terms.length) + 0.45 * minVal
}

/**
 * Deterministic baseline static rule classifier matching Python `LandmarkCoreClassifier`.
 * Serves as Syne's offline transitional static baseline while learned multimodal/ONNX
 * language-pack models plug into `LocalPackRuntimeAdapter`.
 */
export class LandmarkCoreLocalClassifier {
  constructor(
    public readonly minConfidence = 0.62,
    public readonly minMargin = 0.14,
  ) {}

  predict(
    features: NormalizedHandFeatures,
    overrides?: { minConfidence?: number; minMargin?: number },
  ): ClassificationOutput {
    const confGate = overrides?.minConfidence ?? this.minConfidence
    const marginGate = overrides?.minMargin ?? this.minMargin
    const { thumb: t, index: i, middle: m, ring: r, pinky: p } = features.fingerExtension

    const rawScores: Record<string, number> = {}

    const spreadOk = rangeScore(features.fingerSpreadRatio, 0.15, 1.25)
    rawScores.open_palm = conjunctive([
      extMatch(t, true),
      extMatch(i, true),
      extMatch(m, true),
      extMatch(r, true),
      extMatch(p, true),
      spreadOk,
    ])

    const thumbTucked = rangeScore(t, 0.0, 0.55)
    const thumbNotVertical =
      t < 0.45 ? 1.0 : rangeScore(Math.abs(features.thumbVerticalScore), 0.0, 0.62)
    rawScores.closed_fist = conjunctive([
      thumbTucked,
      thumbNotVertical,
      extMatch(i, false),
      extMatch(m, false),
      extMatch(r, false),
      extMatch(p, false),
    ])

    const upScore = Math.max(0, Math.min(1, (features.thumbVerticalScore - 0.35) / 0.45))
    rawScores.thumbs_up = conjunctive([
      extMatch(t, true),
      upScore,
      extMatch(i, false),
      extMatch(m, false),
      extMatch(r, false),
      extMatch(p, false),
    ])

    const downScore = Math.max(0, Math.min(1, (-features.thumbVerticalScore - 0.35) / 0.45))
    rawScores.thumbs_down = conjunctive([
      extMatch(t, true),
      downScore,
      extMatch(i, false),
      extMatch(m, false),
      extMatch(r, false),
      extMatch(p, false),
    ])

    const pinchOk = Math.max(0, Math.min(1, (0.46 - features.thumbIndexPinchRatio) / 0.26))
    const indexLooped = rangeScore(i, 0.0, 0.72)
    rawScores.ok_sign = conjunctive([
      pinchOk,
      indexLooped,
      extMatch(m, true),
      extMatch(r, true),
      extMatch(p, true),
    ])

    const vSep = Math.max(0, Math.min(1, (features.indexMiddleSepRatio - 0.18) / 0.24))
    rawScores.peace_sign = conjunctive([
      extMatch(t, false),
      extMatch(i, true),
      extMatch(m, true),
      extMatch(r, false),
      extMatch(p, false),
      vSep,
    ])

    rawScores.pointing_index = conjunctive([
      extMatch(t, false),
      extMatch(i, true),
      extMatch(m, false),
      extMatch(r, false),
      extMatch(p, false),
    ])

    rawScores.three_fingers = conjunctive([
      extMatch(t, false),
      extMatch(i, true),
      extMatch(m, true),
      extMatch(r, true),
      extMatch(p, false),
    ])

    const fourThumbTucked = rangeScore(t, 0.0, 0.44)
    rawScores.four_fingers = conjunctive([
      fourThumbTucked,
      extMatch(i, true),
      extMatch(m, true),
      extMatch(r, true),
      extMatch(p, true),
    ])

    rawScores.i_love_you = conjunctive([
      extMatch(t, true),
      extMatch(i, true),
      extMatch(m, false),
      extMatch(r, false),
      extMatch(p, true),
    ])

    rawScores.call_me = conjunctive([
      extMatch(t, true),
      extMatch(i, false),
      extMatch(m, false),
      extMatch(r, false),
      extMatch(p, true),
    ])

    const lOpen = Math.max(0, Math.min(1, (features.thumbIndexPinchRatio - 0.55) / 0.4))
    rawScores.l_sign = conjunctive([
      extMatch(t, true),
      extMatch(i, true),
      lOpen,
      extMatch(m, false),
      extMatch(r, false),
      extMatch(p, false),
    ])

    const ordered = Object.entries(rawScores).sort((a, b) => b[1] - a[1])
    const [topId, topRaw] = ordered[0]
    const secondRaw = ordered[1][1]
    const margin = topRaw - secondRaw

    const logits = [...ordered.map(([, s]) => s), 0.55].map((v) => v * 10.0)
    const maxLogit = Math.max(...logits)
    const exps = logits.map((v) => Math.exp(v - maxLogit))
    const expSum = exps.reduce((acc, v) => acc + v, 0)
    const probs = exps.map((v) => v / expSum)

    const calibratedTopProb = probs[0]
    const calibratedSecondProb = probs[1]
    const calibratedMargin = calibratedTopProb - calibratedSecondProb

    const candidates = ordered.slice(0, 4).map(([gid, score], idx) => {
      const spec = CORE_LANDMARK_SPECS[gid]
      return {
        gestureId: gid,
        displayName: spec.label,
        meaning: spec.meaning,
        score: Number(score.toFixed(4)),
        probability: Number(probs[idx].toFixed(4)),
      }
    })

    if (topRaw < 0.72 || calibratedTopProb < confGate) {
      return {
        gestureId: null,
        confidence: Number(Math.min(topRaw, calibratedTopProb).toFixed(4)),
        margin: Number(margin.toFixed(4)),
        topCandidates: candidates,
        rejected: true,
        rejectionReason: 'unsupported_or_low_confidence',
      }
    }

    if (margin < 0.08 || calibratedMargin < marginGate) {
      return {
        gestureId: null,
        confidence: Number(calibratedTopProb.toFixed(4)),
        margin: Number(calibratedMargin.toFixed(4)),
        topCandidates: candidates,
        rejected: true,
        rejectionReason: 'ambiguous_margin',
      }
    }

    return {
      gestureId: topId,
      confidence: Number(calibratedTopProb.toFixed(4)),
      margin: Number(calibratedMargin.toFixed(4)),
      topCandidates: candidates,
      rejected: false,
      rejectionReason: null,
    }
  }
}

export interface LocalDetectedHandInput {
  landmarks: readonly (readonly [number, number, number])[]
  handedness: 'Left' | 'Right'
  score: number
}

export interface LocalFrameInferenceInput {
  hands: LocalDetectedHandInput[]
  frameWidth: number
  frameHeight: number
  detectMs: number
  source: 'frame' | 'image' | 'sequence'
  engine?: RecognitionEngineName
  mirrored?: boolean
}

export interface LocalInferenceAdapter {
  readonly id: string
  readonly version: string
  readonly engine: RecognitionEngineName
  readonly engineType: string
  predictFrame(input: LocalFrameInferenceInput): Prediction
}

export function buildNoHandLocalPrediction(input: {
  frameWidth: number
  frameHeight: number
  detectMs: number
  source: 'frame' | 'image' | 'sequence'
  engine: RecognitionEngineName
  modelId: string
}): Prediction {
  return {
    status: 'no_hand',
    gesture: null,
    confidence: 0,
    margin: 0,
    rejection: { reason: 'no_hand_detected', confidenceAccepted: false },
    alternatives: [],
    hand: { detected: false, count: 0, handedness: null, score: 0, bbox: null, tooSmall: false, hands: [] },
    frame: { width: input.frameWidth, height: input.frameHeight },
    timing: {
      detect: Number(input.detectMs.toFixed(2)),
      classify: 0,
      total: Number(input.detectMs.toFixed(2)),
    },
    source: input.source,
    model: {
      id: input.modelId,
      version: '1.0.0',
      engine: input.engine,
      engineType: 'on_device_wasm_local',
      usable: true,
      trained: false,
      calibrated: false,
    },
  }
}

export class LocalLandmarkCoreRuntime implements LocalInferenceAdapter {
  readonly id = 'syne-local-landmark-core-v1'
  readonly version = '1.0.0'
  readonly engine: RecognitionEngineName = 'landmark_core'
  readonly engineType = 'on_device_wasm_local'
  private readonly classifier = new LandmarkCoreLocalClassifier()

  predictFrame(input: LocalFrameInferenceInput): Prediction {
    const classifyStart = typeof performance !== 'undefined' ? performance.now() : Date.now()

    if (!input.hands.length) {
      return buildNoHandLocalPrediction({
        frameWidth: input.frameWidth,
        frameHeight: input.frameHeight,
        detectMs: input.detectMs,
        source: input.source,
        engine: this.engine,
        modelId: this.id,
      })
    }

    const publicHands: DetectedHandPublic[] = input.hands.map((h) => ({
      handedness: h.handedness,
      score: Number(h.score.toFixed(4)),
      bbox: landmarkBoundingBox(h.landmarks),
      tooSmall: isHandTooSmall(h.landmarks),
      landmarks: h.landmarks.map(([x, y]) => [x, y]),
      landmarks3d: h.landmarks.map(([x, y, z]) => [x, y, z]),
    }))

    const primary = input.hands[0]
    const primaryBox = publicHands[0].bbox
    const tooSmall = publicHands[0].tooSmall
    const handInfo: HandInfo = {
      detected: true,
      count: input.hands.length,
      handedness: primary.handedness,
      score: Number(primary.score.toFixed(4)),
      bbox: primaryBox,
      tooSmall,
      landmarks: publicHands[0].landmarks,
      hands: publicHands,
    }

    const aspectRatio = input.frameHeight > 0 ? input.frameWidth / input.frameHeight : 1.0
    const classifyEnd = () =>
      Number(Math.max(0.05, (typeof performance !== 'undefined' ? performance.now() : Date.now()) - classifyStart).toFixed(2))

    if (tooSmall) {
      const classifyMs = classifyEnd()
      return {
        status: 'uncertain',
        gesture: null,
        confidence: 0,
        margin: 0,
        rejection: { reason: 'hand_too_small', confidenceAccepted: false },
        alternatives: [],
        hand: handInfo,
        frame: { width: input.frameWidth, height: input.frameHeight },
        timing: {
          detect: Number(input.detectMs.toFixed(2)),
          classify: classifyMs,
          total: Number((input.detectMs + classifyMs).toFixed(2)),
        },
        source: input.source,
        model: {
          id: this.id,
          version: this.version,
          engine: this.engine,
          engineType: this.engineType,
          usable: true,
          trained: false,
          calibrated: false,
        },
      }
    }

    let features: NormalizedHandFeatures
    try {
      features = extractLandmarkFeatures(primary.landmarks, primary.handedness, aspectRatio)
    } catch (err) {
      const classifyMs = classifyEnd()
      const msg = err instanceof LandmarkValidationError ? 'invalid_landmarks' : 'classification_failed'
      return {
        status: 'uncertain',
        gesture: null,
        confidence: 0,
        margin: 0,
        rejection: { reason: msg, confidenceAccepted: false },
        alternatives: [],
        hand: handInfo,
        frame: { width: input.frameWidth, height: input.frameHeight },
        timing: {
          detect: Number(input.detectMs.toFixed(2)),
          classify: classifyMs,
          total: Number((input.detectMs + classifyMs).toFixed(2)),
        },
        source: input.source,
        model: {
          id: this.id,
          version: this.version,
          engine: this.engine,
          engineType: this.engineType,
          usable: true,
          trained: false,
          calibrated: false,
        },
      }
    }

    const output = this.classifier.predict(features)
    const classifyMs = classifyEnd()
    const alternatives: Alternative[] = output.topCandidates.map((c) => {
      const spec = CORE_LANDMARK_SPECS[c.gestureId]
      return {
        ...spec,
        confidence: c.probability,
      }
    })

    const recognizedSpec = output.gestureId ? CORE_LANDMARK_SPECS[output.gestureId] : null
    return {
      status: !output.rejected && recognizedSpec ? 'recognized' : 'uncertain',
      gesture: !output.rejected && recognizedSpec ? recognizedSpec : null,
      confidence: output.confidence,
      margin: output.margin,
      rejection: {
        reason: output.rejectionReason,
        confidenceAccepted: !output.rejected && Boolean(recognizedSpec),
      },
      alternatives,
      hand: handInfo,
      frame: { width: input.frameWidth, height: input.frameHeight },
      timing: {
        detect: Number(input.detectMs.toFixed(2)),
        classify: classifyMs,
        total: Number((input.detectMs + classifyMs).toFixed(2)),
      },
      source: input.source,
      model: {
        id: this.id,
        version: this.version,
        engine: this.engine,
        engineType: this.engineType,
        usable: true,
        trained: false,
        calibrated: false,
      },
    }
  }
}

export const defaultLocalRuntime = new LocalLandmarkCoreRuntime()
