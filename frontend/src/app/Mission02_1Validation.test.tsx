import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import MvpSampleCapturePanel from '../components/MvpSampleCapturePanel'
import { ApiError, api } from '../lib/api'
import { PresenterProvider } from '../lib/presenter'
import type { Prediction } from '../lib/types'
import RecognitionApp from './RecognitionApp'

function makeTrack(label = 'Integrated Camera', deviceId = 'cam-1') {
  const listeners = new Map<string, Set<() => void>>()
  return {
    label,
    stop: vi.fn(),
    getSettings: () => ({ deviceId, width: 1280, height: 720, frameRate: 30 }),
    addEventListener: (ev: string, fn: () => void) => {
      if (!listeners.has(ev)) listeners.set(ev, new Set())
      listeners.get(ev)!.add(fn)
    },
    removeEventListener: (ev: string, fn: () => void) => {
      listeners.get(ev)?.delete(fn)
    },
    triggerEnded: () => {
      listeners.get('ended')?.forEach((fn) => fn())
    },
  }
}

function makeMvpPrediction(overrides: Partial<Prediction> = {}): Prediction {
  return {
    status: 'recognized',
    gesture: {
      id: 'G03',
      label: 'Good',
      display: 'Good',
      kind: 'word',
      meaning: 'Both hands displaying thumbs-up',
    },
    confidence: 0.92,
    margin: 0.85,
    rejection: { reason: null, confidenceAccepted: true },
    alternatives: [{ id: 'G03', label: 'Good', display: 'Good', kind: 'word', meaning: 'Thumbs up', confidence: 0.92 }],
    hand: {
      detected: true,
      count: 2,
      handedness: 'Left',
      score: 0.95,
      bbox: { x: 0.2, y: 0.2, w: 0.6, h: 0.5 },
      tooSmall: false,
      landmarks: Array.from({ length: 21 }, () => [0.4, 0.5]),
      hands: [
        {
          handedness: 'Left',
          score: 0.95,
          bbox: { x: 0.2, y: 0.2, w: 0.25, h: 0.4 },
          tooSmall: false,
          landmarks: Array.from({ length: 21 }, () => [0.4, 0.5]),
          landmarks3d: Array.from({ length: 21 }, () => [0.4, 0.5, 0.0]),
        },
        {
          handedness: 'Right',
          score: 0.94,
          bbox: { x: 0.55, y: 0.2, w: 0.25, h: 0.4 },
          tooSmall: false,
          landmarks: Array.from({ length: 21 }, () => [0.6, 0.5]),
          landmarks3d: Array.from({ length: 21 }, () => [0.6, 0.5, 0.0]),
        },
      ],
    },
    frame: { width: 640, height: 360 },
    windowStats: {
      frameCount: 8,
      validHandFrames: 8,
      twoHandFrames: 8,
      validHandFraction: 1,
      twoHandFraction: 1,
      durationMs: 1400,
      motionMagnitude: 0.12,
      primarySpeedRms: 0.08,
      boundaries: {
        onsetFrameIndex: 0,
        peakFrameIndex: 4,
        offsetFrameIndex: 7,
        activeFrameCount: 8,
        activeDurationMs: 1400,
        hasMotionSpan: true,
      },
    },
    timing: { detect: 10.5, classify: 1.5, total: 12.0 },
    source: 'sequence',
    model: {
      id: 'signary-landmark_mvp4',
      version: '1.0.0',
      engine: 'landmark_mvp4',
      usable: true,
      trained: false,
      calibrated: false,
    },
    ...overrides,
  }
}

