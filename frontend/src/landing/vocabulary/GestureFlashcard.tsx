import { useReducedMotion } from 'framer-motion'
import HandGlyphSvg from '../../components/HandGlyphSvg'
import type { VocabularyDeckCard } from './vocabularyData'

interface GestureFlashcardProps {
  card: VocabularyDeckCard
  index: number
  total: number
  flipped: boolean
  onToggleFlip: () => void
  onNext: () => void
}

export default function GestureFlashcard({
  card,
  index,
  total,
  flipped,
  onToggleFlip,
  onNext,
}: GestureFlashcardProps) {
  const reduce = useReducedMotion()
  const posLabel = `${String(index + 1).padStart(2, '0')} / ${String(total).padStart(2, '0')}`

  return (
    <div className="relative mx-auto w-full max-w-[440px]">
      {/* Subtle tactile deck stack layers peeking behind active flashcard */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-4 -bottom-2.5 top-3 rounded-3xl border border-white/10 bg-[#1B1815] transition-transform duration-300"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-8 -bottom-5 top-6 hidden rounded-3xl border border-white/10 bg-[#141210] sm:block"
      />

      <div className="relative min-h-[410px] w-full sm:min-h-[430px]" style={{ perspective: '1200px' }}>
        <div
          className={`relative h-[410px] w-full sm:h-[430px] ${
            reduce ? '' : 'transition-transform duration-500 ease-out'
          }`}
          style={{
            transformStyle: reduce ? 'flat' : 'preserve-3d',
            transform: reduce ? 'none' : flipped ? 'rotateY(180deg)' : 'rotateY(0deg)',
          }}
        >
          {/* FRONT FACE */}
          <div
            className={`absolute inset-0 flex flex-col justify-between rounded-3xl border border-[#DFD5C6] bg-[#FAF7F2] p-6 text-ink shadow-2xl sm:p-7 ${
              flipped && reduce ? 'hidden' : ''
            }`}
            style={reduce ? undefined : { backfaceVisibility: 'hidden', WebkitBackfaceVisibility: 'hidden' }}
            aria-hidden={flipped}
          >
            <div className="flex items-center justify-between gap-2 border-b border-line pb-3.5">
              <span className="font-mono text-[10.5px] font-medium uppercase tracking-[0.14em] text-ink-muted">
                {card.id} · {card.kind}
              </span>
              <span className="font-mono text-[11px] font-semibold tracking-[0.12em] text-brand-600 tabular">
                {posLabel}
              </span>
            </div>

            <button
              type="button"
              onClick={onToggleFlip}
              disabled={flipped}
              tabIndex={flipped ? -1 : 0}
              aria-label={`Flip gesture card ${card.id}: What does this gesture mean?`}
              className="group flex flex-1 flex-col items-center justify-center gap-4 rounded-2xl py-3 text-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-[#FAF7F2]"
            >
              <HandGlyphSvg
                gestureId={card.id}
                className="h-36 w-36 transition-transform duration-300 group-hover:scale-105 sm:h-40 sm:w-40"
              />
              <div>
                <p className="font-display text-2xl text-ink sm:text-[1.75rem]">
                  What does this gesture mean?
                </p>
                <p className="mt-1.5 font-mono text-[10px] uppercase tracking-[0.14em] text-brand-600">
                  Tap card or press Enter to reveal
                </p>
              </div>
            </button>

            <div className="flex items-center justify-between border-t border-line pt-3.5 text-[11px] text-ink-muted">
              <span className="font-mono uppercase tracking-[0.1em]">Interactive deck</span>
              <span className="font-mono uppercase tracking-[0.1em] text-signal">Reveal answer ↻</span>
            </div>
          </div>

          {/* BACK FACE */}
          <div
            className={`absolute inset-0 flex flex-col justify-between rounded-3xl border border-[#DFD5C6] bg-[#F0EAE0] p-6 text-ink shadow-2xl sm:p-7 ${
              !flipped && reduce ? 'hidden' : ''
            }`}
            style={
              reduce
                ? undefined
                : {
                    backfaceVisibility: 'hidden',
                    WebkitBackfaceVisibility: 'hidden',
                    transform: 'rotateY(180deg)',
                  }
            }
            aria-hidden={!flipped}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line-strong pb-3.5">
              <span
                className={`rounded-full border px-2.5 py-0.5 font-mono text-[9.5px] font-medium uppercase tracking-[0.09em] ${
                  card.capabilityClass === 'verified_static'
                    ? 'border-success/35 bg-success-soft text-success'
                    : 'border-warn/35 bg-warn-soft text-warn'
                }`}
              >
                {card.classificationLabel}
              </span>
              <span className="font-mono text-[10.5px] font-medium text-ink-muted tabular">
                {card.id} · {posLabel}
              </span>
            </div>

            <div className="flex flex-1 flex-col justify-center gap-4 py-3">
              <div className="flex items-center gap-4">
                <HandGlyphSvg gestureId={card.id} className="h-16 w-16 shrink-0" />
                <div>
                  <div className="font-display text-3xl text-ink sm:text-4xl">{card.display}</div>
                  <div className="mt-0.5 text-sm font-medium text-brand-700">{card.label}</div>
                </div>
              </div>

              <div className="rounded-2xl border border-line-strong bg-[#FAF7F2] p-4">
                <span className="font-mono text-[9.5px] uppercase tracking-[0.12em] text-ink-muted">
                  Hand configuration
                </span>
                <p className="mt-1 text-[0.92rem] leading-relaxed text-ink">{card.handConfiguration}</p>
              </div>

              {(card.semanticOverlapNote || card.limitations) && (
                <p className="text-[0.82rem] leading-snug text-ink-soft">
                  <strong className="font-medium text-ink">Scope note:</strong>{' '}
                  {card.semanticOverlapNote || card.limitations}
                </p>
              )}
            </div>

            <div className="flex items-center justify-between gap-3 border-t border-line-strong pt-3.5">
              <button
                type="button"
                onClick={onToggleFlip}
                disabled={!flipped}
                tabIndex={flipped ? 0 : -1}
                className="rounded-full border border-line-strong bg-surface px-4 py-2 font-mono text-[10.5px] uppercase tracking-[0.1em] text-ink-soft transition-colors hover:border-brand-400 hover:text-ink"
              >
                ↻ Flip to front
              </button>
              <button
                type="button"
                onClick={onNext}
                disabled={!flipped}
                tabIndex={flipped ? 0 : -1}
                className="btn-accent !px-4 !py-2 !text-xs"
              >
                Next card →
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
