import { FaceLandmarker, FilesetResolver, HandLandmarker, PoseLandmarker } from '@mediapipe/tasks-vision'
import type { Prediction } from '../lib/types'
import { defaultLocalRuntime, type LocalDetectedHandInput } from './localClassifiers'
import { LocalContinuousEngine, type ContinuousStepOutput } from './temporalEngine'
import { DEFAULT_STATIC_DWELL_MS, type SignLanguageCode } from './linguisticTranslator'
import type { PersonalShortcutRecord } from '../shortcuts/personalShortcuts'
import {
  extractNonManualFromFace,
  extractPoseAnchorsFromLandmarks,
  type HeadPoseSample,
  type HolisticModalityAudit,
  type NonManualSignalPayload,
  type PoseAnchorObservationPayload,
} from './holisticExtractors'

export type LocalVisionState = 'idle' | 'loading' | 'ready' | 'unavailable'

export interface HolisticFrameObservation {
  timestampMs: number
  frameWidth: number
  frameHeight: number
  hands: LocalDetectedHandInput[]
  pose: PoseAnchorObservationPayload | null
  nonManual: NonManualSignalPayload | null
  audit: HolisticModalityAudit
}

let cachedVideoLandmarker: HandLandmarker | null = null
let cachedImageLandmarker: HandLandmarker | null = null
let cachedPoseVideoLandmarker: PoseLandmarker | null = null
let cachedFaceVideoLandmarker: FaceLandmarker | null = null
let visionState: LocalVisionState = 'idle'
let lastInitError: string | null = null
let pendingInit: Promise<boolean> | null = null

const continuousEngine = new LocalContinuousEngine()
let latestObservedHands: LocalDetectedHandInput[] = []
let latestHolisticFrame: HolisticFrameObservation | null = null
let prevHeadSample: HeadPoseSample | null = null
let activeShortcuts: readonly PersonalShortcutRecord[] = []
let activeLanguageCode: SignLanguageCode = 'asl'
let activeStaticDwellMs = DEFAULT_STATIC_DWELL_MS
let lastContinuousStep: ContinuousStepOutput | null = null

export function configureLocalContinuousRuntime(opts: {
  language?: SignLanguageCode
  staticDwellMs?: number
  shortcuts?: readonly PersonalShortcutRecord[]
}): void {
  if (opts.language !== undefined) activeLanguageCode = opts.language
  if (opts.staticDwellMs !== undefined) activeStaticDwellMs = opts.staticDwellMs
  if (opts.shortcuts !== undefined) activeShortcuts = opts.shortcuts
}

export function getLatestObservedLocalHands(): LocalDetectedHandInput[] {
  return latestObservedHands
}

export function getLatestHolisticObservation(): HolisticFrameObservation | null {
  return latestHolisticFrame
}

export function getLastContinuousStep(): ContinuousStepOutput | null {
  return lastContinuousStep
}

export function resetLocalContinuousRuntime(): void {
  continuousEngine.reset()
  lastContinuousStep = null
  prevHeadSample = null
}

export function getLocalVisionState(): {
  state: LocalVisionState
  error: string | null
  poseReady: boolean
  faceReady: boolean
} {
  return {
    state: visionState,
    error: lastInitError,
    poseReady: Boolean(cachedPoseVideoLandmarker),
    faceReady: Boolean(cachedFaceVideoLandmarker),
  }
}

function canAttemptLocalWasm(): boolean {
  if (typeof window === 'undefined' || typeof document === 'undefined') return false
  if (typeof WebAssembly === 'undefined') return false
  // Headless JSDOM environments expose navigator.userAgent containing jsdom and lack WebGL/WASM worker runtime.
  if (typeof navigator !== 'undefined' && /jsdom/i.test(navigator.userAgent)) return false
  return true
}

