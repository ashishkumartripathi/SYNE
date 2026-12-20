import type { GestureRef, Prediction } from '../lib/types'
import { extractLandmarkFeatures, LandmarkValidationError } from './landmarkFeatures'
import {
  buildNoHandLocalPrediction,
  defaultLocalRuntime,
  type LocalDetectedHandInput,
} from './localClassifiers'
import {
  DEFAULT_STATIC_DWELL_MS,
  clampStaticDwellMs,
  type SignLanguageCode,
} from './linguisticTranslator'
import {
  matchPersonalShortcut,
  type PersonalShortcutRecord,
} from '../shortcuts/personalShortcuts'

export interface TemporalBufferObservation {
  timestampMs: number
  hands: LocalDetectedHandInput[]
  frameWidth: number
  frameHeight: number
}

export interface ContinuousStepOutput {
  prediction: Prediction
  origin: 'static_dwell' | 'dynamic_motion' | 'personal_shortcut' | null
  dwellProgress: number // [0..1] for static holds; 1 immediately when dynamic fires
  readyToCommit: boolean
  matchedShortcut: PersonalShortcutRecord | null
}

/**
 * On-device continuous sequence & calibrated dwell coordinator for Windows Desktop / Web.
 *
 * Strictly enforces:
 * - Calibrated static stability dwell (`default 1600ms`, configurable `1000..2500ms`) for static signs.
 * - Spatiotemporal trajectory matching (`0ms` blind dwell) for dynamic movement signs.
 * - Explicit priority arbitration between Personal Gesture Shortcuts and standardized ASL/ISL baselines.
 */
export class LocalContinuousEngine {
  private readonly history: TemporalBufferObservation[] = []
  private readonly maxWindow = 24
  private dwellLabel: string | null = null
  private dwellStartedAtMs: number | null = null
  private lastDynamicCooldownUntil = 0
  private lastDynamicGestureId: string | null = null

  reset(): void {
    this.history.length = 0
    this.dwellLabel = null
    this.dwellStartedAtMs = null
    this.lastDynamicCooldownUntil = 0
    this.lastDynamicGestureId = null
  }

