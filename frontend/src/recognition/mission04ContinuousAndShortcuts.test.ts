import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { LocalContinuousEngine } from './temporalEngine'
import { translateSequenceToFiveLayers, type SignedTokenEvent } from './linguisticTranslator'
import {
  PersonalShortcutStore,
  detectShortcutCollisions,
  extractSignatureFromFrames,
} from '../shortcuts/personalShortcuts'

const FIXTURE_PATH = resolve(
  __dirname,
  '../../../backend/tests/fixtures/landmark_core_golden_v1.json',
)

function loadGoldenPalmLandmarks(): Array<readonly [number, number, number]> {
  const fixture = JSON.parse(readFileSync(FIXTURE_PATH, 'utf-8')) as {
    cases: Array<{ caseId: string; rawLandmarks: number[][] }>
  }
  const palm = fixture.cases.find((c) => c.caseId === 'open_palm_right')!
  return palm.rawLandmarks.map(([x, y, z]) => [x, y, z] as const)
}

function loadGoldenFistLandmarks(): Array<readonly [number, number, number]> {
  const fixture = JSON.parse(readFileSync(FIXTURE_PATH, 'utf-8')) as {
    cases: Array<{ caseId: string; rawLandmarks: number[][] }>
  }
  const fist = fixture.cases.find((c) => c.caseId === 'closed_fist_right')!
  return fist.rawLandmarks.map(([x, y, z]) => [x, y, z] as const)
}

