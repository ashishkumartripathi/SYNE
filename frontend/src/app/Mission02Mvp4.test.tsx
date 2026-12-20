import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import RecognitionApp from './RecognitionApp'
import { api } from '../lib/api'
import { PresenterProvider } from '../lib/presenter'
import type { Prediction } from '../lib/types'

const MVP4_VOCAB = [
  {
    id: 'G01',
    label: 'Clapping',
    display: 'Clapping',
    spokenPhrase: 'Clapping',
    kind: 'word' as const,
    meaning: 'Two hands repeatedly moving together and apart in a clapping motion',
    handConfiguration: 'Open palms clapping',
    limitations: 'Requires temporal motion sequence',
    temporalRequired: true,
    requiresTwoHands: true,
    referenceImageUrl: '/images/mvp4/clapping.jpeg',
    modelSupport: { supported: true, rawClasses: ['G01'], trainSamples: 0, trainSamplesKnown: true },
    tags: ['mvp4', 'two_hand', 'temporal'],
  },
  {
    id: 'G02',
    label: 'Good Luck',
    display: 'Good Luck',
    spokenPhrase: 'Good luck',
    kind: 'word' as const,
    meaning: 'Two index fingers crossed',
    handConfiguration: 'Crossed index fingers',
    limitations: 'Two hands required',
    temporalRequired: false,
    requiresTwoHands: true,
    referenceImageUrl: '/images/mvp4/good-luck.jpeg',
    modelSupport: { supported: true, rawClasses: ['G02'], trainSamples: 0, trainSamplesKnown: true },
    tags: ['mvp4', 'two_hand'],
  },
  {
    id: 'G03',
    label: 'Good',
    display: 'Good',
    spokenPhrase: 'Good',
    kind: 'word' as const,
    meaning: 'Both hands displaying thumbs-up',
    handConfiguration: 'Dual thumbs up',
    limitations: 'Two hands required',
    temporalRequired: false,
    requiresTwoHands: true,
    referenceImageUrl: '/images/mvp4/good.jpeg',
    modelSupport: { supported: true, rawClasses: ['G03'], trainSamples: 0, trainSamplesKnown: true },
    tags: ['mvp4', 'two_hand'],
  },
  {
    id: 'G04',
    label: 'Triangle',
    display: 'Triangle',
    spokenPhrase: 'Triangle',
    kind: 'word' as const,
    meaning: 'Both hands forming a triangular shape',
    handConfiguration: 'Open palms apex + horizontal thumbs',
    limitations: 'Two hands required',
    temporalRequired: false,
    requiresTwoHands: true,
    referenceImageUrl: '/images/mvp4/triangle.jpeg',
    modelSupport: { supported: true, rawClasses: ['G04'], trainSamples: 0, trainSamplesKnown: true },
    tags: ['mvp4', 'two_hand'],
  },
]

