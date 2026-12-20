import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../lib/api'
import { PRESENTER_STORAGE_KEY, PresenterProvider } from '../lib/presenter'
import type { Prediction } from '../lib/types'
import RecognitionApp from './RecognitionApp'

function recognizedHelloPrediction(): Prediction {
  return {
    status: 'recognized',
    gesture: {
      id: 'open_palm',
      label: 'open_palm',
      display: 'HELLO',
      kind: 'word',
      meaning: 'Hello / Open palm',
    },
    confidence: 0.91,
    margin: 0.42,
    rejection: { reason: null, confidenceAccepted: true },
    alternatives: [],
    hand: {
      detected: true,
      count: 1,
      handedness: 'Right',
      score: 0.96,
      bbox: { x: 0.2, y: 0.2, w: 0.3, h: 0.4 },
      tooSmall: false,
      landmarks: Array.from({ length: 21 }, () => [0.4, 0.5]),
    },
    frame: { width: 640, height: 480 },
    timing: { detect: 10, classify: 1, total: 11 },
    source: 'image',
    model: {
      id: 'signary-landmark-core-v1',
      version: '1.0.0',
      engine: 'landmark_core',
      usable: true,
      trained: false,
    },
  }
}

describe('RecognitionApp confirmation gate, speech synthesis, and dual-presenter switching', () => {
  beforeEach(() => {
    window.localStorage.clear()
    Object.defineProperty(URL, 'createObjectURL', { value: vi.fn(() => 'blob:mock-preview'), configurable: true })
    Object.defineProperty(URL, 'revokeObjectURL', { value: vi.fn(), configurable: true })
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response('<html></html>', {
        status: 200,
        headers: { 'content-type': 'text/html' },
      }),
    )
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
      engines: { landmark_ml: { available: false }, landmark_temporal: { available: true, trained: false, validated: false, usable: false } },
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
        createdAt: '2026-12-05T00:00:00Z',
        classCount: 12,
        rawClasses: ['open_palm'],
        sha256: {},
        provenance: {},
        metrics: {},
        decisionPolicy: { confidenceThreshold: 0.62, marginThreshold: 0.14 },
        notes: 'Deterministic baseline',
      },
      decisionPolicy: { confidenceThreshold: 0.62, marginThreshold: 0.14, handDetectionConfidence: 0.55, cropPadding: 0.28, minHandFraction: 0.04 },
      runtime: { engines: 2, registry: 'ok', classifier: 'ok', detector: 'ok', startupError: null },
    })
    vi.spyOn(api, 'vocabulary').mockResolvedValue({
      schemaVersion: 2,
      engine: 'landmark_core',
      scope: { summary: '12 gestures', isFullLanguageTranslation: false, supportsMotion: false, supportsGrammar: false, supportsFacialExpression: false, notes: '' },
      counts: { words: 11, controls: 1, total: 12 },
      gestures: [],
    })
  })

  it('queues pending recognized prediction without auto-speaking, confirms cleanly, and supports presenter switching', async () => {
    const speakSpy = vi.fn()
    const cancelSpy = vi.fn()
    Object.defineProperty(window, 'speechSynthesis', {
      value: {
        speak: speakSpy,
        cancel: cancelSpy,
        getVoices: () => [{ name: 'Michelle Natural', lang: 'en-US', voiceURI: 'v1' }],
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
      onend: (() => void) | null = null
      onerror: (() => void) | null = null
      constructor(t: string) {
        this.text = t
      }
    }
    Object.defineProperty(window, 'SpeechSynthesisUtterance', {
      value: MockUtterance,
      configurable: true,
    })

    const user = userEvent.setup({ applyAccept: false })
    vi.spyOn(api, 'predictImage').mockResolvedValueOnce(recognizedHelloPrediction())

    const { container } = render(
      <MemoryRouter>
        <PresenterProvider>
          <RecognitionApp />
        </PresenterProvider>
      </MemoryRouter>,
    )

    // Switch presenter to male -> verifies localStorage persistence and honest missing GLB dependency UI
    const maleBtns = await screen.findAllByRole('button', { name: /Liam/i })
    await user.click(maleBtns[0])
    expect(window.localStorage.getItem(PRESENTER_STORAGE_KEY)).toBe('male')
    expect(await screen.findByText(/Male 3D asset missing/i)).toBeInTheDocument()

    // Switch back to Michelle
    await user.click(screen.getAllByRole('button', { name: /Michelle/i })[0])
    expect(window.localStorage.getItem(PRESENTER_STORAGE_KEY)).toBe('female')

    // Initially presenter is idle with accessible status pill
    expect(screen.getByText(/Idle · Attentive/i)).toBeInTheDocument()

    // Upload recognized sign image -> creates Pending Confirmation WITHOUT speaking or writing transcript
    await user.click(screen.getByRole('tab', { name: 'upload' }))
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    await user.upload(input, new File(['img'], 'hello.png', { type: 'image/png' }))

    expect(await screen.findByText(/Confirmed candidate/i)).toBeInTheDocument()
    expect(screen.getByText(/Signing · HELLO/i)).toBeInTheDocument()
    // Studio playback controls work cleanly (Pause -> Paused, 0.5x slow toggle)
    const slowStudioBtn = screen.getByRole('button', { name: /^0\.5x$/i })
    expect(slowStudioBtn).toHaveAttribute('aria-pressed', 'false')
    await user.click(slowStudioBtn)
    expect(slowStudioBtn).toHaveAttribute('aria-pressed', 'true')
    await user.click(screen.getByRole('button', { name: /^Pause presenter$/i }))
    expect(screen.getByText(/Paused · HELLO/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /^Replay presenter$/i }))
    expect(screen.getByText(/Signing · HELLO/i)).toBeInTheDocument()

    expect(speakSpy).not.toHaveBeenCalled()
    const textbox = screen.getByLabelText(/Recognised text/i)
    expect(textbox).toHaveValue('')

    // Click Confirm & speak -> appends to transcript and speaks only confirmed display string
    await user.click(screen.getByRole('button', { name: /Confirm & speak/i }))
    await waitFor(() => expect(textbox).toHaveValue('HELLO'))
    expect(speakSpy).toHaveBeenCalledTimes(1)
    expect(speakSpy.mock.calls[0][0].text).toBe('HELLO')

    // Replay last confirmed entry works
    await user.click(screen.getByRole('button', { name: /Replay last/i }))
    expect(speakSpy).toHaveBeenCalledTimes(2)
    // Shared speech state turns TranscriptPanel Speak button into "Speaking…"
    expect(screen.getByRole('button', { name: /Speaking…/i })).toBeInTheDocument()

    // Finish active utterance -> button returns to "Replay / Speak", and clicking it uses shared voice state
    act(() => {
      speakSpy.mock.calls[1][0].onend?.()
    })
    await user.click(await screen.findByRole('button', { name: /Replay \/ Speak/i }))
    expect(speakSpy).toHaveBeenCalledTimes(3)
    expect(speakSpy.mock.calls[2][0].text).toBe('HELLO')
    expect(screen.getByText(/Speaking · "HELLO"/i)).toBeInTheDocument()
  })

  it('supports Reject and Retry on pending result without speaking or writing transcript', async () => {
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
    const user = userEvent.setup({ applyAccept: false })
    vi.spyOn(api, 'predictImage')
      .mockResolvedValueOnce(recognizedHelloPrediction())
      .mockResolvedValueOnce(recognizedHelloPrediction())

    const { container } = render(
      <MemoryRouter>
        <PresenterProvider>
          <RecognitionApp />
        </PresenterProvider>
      </MemoryRouter>,
    )

    await user.click(screen.getByRole('tab', { name: 'upload' }))
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    await user.upload(input, new File(['img1'], 'hello1.png', { type: 'image/png' }))
    expect(await screen.findByText(/Confirmed candidate/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /^Reject$/i }))
    expect(screen.queryByText(/Confirmed candidate/i)).not.toBeInTheDocument()
    expect(speakSpy).not.toHaveBeenCalled()
    expect(screen.getByLabelText(/Recognised text/i)).toHaveValue('')

    await user.upload(input, new File(['img2'], 'hello2.png', { type: 'image/png' }))
    expect(await screen.findByText(/Confirmed candidate/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /^Retry$/i }))
    expect(screen.queryByText(/Confirmed candidate/i)).not.toBeInTheDocument()
    expect(speakSpy).not.toHaveBeenCalled()
  })

  it('refuses silent static fallback when landmark_temporal is selected on image upload', async () => {
    const predictSpy = vi.spyOn(api, 'predictImage').mockResolvedValue(recognizedHelloPrediction())
    const user = userEvent.setup({ applyAccept: false })

    const { container } = render(
      <MemoryRouter>
        <PresenterProvider>
          <RecognitionApp />
        </PresenterProvider>
      </MemoryRouter>,
    )

    const select = screen.getByLabelText(/Recognition engine/i)
    await user.selectOptions(select, 'landmark_temporal')
    await user.click(screen.getByRole('tab', { name: 'upload' }))
    const input = container.querySelector('input[type="file"]') as HTMLInputElement
    await user.upload(input, new File(['img'], 'wave.png', { type: 'image/png' }))

    expect(
      await screen.findByText(/Temporal sequence mode requires live multi-frame camera motion/i),
    ).toBeInTheDocument()
    expect(predictSpy).not.toHaveBeenCalled()
  })
})
