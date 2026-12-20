import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../lib/api'
import DatasetStudio from './DatasetStudio'

describe('DatasetStudio Mission 10 governance & privacy controls', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.spyOn(api, 'models').mockResolvedValue({
      schemaVersion: 2,
      active: 'signary-landmark-core-v1',
      activeByEngine: { landmark_core: 'signary-landmark-core-v1', landmark_ml: null, landmark_temporal: null, asl_cnn: null },
      models: [],
    })
    vi.spyOn(api, 'vocabulary').mockResolvedValue({
      schemaVersion: 2,
      engine: 'landmark_core',
      scope: { summary: '', isFullLanguageTranslation: false, supportsMotion: false, supportsGrammar: false, supportsFacialExpression: false, notes: '' },
      counts: { words: 11, controls: 1, total: 12 },
      gestures: [{ id: 'open_palm', label: 'Open Palm', display: 'HELLO', kind: 'word', meaning: 'HELLO', handConfiguration: '', limitations: '', modelSupport: { supported: true, rawClasses: ['open_palm'], trainSamples: 0, trainSamplesKnown: true }, tags: [] }],
    })
    vi.spyOn(api, 'listDatasets').mockResolvedValue({ datasets: [] })
    vi.spyOn(api, 'getConsentPolicy').mockResolvedValue({
      retentionPolicyDays: 30,
      whyRecordingsAreUsed: 'Local participant-disjoint evaluation only.',
    })
    vi.spyOn(api, 'listParticipants').mockResolvedValue({
      participants: [
        {
          participant_id: 'user_1',
          consent_status: 'active',
          withdrawn: false,
          active_purposes: ['temporal_training'],
        },
      ],
    })
    vi.spyOn(api, 'listSessions').mockResolvedValue({ dataset_id: 'local_custom', sessions: [] })
    vi.spyOn(api, 'listTemporalSamples').mockResolvedValue({ dataset_id: 'local_custom', samples: [] })
    vi.spyOn(api, 'listTemporalVersions').mockResolvedValue({ dataset_id: 'local_custom', versions: [] })
    vi.spyOn(api, 'getEvaluationReadiness').mockResolvedValue({
      ready_for_evaluation: false,
      verified_accepted_sample_count: 0,
      participant_count: 0,
      notice: 'Pending human data.',
    })
  })

  it('displays consent disclosure, participant withdrawal control, and retention dry-run check', async () => {
    const user = userEvent.setup()
    const withdrawSpy = vi.spyOn(api, 'withdrawConsent').mockResolvedValue({ withdrawal: { consent_id: 'wdr_1' } })
    const purgeSpy = vi.spyOn(api, 'purgeRetention').mockResolvedValue({
      expired_samples: 0,
      temporal: { expired_samples: 0 },
    })

    render(
      <MemoryRouter>
        <DatasetStudio />
      </MemoryRouter>,
    )

    expect(await screen.findByText(/Consent, Privacy & Retention Disclosure/i)).toBeInTheDocument()
    expect(screen.getByText(/user_1/i)).toBeInTheDocument()
    expect(screen.getByText(/Held-Out Human Evaluation Status/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Dry-run Check/i }))
    await waitFor(() => expect(purgeSpy).toHaveBeenCalledWith(expect.objectContaining({ dry_run: true }), expect.any(Object)))

    await user.click(screen.getByRole('button', { name: /Withdraw & Delete/i }))
    await waitFor(() => expect(withdrawSpy).toHaveBeenCalledWith(expect.objectContaining({ subject_id: 'user_1', delete_existing_data: true }), expect.any(Object)))
  })
})
