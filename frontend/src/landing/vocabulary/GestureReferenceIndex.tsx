import { useId, useState } from 'react'
import { useReducedMotion } from 'framer-motion'
import HandGlyphSvg from '../../components/HandGlyphSvg'
import type { VocabularyDeckCard } from './vocabularyData'

export type CapabilityStatus =
  | 'verified_static'
  | 'implemented_awaiting_evaluation'
  | 'requires_motion_recognition'
  | 'requires_body_anchoring'
  | 'not_implemented'

export interface Target19Item {
  id: string
  targetLabel: string
  verdict?: string
  capabilityStatus?: CapabilityStatus
  requirements: {
    temporal: boolean
    twoHands: boolean
    bodyContext: boolean
    palmOrientation: boolean
  }
  notes: string
}

export function resolveCapabilityStatus(t: Target19Item, promotedMotion: boolean): CapabilityStatus {
  if (promotedMotion) return 'implemented_awaiting_evaluation'
  if (t.capabilityStatus) return t.capabilityStatus
  if (t.verdict === 'feasible_static') return 'verified_static'
  if (t.verdict === 'static_with_orientation_caveat') return 'implemented_awaiting_evaluation'
  if (t.id === 'my_name_is') return 'not_implemented'
  if (t.requirements.bodyContext) return 'requires_body_anchoring'
  return t.requirements.temporal ? 'requires_motion_recognition' : 'not_implemented'
}

export const CAPABILITY_GROUPS: {
  id: CapabilityStatus
  heading: string
  summary: string
}[] = [
  {
    id: 'verified_static',
    heading: '1. Verified static signs',
    summary: 'Feasible single-frame handshape recognized cleanly by deterministic geometry.',
  },
  {
    id: 'implemented_awaiting_evaluation',
    heading: '2. Implemented · awaiting evaluation',
    summary: 'Static shortcut or temporal candidate requiring signer/orientation validation before full claim.',
  },
  {
    id: 'requires_motion_recognition',
    heading: '3. Motion-dependent signs',
    summary: 'Dynamic trajectories or 2-hand movement patterns awaiting consented human sequence training.',
  },
  {
    id: 'requires_body_anchoring',
    heading: '4. Body-anchored signs',
    summary: 'Require face, chin, mouth, temple, or chest contact reference beyond isolated hand crops.',
  },
  {
    id: 'not_implemented',
    heading: '5. Unsupported expressions',
    summary: 'Multi-sign phrases or compound grammar outside closed single-gesture scope.',
  },
]

export const CAPABILITY_STATUS_META: Record<
  CapabilityStatus,
  { label: string; dotClass: string; pillClass: string }
> = {
  verified_static: {
    label: 'Verified Static',
    dotClass: 'bg-success',
    pillClass: 'border-success/25 bg-success-soft text-success',
  },
  implemented_awaiting_evaluation: {
    label: 'Awaiting Eval',
    dotClass: 'bg-signal',
    pillClass: 'border-signal/30 bg-signal-soft text-signal-deep',
  },
  requires_motion_recognition: {
    label: 'Motion Dependent',
    dotClass: 'bg-warn',
    pillClass: 'border-warn/25 bg-warn-soft text-warn',
  },
  requires_body_anchoring: {
    label: 'Body Anchored',
    dotClass: 'bg-warn',
    pillClass: 'border-warn/25 bg-warn-soft text-warn',
  },
  not_implemented: {
    label: 'Unsupported',
    dotClass: 'bg-ink-faint',
    pillClass: 'border-line-strong bg-paper-deep text-ink-muted',
  },
}

