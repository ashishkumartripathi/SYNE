import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import RecognitionApp from '../app/RecognitionApp'
import VocabularyStrip from '../app/VocabularyStrip'
import { api } from '../lib/api'
import { PresenterProvider } from '../lib/presenter'
import type { Prediction } from '../lib/types'

function makeRecognizedPeace(): Prediction {
  return {
    status: 'recognized',
    gesture: {
      id: 'peace_sign',
      label: 'peace_sign',
      display: 'PEACE',
      kind: 'word',
      meaning: 'Two fingers V pose',
    },
    confidence: 0.94,
    margin: 0.51,
    rejection: { reason: null, confidenceAccepted: true },
    alternatives: [],
    hand: {
      detected: true,
      count: 1,
      handedness: 'Right',
      score: 0.98,
      bbox: { x: 0.25, y: 0.2, w: 0.3, h: 0.4 },
      tooSmall: false,
      landmarks: Array.from({ length: 21 }, () => [0.5, 0.5]),
    },
    frame: { width: 640, height: 480 },
    timing: { detect: 9, classify: 1, total: 10 },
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

describe('Mission 16 Recognition Studio visual redesign, drag-and-drop, vocabulary grid & presenter probe retry', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.restoreAllMocks()
    Object.defineProperty(URL, 'createObjectURL', { value: vi.fn(() => 'blob:mock-drop'), configurable: true })
    Object.defineProperty(URL, 'revokeObjectURL', { value: vi.fn(), configurable: true })
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    Object.defineProperty(navigator, 'mediaDevices', {
      value: { getUserMedia: vi.fn().mockRejectedValue(new DOMException('No camera', 'NotFoundError')) },
      configurable: true,
    })

    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response('<!doctype html>', { status: 200, headers: { 'content-type': 'text/html' } }),
    )
    vi.spyOn(api, 'health').mockResolvedValue({
      status: 'ok',
      version: '1.0.0',
      uptimeSeconds: 5,
      checks: { registry: 'ok', classifier: 'ok', detector: 'ok' },
      model: { id: 'signary-landmark-core-v1', version: '1.0.0', loaded: true },
      engines: 2,
    })
    vi.spyOn(api, 'modelInfo').mockResolvedValue({
      defaultEngine: 'landmark_core',
      engines: { landmark_ml: { available: false } },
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
        rawClasses: ['open_palm', 'peace_sign', 'l_sign'],
        sha256: {},
        provenance: {},
        metrics: {},
        decisionPolicy: { confidenceThreshold: 0.62, marginThreshold: 0.14 },
        notes: 'Deterministic baseline',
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
    vi.spyOn(api, 'vocabulary').mockResolvedValue({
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
      counts: { words: 2, controls: 1, total: 3 },
      gestures: [
        {
          id: 'open_palm',
          label: 'open_palm',
          display: 'HELLO',
          kind: 'word',
          meaning: 'Open palm greeting',
          handConfiguration: 'Five fingers open',
          limitations: 'Static pose only',
          modelSupport: { supported: true, rawClasses: ['open_palm'], trainSamples: null, trainSamplesKnown: false },
          tags: ['word'],
        },
        {
          id: 'peace_sign',
          label: 'peace_sign',
          display: 'PEACE',
          kind: 'word',
          meaning: 'Victory V pose',
          handConfiguration: 'Index + middle raised',
          limitations: 'Static pose only',
          modelSupport: { supported: true, rawClasses: ['peace_sign'], trainSamples: null, trainSamplesKnown: false },
          tags: ['word'],
        },
        {
          id: 'l_sign',
          label: 'l_sign',
          display: ' ',
          kind: 'control',
          meaning: 'Insert space',
          handConfiguration: 'L shape',
          limitations: 'Static pose only',
          modelSupport: { supported: true, rawClasses: ['l_sign'], trainSamples: null, trainSamplesKnown: false },
          tags: ['control'],
        },
      ],
    })
  })

  it('renders visual metrics, concise workspace cues, drag-and-drop upload, and recoverable Liam probe retry', async () => {
    const predictSpy = vi.spyOn(api, 'predictImage').mockResolvedValueOnce(makeRecognizedPeace())
    const user = userEvent.setup()

    render(
      <MemoryRouter>
        <PresenterProvider>
          <RecognitionApp />
        </PresenterProvider>
      </MemoryRouter>,
    )

    // Visual-first headings and 5 telemetry metric cards present cleanly
    expect(await screen.findByText(/GESTURE DETECTION/i)).toBeInTheDocument()
    expect(screen.getByText(/DROP IMAGE · UPLOAD · CAMERA/i)).toBeInTheDocument()
    expect(screen.getByText(/CONFIRM → SPEAK/i)).toBeInTheDocument()
    expect(screen.getByText(/^Frames$/i)).toBeInTheDocument()
    expect(screen.getByText(/^Latency$/i)).toBeInTheDocument()
    expect(screen.getByText(/^Active model$/i)).toBeInTheDocument()
    expect(screen.getByText(/^Confidence$/i)).toBeInTheDocument()
    expect(screen.getByText(/^Recognition status$/i)).toBeInTheDocument()
    expect(screen.getByText(/3D Playback/i)).toBeInTheDocument()

    // Drag-and-drop file onto stage classifies directly
    const dropFile = new File(['png'], 'peace.png', { type: 'image/png' })
    const canvasRegion = screen.getByText(/GESTURE DETECTION/i).closest('.rounded-2xl') as HTMLElement
    fireEvent.drop(canvasRegion, { dataTransfer: { files: [dropFile] } })
    await waitFor(() => expect(predictSpy).toHaveBeenCalledWith(dropFile, expect.objectContaining({ engine: 'landmark_core' })))
    expect(await screen.findByText(/Signing · PEACE/i)).toBeInTheDocument()

    // Switch repeatedly Michelle <-> Liam and test Re-check GLB retry
    const liamBtns = screen.getAllByRole('button', { name: /Liam/i })
    await user.click(liamBtns[0])
    expect(await screen.findByText(/Male 3D asset missing/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Re-check GLB/i }))
    await user.click(screen.getByRole('button', { name: /Switch to Michelle \(3D Ready\)/i }))
    expect(await screen.findByText(/3D Playback/i)).toBeInTheDocument()
  })

  it('filters VocabularyStrip illustrated gesture cards by category and search text', async () => {
    const user = userEvent.setup()
    render(<VocabularyStrip activeLabel="peace_sign" engine="landmark_core" />)

    expect(await screen.findByText('HELLO')).toBeInTheDocument()
    expect(screen.getByText('PEACE')).toBeInTheDocument()
    expect(screen.getByText('l_sign')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /^Control$/i }))
    expect(screen.queryByText('HELLO')).not.toBeInTheDocument()
    expect(screen.getByText('l_sign')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /^All$/i }))
    const search = screen.getByLabelText(/Search vocabulary gestures/i)
    await user.type(search, 'peace')
    expect(screen.getByText('PEACE')).toBeInTheDocument()
    expect(screen.queryByText('HELLO')).not.toBeInTheDocument()
  })
})