function makeMvpPrediction(id: 'G01' | 'G02' | 'G03' | 'G04'): Prediction {
  const item = MVP4_VOCAB.find((g) => g.id === id)!
  return {
    status: 'recognized',
    gesture: {
      id: item.id,
      label: item.label,
      display: item.spokenPhrase,
      kind: 'word',
      meaning: item.meaning,
    },
    confidence: 0.94,
    margin: 0.88,
    rejection: { reason: null, confidenceAccepted: true },
    alternatives: [],
    hand: {
      detected: true,
      count: 2,
      handedness: 'Left',
      score: 0.96,
      bbox: { x: 0.2, y: 0.2, w: 0.6, h: 0.5 },
      tooSmall: false,
      landmarks: Array.from({ length: 21 }, () => [0.35, 0.5]),
      hands: [
        {
          handedness: 'Left',
          score: 0.96,
          bbox: { x: 0.2, y: 0.2, w: 0.25, h: 0.4 },
          tooSmall: false,
          landmarks: Array.from({ length: 21 }, () => [0.35, 0.5]),
          landmarks3d: Array.from({ length: 21 }, () => [0.35, 0.5, 0.0]),
        },
        {
          handedness: 'Right',
          score: 0.95,
          bbox: { x: 0.55, y: 0.2, w: 0.25, h: 0.4 },
          tooSmall: false,
          landmarks: Array.from({ length: 21 }, () => [0.65, 0.5]),
          landmarks3d: Array.from({ length: 21 }, () => [0.65, 0.5, 0.0]),
        },
      ],
    },
    frame: { width: 640, height: 480 },
    windowStats: {
      frameCount: 10,
      validHandFrames: 10,
      twoHandFrames: 10,
      validHandFraction: 1,
      twoHandFraction: 1,
      durationMs: 1200,
      motionMagnitude: 0.4,
      primarySpeedRms: 0.3,
      boundaries: {
        onsetFrameIndex: 0,
        peakFrameIndex: 5,
        offsetFrameIndex: 9,
        activeFrameCount: 10,
        activeDurationMs: 1200,
        hasMotionSpan: true,
      },
    },
    timing: { detect: 12, classify: 2, total: 14 },
    source: 'sequence',
    model: {
      id: 'signary-landmark_mvp4',
      version: '1.0.0',
      engine: 'landmark_mvp4',
      usable: true,
      trained: false,
      calibrated: false,
    },
  }
}