describe('Mission 02.1 live diagnostics, camera lifecycle, stale response guard & sample capture integrity', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.restoreAllMocks()
    Object.defineProperty(window, 'isSecureContext', { value: true, configurable: true })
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
    vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)

    Object.defineProperty(HTMLVideoElement.prototype, 'readyState', { value: 4, configurable: true })
    Object.defineProperty(HTMLVideoElement.prototype, 'videoWidth', { value: 1280, configurable: true })
    Object.defineProperty(HTMLVideoElement.prototype, 'videoHeight', { value: 720, configurable: true })

    vi.spyOn(api, 'health').mockResolvedValue({
      status: 'ok',
      version: '1.0.0',
      uptimeSeconds: 42,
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
        displayName: 'Core',
        architecture: 'rules',
        inputSize: 21,
        status: 'active',
        usable: true,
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
    vi.spyOn(api, 'vocabulary').mockResolvedValue({
      schemaVersion: 2,
      engine: 'landmark_mvp4',
      scope: {
        summary: 'MVP4',
        isFullLanguageTranslation: false,
        supportsMotion: true,
        supportsGrammar: false,
        supportsFacialExpression: false,
        notes: '',
      },
      counts: { words: 4, controls: 0, total: 4 },
      gestures: [],
    })
  })

  it(
    'opens LiveDiagnosticsPanel with real telemetry, switches cameras cleanly, and recovers on stream end',
    async () => {
      const user = userEvent.setup()
      const track1 = makeTrack('Integrated Camera', 'cam-1')
      const track2 = makeTrack('USB Desk Camera', 'cam-2')

      const getUserMediaMock = vi
        .fn()
        .mockResolvedValueOnce({ getTracks: () => [track1], getVideoTracks: () => [track1] })
        .mockResolvedValueOnce({ getTracks: () => [track2], getVideoTracks: () => [track2] })

      Object.defineProperty(navigator, 'mediaDevices', {
        value: {
          getUserMedia: getUserMediaMock,
          enumerateDevices: vi.fn().mockResolvedValue([
            { kind: 'videoinput', deviceId: 'cam-1', label: 'Integrated Camera' },
            { kind: 'videoinput', deviceId: 'cam-2', label: 'USB Desk Camera' },
          ]),
          addEventListener: vi.fn(),
          removeEventListener: vi.fn(),
        },
        configurable: true,
      })

      const seqSpy = vi.spyOn(api, 'predictSequenceStep').mockResolvedValue(makeMvpPrediction())
      vi.spyOn(api, 'clearSequenceSession').mockResolvedValue({ cleared: true })

      render(
        <MemoryRouter>
          <PresenterProvider>
            <RecognitionApp />
          </PresenterProvider>
        </MemoryRouter>,
      )

      expect(screen.queryByRole('region', { name: /Developer live diagnostics/i })).not.toBeInTheDocument()

      await waitFor(() => expect(seqSpy).toHaveBeenCalled(), { timeout: 10000 })

      await user.click(screen.getByRole('button', { name: /Live diagnostics/i }))
      const diag = screen.getByRole('region', { name: /Developer live diagnostics/i })
      expect(diag).toBeInTheDocument()
      expect(diag).toHaveTextContent(/Integrated Camera/i)
      expect(diag).toHaveTextContent(/1280×720/)
      expect(diag).toHaveTextContent(/Connected \(ok\)/i)
      expect(diag).toHaveTextContent(/G03 · Good/i)
      expect(diag).toHaveTextContent(/2 hands/i)

      const camSelect = screen.getByLabelText(/Select camera device/i)
      await user.selectOptions(camSelect, 'cam-2')
      await waitFor(() => expect(track1.stop).toHaveBeenCalled(), { timeout: 6000 })
      expect(getUserMediaMock).toHaveBeenCalledTimes(2)

      await act(async () => {
        track2.triggerEnded()
      })
      expect(screen.getByText(/Camera stream ended or device was disconnected/i)).toBeInTheDocument()

      await user.click(screen.getByRole('button', { name: /Close diagnostics/i }))
      expect(screen.queryByRole('region', { name: /Developer live diagnostics/i })).not.toBeInTheDocument()
    },
    30000,
  )

  it(
    'ignores late cross-engine responses so stale results never overwrite active engine state',
    async () => {
      const user = userEvent.setup()
      const track1 = makeTrack('Integrated Camera', 'cam-1')

      Object.defineProperty(navigator, 'mediaDevices', {
        value: {
          getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [track1], getVideoTracks: () => [track1] }),
          enumerateDevices: vi.fn().mockResolvedValue([{ kind: 'videoinput', deviceId: 'cam-1', label: 'Integrated Camera' }]),
          addEventListener: vi.fn(),
          removeEventListener: vi.fn(),
        },
        configurable: true,
      })

      let resolveLateMvp: ((p: Prediction) => void) | null = null
      vi.spyOn(api, 'predictSequenceStep').mockImplementation(
        () =>
          new Promise<Prediction>((resolve) => {
            resolveLateMvp = resolve
          }),
      )
      vi.spyOn(api, 'predictFrame').mockResolvedValue(
        makeMvpPrediction({
          status: 'no_hand',
          gesture: null,
          model: { id: 'signary-landmark-core-v1', version: '1.0.0', engine: 'landmark_core', usable: true },
          source: 'frame',
        }),
      )
      vi.spyOn(api, 'clearSequenceSession').mockResolvedValue({ cleared: true })

      render(
        <MemoryRouter>
          <PresenterProvider>
            <RecognitionApp />
          </PresenterProvider>
        </MemoryRouter>,
      )

      await waitFor(() => expect(resolveLateMvp).not.toBeNull(), { timeout: 8000 })

      // Switch to landmark_core while mvp4 request is still in-flight
      await user.selectOptions(screen.getByLabelText(/Recognition engine/i), 'landmark_core')

      await act(async () => {
        resolveLateMvp?.(
          makeMvpPrediction({ gesture: { id: 'G01', label: 'Clapping', display: 'Clapping', kind: 'word', meaning: 'Clap' } }),
        )
      })

      // Late mvp4 response must never queue Clapping confirmation under landmark_core
      expect(screen.queryByRole('button', { name: /Confirm & speak/i })).not.toBeInTheDocument()
    },
    15000,
  )

  it('sends clean enrollment/session schema on MvpSampleCapturePanel save, surfaces conflicts, and supports withdrawal', async () => {
    const user = userEvent.setup()
    const enrollSpy = vi.spyOn(api, 'enrollParticipant').mockResolvedValue({ participant: { participant_id: 'mvp_p1' } })
    const consentSpy = vi.spyOn(api, 'grantConsent').mockResolvedValue({ consent: { consent_id: 'c1' } })
    const sessionSpy = vi.spyOn(api, 'createRecordingSession').mockResolvedValue({
      session: { session_id: 'mvp_sess_1', dataset_id: 'mvp_four_gestures', participant_id: 'mvp_p1' },
    })
    const addSampleSpy = vi
      .spyOn(api, 'addTemporalSample')
      .mockRejectedValue(
        new ApiError(409, 'participant_split_conflict', "Participant 'mvp_p1' is already assigned to split 'train'."),
      )
    const withdrawSpy = vi.spyOn(api, 'withdrawConsent').mockResolvedValue({ withdrawn: true })

    const { rerender } = render(
      <MvpSampleCapturePanel
        latestPrediction={makeMvpPrediction()}
        cameraActive={true}
        cameraStats={{ width: 1280, height: 720, frameRate: 30 }}
      />,
    )

    fireEvent.click(screen.getByText(/Controlled real-data capture/i))
    await user.click(screen.getByRole('checkbox'))
    await user.click(screen.getByRole('button', { name: /Record camera sample/i }))

    for (let i = 0; i < 8; i += 1) {
      rerender(
        <MvpSampleCapturePanel
          latestPrediction={makeMvpPrediction({ timing: { detect: 10, classify: 1, total: 11 + i } })}
          cameraActive={true}
          cameraStats={{ width: 1280, height: 720, frameRate: 30 }}
        />,
      )
    }

    expect(screen.getByText(/(8|9) frames/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Stop recording/i }))
    await user.click(screen.getByRole('button', { name: /Save approved sample/i }))

    await waitFor(() => expect(enrollSpy).toHaveBeenCalled())
    const enrollArg = enrollSpy.mock.calls[0][0] as Record<string, unknown>
    expect(enrollArg).not.toHaveProperty('notes')
    expect(enrollArg.preferred_hand).toBe('unknown')

    expect(consentSpy).toHaveBeenCalled()
    expect(sessionSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        session_id: 'mvp_sess_1',
        participant_id: 'mvp_p1',
        recording_metadata: expect.objectContaining({
          split_role: 'train',
          camera_fps: 30,
          camera_resolution: '1280x720',
        }),
      }),
      expect.any(Object),
    )
    expect(addSampleSpy).toHaveBeenCalled()
    expect(screen.getByText(/already assigned to split 'train'/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Withdraw & delete/i }))
    await waitFor(() =>
      expect(withdrawSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          subject_id: 'mvp_p1',
          dataset_id: 'mvp_four_gestures',
          delete_existing_data: true,
        }),
        expect.any(Object),
      ),
    )
  })
})
