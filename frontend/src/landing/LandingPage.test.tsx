import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../lib/api'
import LandingPage from './LandingPage'

describe('LandingPage 3D experience & accessibility fallbacks', () => {
  beforeEach(() => {
    class MockIntersectionObserver {
      observe = vi.fn()
      unobserve = vi.fn()
      disconnect = vi.fn()
      takeRecords = vi.fn(() => [])
      root = null
      rootMargin = ''
      thresholds = []
    }
    Object.defineProperty(globalThis, 'IntersectionObserver', {
      value: MockIntersectionObserver,
      configurable: true,
      writable: true,
    })

    vi.spyOn(api, 'health').mockResolvedValue({
      status: 'ok',
      version: '1.0.0',
      uptimeSeconds: 12,
      checks: { registry: 'ok', classifier: 'ok', detector: 'ok' },
      model: { id: 'signary-landmark-core-v1', version: '1.0.0', loaded: true },
      engines: 2,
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
      counts: { words: 11, controls: 1, total: 12 },
      gestures: [],
    })
  })

  it('renders hero copy, primary/secondary CTAs, and graceful 2D fallback when WebGL is unavailable', async () => {
    const originalGetContext = HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext = vi.fn(() => null) as typeof originalGetContext

    try {
      render(
        <MemoryRouter>
          <LandingPage />
        </MemoryRouter>,
      )

      expect(screen.getByRole('heading', { name: /Communication, made more accessible\./i })).toBeInTheDocument()
      expect(screen.getAllByRole('link', { name: /Launch Sign Recognition/i }).length).toBeGreaterThan(0)
      expect(screen.getByRole('link', { name: /Explore Syne/i })).toHaveAttribute('href', '#introduction')
      expect(await screen.findByText(/2D fallback · WebGL unavailable on this browser/i)).toBeInTheDocument()
    } finally {
      HTMLCanvasElement.prototype.getContext = originalGetContext
    }
  })

  it('respects prefers-reduced-motion and supports sign playback controls + unavailable phrase labelling', async () => {
    const user = userEvent.setup()
    const originalMatchMedia = window.matchMedia
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: query.includes('prefers-reduced-motion'),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }))

    try {
      render(
        <MemoryRouter>
          <LandingPage />
        </MemoryRouter>,
      )

      expect(await screen.findByText(/Reduced motion/i)).toBeInTheDocument()

      await user.click(screen.getByRole('button', { name: 'PEACE' }))
      expect(screen.getByText(/Sign: PEACE/i)).toBeInTheDocument()

      const slowBtn = screen.getByRole('button', { name: /0\.5x slow/i })
      expect(slowBtn).toHaveAttribute('aria-pressed', 'false')
      await user.click(slowBtn)
      expect(slowBtn).toHaveAttribute('aria-pressed', 'true')

      await user.click(screen.getByRole('button', { name: /THANK YOU/i }))
      expect(screen.getByText(/Unavailable sequence:/i)).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Replay' })).toBeDisabled()
    } finally {
      window.matchMedia = originalMatchMedia
    }
  })
})