describe('Mission 04 On-Device Continuous Engine, Sentence Layer & Personal Shortcuts', () => {
  it('enforces calibrated static dwell (~1.6s) while allowing zero-dwell dynamic motion trajectories', () => {
    const engine = new LocalContinuousEngine()
    const palm = loadGoldenPalmLandmarks()

    // Static hold at 100ms, 900ms (still holding), then 1750ms (>= 1600ms -> ready)
    const step1 = engine.evaluateFrame({
      hands: [{ landmarks: palm, handedness: 'Right', score: 0.95 }],
      frameWidth: 640,
      frameHeight: 480,
      timestampMs: 100,
      detectMs: 4,
      source: 'frame',
      language: 'asl',
      staticDwellMs: 1600,
    })
    expect(step1.origin).toBe('static_dwell')
    expect(step1.readyToCommit).toBe(false)

    const step2 = engine.evaluateFrame({
      hands: [{ landmarks: palm, handedness: 'Right', score: 0.95 }],
      frameWidth: 640,
      frameHeight: 480,
      timestampMs: 900,
      detectMs: 4,
      source: 'frame',
      language: 'asl',
      staticDwellMs: 1600,
    })
    expect(step2.dwellProgress).toBeGreaterThanOrEqual(0.49)
    expect(step2.readyToCommit).toBe(false)

    const step3 = engine.evaluateFrame({
      hands: [{ landmarks: palm, handedness: 'Right', score: 0.95 }],
      frameWidth: 640,
      frameHeight: 480,
      timestampMs: 1750,
      detectMs: 4,
      source: 'frame',
      language: 'asl',
      staticDwellMs: 1600,
    })
    expect(step3.readyToCommit).toBe(true)
    expect(step3.prediction.gesture?.display).toBe('HELLO')

    // Dynamic lateral wave motion across 9 short frames (500ms total < 1600ms dwell) commits via dynamic_motion
    engine.reset()
    const xShifts = [-0.08, -0.02, 0.06, 0.11, 0.04, -0.05, -0.10, -0.03, 0.07]
    let waveReady = false
    let waveOrigin: string | null = null
    xShifts.forEach((dx, idx) => {
      const shifted = palm.map(([x, y, z]) => [x + dx, y, z] as const)
      const out = engine.evaluateFrame({
        hands: [{ landmarks: shifted, handedness: 'Right', score: 0.95 }],
        frameWidth: 640,
        frameHeight: 480,
        timestampMs: 100 + idx * 55,
        detectMs: 4,
        source: 'frame',
        language: 'asl',
        staticDwellMs: 1600,
      })
      if (out.readyToCommit) {
        waveReady = true
        waveOrigin = out.origin
      }
    })
    expect(waveReady).toBe(true)
    expect(waveOrigin).toBe('dynamic_motion')
  })

  it('keeps ASL and ISL translation rules distinct and blocks uncertain tokens', () => {
    const aslEvents: SignedTokenEvent[] = [
      {
        tokenId: 'a1', gloss: 'TODAY', displayText: 'TODAY', kind: 'word',
        origin: 'dynamic_motion', confidence: 0.91, timestampMs: 100, language: 'asl',
      },
      {
        tokenId: 'a2', gloss: 'NAME', displayText: 'NAME', kind: 'word',
        origin: 'dynamic_motion', confidence: 0.90, timestampMs: 400, language: 'asl',
      },
      {
        tokenId: 'a3', gloss: 'ME', displayText: 'ME', kind: 'word',
        origin: 'static_dwell', confidence: 0.92, timestampMs: 700, language: 'asl',
      },
      {
        tokenId: 'a4', gloss: 'ALEX', displayText: 'Alex', kind: 'word',
        origin: 'static_dwell', confidence: 0.95, timestampMs: 1000, language: 'asl',
      },
    ]
    const aslRes = translateSequenceToFiveLayers(aslEvents, 'asl', 'recognized')
    expect(aslRes.translatedText).toBe('Today, my name is Alex.')
    expect(aslRes.requiresHumanConfirmation).toBe(true)
    expect(aslRes.linguisticValidated).toBe(false)

    const islEvents: SignedTokenEvent[] = [
      {
        tokenId: 'i1', gloss: 'I', displayText: 'I', kind: 'word',
        origin: 'static_dwell', confidence: 0.9, timestampMs: 100, language: 'isl',
      },
      {
        tokenId: 'i2', gloss: 'WATER', displayText: 'water', kind: 'word',
        origin: 'dynamic_motion', confidence: 0.9, timestampMs: 400, language: 'isl',
      },
      {
        tokenId: 'i3', gloss: 'WANT', displayText: 'want', kind: 'word',
        origin: 'dynamic_motion', confidence: 0.92, timestampMs: 700, language: 'isl',
      },
      {
        tokenId: 'i4', gloss: 'NOISE', displayText: 'NOISE', kind: 'word',
        origin: 'dynamic_motion', confidence: 0.3, timestampMs: 900, language: 'isl', uncertain: true,
      },
    ]
    const islRes = translateSequenceToFiveLayers(islEvents, 'isl', 'recognized')
    expect(islRes.translatedText).toBe('I want water.')
    expect(islRes.hasUncertainTokens).toBe(true)
  })

  it('encrypts personal shortcuts locally, detects standard-sign collisions, and validates import checksums', async () => {
    window.localStorage.clear()
    const palm = loadGoldenPalmLandmarks()
    const fist = loadGoldenFistLandmarks()
    const sigPalm = extractSignatureFromFrames([{ landmarks: palm, handedness: 'Right' }])
    const sigFist = extractSignatureFromFrames([{ landmarks: fist, handedness: 'Right' }])

    // Standard ASL open_palm collision must be flagged clearly
    const collisions = detectShortcutCollisions(sigPalm, [])
    expect(collisions.some((c) => c.targetType === 'standardized_sign' && c.targetId === 'open_palm')).toBe(true)

    const store = new PersonalShortcutStore()
    await store.load()
    const saved = await store.saveShortcut({
      phrase: 'My name is Alex.',
      category: 'Introductions',
      priority: 'personal_first',
      signature: sigPalm,
    })
    expect(saved.collisions.length).toBeGreaterThanOrEqual(1)

    // Ensure localStorage does NOT store plaintext phrase
    const rawStored = window.localStorage.getItem('syne.personal_shortcuts.vault.v1')
    expect(rawStored).toBeTruthy()
    expect(rawStored!.startsWith('syne.aesgcm.v1:')).toBe(true)
    expect(rawStored).not.toContain('My name is Alex.')

    // Verify priority arbitration cleanly
    const continuous = new LocalContinuousEngine()
    const stepPersonal = continuous.evaluateFrame({
      hands: [{ landmarks: palm, handedness: 'Right', score: 0.95 }],
      frameWidth: 640,
      frameHeight: 480,
      timestampMs: 100,
      detectMs: 3,
      source: 'frame',
      language: 'asl',
      shortcuts: store.list(),
    })
    expect(stepPersonal.origin).toBe('personal_shortcut')
    expect(stepPersonal.prediction.gesture?.display).toBe('My name is Alex.')

    await store.updatePhraseAndPriority(saved.record.id, 'My name is Alex.', 'language_first')
    const stepLanguageWins = continuous.evaluateFrame({
      hands: [{ landmarks: palm, handedness: 'Right', score: 0.95 }],
      frameWidth: 640,
      frameHeight: 480,
      timestampMs: 200,
      detectMs: 3,
      source: 'frame',
      language: 'asl',
      shortcuts: store.list(),
    })
    expect(stepLanguageWins.origin).toBe('static_dwell')
    expect(stepLanguageWins.prediction.gesture?.display).toBe('HELLO')

    // Export, tamper test, and valid re-import
    await store.saveShortcut({
      phrase: 'Please wait a moment.',
      category: 'Assistance',
      priority: 'personal_first',
      signature: sigFist,
    })
    const exported = await store.exportBundle()
    const rawExport = JSON.stringify(exported)
    const tampered = rawExport.replace('Please wait a moment.', 'Tampered phrase')
    await expect(store.importBundle(tampered)).rejects.toThrow(/checksum mismatch/i)

    const store2 = new PersonalShortcutStore()
    window.localStorage.removeItem('syne.personal_shortcuts.vault.v1')
    const imported = await store2.importBundle(rawExport)
    expect(imported.importedCount).toBe(2)
  })
})