export async function ensureLocalVisionReady(): Promise<boolean> {
  if (cachedVideoLandmarker) return true
  if (visionState === 'unavailable') return false
  if (pendingInit) return pendingInit

  if (!canAttemptLocalWasm()) {
    visionState = 'unavailable'
    lastInitError = 'On-device WASM vision unavailable in headless environment.'
    return false
  }

  visionState = 'loading'
  pendingInit = (async () => {
    try {
      const vision = await FilesetResolver.forVisionTasks('/mediapipe/wasm')
      cachedVideoLandmarker = await HandLandmarker.createFromOptions(vision, {
        baseOptions: {
          modelAssetPath: '/mediapipe/hand_landmarker.task',
          delegate: 'CPU',
        },
        runningMode: 'VIDEO',
        numHands: 2,
        minHandDetectionConfidence: 0.55,
        minHandPresenceConfidence: 0.5,
        minTrackingConfidence: 0.5,
      })
      cachedImageLandmarker = await HandLandmarker.createFromOptions(vision, {
        baseOptions: {
          modelAssetPath: '/mediapipe/hand_landmarker.task',
          delegate: 'CPU',
        },
        runningMode: 'IMAGE',
        numHands: 2,
        minHandDetectionConfidence: 0.55,
      })

      // Initialize PoseLandmarker & FaceLandmarker gracefully without breaking core hand detection
      try {
        cachedPoseVideoLandmarker = await PoseLandmarker.createFromOptions(vision, {
          baseOptions: {
            modelAssetPath: '/mediapipe/pose_landmarker_lite.task',
            delegate: 'CPU',
          },
          runningMode: 'VIDEO',
          numPoses: 1,
          minPoseDetectionConfidence: 0.5,
          minPosePresenceConfidence: 0.5,
          minTrackingConfidence: 0.5,
        })
      } catch {
        cachedPoseVideoLandmarker = null
      }

      try {
        cachedFaceVideoLandmarker = await FaceLandmarker.createFromOptions(vision, {
          baseOptions: {
            modelAssetPath: '/mediapipe/face_landmarker.task',
            delegate: 'CPU',
          },
          runningMode: 'VIDEO',
          numFaces: 1,
          outputFaceBlendshapes: true,
          minFaceDetectionConfidence: 0.5,
          minFacePresenceConfidence: 0.5,
          minTrackingConfidence: 0.5,
        })
      } catch {
        cachedFaceVideoLandmarker = null
      }

      visionState = 'ready'
      lastInitError = null
      return true
    } catch (err) {
      visionState = 'unavailable'
      lastInitError = err instanceof Error ? err.message : 'Unable to load offline MediaPipe WASM engine.'
      return false
    } finally {
      pendingInit = null
    }
  })()

  return pendingInit
}

function toDetectedHands(result: ReturnType<HandLandmarker['detect']>): LocalDetectedHandInput[] {
  const landmarksList = result.landmarks ?? []
  const handednessList = result.handednesses ?? []
  const hands: LocalDetectedHandInput[] = []
  for (let i = 0; i < landmarksList.length; i += 1) {
    const rawPts = landmarksList[i]
    if (!rawPts || rawPts.length !== 21) continue
    const hCat = handednessList[i]?.[0]
    const rawLabel = hCat?.categoryName ?? hCat?.displayName ?? 'Right'
    const handedness: 'Left' | 'Right' = rawLabel.toLowerCase().startsWith('l') ? 'Left' : 'Right'
    const score = typeof hCat?.score === 'number' ? hCat.score : 0.9
    const tuples = rawPts.map((p) => [p.x, p.y, p.z] as readonly [number, number, number])
    hands.push({ landmarks: tuples, handedness, score })
  }
  return hands
}

