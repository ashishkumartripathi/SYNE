import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import TranscriptPanel from '../app/TranscriptPanel'
import PresenterViewport from '../components/PresenterViewport'
import HeroSceneWrapper from '../landing/HeroSceneWrapper'
import { PRESENTER_STORAGE_KEY, PresenterProvider, usePresenter } from './presenter'

function PresenterProbe() {
  const { presenter, presenters, setPresenterId } = usePresenter()
  return (
    <div>
      <span data-testid="active-id">{presenter.id}</span>
      <span data-testid="active-available">{String(presenter.available)}</span>
      <span data-testid="male-available">{String(presenters.male?.available)}</span>
      <button type="button" onClick={() => setPresenterId('male')}>
        select-male
      </button>
    </div>
  )
}

describe('PresenterProvider, PresenterViewport, HeroSceneWrapper, and TranscriptPanel accessibility', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.restoreAllMocks()
  })

  it('rejects SPA text/html fallbacks for male presenter and unlocks only when valid glTF-binary responds', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response('<!doctype html>', { status: 200, headers: { 'content-type': 'text/html' } }),
    )
    const { unmount } = render(
      <PresenterProvider>
        <PresenterProbe />
      </PresenterProvider>,
    )
    expect(screen.getByTestId('active-id')).toHaveTextContent('female')
    await waitFor(() => {
      expect(screen.getByTestId('male-available')).toHaveTextContent('false')
    })
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'select-male' }))
    expect(window.localStorage.getItem(PRESENTER_STORAGE_KEY)).toBe('male')
    expect(screen.getByTestId('active-available')).toHaveTextContent('false')
    unmount()

    // Now simulate valid GLB response on HEAD
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(null, { status: 200, headers: { 'content-type': 'model/gltf-binary' } }),
    )
    render(
      <PresenterProvider>
        <PresenterProbe />
      </PresenterProvider>,
    )
    await waitFor(() => {
      expect(screen.getByTestId('male-available')).toHaveTextContent('true')
    })
  })

  it('renders honest WebGL fallback and reduced-motion state in HeroSceneWrapper without crashing', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response('<html></html>', { status: 200, headers: { 'content-type': 'text/html' } }),
    )
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: query.includes('prefers-reduced-motion'),
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    })

    render(
      <PresenterProvider>
        <HeroSceneWrapper />
      </PresenterProvider>,
    )

    expect(await screen.findByText(/2D fallback · WebGL unavailable/i)).toBeInTheDocument()
    expect(screen.getByText(/Reduced motion/i)).toBeInTheDocument()

    // Sign posture pills remain interactive & aria-pressed updated in reduced-motion / fallback mode
    const user = userEvent.setup()
    const peaceBtn = screen.getByRole('button', { name: /PEACE/i })
    expect(peaceBtn).toHaveAttribute('aria-pressed', 'false')
    await user.click(peaceBtn)
    expect(peaceBtn).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByText(/Sign: PEACE/i)).toBeInTheDocument()

    // Unavailable sequence THANK YOU remains explicitly marked unavailable
    const thankBtn = screen.getByRole('button', { name: /Thank You · Unavail\./i })
    await user.click(thankBtn)
    expect(screen.getByText(/Unavailable sequence:/i)).toBeInTheDocument()
  })

  it('recovers from missing male presenter to Michelle inside PresenterViewport and connects TranscriptPanel speak callback', async () => {
    window.localStorage.setItem(PRESENTER_STORAGE_KEY, 'male')
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response('<html></html>', { status: 200, headers: { 'content-type': 'text/html' } }),
    )
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)

    const onSpeakText = vi.fn()
    const user = userEvent.setup()

    const { rerender } = render(
      <PresenterProvider>
        <PresenterViewport
          activeSignId="open_palm"
          activeSignLabel="HELLO"
          playing
          showControls
        />
        <TranscriptPanel
          text="HELLO WORLD"
          onChange={vi.fn()}
          onUndo={vi.fn()}
          onClear={vi.fn()}
          onSpace={vi.fn()}
          lastEvent={null}
          onSpeakText={onSpeakText}
          speaking={false}
          speechSupported
        />
      </PresenterProvider>,
    )

    // Missing Liam notice shown + one-click restoration button works
    expect(await screen.findByText(/Male 3D asset missing/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Switch to Michelle \(3D Ready\)/i }))
    expect(window.localStorage.getItem(PRESENTER_STORAGE_KEY)).toBe('female')

    // TranscriptPanel Speak triggers unified onSpeakText callback instead of bypassing voice settings
    await user.click(screen.getByRole('button', { name: /Replay \/ Speak/i }))
    expect(onSpeakText).toHaveBeenCalledWith('HELLO WORLD')

    // External speaking flag updates TranscriptPanel status cleanly
    rerender(
      <PresenterProvider>
        <PresenterViewport
          activeSignId="open_palm"
          activeSignLabel="HELLO"
          playing
          speaking
          spokenPhrase="HELLO WORLD"
          showControls
        />
        <TranscriptPanel
          text="HELLO WORLD"
          onChange={vi.fn()}
          onUndo={vi.fn()}
          onClear={vi.fn()}
          onSpace={vi.fn()}
          lastEvent={null}
          onSpeakText={onSpeakText}
          speaking
          speechSupported
        />
      </PresenterProvider>,
    )
    expect(screen.getByRole('button', { name: /Speaking…/i })).toBeInTheDocument()
    expect(screen.getByText(/Speaking · "HELLO WORLD"/i)).toBeInTheDocument()
  })
})