describe('Mission 02 Recognition Studio four-gesture MVP (G01-G04)', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.restoreAllMocks()
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      drawImage: vi.fn(),
      setTransform: vi.fn(),
      clearRect: vi.fn(),
      beginPath: vi.fn(),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      stroke: vi.fn(),
      arc: vi.fn(),
      fill: vi.fn(),
      strokeRect: vi.fn(),
      setLineDash: vi.fn(),
      fillText: vi.fn(),
    } as unknown as CanvasRenderingContext2D)
    vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockReturnValue('data:image/jpeg;base64,ZmFrZQ==')
    Object.defineProperty(URL, 'createObjectURL', { value: vi.fn(() => 'blob:mock'), configurable: true })
    Object.defineProperty(URL, 'revokeObjectURL', { value: vi.fn(), configurable: true })

    Object.defineProperty(navigator, 'mediaDevices', {
      value: { getUserMedia: vi.fn().mockRejectedValue(new DOMException('No camera', 'NotFoundError')) },
      configurable: true,
    })

    vi.spyOn(api, 'health').mockResolvedValue({
      status: 'ok',
      version: '1.0.0',
      uptimeSeconds: 10,
      checks: { registry: 'ok', classifier: 'ok', detector: 'ok' },
      model: { id: 'signary-landmark-core-v1', version: '1.0.0', loaded: true },
      engines: 2,
    })
    vi.spyOn(api, 'modelInfo').mockResolvedValue({
      defaultEngine: 'landmark_core',
      engines: {
        landmark_core: { available: true, usable: true, vocabularySize: 12 },
        landmark_mvp4: { available: true, usable: true, vocabularySize: 4 },
        landmark_ml: { available: false },
      },
      model: {
        id: 'signary-landmark-core-v1',
        version: '1.0.0',
        displayName: 'Signary Landmark Core v1',
        architecture: '21-landmark rules',
        inputSize: 21,
        status: 'active',
        usable: true,
        trained: false,
        calibrated: false,
        createdAt: '2026-12-06T00:00:00Z',
        classCount: 12,
        rawClasses: ['open_palm'],
        sha256: {},
        provenance: {},
        metrics: {},
        decisionPolicy: { confidenceThreshold: 0.62, marginThreshold: 0.14 },
        notes: '',
      },
      decisionPolicy: {
        confidenceThreshold: 0.62,
        marginThreshold: 0.14,
        handDetectionConfidence: 0.55,
        cropPadding: 0.28,
        minHandFraction: 0.04,
      },
      runtime: { engines: 2, registry: 'ok', classifier: 'ok', detector: 'ok', startupError: null },
    })
    vi.spyOn(api, 'vocabulary').mockImplementation(async (opts) => {
      if (opts?.engine === 'landmark_mvp4') {
        return {
          schemaVersion: 2,
          engine: 'landmark_mvp4',
          scope: {
            summary: 'Four custom two-hand gestures (G01-G04).',
            isFullLanguageTranslation: false,
            supportsMotion: true,
            supportsGrammar: false,
            supportsFacialExpression: false,
            notes: '',
          },
          counts: { words: 4, controls: 0, total: 4 },
          gestures: MVP4_VOCAB,
        }
      }
      return {
        schemaVersion: 2,
        engine: 'landmark_core',
        scope: {
          summary: '12 static gestures',
          isFullLanguageTranslation: false,
          supportsMotion: false,
          supportsGrammar: false,
          supportsFacialExpression: false,
          notes: '',
        },
        counts: { words: 11, controls: 1, total: 12 },
        gestures: [],
      }
    })
  })

  it('activates Four-Gesture MVP automatically, shows all 4 owner images, and speaks only on human confirmation', async () => {
    const speakSpy = vi.fn()
    Object.defineProperty(window, 'speechSynthesis', {
      value: {
        speak: speakSpy,
        cancel: vi.fn(),
        getVoices: () => [],
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      },
      configurable: true,
    })
    class MockUtterance {
      text: string
      rate = 1
      pitch = 1
      voice: unknown = null
      onstart: (() => void) | null = null
      onend: (() => void) | null = null
      onerror: (() => void) | null = null
      constructor(t: string) {
        this.text = t
      }
    }
    vi.stubGlobal('SpeechSynthesisUtterance', MockUtterance)

    const predictImgSpy = vi.spyOn(api, 'predictImage').mockResolvedValueOnce(makeMvpPrediction('G02'))
    const user = userEvent.setup()

    render(
      <MemoryRouter>
        <PresenterProvider>
          <RecognitionApp />
        </PresenterProvider>
      </MemoryRouter>,
    )

    // Auto-selects landmark_mvp4 and renders G01-G04 owner images
    expect(await screen.findByText(/Gesture reference \(G01–G04\)/i)).toBeInTheDocument()
    await waitFor(() => {
      const refImgs = screen.getAllByRole('img').map((el) => el.getAttribute('src'))
      expect(refImgs).toContain('/images/mvp4/clapping.jpeg')
      expect(refImgs).toContain('/images/mvp4/good-luck.jpeg')
      expect(refImgs).toContain('/images/mvp4/good.jpeg')
      expect(refImgs).toContain('/images/mvp4/triangle.jpeg')
    })

    // Upload triggers landmark_mvp4 recognition and queues Good luck WITHOUT auto-speaking
    await user.click(screen.getByRole('button', { name: /^Upload$/i }))
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement
    const file = new File(['png'], 'goodluck.png', { type: 'image/png' })
    await act(async () => {
      await user.upload(fileInput, file)
    })

    await waitFor(() =>
      expect(predictImgSpy).toHaveBeenCalledWith(file, expect.objectContaining({ engine: 'landmark_mvp4' })),
    )
    expect((await screen.findAllByText('Good luck')).length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText(/2 hands tracked/i)).toBeInTheDocument()
    expect(speakSpy).not.toHaveBeenCalled()

    // Explicit human confirmation triggers speech & session history
    await user.click(screen.getByRole('button', { name: /Confirm & speak/i }))
    expect(speakSpy).toHaveBeenCalledTimes(1)
    expect(speakSpy.mock.calls[0][0].text).toBe('Good luck')
    expect(screen.getByText(/Session history \(1 confirmed\)/i)).toBeInTheDocument()

    // Consent capture panel keeps Save disabled until explicit consent + frames exist
    const saveBtn = screen.getByRole('button', { name: /Save approved sample/i })
    expect(saveBtn).toBeDisabled()
  }, 15000)
})