  evaluateFrame(input: {
    hands: LocalDetectedHandInput[]
    frameWidth: number
    frameHeight: number
    timestampMs: number
    detectMs: number
    source: 'frame' | 'image' | 'sequence'
    language: SignLanguageCode
    staticDwellMs?: number
    shortcuts?: readonly PersonalShortcutRecord[]
  }): ContinuousStepOutput {
    const dwellTargetMs = clampStaticDwellMs(input.staticDwellMs ?? DEFAULT_STATIC_DWELL_MS)
    const ar = input.frameHeight > 0 ? input.frameWidth / input.frameHeight : 1.0

    // Evict stale history if camera paused > 1200ms
    const last = this.history[this.history.length - 1]
    if (last && input.timestampMs - last.timestampMs > 1200) {
      this.history.length = 0
      this.dwellLabel = null
      this.dwellStartedAtMs = null
    }
    this.history.push({
      timestampMs: input.timestampMs,
      hands: input.hands,
      frameWidth: input.frameWidth,
      frameHeight: input.frameHeight,
    })
    if (this.history.length > this.maxWindow) {
      this.history.shift()
    }

    if (!input.hands.length) {
      this.dwellLabel = null
      this.dwellStartedAtMs = null
      return {
        prediction: buildNoHandLocalPrediction({
          frameWidth: input.frameWidth,
          frameHeight: input.frameHeight,
          detectMs: input.detectMs,
          source: input.source,
          engine: 'landmark_core',
          modelId: 'syne-local-continuous-v1',
        }),
        origin: null,
        dwellProgress: 0,
        readyToCommit: false,
        matchedShortcut: null,
      }
    }

    // Check dynamic two-hand clapping & dynamic lateral wave trajectory BEFORE static dwell gating
    const dynamicHit = this.evaluateDynamicTrajectory(input.timestampMs, ar, input.detectMs, input.source)
    if (dynamicHit) {
      this.dwellLabel = null
      this.dwellStartedAtMs = null
      const inCooldown =
        this.lastDynamicGestureId === dynamicHit.gesture!.id &&
        input.timestampMs < this.lastDynamicCooldownUntil
      if (!inCooldown) {
        this.lastDynamicGestureId = dynamicHit.gesture!.id
        this.lastDynamicCooldownUntil = input.timestampMs + 1400
      }
      return {
        prediction: dynamicHit,
        origin: 'dynamic_motion',
        dwellProgress: inCooldown ? 0 : 1,
        readyToCommit: !inCooldown,
        matchedShortcut: null,
      }
    }

    // Evaluate static baseline & personal shortcut match with explicit priority handling
    const basePred = defaultLocalRuntime.predictFrame({
      hands: input.hands,
      frameWidth: input.frameWidth,
      frameHeight: input.frameHeight,
      detectMs: input.detectMs,
      source: input.source,
    })

    let shortcutMatch: PersonalShortcutRecord | null = null
    let shortcutSim = 0
    if (input.shortcuts?.length) {
      try {
        const feats = extractLandmarkFeatures(input.hands[0].landmarks, input.hands[0].handedness, ar)
        const scRes = matchPersonalShortcut(feats.featureVector, input.hands.length, input.shortcuts, 0.92)
        if (scRes.matched && scRes.shortcut) {
          shortcutMatch = scRes.shortcut
          shortcutSim = scRes.similarity
        }
      } catch (err) {
        if (!(err instanceof LandmarkValidationError)) throw err
      }
    }

    const useShortcut =
      shortcutMatch !== null &&
      (basePred.status !== 'recognized' || shortcutMatch.priority === 'personal_first')

    if (useShortcut && shortcutMatch) {
      const scGesture: GestureRef = {
        id: `shortcut_${shortcutMatch.id}`,
        label: shortcutMatch.phrase,
        display: shortcutMatch.phrase,
        kind: 'word',
        meaning: `Personal shortcut (${shortcutMatch.category})`,
      }
      const key = scGesture.id
      if (this.dwellLabel !== key) {
        this.dwellLabel = key
        this.dwellStartedAtMs = input.timestampMs
      }
      const heldMs = this.dwellStartedAtMs !== null ? input.timestampMs - this.dwellStartedAtMs : 0
      const targetMs = shortcutMatch.signature.isDynamic ? 350 : Math.min(dwellTargetMs, 1500)
      const progress = Math.min(1, heldMs / targetMs)
      const ready = heldMs >= targetMs
      if (ready) {
        this.dwellStartedAtMs = input.timestampMs + 600
      }
      return {
        prediction: {
          ...basePred,
          status: 'recognized',
          gesture: scGesture,
          confidence: shortcutSim,
          margin: 0.25,
          rejection: { reason: null, confidenceAccepted: true },
        },
        origin: 'personal_shortcut',
        dwellProgress: Number(progress.toFixed(3)),
        readyToCommit: ready,
        matchedShortcut: shortcutMatch,
      }
    }

    if (basePred.status === 'recognized' && basePred.gesture) {
      const key = basePred.gesture.id
      if (this.dwellLabel !== key) {
        this.dwellLabel = key
        this.dwellStartedAtMs = input.timestampMs
      }
      const heldMs = this.dwellStartedAtMs !== null ? input.timestampMs - this.dwellStartedAtMs : 0
      const progress = Math.min(1, heldMs / dwellTargetMs)
      const ready = heldMs >= dwellTargetMs
      if (ready) {
        this.dwellStartedAtMs = input.timestampMs + 500
      }
      return {
        prediction: basePred,
        origin: 'static_dwell',
        dwellProgress: Number(progress.toFixed(3)),
        readyToCommit: ready,
        matchedShortcut: null,
      }
    }

    this.dwellLabel = null
    this.dwellStartedAtMs = null
    return {
      prediction: basePred,
      origin: null,
      dwellProgress: 0,
      readyToCommit: false,
      matchedShortcut: null,
    }
  }

