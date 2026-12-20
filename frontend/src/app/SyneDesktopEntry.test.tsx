import { act, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { api } from '../lib/api'

describe('Syne Desktop vs Web Entrypoint Separation (Mission 02)', () => {
  const originalTauriInternals = (window as unknown as { __TAURI_INTERNALS__?: unknown }).__TAURI_INTERNALS__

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

    vi.spyOn(api, 'health').mockResolvedValue({
      status: 'ok',
      version: '1.0.0',
      uptimeSeconds: 10,
      checks: { registry: 'ok', classifier: 'ok', detector: 'ok' },
      model: { id: 'signary-landmark-core-v1', version: '1.0.0', loaded: true },
      engines: 2,
    })
    vi.spyOn(api, 'models').mockResolvedValue({
      schemaVersion: 2,
      active: 'signary-landmark-core-v1',
      activeByEngine: {
        landmark_core: 'signary-landmark-core-v1',
        landmark_ml: null,
        landmark_temporal: null,
        asl_cnn: null,
      },
      models: [
        {
          id: 'signary-landmark-core-v1',
          displayName: 'Signary Landmark Core v1',
          version: '1.0.0',
          modelFamily: 'landmark_core',
          engineType: 'deterministic_geometric_rules',
          status: 'active',
          usable: true,
          validated: true,
          trained: false,
          calibrated: false,
          sha256: {},
          metrics: {},
          notes: 'Baseline offline rules.',
        },
      ],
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

  afterEach(() => {
    if (originalTauriInternals === undefined) {
      delete (window as unknown as { __TAURI_INTERNALS__?: unknown }).__TAURI_INTERNALS__
    } else {
      ;(window as unknown as { __TAURI_INTERNALS__?: unknown }).__TAURI_INTERNALS__ = originalTauriInternals
    }
  })

  it(
    'launches Windows Desktop (Tauri) root directly into calm offline-first Syne communication workspace without landing page or engineering clutter',
    async () => {
      ;(window as unknown as { __TAURI_INTERNALS__?: unknown }).__TAURI_INTERNALS__ = { invoke: vi.fn() }

      render(
        <MemoryRouter initialEntries={['/']}>
          <App />
        </MemoryRouter>,
      )

      expect(await screen.findByText(/Communication workspace/i, {}, { timeout: 15000 })).toBeInTheDocument()
      expect(screen.getAllByText('Syne').length).toBeGreaterThan(0)
      expect(screen.queryByRole('link', { name: /Explore Syne/i })).not.toBeInTheDocument()
      expect(screen.queryByRole('link', { name: 'Vocabulary' })).not.toBeInTheDocument()
      expect(screen.queryByRole('link', { name: 'Home' })).not.toBeInTheDocument()

      // Mission 03 calm communication defaults: everyday phrases & language pack available, engineering chrome hidden
      expect(screen.getByRole('button', { name: /Language: ASL/i })).toBeInTheDocument()
      expect(screen.getByText(/Everyday Phrases \(Offline\)/i)).toBeInTheDocument()
      expect(screen.queryByLabelText(/Recognition engine/i)).not.toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /Backend setup/i })).not.toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /Live diagnostics/i })).not.toBeInTheDocument()

      // Everyday phrase works offline straight into transcript without a backend
      fireEvent.click(screen.getByRole('button', { name: 'Thank you.' }))
      expect(screen.getByLabelText(/Recognised text/i)).toHaveValue('Thank you.')

      // Offline network shows calm informational status instead of claiming backend is mandatory
      act(() => {
        window.dispatchEvent(new Event('offline'))
      })
      expect(screen.getByText(/Offline mode · On-device recognition/i)).toBeInTheDocument()
      expect(screen.getByText(/On-device · Offline ready/i)).toBeInTheDocument()

      // Remote pack download fails honestly offline without breaking installed ASL starter
      fireEvent.click(screen.getByRole('button', { name: /Language: ASL/i }))
      fireEvent.click(screen.getByRole('button', { name: /^Download$/i }))
      expect(screen.getByText(/Offline: Connect to download new language packs/i)).toBeInTheDocument()

      // Opt-in Advanced reveals technical diagnostics & engine selector cleanly
      fireEvent.click(screen.getByRole('button', { name: /Advanced/i }))
      expect(screen.getByLabelText(/Recognition engine/i)).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /Backend setup/i })).toBeInTheDocument()
    },
    20000,
  )

  it('keeps public Syne landing showcase on Web root and calm product UI on /app?demo=1', async () => {
    delete (window as unknown as { __TAURI_INTERNALS__?: unknown }).__TAURI_INTERNALS__

    const { unmount } = render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('link', { name: /Explore Syne/i })).toBeInTheDocument()
    expect(screen.getAllByText('Syne').length).toBeGreaterThan(0)
    unmount()

    window.history.pushState({}, '', '/app?demo=1')
    try {
      render(
        <MemoryRouter initialEntries={['/app?demo=1']}>
          <App />
        </MemoryRouter>,
      )
      expect(await screen.findByText(/Welcome to SYNE/i, {}, { timeout: 15000 })).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /Live diagnostics/i })).not.toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /Backend setup/i })).not.toBeInTheDocument()
    } finally {
      window.history.pushState({}, '', '/')
    }
  })
})
