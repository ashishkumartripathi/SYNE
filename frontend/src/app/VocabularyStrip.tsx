import { useEffect, useMemo, useState } from 'react'
import HandGlyphSvg from '../components/HandGlyphSvg'
import { api } from '../lib/api'
import type { GestureEntry, RecognitionEngineName } from '../lib/types'

type CategoryFilter = 'all' | 'word' | 'control' | 'letter'

export default function VocabularyStrip({
  activeLabel,
  engine = 'landmark_core',
}: {
  activeLabel?: string | null
  engine?: RecognitionEngineName
}) {
  const [gestures, setGestures] = useState<GestureEntry[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState<CategoryFilter>('all')

  useEffect(() => {
    let cancelled = false
    const queryEngine =
      engine === 'asl_cnn'
        ? 'asl_cnn'
        : engine === 'landmark_mvp4'
          ? 'landmark_mvp4'
          : engine === 'landmark_temporal'
            ? 'landmark_temporal'
            : 'landmark_core'
    api
      .vocabulary({ engine: queryEngine })
      .then((data) => {
        if (!cancelled) {
          setGestures(data.gestures)
          setFailed(false)
          setFilter('all')
        }
      })
      .catch(() => {
        if (!cancelled) setFailed(true)
      })
    return () => {
      cancelled = true
    }
  }, [engine])

  const filtered = useMemo(() => {
    if (!gestures) return []
    const q = query.trim().toLowerCase()
    return gestures.filter((g) => {
      if (filter !== 'all' && g.kind !== filter) return false
      if (!q) return true
      return (
        g.display.toLowerCase().includes(q) ||
        g.label.toLowerCase().includes(q) ||
        g.meaning.toLowerCase().includes(q)
      )
    })
  }, [filter, gestures, query])

  const categories = useMemo(() => {
    if (!gestures) return ['all'] as CategoryFilter[]
    const kinds = new Set(gestures.map((g) => g.kind))
    const list: CategoryFilter[] = ['all']
    if (kinds.has('word')) list.push('word')
    if (kinds.has('letter')) list.push('letter')
    if (kinds.has('control')) list.push('control')
    return list
  }, [gestures])

  return (
    <section className="card p-4 sm:p-5" aria-label="Supported gestures">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="label-mono">
            {engine === 'landmark_mvp4' ? 'Gesture reference (G01–G04)' : 'Vocabulary'}
          </span>
          <span className="rounded-full border border-line bg-paper px-2 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-muted">
            {gestures
              ? engine === 'landmark_mvp4'
                ? `${gestures.length} custom two-hand`
                : engine === 'landmark_temporal'
                  ? `${gestures.length} motion targets`
                  : `${gestures.length} static`
              : failed
                ? 'unavailable'
                : 'loading…'}
          </span>
        </div>

        {gestures && gestures.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5">
            {categories.map((cat) => (
              <button
                key={cat}
                type="button"
                aria-pressed={filter === cat}
                onClick={() => setFilter(cat)}
                className={`rounded-full border px-2.5 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.08em] transition-colors ${
                  filter === cat
                    ? 'border-brand-500 bg-brand-500 text-surface'
                    : 'border-line bg-paper text-ink-muted hover:text-ink'
                }`}
              >
                {cat === 'all' ? 'All' : cat === 'word' ? 'Words' : cat === 'letter' ? 'Letters' : 'Control'}
              </button>
            ))}
          </div>
        )}
      </div>

      {gestures && gestures.length > 0 && (
        <div className="mt-3">
          <label htmlFor="vocab-search" className="sr-only">
            Search vocabulary gestures
          </label>
          <input
            id="vocab-search"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search gestures…"
            className="w-full rounded-xl border border-line bg-paper px-3 py-1.5 text-xs text-ink placeholder:text-ink-faint focus:border-brand-500 focus:bg-surface focus:outline-none"
          />
        </div>
      )}

      {gestures && engine === 'landmark_mvp4' && (
        <>
          <ul className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            {gestures.map((gesture) => {
              const isActive =
                activeLabel != null &&
                (gesture.label === activeLabel || gesture.id === activeLabel)
              return (
                <li key={gesture.id} className="min-w-0">
                  <div
                    title={`${gesture.id} ${gesture.label}: ${gesture.meaning}`}
                    className={`flex h-full flex-col overflow-hidden rounded-xl border transition-colors ${
                      isActive
                        ? 'border-brand-600 bg-brand-500 text-surface shadow-sm'
                        : 'border-line bg-surface text-ink hover:border-brand-300'
                    }`}
                  >
                    <div className="relative aspect-[4/3] w-full overflow-hidden bg-paper">
                      {gesture.referenceImageUrl ? (
                        <img
                          src={gesture.referenceImageUrl}
                          alt={`${gesture.label} gesture reference`}
                          className="h-full w-full object-contain p-1"
                        />
                      ) : (
                        <div className="flex h-full items-center justify-center">
                          <HandGlyphSvg gestureId={gesture.id} className="h-12 w-12" />
                        </div>
                      )}
                      <span
                        className={`absolute left-1.5 top-1.5 rounded-full px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-[0.08em] ${
                          isActive
                            ? 'bg-surface text-brand-700'
                            : 'border border-line bg-surface/95 text-ink'
                        }`}
                      >
                        {gesture.id}
                      </span>
                    </div>
                    <div className="flex flex-1 flex-col justify-between p-2.5">
                      <div>
                        <p className={`font-display text-sm font-semibold leading-tight ${isActive ? 'text-surface' : 'text-ink'}`}>
                          {gesture.label}
                        </p>
                        <p className={`mt-0.5 text-[10.5px] leading-snug ${isActive ? 'text-brand-100' : 'text-ink-muted'}`}>
                          {gesture.meaning}
                        </p>
                      </div>
                      <p className={`mt-1.5 font-mono text-[9px] uppercase tracking-[0.07em] ${isActive ? 'text-surface/90' : 'text-brand-700'}`}>
                        {gesture.temporalRequired ? 'Temporal · Two hands' : 'Two-hand pose'}
                      </p>
                    </div>
                  </div>
                </li>
              )
            })}
          </ul>
          <p className="mt-2.5 text-[11px] leading-relaxed text-ink-muted">
            Custom four-gesture MVP prototype vocabulary (G01–G04). Not claimed as validated ASL, ISL, or another signed language.
          </p>
        </>
      )}

      {gestures && engine !== 'landmark_mvp4' && (
        <ul className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-4">
          {filtered.map((gesture) => {
            const isActive = activeLabel != null && gesture.label === activeLabel
            const isControl = gesture.kind === 'control' || gesture.kind === 'rest'
            return (
              <li key={gesture.id} className="min-w-0">
                <div
                  title={`${gesture.meaning}${gesture.handConfiguration ? ` — ${gesture.handConfiguration}` : ''}`}
                  className={`flex items-center gap-2.5 rounded-xl border p-2 transition-colors ${
                    isActive
                      ? 'border-brand-600 bg-brand-500 text-surface shadow-sm'
                      : isControl
                        ? 'border-line bg-paper text-ink'
                        : 'border-line bg-surface text-ink hover:border-brand-200'
                  }`}
                >
                  <div
                    className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border ${
                      isActive ? 'border-surface/30 bg-surface/95' : 'border-line bg-paper'
                    }`}
                  >
                    <HandGlyphSvg gestureId={gesture.id} className="h-8 w-8" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p
                      className={`truncate font-mono text-[11px] font-semibold ${
                        isActive ? 'text-surface' : 'text-ink'
                      }`}
                    >
                      {gesture.display.trim() || 'SPACE'}
                    </p>
                    <p
                      className={`truncate font-mono text-[9px] uppercase tracking-[0.06em] ${
                        isActive ? 'text-brand-100' : 'text-ink-muted'
                      }`}
                    >
                      {gesture.label}
                    </p>
                  </div>
                </div>
              </li>
            )
          })}
        </ul>
      )}

      {gestures && engine !== 'landmark_mvp4' && filtered.length === 0 && (
        <p className="mt-3 text-center font-mono text-[10px] uppercase tracking-[0.09em] text-ink-muted">
          No matching gestures
        </p>
      )}

      {failed && (
        <p className="mt-2.5 text-[11.5px] text-ink-muted">
          Vocabulary unavailable · recognition remains active.
        </p>
      )}
    </section>
  )
}
