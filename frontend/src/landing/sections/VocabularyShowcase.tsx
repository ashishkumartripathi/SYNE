import { useEffect, useMemo, useState } from 'react'
import { Section, SectionHead } from '../../components/Section'
import { api } from '../../lib/api'
import type { GestureEntry } from '../../lib/types'
import GestureFlashcard from '../vocabulary/GestureFlashcard'
import GestureQuiz from '../vocabulary/GestureQuiz'
import GestureReferenceIndex, {
  FALLBACK_19_TARGETS,
  type Target19Item,
} from '../vocabulary/GestureReferenceIndex'
import { buildCanonicalDeck, shuffleArray } from '../vocabulary/vocabularyData'

/**
 * Interactive Vocabulary Learning Deck (Explore Flashcards + "What does this gesture mean?" Quiz)
 * paired with the compact collapsible canonical Gesture Reference index sourced from `/api/v1/gestures`.
 */
export default function VocabularyShowcase() {
  const [liveGestures, setLiveGestures] = useState<GestureEntry[] | null>(null)
  const [registryNotes, setRegistryNotes] = useState<Record<string, string | null | undefined>>({})
  const [targets19, setTargets19] = useState<Target19Item[]>(FALLBACK_19_TARGETS)
  const [activeTemporalClasses, setActiveTemporalClasses] = useState<string[]>([])

  const [mode, setMode] = useState<'explore' | 'quiz'>('explore')
  const [deckOrder, setDeckOrder] = useState<number[] | null>(null)
  const [cardCursor, setCardCursor] = useState(0)
  const [flipped, setFlipped] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .vocabulary({ engine: 'landmark_core', timeoutMs: 4000 })
      .then((res) => {
        if (!cancelled) {
          setLiveGestures(res.gestures)
          const r19 = res as unknown as {
            capabilityRegistry?: {
              referenceTargets?: Target19Item[]
              staticCoreEntries?: { id: string; semanticOverlapNote?: string | null }[]
            }
            referenceVocabulary19?: { targets?: Target19Item[] }
          }
          const staticNotes: Record<string, string | null | undefined> = {}
          for (const entry of r19.capabilityRegistry?.staticCoreEntries ?? []) {
            staticNotes[entry.id] = entry.semanticOverlapNote
          }
          setRegistryNotes(staticNotes)
          const capTargets = r19.capabilityRegistry?.referenceTargets
          const legacyTargets = r19.referenceVocabulary19?.targets
          if (Array.isArray(capTargets) && capTargets.length === 19) setTargets19(capTargets)
          else if (Array.isArray(legacyTargets) && legacyTargets.length === 19) setTargets19(legacyTargets)
        }
      })
      .catch(() => undefined)
    api
      .vocabulary({ engine: 'landmark_temporal', timeoutMs: 4000 })
      .then((res) => {
        if (!cancelled) {
          const active = (res as unknown as { activeTemporalClasses?: string[] }).activeTemporalClasses
          if (Array.isArray(active)) setActiveTemporalClasses(active)
        }
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [])

  const canonicalDeck = useMemo(
    () => buildCanonicalDeck(liveGestures, registryNotes),
    [liveGestures, registryNotes],
  )

  const orderedDeck = useMemo(() => {
    if (!deckOrder || deckOrder.length !== canonicalDeck.length) return canonicalDeck
    return deckOrder.map((idx) => canonicalDeck[idx]).filter(Boolean)
  }, [canonicalDeck, deckOrder])

  const activeCard = orderedDeck[cardCursor] ?? orderedDeck[0]
  const totalCards = orderedDeck.length

  const goPrev = () => {
    setFlipped(false)
    setCardCursor((c) => (c - 1 + totalCards) % Math.max(1, totalCards))
  }

  const goNext = () => {
    setFlipped(false)
    setCardCursor((c) => (c + 1) % Math.max(1, totalCards))
  }

  const handleShuffle = () => {
    setDeckOrder(shuffleArray(canonicalDeck.map((_, i) => i)))
    setCardCursor(0)
    setFlipped(false)
  }

  const handleRestartDeck = () => {
    setDeckOrder(null)
    setCardCursor(0)
    setFlipped(false)
  }

  return (
    <Section id="vocabulary" tone="brand" className="overflow-hidden border-y border-white/10">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-28 top-12 h-[420px] w-[480px] rounded-full opacity-45 blur-3xl"
        style={{
          background: 'radial-gradient(circle, rgba(255,90,31,0.30), rgba(150,26,18,0.12) 55%, transparent 78%)',
        }}
      />

      <div className="relative flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
        <SectionHead
          eyebrow="Vocabulary studio"
          index="07"
          invert
          title={
            <>
              Learn the language,{' '}
              <span className="bg-gradient-to-r from-[#FF8C5A] via-[#FF5A1F] to-[#D9380E] bg-clip-text italic text-transparent">
                one gesture at a time.
              </span>
            </>
          }
          intro="Explore each gesture, recognise its hand shape, and test what you've learned."
        />

        {/* Explore Cards <-> Test Yourself mode switcher */}
        <div
          className="inline-flex shrink-0 self-start rounded-full border border-white/15 bg-white/[0.06] p-1 backdrop-blur-sm lg:self-end"
          role="tablist"
          aria-label="Vocabulary learning mode"
        >
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'explore'}
            onClick={() => setMode('explore')}
            className={`rounded-full px-4 py-2 font-mono text-[11px] font-medium uppercase tracking-[0.1em] transition-colors ${
              mode === 'explore'
                ? 'bg-gradient-to-r from-[#FF5A1F] to-[#B22214] text-white shadow-sm'
                : 'text-charcoal-muted hover:text-charcoal-ink'
            }`}
          >
            Explore Cards
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'quiz'}
            onClick={() => setMode('quiz')}
            className={`rounded-full px-4 py-2 font-mono text-[11px] font-medium uppercase tracking-[0.1em] transition-colors ${
              mode === 'quiz'
                ? 'bg-gradient-to-r from-[#FF5A1F] to-[#B22214] text-white shadow-sm'
                : 'text-charcoal-muted hover:text-charcoal-ink'
            }`}
          >
            Test Yourself
          </button>
        </div>
      </div>

      {/* Primary Interactive Deck / Quiz Workspace */}
      <div
        className="relative mt-12"
        onKeyDown={(e) => {
          if (mode !== 'explore') return
          if (e.key === 'ArrowLeft') {
            e.preventDefault()
            goPrev()
          } else if (e.key === 'ArrowRight') {
            e.preventDefault()
            goNext()
          }
        }}
      >
        {mode === 'explore' && activeCard ? (
          <div className="space-y-8">
            <GestureFlashcard
              card={activeCard}
              index={cardCursor}
              total={totalCards}
              flipped={flipped}
              onToggleFlip={() => setFlipped((f) => !f)}
              onNext={goNext}
            />

            {/* Tactile Deck Controls & Direct Progress Rail */}
            <div className="mx-auto max-w-[540px] space-y-5 pt-2">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={goPrev}
                    className="rounded-full border border-white/20 bg-white/[0.06] px-4 py-2 font-mono text-[11px] uppercase tracking-[0.1em] text-charcoal-ink transition-colors hover:border-signal hover:bg-white/[0.12]"
                  >
                    ← Prev
                  </button>
                  <span
                    className="min-w-[4.5rem] text-center font-mono text-xs font-medium text-charcoal-ink tabular"
                    aria-live="polite"
                  >
                    {String(cardCursor + 1).padStart(2, '0')} / {String(totalCards).padStart(2, '0')}
                  </span>
                  <button
                    type="button"
                    onClick={goNext}
                    className="rounded-full border border-white/20 bg-white/[0.06] px-4 py-2 font-mono text-[11px] uppercase tracking-[0.1em] text-charcoal-ink transition-colors hover:border-signal hover:bg-white/[0.12]"
                  >
                    Next →
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleShuffle}
                    className="rounded-full border border-white/15 px-3.5 py-2 font-mono text-[10.5px] uppercase tracking-[0.1em] text-charcoal-muted transition-colors hover:border-white/35 hover:text-charcoal-ink"
                  >
                    Shuffle
                  </button>
                  <button
                    type="button"
                    onClick={handleRestartDeck}
                    className="rounded-full border border-white/15 px-3.5 py-2 font-mono text-[10.5px] uppercase tracking-[0.1em] text-charcoal-muted transition-colors hover:border-white/35 hover:text-charcoal-ink"
                  >
                    Restart
                  </button>
                </div>
              </div>

              {/* Compact jump rail across all 12 verified cards */}
              <div
                className="flex flex-wrap justify-center gap-1.5"
                role="group"
                aria-label="Jump to gesture card"
              >
                {orderedDeck.map((c, idx) => {
                  const isCurrent = idx === cardCursor
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => {
                        setCardCursor(idx)
                        setFlipped(false)
                      }}
                      aria-label={`Select card ${idx + 1}: ${c.display}`}
                      aria-current={isCurrent ? 'step' : undefined}
                      className={`h-2 rounded-full transition-all ${
                        isCurrent ? 'w-7 bg-signal' : 'w-2 bg-white/25 hover:bg-white/50'
                      }`}
                    />
                  )
                })}
              </div>
            </div>
          </div>
        ) : (
          <GestureQuiz deck={canonicalDeck} onSwitchToExplore={() => setMode('explore')} />
        )}
      </div>

      {/* Compact Collapsible Secondary Reference Index */}
      <GestureReferenceIndex
        canonicalDeck={canonicalDeck}
        targets19={targets19}
        activeTemporalClasses={activeTemporalClasses}
      />
    </Section>
  )
}
