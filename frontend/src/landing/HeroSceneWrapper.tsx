import { Component, Suspense, lazy, useEffect, useState, type ReactNode } from 'react'
import HandGlyphSvg from '../components/HandGlyphSvg'
import PresenterSwitcher from '../components/PresenterSwitcher'
import { EDGES, FINGERTIPS, LANDMARKS, project2D } from '../lib/handLandmarks'
import { usePresenter } from '../lib/presenter'
import { SIGN_SEQUENCES, getSignSequence } from '../lib/signAnimations'

const Hero3DScene = lazy(() => import('./Hero3DScene'))

export function supportsWebGL(): boolean {
  try {
    const canvas = document.createElement('canvas')
    const ctx =
      canvas.getContext('webgl2') ??
      canvas.getContext('webgl') ??
      canvas.getContext('experimental-webgl')
    return Boolean(ctx)
  } catch {
    return false
  }
}

class SceneErrorBoundary extends Component<
  { resetKey: string; fallback: ReactNode; children: ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false }

  static getDerivedStateFromError() {
    return { hasError: true }
  }

  componentDidUpdate(prevProps: { resetKey: string }) {
    if (prevProps.resetKey !== this.props.resetKey && this.state.hasError) {
      this.setState({ hasError: false })
    }
  }

  render() {
    if (this.state.hasError) return this.props.fallback
    return this.props.children
  }
}

export function HeroFallbackGraphic({ reason }: { reason: string }) {
  const nodes = LANDMARKS.map((lm) => project2D(lm))
  return (
    <div
      className="flex h-full w-full flex-col items-center justify-center bg-surface/90 p-5 text-center"
      role="img"
      aria-label="SYNE 21-point hand landmark architectural fallback"
    >
      <svg viewBox="0 0 100 100" className="h-40 w-40 max-w-full sm:h-48 sm:w-48" aria-hidden="true">
        <circle cx="50" cy="50" r="42" fill="#FAF4EC" />
        <circle cx="50" cy="50" r="35" fill="none" stroke="#E6DACB" strokeWidth="0.6" strokeDasharray="2 2" />
        {EDGES.map(([a, b], i) => (
          <line
            key={i}
            x1={nodes[a][0]}
            y1={nodes[a][1]}
            x2={nodes[b][0]}
            y2={nodes[b][1]}
            stroke="#8A220D"
            strokeWidth="0.8"
            strokeLinecap="round"
            opacity="0.7"
          />
        ))}
        {nodes.map(([x, y], i) => (
          <circle
            key={i}
            cx={x}
            cy={y}
            r={FINGERTIPS.has(i) ? 2.1 : 1.4}
            fill={FINGERTIPS.has(i) ? '#FF5A1F' : '#121110'}
          />
        ))}
      </svg>
      <p className="mt-2 font-mono text-[10px] uppercase tracking-[0.12em] text-brand-700">
        {reason}
      </p>
      <p className="mt-1 max-w-[34ch] text-xs text-ink-muted">
        All recognition and dataset features remain fully operational without WebGL.
      </p>
    </div>
  )
}

const FEATURED_SIGN_IDS = ['open_palm', 'peace_sign', 'ok_sign', 'thumbs_up', 'i_love_you', 'thank_you']