export async function recognizeVideoFrameLocally(
  video: HTMLVideoElement,
  timestampMs: number,
  mirrored = false,
): Promise<Prediction | null> {
  const ok = await ensureLocalVisionReady()
  if (!ok || !cachedVideoLandmarker) return null

  const tFrameStart = performance.now()
  const res = cachedVideoLandmarker.detectForVideo(video, timestampMs)
  const handsLatencyMs = performance.now() - tFrameStart
  const hands = toDetectedHands(res)
  latestObservedHands = hands
  void mirrored

  let faceLatencyMs = 0
  let faceLandmarks: ReturnType<FaceLandmarker['detectForVideo']>['faceLandmarks'][number] | undefined
  let blendshapes: ReturnType<FaceLandmarker['detectForVideo']>['faceBlendshapes'][number]['categories'] | undefined
  if (cachedFaceVideoLandmarker) {
    const tFace0 = performance.now()
    const faceRes = cachedFaceVideoLandmarker.detectForVideo(video, timestampMs)
    faceLatencyMs = performance.now() - tFace0
    faceLandmarks = faceRes.faceLandmarks?.[0]
    blendshapes = faceRes.faceBlendshapes?.[0]?.categories
  }

  let poseLatencyMs = 0
  let poseLandmarks: ReturnType<PoseLandmarker['detectForVideo']>['landmarks'][number] | undefined
  if (cachedPoseVideoLandmarker) {
    const tPose0 = performance.now()
    const poseRes = cachedPoseVideoLandmarker.detectForVideo(video, timestampMs)
    poseLatencyMs = performance.now() - tPose0
    poseLandmarks = poseRes.landmarks?.[0]
  }

  const combinedLatencyMs = performance.now() - tFrameStart
  const pose = extractPoseAnchorsFromLandmarks(poseLandmarks, faceLandmarks)
  const { nms, nextHead } = extractNonManualFromFace({
    faceLandmarks,
    blendshapes,
    timestampMs,
    prevHead: prevHeadSample,
  })
  if (nextHead) {
    prevHeadSample = nextHead
  }

  const syncSkewMs = Number(Math.max(0, combinedLatencyMs - handsLatencyMs).toFixed(2))
  const audit: HolisticModalityAudit = {
    handsObserved: hands.length > 0,
    poseObserved: pose !== null,
    faceObserved: nms !== null,
    handsLatencyMs: Number(handsLatencyMs.toFixed(2)),
    poseLatencyMs: Number(poseLatencyMs.toFixed(2)),
    faceLatencyMs: Number(faceLatencyMs.toFixed(2)),
    combinedLatencyMs: Number(combinedLatencyMs.toFixed(2)),
    syncSkewMs,
  }
  latestHolisticFrame = {
    timestampMs,
    frameWidth: video.videoWidth || 640,
    frameHeight: video.videoHeight || 480,
    hands,
    pose,
    nonManual: nms,
    audit,
  }

  const step = continuousEngine.evaluateFrame({
    hands,
    frameWidth: video.videoWidth || 640,
    frameHeight: video.videoHeight || 480,
    timestampMs,
    detectMs: combinedLatencyMs,
    source: 'frame',
    language: activeLanguageCode,
    staticDwellMs: activeStaticDwellMs,
    shortcuts: activeShortcuts,
  })
  lastContinuousStep = step
  return step.prediction
}

export async function recognizeImageFileLocally(file: File): Promise<Prediction | null> {
  const ok = await ensureLocalVisionReady()
  if (!ok || !cachedImageLandmarker) return null

  const url = URL.createObjectURL(file)
  try {
    const img = new Image()
    img.src = url
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve()
      img.onerror = () => reject(new Error('Could not decode uploaded image locally.'))
    })
    const t0 = performance.now()
    const res = cachedImageLandmarker.detect(img)
    const detectMs = performance.now() - t0
    const hands = toDetectedHands(res)
    return defaultLocalRuntime.predictFrame({
      hands,
      frameWidth: img.naturalWidth || 640,
      frameHeight: img.naturalHeight || 480,
      detectMs,
      source: 'image',
    })
  } finally {
    URL.revokeObjectURL(url)
  }
}

export function disposeLocalVision(): void {
  cachedVideoLandmarker?.close()
  cachedImageLandmarker?.close()
  cachedPoseVideoLandmarker?.close()
  cachedFaceVideoLandmarker?.close()
  cachedVideoLandmarker = null
  cachedImageLandmarker = null
  cachedPoseVideoLandmarker = null
  cachedFaceVideoLandmarker = null
  latestHolisticFrame = null
  prevHeadSample = null
  visionState = 'idle'
}
