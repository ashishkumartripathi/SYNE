import { Component, Suspense, lazy, useEffect, useState, type ReactNode } from 'react'
import { HeroFallbackGraphic, supportsWebGL } from '../landing/HeroSceneWrapper'
import { usePresenter } from '../lib/presenter'
import HandGlyphSvg from './HandGlyphSvg'
import SpeechWaveform from './SpeechWaveform'

const Hero3DScene = lazy(() => import('../landing/Hero3DScene'))

class ViewportErrorBoundary extends Component<
  { resetKey: string; onRetry: () => void; presenterName: string; children: ReactNode },
  { hasError: boolean; message: string | null }
> {
  state = { hasError: false, message: null as string | null }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error?.message || '3D asset failed to decode' }
  }

  componentDidUpdate(prevProps: { resetKey: string }) {
    if (prevProps.resetKey !== this.props.resetKey && this.state.hasError) {
      this.setState({ hasError: false, message: null })
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex h-full min-h-[220px] w-full flex-col items-center justify-center gap-3 p-4 text-center">
          <HeroFallbackGraphic reason={`3D load error (${this.props.presenterName})`} />
          <button
            type="button"
            onClick={() => {
              this.setState({ hasError: false, message: null })
              this.props.onRetry()
            }}
            className="btn-quiet border border-brand-200 bg-surface !px-3 !py-1.5 !text-[11px] text-brand-700"
          >
            Retry 3D presenter
          </button>
        </div>
      )
    }
    return this.props.children
  }
}

export interface PresenterViewportProps {
  activeSignId: string | null
  activeSignLabel?: string | null
  playing: boolean
  slowMode?: boolean
  replayNonce?: number
  speaking?: boolean
  spokenPhrase?: string | null
  showParticles?: boolean
  showControls?: boolean
  onTogglePlay?: () => void
  onReplay?: () => void
  onToggleSlow?: () => void
}

/**
 * Structured non-overlapping 3D presenter viewport for Recognition Studio.
 * Keeps status HUD and playback controls in dedicated header/footer strips
 * outside the WebGL canvas bounds so the character is never occluded.
 */
