import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../lib/api'
import RecognitionApp from './RecognitionApp'

describe('RecognitionApp evaluator walkthrough separation', () => {
  beforeEach(() => {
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
        createdAt: '2026-12-05T00:00:00Z',
        classCount: 12,
        rawClasses: ['open_palm'],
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
        summary: '12 gestures',
        isFullLanguageTranslation: false,
        supportsMotion: false,
        supportsGrammar: false,
        supportsFacialExpression: false,
        notes: '',
      },
      counts: { words: 11, controls: 1, total: 12 },
      gestures: [],
    })
  })

  it('clearly distinguishes predefined walkthrough data from live predictions and keeps transcript untouched', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter>
        <RecognitionApp />
      </MemoryRouter>,
    )

    const guideBtn = await screen.findByRole('button', { name: /Evaluator guide/i })
    await user.click(guideBtn)

    expect(
      screen.getByText(/Predefined walkthrough · simulated demonstration data \(not live model output\)/i),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Step 3' }))
    expect(screen.getByText(/Rejected as Uncertain — nothing inserted/i)).toBeInTheDocument()

    const textbox = screen.getByLabelText(/Recognised text/i)
    expect(textbox).toHaveValue('')
    expect(screen.getByText(/No gesture recognised yet/i)).toBeInTheDocument()
  })
})
