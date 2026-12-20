import { VALIDATED_SIGN_SEQUENCES } from '../../lib/signAnimations'
import type { GestureEntry } from '../../lib/types'

export type DeckCapabilityClass = 'verified_static' | 'awaiting_evaluation'

export interface VocabularyDeckCard {
  id: string
  display: string
  label: string
  meaning: string
  kind: GestureEntry['kind']
  handConfiguration: string
  limitations: string
  classificationLabel: string
  capabilityClass: DeckCapabilityClass
  semanticOverlapNote?: string | null
}

export interface QuizQuestion {
  card: VocabularyDeckCard
  choices: { id: string; display: string; meaning: string }[]
}

const STATIC_OVERLAP_NOTES: Record<string, string> = {
  open_palm: 'Static open-hand trigger; dynamic ASL HELLO adds temple-to-outward motion.',
  closed_fist: 'Static fist STOP control; orientation-calibrated ASL STOP awaits signer validation.',
  thumbs_up: 'Static thumbs-up trigger; distinct from ASL nodding S-fist YES.',
  thumbs_down: 'Static thumbs-down trigger; distinct from ASL snapping NO.',
}

export function buildCanonicalDeck(
  liveGestures: GestureEntry[] | null,
  registryNotes?: Record<string, string | null | undefined>,
): VocabularyDeckCard[] {
  const source: GestureEntry[] =
    liveGestures ??
    VALIDATED_SIGN_SEQUENCES.map((s) => ({
      id: s.id,
      label: s.label,
      display: s.display,
      kind: s.id === 'l_sign' ? ('control' as const) : ('word' as const),
      meaning: s.display,
      handConfiguration: s.handConfiguration,
      limitations: s.limitations,
      modelSupport: { supported: true, rawClasses: [s.id], trainSamples: 0, trainSamplesKnown: true },
      tags: ['landmark_core'],
    }))

  return source.map((g) => {
    const seqFallback = VALIDATED_SIGN_SEQUENCES.find((s) => s.id === g.id)
    const display = g.display.trim() || 'SPACE'
    const label = seqFallback?.label || g.label || display
    const overlap = registryNotes?.[g.id] ?? STATIC_OVERLAP_NOTES[g.id] ?? null
    const supported = g.modelSupport?.supported !== false
    const capabilityClass: DeckCapabilityClass = supported ? 'verified_static' : 'awaiting_evaluation'

    return {
      id: g.id,
      display,
      label,
      meaning: g.id === 'l_sign' ? 'Insert space (L-shape control)' : `${display} · ${label}`,
      kind: g.kind,
      handConfiguration: g.handConfiguration || seqFallback?.handConfiguration || 'Single-frame static handshape.',
      limitations: g.limitations || seqFallback?.limitations || '',
      classificationLabel:
        capabilityClass === 'verified_static'
          ? overlap
            ? 'Static shortcut · Verified geometry'
            : 'Static · Verified'
          : 'Awaiting evaluation',
      capabilityClass,
      semanticOverlapNote: overlap,
    }
  })
}

export function shuffleArray<T>(items: readonly T[], rng: () => number = Math.random): T[] {
  const copy = [...items]
  for (let i = copy.length - 1; i > 0; i -= 1) {
    const j = Math.floor(rng() * (i + 1))
    ;[copy[i], copy[j]] = [copy[j], copy[i]]
  }
  return copy
}

export function buildQuizQuestions(
  deck: readonly VocabularyDeckCard[],
  rng: () => number = Math.random,
): QuizQuestion[] {
  // Preferentially quiz strictly on the verified static gesture set
  const eligible = deck.filter((c) => c.capabilityClass === 'verified_static')
  const pool = eligible.length >= 4 ? eligible : deck
  const orderedQuestions = shuffleArray(pool, rng)

  return orderedQuestions.map((card) => {
    const distractors = shuffleArray(
      pool.filter((other) => other.id !== card.id),
      rng,
    ).slice(0, 3)

    const rawChoices = [card, ...distractors].map((c) => ({
      id: c.id,
      display: c.display,
      meaning: c.label,
    }))

    return {
      card,
      choices: shuffleArray(rawChoices, rng),
    }
  })
}