export default function PresenterViewport({
  activeSignId,
  activeSignLabel = null,
  playing,
  slowMode = false,
  replayNonce = 0,
  speaking = false,
  spokenPhrase = null,
  showParticles = false,
  showControls = false,
  onTogglePlay,
  onReplay,
  onToggleSlow,
}: PresenterViewportProps) {
  const { presenter, setPresenterId, retryProbe } = usePresenter()
  const [webglReady, setWebglReady] = useState<'checking' | 'ready' | 'unavailable'>('checking')
  const [reducedMotion, setReducedMotion] = useState(false)
  const [lowPerf, setLowPerf] = useState(false)
  const [sceneRetryNonce, setSceneRetryNonce] = useState(0)

  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    setReducedMotion(mq?.matches ?? false)
    const onChange = (e: MediaQueryListEvent) => setReducedMotion(e.matches)
    mq?.addEventListener?.('change', onChange)
    const cores = navigator.hardwareConcurrency ?? 4
    setLowPerf(cores <= 2 || window.innerWidth < 420)
    setWebglReady(supportsWebGL() ? 'ready' : 'unavailable')
    return () => {
      mq?.removeEventListener?.('change', onChange)
    }
  }, [])

  const stateSymbol = speaking ? '◉' : activeSignId && playing ? '▶' : activeSignId ? '❚❚' : '○'
  const stateLabel =
    speaking && spokenPhrase
      ? `Speaking · "${spokenPhrase}"`
      : activeSignId
        ? playing
          ? `Signing · ${activeSignLabel ?? activeSignId.toUpperCase()}`
          : `Paused · ${activeSignLabel ?? activeSignId.toUpperCase()}`
        : 'Idle · Attentive'

  return (
    <div className="flex h-full min-h-[280px] w-full flex-col overflow-hidden rounded-xl border border-line bg-gradient-to-b from-[#FFFEFA] via-[#FAF2E8] to-[#F3E7DA]">
      {/* Dedicated top status strip — zero overlap with 3D model head */}
      <div className="flex items-center justify-between gap-2 border-b border-line/80 bg-surface/95 px-3 py-1.5">
        <span
          className={`inline-flex min-w-0 items-center gap-1.5 font-mono text-[9.5px] uppercase tracking-[0.08em] ${
            speaking ? 'text-brand-700' : activeSignId && playing ? 'text-brand-700' : 'text-ink-muted'
          }`}
          role="status"
          aria-live="polite"
        >
          <span aria-hidden="true" className={speaking ? 'text-signal' : 'text-brand-600'}>
            {stateSymbol}
          </span>
          <span className="truncate">{stateLabel}</span>
        </span>
        <SpeechWaveform active={speaking} />
      </div>

      {/* Main 3D stage or explicit honest fallback */}
      <div className="relative flex-1 min-h-[220px] w-full overflow-hidden">
        {!presenter.available ? (
          <div className="flex h-full w-full flex-col items-center justify-center gap-3 p-4 text-center">
            <HandGlyphSvg gestureId={activeSignId || 'open_palm'} className="h-16 w-16" />
            <div className="space-y-1">
              <span className="inline-block rounded-full border border-warn/30 bg-warn-soft px-2.5 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.09em] text-warn">
                ! Male 3D asset missing
              </span>
              <p className="font-display text-lg text-ink">{presenter.name} · 3D Asset Dependency</p>
              <p className="mx-auto max-w-[34ch] text-[11.5px] leading-relaxed text-ink-muted">
                {presenter.missingAssetNotice}
              </p>
            </div>
            <div className="flex flex-wrap items-center justify-center gap-2">
              <button
                type="button"
                onClick={() => setPresenterId('female')}
                className="btn-quiet border border-line bg-surface !px-3 !py-1.5 !text-[11px]"
              >
                Switch to Michelle (3D Ready)
              </button>
              <button
                type="button"
                onClick={retryProbe}
                className="btn-quiet border border-line bg-paper !px-2.5 !py-1.5 !text-[11px]"
              >
                Re-check GLB
              </button>
            </div>
          </div>
        ) : (
          <>
            {webglReady === 'checking' && <HeroFallbackGraphic reason="Preparing 3D presenter…" />}
            {webglReady === 'unavailable' && (
              <HeroFallbackGraphic reason="2D fallback · WebGL unavailable on this browser" />
            )}
            {webglReady === 'ready' && (
              <ViewportErrorBoundary
                resetKey={`${presenter.modelUrl}:${sceneRetryNonce}`}
                presenterName={presenter.name}
                onRetry={() => setSceneRetryNonce((n) => n + 1)}
              >
                <Suspense
                  fallback={<HeroFallbackGraphic reason="Loading 3D human presenter…" />}
                >
                  <Hero3DScene
                    activeSignId={activeSignId}
                    playing={playing && !reducedMotion}
                    slowMode={slowMode}
                    replayNonce={replayNonce}
                    reducedMotion={reducedMotion}
                    lowPerf={lowPerf}
                    speaking={speaking}
                    modelUrl={presenter.modelUrl}
                    showParticles={showParticles}
                  />
                </Suspense>
              </ViewportErrorBoundary>
            )}
          </>
        )}
      </div>

      {/* Dedicated bottom playback controls bar — never floats over presenter body */}
      {showControls && presenter.available && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line/80 bg-surface/95 px-3 py-1.5">
          <span className="font-mono text-[9px] uppercase tracking-[0.09em] text-ink-muted">
            3D Playback
          </span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              aria-label={playing ? 'Pause presenter' : 'Play presenter'}
              onClick={onTogglePlay}
              disabled={!activeSignId || reducedMotion}
              className="rounded-full border border-line bg-paper px-2.5 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.06em] text-ink-soft transition-colors hover:border-brand-300 hover:text-ink disabled:opacity-40"
            >
              {playing ? 'Pause' : 'Play'}
            </button>
            <button
              type="button"
              aria-label="Replay presenter"
              onClick={onReplay}
              disabled={!activeSignId}
              className="rounded-full border border-line bg-paper px-2.5 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.06em] text-ink-soft transition-colors hover:border-brand-300 hover:text-ink disabled:opacity-40"
            >
              Replay
            </button>
            <button
              type="button"
              aria-pressed={slowMode}
              onClick={onToggleSlow}
              disabled={!activeSignId}
              className={`rounded-full border px-2.5 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.06em] transition-colors disabled:opacity-40 ${
                slowMode
                  ? 'border-brand-500 bg-brand-500 text-surface'
                  : 'border-line bg-paper text-ink-muted hover:text-ink'
              }`}
            >
              0.5x
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