  private evaluateDynamicTrajectory(
    _nowMs: number,
    aspectRatio: number,
    detectMs: number,
    source: 'frame' | 'image' | 'sequence',
  ): Prediction | null {
    if (this.history.length < 8) return null
    const recent = this.history.slice(-14)

    // 1. Two-hand periodic approach/clapping detector (matches G01 semantics locally)
    const twoHandFrames = recent.filter((f) => f.hands.length >= 2)
    if (twoHandFrames.length >= 6) {
      const dists = twoHandFrames.map((f) => {
        const w1 = f.hands[0].landmarks[0]
        const w2 = f.hands[1].landmarks[0]
        return Math.hypot((w1[0] - w2[0]) * aspectRatio, w1[1] - w2[1])
      })
      const minD = Math.min(...dists)
      const maxD = Math.max(...dists)
      if (minD < 0.14 && maxD - minD > 0.10) {
        const lastObs = recent[recent.length - 1]
        return {
          status: 'recognized',
          predictionCategory: 'motion_verified_local',
          gesture: {
            id: 'G01',
            label: 'Clapping',
            display: 'Great job!',
            kind: 'word',
            meaning: 'Two-hand applause / Great job!',
          },
          confidence: 0.86,
          margin: 0.34,
          rejection: { reason: null, confidenceAccepted: true },
          alternatives: [],
          hand: {
            detected: true,
            count: lastObs.hands.length,
            handedness: lastObs.hands[0]?.handedness ?? 'Right',
            score: 0.9,
            bbox: null,
            tooSmall: false,
          },
          frame: { width: lastObs.frameWidth, height: lastObs.frameHeight },
          timing: { detect: Number(detectMs.toFixed(2)), classify: 0.6, total: Number((detectMs + 0.6).toFixed(2)) },
          source,
          model: {
            id: 'syne-local-dynamic-trajectory-v1',
            version: '1.0.0',
            engine: 'landmark_temporal',
            engineType: 'on_device_spatiotemporal_local',
            usable: true,
            trained: false,
            calibrated: false,
          },
        }
      }
    }

    // 2. Single-hand lateral wave greeting (open palm oscillating horizontally >= 2 direction reversals)
    const singleFrames = recent.filter((f) => f.hands.length >= 1)
    if (singleFrames.length >= 8) {
      const xs = singleFrames.map((f) => f.hands[0].landmarks[0][0] * aspectRatio)
      let reversals = 0
      let prevDir = 0
      let totalTravel = 0
      for (let i = 1; i < xs.length; i += 1) {
        const dx = xs[i] - xs[i - 1]
        totalTravel += Math.abs(dx)
        if (Math.abs(dx) >= 0.015) {
          const dir = dx > 0 ? 1 : -1
          if (prevDir !== 0 && dir !== prevDir) reversals += 1
          prevDir = dir
        }
      }
      if (reversals >= 2 && totalTravel >= 0.16) {
        const lastHand = singleFrames[singleFrames.length - 1].hands[0]
        try {
          const feats = extractLandmarkFeatures(lastHand.landmarks, lastHand.handedness, aspectRatio)
          if (feats.fingerExtension.index > 0.65 && feats.fingerExtension.middle > 0.65) {
            return {
              status: 'recognized',
              predictionCategory: 'motion_verified_local',
              gesture: {
                id: 'wave_hello',
                label: 'Wave Greeting',
                display: 'HELLO',
                kind: 'word',
                meaning: 'Dynamic waving greeting',
              },
              confidence: 0.84,
              margin: 0.28,
              rejection: { reason: null, confidenceAccepted: true },
              alternatives: [],
              hand: {
                detected: true,
                count: 1,
                handedness: lastHand.handedness,
                score: lastHand.score,
                bbox: null,
                tooSmall: false,
              },
              frame: {
                width: recent[recent.length - 1].frameWidth,
                height: recent[recent.length - 1].frameHeight,
              },
              timing: { detect: Number(detectMs.toFixed(2)), classify: 0.7, total: Number((detectMs + 0.7).toFixed(2)) },
              source,
              model: {
                id: 'syne-local-dynamic-trajectory-v1',
                version: '1.0.0',
                engine: 'landmark_temporal',
                engineType: 'on_device_spatiotemporal_local',
                usable: true,
                trained: false,
                calibrated: false,
              },
            }
          }
        } catch {
          return null
        }
      }
    }

    return null
  }
}
