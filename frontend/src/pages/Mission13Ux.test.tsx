import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import RecognitionPanel from '../app/RecognitionPanel'
import Nav from '../landing/Nav'
import Hero from '../landing/sections/Hero'
import VocabularyShowcase from '../landing/sections/VocabularyShowcase'
import { api } from '../lib/api'
import { PresenterProvider } from '../lib/presenter'
import type { Prediction } from '../lib/types'

describe('Mission 13 Flagship UX, Information Architecture, Vocabulary Grouping & Recognition Feedback', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    Object.defineProperty(window, 'IntersectionObserver', {
      writable: true,
      configurable: true,
      value: class {
        observe() {}
        unobserve() {}
        disconnect() {}
        takeRecords() {
          return []
        }
      },
    })
  })

  it('exposes consistent cross-product navigation links and mobile menu controls', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter>
        <Nav />
      </MemoryRouter>,
    )

    expect(screen.getByRole('link', { name: 'Syne home' })).toHaveAttribute('href', '/')
    expect(screen.getByRole('link', { name: 'Vocabulary' })).toHaveAttribute('href', '#vocabulary')
    expect(screen.getByRole('link', { name: 'Accessibility & privacy' })).toHaveAttribute(
      'href',
      '#accessibility-privacy',
    )
    expect(screen.getByRole('link', { name: 'Docs' })).toHaveAttribute('href', '/docs/AI_MODEL_CARD.md')
    expect(screen.getByRole('link', { name: 'Evaluation & Dataset' })).toHaveAttribute('href', '/dataset')
    expect(screen.getByRole('link', { name: /Launch Sign Recognition/i })).toHaveAttribute('href', '/app')

    const toggleBtn = screen.getByRole('button', { name: /Open menu/i })
    await user.click(toggleBtn)
    expect(screen.getByRole('button', { name: /Close menu/i })).toBeInTheDocument()
  })

  it('presents honest static-first copy in Hero and separates all 5 capability groups in VocabularyShowcase', async () => {
    vi.spyOn(api, 'vocabulary').mockRejectedValue(new Error('offline in test'))

    render(
      <MemoryRouter>
        <PresenterProvider>
          <Hero />
          <VocabularyShowcase />
        </PresenterProvider>
      </MemoryRouter>,
    )

    expect(screen.getByText(/inspects static handshape locally/i)).toBeInTheDocument()

    // Secondary Gesture Reference starts collapsed by default so visitors see flashcards first
    const user = userEvent.setup()
    const toggleRefBtn = screen.getByRole('button', { name: /Browse all gestures/i })
    expect(toggleRefBtn).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('heading', { name: /1\. Verified static signs/i })).not.toBeInTheDocument()

    await user.click(toggleRefBtn)
    expect(toggleRefBtn).toHaveAttribute('aria-expanded', 'true')

    // Verify all 5 explicit capability sections are displayed cleanly once expanded
    expect(screen.getByRole('heading', { name: /1\. Verified static signs/i })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /2\. Implemented · awaiting evaluation/i })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /3\. Motion-dependent signs/i })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /4\. Body-anchored signs/i })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /5\. Unsupported expressions/i })).toBeInTheDocument()

    // Internal ID + notes + requirements visible
    expect(screen.getByText('(thank_you)')).toBeInTheDocument()
    expect(screen.getByText('(my_name_is)')).toBeInTheDocument()

    // Filtering by Body Anchored isolates group 4 cleanly
    const bodyFilterBtn = screen.getByRole('button', { name: /Body Anchored \(/i })
    await user.click(bodyFilterBtn)
    expect(bodyFilterBtn).toHaveAttribute('aria-pressed', 'true')
    expect(screen.queryByRole('heading', { name: /5\. Unsupported expressions/i })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /4\. Body-anchored signs/i })).toBeInTheDocument()
  })

  it('surfaces explicit small-hand / low-light, multi-hand, and rejection feedback in RecognitionPanel', () => {
    const smallHandPred: Prediction = {
      status: 'uncertain',
      gesture: null,
      confidence: 0.42,
      margin: 0.05,
      rejection: { reason: 'low_confidence', confidenceAccepted: false },
      alternatives: [],
      hand: {
        detected: true,
        count: 2,
        handedness: 'Left',
        score: 0.71,
        bbox: { x: 0.3, y: 0.3, w: 0.1, h: 0.12 },
        tooSmall: true,
        landmarks: undefined,
      },
      frame: { width: 640, height: 480 },
      timing: { detect: 9, classify: 1, total: 10 },
      source: 'frame',
      model: { id: 'signary-landmark-core-v1', version: '1.0.0' },
    }

    render(
      <RecognitionPanel
        prediction={smallHandPred}
        pendingRatio={0}
        pendingLabel={null}
        holding={false}
        confidenceThreshold={0.62}
        marginThreshold={0.14}
      />,
    )

    expect(screen.getByText(/Hand small or dim · move closer & check front light/i)).toBeInTheDocument()
    expect(screen.getByText(/2 hands · primary only/i)).toBeInTheDocument()
    expect(screen.getByText(/conf 42\.0%/i)).toBeInTheDocument()
    expect(screen.getByText(/margin 5\.0/i)).toBeInTheDocument()
  })
})