export const FALLBACK_19_TARGETS: Target19Item[] = [
  { id: 'hello', targetLabel: 'HELLO', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: false, bodyContext: true, palmOrientation: true }, notes: 'Temple-to-outward wave; distinct from static open_palm alias.' },
  { id: 'my_name_is', targetLabel: 'MY NAME IS', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: true, bodyContext: true, palmOrientation: true }, notes: 'Multi-sign phrase combining chest tap + two-hand H-tap.' },
  { id: 'thank_you', targetLabel: 'THANK YOU', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: false, bodyContext: true, palmOrientation: true }, notes: 'Requires chin anchor and forward downward trajectory.' },
  { id: 'yes', targetLabel: 'YES', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: false, bodyContext: false, palmOrientation: false }, notes: 'ASL nodding S-fist (distinct from thumbs-up shortcut).' },
  { id: 'no', targetLabel: 'NO', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: false, bodyContext: false, palmOrientation: false }, notes: 'Index/middle/thumb snap (distinct from thumbs-down shortcut).' },
  { id: 'help', targetLabel: 'HELP', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: true, bodyContext: false, palmOrientation: true }, notes: 'Two-hand fist on open palm lifting upward.' },
  { id: 'please', targetLabel: 'PLEASE', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: false, bodyContext: true, palmOrientation: true }, notes: 'Circular flat palm on chest.' },
  { id: 'sorry', targetLabel: 'SORRY', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: false, bodyContext: true, palmOrientation: true }, notes: 'Circular A-fist on chest.' },
  { id: 'stop', targetLabel: 'STOP', verdict: 'static_with_orientation_caveat', requirements: { temporal: false, twoHands: false, bodyContext: false, palmOrientation: true }, notes: 'Orientation caveat; closed_fist serves as static STOP control.' },
  { id: 'i_love_you', targetLabel: 'I LOVE YOU', verdict: 'feasible_static', requirements: { temporal: false, twoHands: false, bodyContext: false, palmOrientation: false }, notes: 'Single-hand static shape (thumb, index, pinky extended).' },
  { id: 'pain', targetLabel: 'PAIN', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: true, bodyContext: false, palmOrientation: false }, notes: 'Two index fingers twisting near each other.' },
  { id: 'eat', targetLabel: 'EAT', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: false, bodyContext: true, palmOrientation: true }, notes: 'Flattened O-hand toward mouth anchor.' },
  { id: 'drink', targetLabel: 'DRINK', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: false, bodyContext: true, palmOrientation: true }, notes: 'C-hand tilting toward mouth anchor.' },
  { id: 'more', targetLabel: 'MORE', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: true, bodyContext: false, palmOrientation: true }, notes: 'Two flattened O-hands tapping fingertips together.' },
  { id: 'bathroom', targetLabel: 'BATHROOM', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: false, bodyContext: false, palmOrientation: false }, notes: 'Shaking initialized T-hand sequence.' },
  { id: 'how', targetLabel: 'HOW', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: true, bodyContext: false, palmOrientation: true }, notes: 'Two curved hands rotating outward.' },
  { id: 'what', targetLabel: 'WHAT', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: true, bodyContext: false, palmOrientation: true }, notes: 'Upturned open palms shaking laterally.' },
  { id: 'where', targetLabel: 'WHERE', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: false, bodyContext: false, palmOrientation: false }, notes: 'Raised index finger oscillating horizontally.' },
  { id: 'when', targetLabel: 'WHEN', verdict: 'unsupported_current_pipeline', requirements: { temporal: true, twoHands: true, bodyContext: false, palmOrientation: false }, notes: 'Dominant index circling stationary index.' },
]

// Maps each 19-expression target ID to its nearest existing 21-point HandGlyphSvg pose for miniature visual aid.
const TARGET_GLYPH_MAP: Record<string, string> = {
  hello: 'open_palm',
  my_name_is: 'peace_sign',
  thank_you: 'open_palm',
  yes: 'thumbs_up',
  no: 'thumbs_down',
  help: 'thumbs_up',
  please: 'open_palm',
  sorry: 'closed_fist',
  stop: 'closed_fist',
  i_love_you: 'i_love_you',
  pain: 'pointing_index',
  eat: 'ok_sign',
  drink: 'call_me',
  more: 'ok_sign',
  bathroom: 'closed_fist',
  how: 'four_fingers',
  what: 'open_palm',
  where: 'pointing_index',
  when: 'pointing_index',
}

interface GestureReferenceIndexProps {
  canonicalDeck: readonly VocabularyDeckCard[]
  targets19: readonly Target19Item[]
  activeTemporalClasses: readonly string[]
}

/**
 * Compact, collapsible secondary Gesture Reference index placed cleanly below the
 * interactive flashcard & quiz learning workspace.
 */
