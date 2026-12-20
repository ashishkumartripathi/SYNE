import { useMemo, useState } from 'react'
import HandGlyphSvg from '../../components/HandGlyphSvg'
import { buildQuizQuestions, type VocabularyDeckCard } from './vocabularyData'

interface GestureQuizProps {
  deck: readonly VocabularyDeckCard[]
  onSwitchToExplore: () => void
}

const OPTION_KEYS = ['A', 'B', 'C', 'D'] as const

export default function GestureQuiz({ deck, onSwitchToExplore }: GestureQuizProps) {
  const [sessionSeed, setSessionSeed] = useState(0)
  const questions = useMemo(() => {
    void sessionSeed
    return buildQuizQuestions(deck)
  }, [deck, sessionSeed])

  const [qIdx, setQIdx] = useState(0)
  const [selectedChoiceId, setSelectedChoiceId] = useState<string | null>(null)
  const [score, setScore] = useState(0)
  const [completed, setCompleted] = useState(false)

  const current = questions[qIdx]
  if (!current) return null

  const total = questions.length
  const answered = selectedChoiceId !== null
  const isCorrect = selectedChoiceId === current.card.id
  const progressPct = Math.round(((completed ? total : qIdx + (answered ? 1 : 0)) / Math.max(1, total)) * 100)

  const handleSelect = (choiceId: string) => {
    if (answered) return
    setSelectedChoiceId(choiceId)
    if (choiceId === current.card.id) {
      setScore((s) => s + 1)
    }
  }

  const handleNext = () => {
    if (qIdx + 1 >= total) {
      setCompleted(true)
    } else {
      setQIdx((i) => i + 1)
      setSelectedChoiceId(null)
    }
  }

  const handleRestart = () => {
    setSessionSeed((s) => s + 1)
    setQIdx(0)
    setSelectedChoiceId(null)
    setScore(0)
    setCompleted(false)
  }

  if (completed) {
    const pct = Math.round((score / Math.max(1, total)) * 100)
    return (
      <div className="mx-auto max-w-[540px] rounded-3xl border border-[#DFD5C6] bg-[#FAF7F2] p-7 text-center text-ink shadow-2xl sm:p-9">
        <span className="inline-block rounded-full border border-brand-200 bg-brand-50 px-3 py-1 font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-brand-700">
          Deck Quiz Complete
        </span>
        <div className="mt-5 font-display text-6xl text-ink tabular">
          {score} <span className="text-3xl text-ink-muted">/ {total}</span>
        </div>
        <p className="mt-2 font-mono text-xs uppercase tracking-[0.14em] text-signal tabular">
          {pct}% accuracy across verified static handshapes
        </p>
        <p className="mt-4 text-[0.94rem] leading-relaxed text-ink-soft">
          {score === total
            ? 'Every static handshape in the active deck recognized cleanly.'
            : 'Review any missed shapes in Explore Cards or test a freshly shuffled sequence.'}
        </p>

        <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
          <button type="button" onClick={handleRestart} className="btn-accent">
            Play again
          </button>
          <button type="button" onClick={onSwitchToExplore} className="btn-ghost">
            Explore cards
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-[680px] rounded-3xl border border-[#DFD5C6] bg-[#FAF7F2] p-6 text-ink shadow-2xl sm:p-8">
      {/* Progress & live score bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-4">
        <span className="font-mono text-[10.5px] font-medium uppercase tracking-[0.14em] text-ink-muted tabular">
          Question {String(qIdx + 1).padStart(2, '0')} / {String(total).padStart(2, '0')}
        </span>
        <span className="rounded-full border border-brand-200 bg-brand-50 px-3 py-0.5 font-mono text-[10.5px] font-semibold text-brand-700 tabular">
          Score: {score} / {total}
        </span>
      </div>

      <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-paper-deep">
        <div
          className="h-full rounded-full bg-gradient-to-r from-[#FF5A1F] to-[#B22214] transition-all duration-300"
          style={{ width: `${progressPct}%` }}
        />
      </div>

      <div className="mt-6 grid items-center gap-6 sm:grid-cols-[0.82fr_1.18fr]">
        <div className="flex flex-col items-center justify-center rounded-2xl border border-line bg-[#F0EAE0] p-6 text-center">
          <HandGlyphSvg gestureId={current.card.id} className="h-36 w-36" />
          <span className="mt-3 font-mono text-[10px] uppercase tracking-[0.12em] text-ink-muted">
            Verified static shape
          </span>
        </div>

        <div>
          <h3 className="font-display text-2xl text-ink sm:text-[1.75rem]">
            What does this gesture mean?
          </h3>
          <p className="mt-1 text-xs text-ink-muted">Choose one matching label from the active static set.</p>

          <div className="mt-4 grid gap-2.5" role="group" aria-label="Answer choices">
            {current.choices.map((choice, idx) => {
              const isSelected = selectedChoiceId === choice.id
              const isRightChoice = choice.id === current.card.id
              let styleClass =
                'border-line bg-surface text-ink hover:border-brand-400 hover:bg-brand-50/40'
              let marker = OPTION_KEYS[idx]

              if (answered) {
                if (isRightChoice) {
                  styleClass = 'border-success bg-success-soft text-success font-medium'
                  marker = '✓' as unknown as typeof OPTION_KEYS[number]
                } else if (isSelected) {
                  styleClass = 'border-danger bg-danger-soft text-danger'
                  marker = '✕' as unknown as typeof OPTION_KEYS[number]
                } else {
                  styleClass = 'border-line bg-paper text-ink-muted opacity-60'
                }
              }

              return (
                <button
                  key={choice.id}
                  type="button"
                  disabled={answered}
                  onClick={() => handleSelect(choice.id)}
                  className={`flex items-center justify-between gap-3 rounded-xl border px-4 py-3 text-left text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${styleClass}`}
                >
                  <span className="flex items-center gap-3">
                    <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-current/25 font-mono text-[11px] font-semibold">
                      {marker}
                    </span>
                    <span className="font-mono text-xs font-semibold tracking-[0.06em]">
                      {choice.display}
                    </span>
                  </span>
                  <span className="text-xs opacity-75">{choice.meaning}</span>
                </button>
              )
            })}
          </div>
        </div>
      </div>

      {answered && (
        <div
          role="status"
          aria-live="polite"
          className={`mt-6 flex flex-wrap items-center justify-between gap-4 rounded-2xl border p-4 ${
            isCorrect
              ? 'border-success/35 bg-success-soft/75 text-ink'
              : 'border-warn/35 bg-warn-soft/75 text-ink'
          }`}
        >
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-[0.1em]">
              <span aria-hidden="true">{isCorrect ? '✓' : '!'}</span>
              <span>
                {isCorrect
                  ? `Correct — ${current.card.display}`
                  : `Answer: ${current.card.display} (${current.card.label})`}
              </span>
            </div>
            <p className="mt-1 text-[0.84rem] leading-snug text-ink-soft">
              {current.card.handConfiguration}
            </p>
          </div>
          <button type="button" onClick={handleNext} className="btn-accent shrink-0 !px-5 !py-2.5 !text-xs">
            {qIdx + 1 >= total ? 'View score →' : 'Next question →'}
          </button>
        </div>
      )}
    </div>
  )
}