export default function HeroSceneWrapper() {
  const { presenter, setPresenterId, retryProbe } = usePresenter()
  const [webglReady, setWebglReady] = useState<'checking' | 'ready' | 'unavailable'>('checking')
  const [reducedMotion, setReducedMotion] = useState(false)
  const [lowPerf, setLowPerf] = useState(false)

  const [selectedSignId, setSelectedSignId] = useState<string>('open_palm')
  const [playing, setPlaying] = useState<boolean>(true)
  const [slowMode, setSlowMode] = useState<boolean>(false)
  const [replayNonce, setReplayNonce] = useState<number>(0)

  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    const syncMotion = (matches: boolean) => {
      setReducedMotion(matches)
      if (matches) setPlaying(false)
    }
    syncMotion(mq?.matches ?? false)
    const onChange = (e: MediaQueryListEvent) => syncMotion(e.matches)
    mq?.addEventListener?.('change', onChange)

    const cores = navigator.hardwareConcurrency ?? 4
    setLowPerf(cores <= 2 || window.innerWidth < 420)
    setWebglReady(supportsWebGL() ? 'ready' : 'unavailable')

    return () => {
      mq?.removeEventListener?.('change', onChange)
    }
  }, [])

  const currentSpec = getSignSequence(selectedSignId)
  const featured = SIGN_SEQUENCES.filter((s) => FEATURED_SIGN_IDS.includes(s.id))

  return (
    <div
      className="mx-auto flex w-full max-w-[540px] flex-col overflow-hidden rounded-2xl border border-line bg-surface shadow-card"
    >
      {/* Structured Top HUD (clear of presenter silhouette) */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-paper px-3 py-2.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.1em] text-brand-700">
            <span className="h-1.5 w-1.5 rounded-full bg-signal" aria-hidden="true" />
            {currentSpec.available ? `Sign: ${currentSpec.display}` : 'Unvalidated phrase'}
          </span>
          {reducedMotion && (
            <span className="rounded-full border border-line bg-surface px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.1em] text-ink-muted">
              Reduced motion
            </span>
          )}
        </div>

        <PresenterSwitcher compact />
      </div>

      {/* Main 3D Stage Viewport */}
      <div
        className="relative h-[300px] w-full overflow-hidden sm:h-[380px]"
        style={{
          backgroundImage:
            'radial-gradient(ellipse 68% 60% at 50% 34%, rgba(255,254,250,0.96), rgba(250,236,224,0.72) 58%, rgba(242,232,220,0.90) 100%)',
        }}
      >
        {webglReady === 'checking' && <HeroFallbackGraphic reason="Preparing 3D studio stage…" />}

        {webglReady === 'unavailable' && (
          <HeroFallbackGraphic reason="2D fallback · WebGL unavailable on this browser" />
        )}

        {webglReady === 'ready' && !presenter.available && (
          <div className="flex h-full w-full flex-col items-center justify-center gap-3 px-5 py-4 text-center">
            <HandGlyphSvg gestureId={currentSpec.available ? currentSpec.id : 'open_palm'} className="h-20 w-20" />
            <span className="rounded-full border border-warn/30 bg-warn-soft px-2.5 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.09em] text-warn">
              Male 3D asset missing
            </span>
            <p className="font-display text-xl text-ink">{presenter.name} ({presenter.roleLabel})</p>
            <p className="max-w-[38ch] text-xs leading-relaxed text-ink-muted">
              {presenter.missingAssetNotice}
            </p>
            <div className="flex flex-wrap items-center justify-center gap-2">
              <button
                type="button"
                onClick={() => setPresenterId('female')}
                className="btn-quiet border border-line bg-surface !px-3.5 !py-1.5 !text-[11px]"
              >
                Return to Michelle (3D Ready)
              </button>
              <button
                type="button"
                onClick={retryProbe}
                className="btn-quiet border border-line bg-paper !px-3 !py-1.5 !text-[11px]"
              >
                Retry check
              </button>
            </div>
          </div>
        )}

        {webglReady === 'ready' && presenter.available && (
          <SceneErrorBoundary
            resetKey={presenter.modelUrl}
            fallback={<HeroFallbackGraphic reason="2D fallback · 3D asset unavailable" />}
          >
            <Suspense fallback={<HeroFallbackGraphic reason="Loading 3D human character…" />}>
              <Hero3DScene
                activeSignId={currentSpec.available ? currentSpec.id : null}
                playing={playing}
                slowMode={slowMode}
                replayNonce={replayNonce}
                reducedMotion={reducedMotion}
                lowPerf={lowPerf}
                modelUrl={presenter.modelUrl}
              />
            </Suspense>
          </SceneErrorBoundary>
        )}
      </div>

      {/* Playback & Sign Controls Dock (below 3D canvas — zero obstruction) */}
      <div className="border-t border-line bg-surface p-3">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <span className="font-mono text-[9.5px] uppercase tracking-[0.09em] text-ink-muted">
            Demonstrate gesture
          </span>
          <div className="flex items-center gap-1 rounded-full border border-line bg-paper p-0.5">
            <button
              type="button"
              onClick={() => setPlaying((p) => !p)}
              disabled={!currentSpec.available}
              className="rounded-full px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.06em] text-ink-soft transition-colors hover:bg-surface hover:text-ink disabled:opacity-45"
            >
              {playing ? 'Pause' : 'Play'}
            </button>
            <button
              type="button"
              onClick={() => {
                setPlaying(true)
                setReplayNonce((n) => n + 1)
              }}
              disabled={!currentSpec.available}
              className="rounded-full px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.06em] text-ink-soft transition-colors hover:bg-surface hover:text-ink disabled:opacity-45"
            >
              Replay
            </button>
            <button
              type="button"
              aria-pressed={slowMode}
              onClick={() => setSlowMode((s) => !s)}
              disabled={!currentSpec.available}
              className={`rounded-full px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.06em] transition-colors disabled:opacity-45 ${
                slowMode
                  ? 'bg-brand-500 text-surface'
                  : 'text-ink-muted hover:bg-surface hover:text-ink'
              }`}
            >
              0.5x slow
            </button>
          </div>
        </div>

        <div
          className="flex flex-wrap items-center gap-1.5"
          role="group"
          aria-label="Sign posture preview selector"
        >
          {featured.map((seq) => {
            const active = selectedSignId === seq.id
            return (
              <button
                key={seq.id}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  setSelectedSignId(seq.id)
                  setPlaying(seq.available && !reducedMotion)
                  setReplayNonce((n) => n + 1)
                }}
                className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors ${
                  active
                    ? seq.available
                      ? 'border-brand-500 bg-brand-500 text-surface shadow-sm'
                      : 'border-warn bg-warn-soft text-warn'
                    : seq.available
                      ? 'border-line bg-paper text-ink-soft hover:border-brand-300'
                      : 'border-dashed border-line-strong bg-paper text-ink-muted hover:border-warn'
                }`}
              >
                {seq.available ? seq.display : `${seq.label.replace(' (Dynamic)', '')} · Unavail.`}
              </button>
            )
          })}
        </div>

        <p
          className="mt-2 truncate text-[11px] text-ink-muted"
          title={currentSpec.available ? currentSpec.handConfiguration : currentSpec.unavailableReason}
        >
          {currentSpec.available ? (
            <>
              <strong className="font-medium text-ink">{currentSpec.label}:</strong>{' '}
              {currentSpec.handConfiguration}
            </>
          ) : (
            <span className="text-warn">
              <strong>Unavailable sequence:</strong> {currentSpec.unavailableReason}
            </span>
          )}
        </p>
      </div>
    </div>
  )
}