export default function GestureReferenceIndex({
  canonicalDeck,
  targets19,
  activeTemporalClasses,
}: GestureReferenceIndexProps) {
  const [expanded, setExpanded] = useState(false)
  const [selectedGroup, setSelectedGroup] = useState<'all' | CapabilityStatus>('all')
  const panelId = useId()
  const reducedMotion = useReducedMotion()

  const activeSet = new Set(activeTemporalClasses)
  const verifiedStaticCount = targets19.filter(
    (t) => resolveCapabilityStatus(t, activeSet.has(t.id)) === 'verified_static',
  ).length
  const awaitingEvalCount = targets19.filter(
    (t) => resolveCapabilityStatus(t, activeSet.has(t.id)) === 'implemented_awaiting_evaluation',
  ).length
  const staticDirectCount = canonicalDeck.filter((c) => !c.semanticOverlapNote).length
  const staticShortcutCount = canonicalDeck.length - staticDirectCount

  return (
    <div className="mt-14 border-t border-white/15 pt-10">
      <div className="rounded-2xl border border-line-strong/80 bg-paper p-5 text-ink shadow-sm sm:p-6">
        {/* Compact collapsed/expanded header strip */}
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-signal" aria-hidden="true" />
              <span className="font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-ink-muted">
                Secondary index · Capability boundaries
              </span>
            </div>
            <h3 className="mt-1 font-display text-2xl leading-tight text-ink sm:text-[1.65rem]">
              Gesture Reference
            </h3>
            <p className="mt-1 text-xs text-ink-muted sm:text-[13px]">
              Browse the complete vocabulary and its current recognition status.
            </p>
            <div className="mt-2.5 flex flex-wrap items-center gap-x-2.5 gap-y-1 font-mono text-[11px] text-ink-soft">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-1.5 w-1.5 rounded-full bg-success" aria-hidden="true" />
                <strong className="font-semibold text-ink">{canonicalDeck.length}</strong> active static shapes
              </span>
              <span aria-hidden="true" className="text-ink-faint">·</span>
              <span>
                <strong className="font-semibold text-ink">{targets19.length}</strong> vocabulary targets
              </span>
              <span aria-hidden="true" className="text-ink-faint">·</span>
              <span className="text-ink-muted">
                {verifiedStaticCount} verified static · {awaitingEvalCount} awaiting evaluation · {activeSet.size} promoted motion
              </span>
            </div>
          </div>

          <button
            type="button"
            aria-expanded={expanded}
            aria-controls={panelId}
            onClick={() => setExpanded((prev) => !prev)}
            className="inline-flex shrink-0 items-center justify-center gap-2 self-start rounded-full border border-line-strong bg-paper-deep px-4 py-2 font-mono text-[11px] font-medium uppercase tracking-[0.09em] text-ink transition-colors hover:border-signal hover:bg-signal-soft hover:text-signal-deep focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-paper sm:self-center"
          >
            <span>{expanded ? 'Hide all gestures' : 'Browse all gestures'}</span>
            <svg
              viewBox="0 0 16 16"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.75"
              className={`h-3.5 w-3.5 ${reducedMotion ? '' : 'transition-transform duration-150'} ${
                expanded ? 'rotate-180' : ''
              }`}
              aria-hidden="true"
            >
              <path d="M4 6l4 4 4-4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        </div>

        {/* Collapsible expanded vocabulary index */}
        {expanded && (
          <div id={panelId} className="mt-5 space-y-5 border-t border-line pt-5">
            {/* Compact 12 active static shapes index strip */}
            <div className="rounded-xl border border-line bg-paper-deep/65 px-3.5 py-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <span className="font-mono uppercase tracking-[0.1em] text-ink-soft">
                  Active static shapes (<code className="text-ink">landmark_core</code>)
                </span>
                <span className="font-mono text-[10px] text-ink-muted">
                  {staticDirectCount} direct · {staticShortcutCount} static shortcuts
                </span>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {canonicalDeck.map((card) => (
                  <span
                    key={card.id}
                    className="inline-flex items-center gap-1.5 rounded-md border border-line bg-paper-card px-2 py-1 text-[11px] text-ink"
                  >
                    <HandGlyphSvg gestureId={card.id} className="h-4 w-4 shrink-0" />
                    <span className="font-medium">{card.display}</span>
                    <code className="font-mono text-[9.5px] text-ink-muted">({card.id})</code>
                  </span>
                ))}
              </div>
            </div>

            {/* Compact capability filter bar */}
            <div
              className="flex flex-wrap gap-1.5"
              role="group"
              aria-label="Filter expressions by capability group"
            >
              <button
                type="button"
                aria-pressed={selectedGroup === 'all'}
                onClick={() => setSelectedGroup('all')}
                className={`rounded-full border px-3 py-1 font-mono text-[10px] uppercase tracking-[0.08em] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${
                  selectedGroup === 'all'
                    ? 'border-signal bg-signal text-white'
                    : 'border-line-strong bg-paper-deep/60 text-ink-soft hover:border-ink-muted hover:text-ink'
                }`}
              >
                All ({targets19.length})
              </button>
              {CAPABILITY_GROUPS.map((grp) => {
                const count = targets19.filter(
                  (t) => resolveCapabilityStatus(t, activeSet.has(t.id)) === grp.id,
                ).length
                return (
                  <button
                    key={grp.id}
                    type="button"
                    aria-pressed={selectedGroup === grp.id}
                    onClick={() => setSelectedGroup(grp.id)}
                    className={`rounded-full border px-3 py-1 font-mono text-[10px] uppercase tracking-[0.08em] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${
                      selectedGroup === grp.id
                        ? 'border-signal bg-signal text-white'
                        : 'border-line-strong bg-paper-deep/60 text-ink-soft hover:border-ink-muted hover:text-ink'
                    }`}
                  >
                    {CAPABILITY_STATUS_META[grp.id].label} ({count})
                  </button>
                )
              })}
            </div>

            {/* Canonical grouped compact structured rows */}
            <div className="space-y-4">
              {CAPABILITY_GROUPS.filter((g) => selectedGroup === 'all' || selectedGroup === g.id).map(
                (grp) => {
                  const groupItems = targets19.filter(
                    (t) => resolveCapabilityStatus(t, activeSet.has(t.id)) === grp.id,
                  )
                  if (groupItems.length === 0) return null
                  const statusMeta = CAPABILITY_STATUS_META[grp.id]
                  return (
                    <div key={grp.id} className="space-y-2 pt-1">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <h4 className="font-mono text-[11px] font-semibold uppercase tracking-[0.09em] text-ink">
                          {grp.heading}
                        </h4>
                        <span className="text-[11px] text-ink-muted">{grp.summary}</span>
                      </div>
                      <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line bg-paper-card">
                        {groupItems.map((t) => (
                          <li
                            key={t.id}
                            className="flex flex-col gap-2 px-3 py-2.5 sm:flex-row sm:items-center sm:gap-3.5 sm:px-4"
                          >
                            <div className="flex min-w-0 items-center justify-between gap-2 sm:w-60 sm:shrink-0 sm:justify-start">
                              <div className="flex min-w-0 items-center gap-2.5">
                                <HandGlyphSvg
                                  gestureId={TARGET_GLYPH_MAP[t.id] ?? t.id}
                                  className="h-8 w-8 shrink-0"
                                />
                                <div className="min-w-0 truncate">
                                  <span className="text-xs font-semibold text-ink">{t.targetLabel}</span>
                                  <code className="ml-1.5 font-mono text-[10px] text-ink-muted">
                                    ({t.id})
                                  </code>
                                </div>
                              </div>
                              {/* Mobile-only inline status tag for tight scanning */}
                              <span
                                className={`inline-flex shrink-0 items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-[0.05em] sm:hidden ${statusMeta.pillClass}`}
                              >
                                <span
                                  className={`h-1.5 w-1.5 rounded-full ${statusMeta.dotClass}`}
                                  aria-hidden="true"
                                />
                                {statusMeta.label}
                              </span>
                            </div>

                            <div className="min-w-0 flex-1">
                              <p className="text-xs leading-snug text-ink-soft">{t.notes}</p>
                              <div className="mt-0.5 flex flex-wrap items-center gap-1.5 font-mono text-[9.5px] text-ink-muted">
                                <span>{t.requirements.temporal ? 'Dynamic' : 'Static'}</span>
                                <span aria-hidden="true">·</span>
                                <span>{t.requirements.twoHands ? '2-Hand' : '1-Hand'}</span>
                                {t.requirements.bodyContext && (
                                  <>
                                    <span aria-hidden="true">·</span>
                                    <span>Body anchor</span>
                                  </>
                                )}
                                {t.requirements.palmOrientation && (
                                  <>
                                    <span aria-hidden="true">·</span>
                                    <span>Orientation</span>
                                  </>
                                )}
                              </div>
                            </div>

                            {/* Desktop right-aligned status tag */}
                            <span
                              className={`hidden shrink-0 items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.06em] sm:inline-flex ${statusMeta.pillClass}`}
                            >
                              <span
                                className={`h-1.5 w-1.5 rounded-full ${statusMeta.dotClass}`}
                                aria-hidden="true"
                              />
                              {statusMeta.label}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )
                },
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
