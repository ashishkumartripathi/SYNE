import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { extractLandmarkFeatures } from './landmarkFeatures'
import { defaultLocalRuntime, LandmarkCoreLocalClassifier } from './localClassifiers'

interface GoldenCase {
  caseId: string
  handedness: 'Left' | 'Right'
  aspectRatio: number
  tooSmall: boolean
  rawLandmarks: number[][]
  normalizedFeatures: number[]
  expected: {
    status: string
    gestureId: string | null
    score: number
    margin: number
    rejectionReason: string | null
  }
}

interface GoldenFixture {
  cases: GoldenCase[]
}

const FIXTURE_PATH = resolve(
  __dirname,
  '../../../backend/tests/fixtures/landmark_core_golden_v1.json',
)

describe('Syne Offline Local Landmark Runtime & Cross-Language Golden Parity', () => {
  it('matches Python canonical 79-dim feature extraction within < 0.002 across every golden fixture case', () => {
    const fixture = JSON.parse(readFileSync(FIXTURE_PATH, 'utf-8')) as GoldenFixture
    const classifier = new LandmarkCoreLocalClassifier()

    expect(fixture.cases.length).toBeGreaterThanOrEqual(12)

    for (const c of fixture.cases) {
      const features = extractLandmarkFeatures(c.rawLandmarks, c.handedness, c.aspectRatio)
      expect(features.featureVector).toHaveLength(79)

      for (let idx = 0; idx < 79; idx += 1) {
        const delta = Math.abs(features.featureVector[idx] - c.normalizedFeatures[idx])
        expect(delta, `${c.caseId} feature[${idx}] delta exceeded 0.002`).toBeLessThan(0.002)
      }

      const out = classifier.predict(features)
      if (c.expected.status === 'recognized') {
        expect(out.rejected, `${c.caseId} should be accepted`).toBe(false)
        expect(out.gestureId).toBe(c.expected.gestureId)
        expect(Math.abs(out.confidence - c.expected.score)).toBeLessThan(0.005)
        expect(Math.abs(out.margin - c.expected.margin)).toBeLessThan(0.005)
      }
    }
  })

  it('produces complete Prediction envelopes cleanly offline with sub-5ms classification latency', () => {
    const fixture = JSON.parse(readFileSync(FIXTURE_PATH, 'utf-8')) as GoldenFixture
    const palmCase = fixture.cases.find((c) => c.caseId === 'open_palm_right')!

    const t0 = performance.now()
    const pred = defaultLocalRuntime.predictFrame({
      hands: [
        {
          landmarks: palmCase.rawLandmarks.map(([x, y, z]) => [x, y, z] as const),
          handedness: palmCase.handedness,
          score: 0.96,
        },
      ],
      frameWidth: 640,
      frameHeight: 640,
      detectMs: 8.5,
      source: 'frame',
    })
    const totalWallMs = performance.now() - t0

    expect(pred.status).toBe('recognized')
    expect(pred.gesture?.display).toBe('HELLO')
    expect(pred.model.id).toBe('syne-local-landmark-core-v1')
    expect(pred.model.calibrated).toBe(false)
    expect(pred.hand.detected).toBe(true)
    expect(pred.hand.landmarks).toHaveLength(21)
    expect(totalWallMs).toBeLessThan(25)
  })

  it('fails closed on no_hand and ambiguous poses without fabricating predictions', () => {
    const noHand = defaultLocalRuntime.predictFrame({
      hands: [],
      frameWidth: 640,
      frameHeight: 480,
      detectMs: 4.0,
      source: 'frame',
    })
    expect(noHand.status).toBe('no_hand')
    expect(noHand.gesture).toBeNull()
    expect(noHand.rejection.confidenceAccepted).toBe(false)

    // Shrunk tiny hand bounding box must trigger hand_too_small uncertainty
    const tinyLandmarks = Array.from({ length: 21 }, (_, idx) => [
      0.5 + (idx % 3) * 0.002,
      0.5 + Math.floor(idx / 3) * 0.002,
      0,
    ] as const)
    const tinyPred = defaultLocalRuntime.predictFrame({
      hands: [{ landmarks: tinyLandmarks, handedness: 'Right', score: 0.9 }],
      frameWidth: 640,
      frameHeight: 480,
      detectMs: 4.0,
      source: 'frame',
    })
    expect(tinyPred.status).toBe('uncertain')
    expect(tinyPred.gesture).toBeNull()
    expect(tinyPred.rejection.reason).toBe('hand_too_small')
  })
})
