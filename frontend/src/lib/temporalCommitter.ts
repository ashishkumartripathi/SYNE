import type { GestureRef, RecognitionStatus } from './types'

/**
 * Transition-aware transcript committer designed for temporal gesture sequences.
 *
 * Unlike static single-frame debouncing (`transcript.ts`), dynamic gestures change
 * pose from frame to frame across an onset -> peak -> offset trajectory and risk
 * sliding-window re-triggers on trailing frames.
 *
 * Policy:
 * 1. Expose both coarse `phase` (`idle` | `collecting` | `candidate` | `recognized` | `cooldown` | `interrupted`)
 *    and fine-grained `lifecycleState` (`idle` | `motion_detected` | `sequence_accumulating` | `sequence_complete`
 *    | `awaiting_classification` | `candidate_recognized` | `ambiguous` | `rejected` | `confirmed`).
 * 2. Require `requiredConfirmations` sequential candidate ticks (default 2) before emitting a dynamic token.
 * 3. Enforce duplicate suppression via BOTH a time cooldown (`cooldownMs`) AND
 *    neutral-return/transition release (`requireNeutralReturn`).
 * 4. Never fall back silently to static single-frame classification; treat interrupted,
 *    insufficient, ambiguous, and unvalidated states explicitly.
 */

export type TemporalPhase =
  | 'idle'
  | 'collecting'
  | 'candidate'
  | 'recognized'
  | 'cooldown'
  | 'interrupted'

export type TemporalLifecycleState =
  | 'idle'
  | 'motion_detected'
  | 'sequence_accumulating'
  | 'sequence_complete'
  | 'awaiting_classification'
  | 'candidate_recognized'
  | 'ambiguous'
  | 'rejected'
  | 'confirmed'

export interface TemporalCommitConfig {
  requiredConfirmations: number
  cooldownMs: number
  maxGapMs: number
  maxLength: number
  requireNeutralReturn: boolean
}

export const DEFAULT_TEMPORAL_COMMIT_CONFIG: TemporalCommitConfig = {
  requiredConfirmations: 2,
  cooldownMs: 1400,
  maxGapMs: 1200,
  maxLength: 400,
  requireNeutralReturn: true,
}

export interface TemporalCommitEvent {
  label: string
  display: string
  at: number
  text: string
}

export interface TemporalCommitState {
  phase: TemporalPhase
  lifecycleState: TemporalLifecycleState
  text: string
  candidateLabel: string | null
  confirmCount: number
  lastTimestampMs: number | null
  lastCommitted: { label: string; at: number } | null
  awaitingNeutralFor: string | null
  lastEvent: TemporalCommitEvent | null
  interruptionReason: string | null
}

export const initialTemporalCommitState: TemporalCommitState = {
  phase: 'idle',
  lifecycleState: 'idle',
  text: '',
  candidateLabel: null,
  confirmCount: 0,
  lastTimestampMs: null,
  lastCommitted: null,
  awaitingNeutralFor: null,
  lastEvent: null,
  interruptionReason: null,
}

function resolveNonRecognizedLifecycle(input: {
  status: RecognitionStatus
  rejectionReason?: string | null
  hasMotionSpan?: boolean
  sequenceComplete?: boolean
  predictionCategory?: string
}): TemporalLifecycleState {
  const { status, rejectionReason, hasMotionSpan, sequenceComplete, predictionCategory } = input
  if (status === 'no_hand') return 'idle'
  if (rejectionReason === 'insufficient_temporal_window') {
    return hasMotionSpan ? 'motion_detected' : 'sequence_accumulating'
  }
  if (
    rejectionReason === 'temporal_model_untrained' ||
    predictionCategory === 'motion_awaiting_validation'
  ) {
    return sequenceComplete ? 'awaiting_classification' : hasMotionSpan ? 'motion_detected' : 'sequence_accumulating'
  }
  if (rejectionReason === 'ambiguous_margin') {
    return 'ambiguous'
  }
  if (sequenceComplete && !rejectionReason) {
    return 'sequence_complete'
  }
  return 'rejected'
}

export function confirmTemporalCandidate(state: TemporalCommitState): TemporalCommitState {
  return {
    ...state,
    lifecycleState: 'confirmed',
  }
}

export function advanceTemporal(
  state: TemporalCommitState,
  input: {
    status: RecognitionStatus
    gesture: GestureRef | null
    timestampMs: number
    rejectionReason?: string | null
    hasMotionSpan?: boolean
    sequenceComplete?: boolean
    predictionCategory?: string
  },
  config: TemporalCommitConfig = DEFAULT_TEMPORAL_COMMIT_CONFIG,
): { state: TemporalCommitState; committed: TemporalCommitEvent | null } {
  const { status, gesture, timestampMs, rejectionReason } = input
  const hasGap =
    state.lastTimestampMs !== null && timestampMs - state.lastTimestampMs > config.maxGapMs

  if (state.lastTimestampMs !== null && timestampMs <= state.lastTimestampMs) {
    return {
      state: {
        ...state,
        phase: 'interrupted',
        lifecycleState: 'rejected',
        candidateLabel: null,
        confirmCount: 0,
        awaitingNeutralFor: null,
        interruptionReason: 'non_monotonic_timestamp',
      },
      committed: null,
    }
  }

  if (hasGap) {
    return {
      state: {
        ...state,
        phase: 'interrupted',
        lifecycleState: 'rejected',
        candidateLabel: null,
        confirmCount: 0,
        lastTimestampMs: timestampMs,
        awaitingNeutralFor: null,
        interruptionReason: 'sequence_gap_exceeded',
      },
      committed: null,
    }
  }

  if (status === 'no_hand') {
    return {
      state: {
        ...state,
        phase: 'idle',
        lifecycleState: 'idle',
        candidateLabel: null,
        confirmCount: 0,
        lastTimestampMs: timestampMs,
        awaitingNeutralFor: null,
        interruptionReason: null,
      },
      committed: null,
    }
  }

  if (status === 'uncertain' || status === 'unknown' || status === 'rest' || !gesture) {
    const isInterruption =
      rejectionReason === 'interrupted_hand_dropout' ||
      rejectionReason === 'missing_second_hand_for_two_hand_sign'

    const inCooldown =
      state.lastCommitted !== null && timestampMs - state.lastCommitted.at < config.cooldownMs

    return {
      state: {
        ...state,
        phase: isInterruption
          ? 'interrupted'
          : inCooldown
            ? 'cooldown'
            : rejectionReason === 'insufficient_temporal_window'
              ? 'collecting'
              : 'idle',
        lifecycleState: resolveNonRecognizedLifecycle(input),
        candidateLabel: null,
        confirmCount: 0,
        lastTimestampMs: timestampMs,
        awaitingNeutralFor: null,
        interruptionReason: isInterruption ? rejectionReason ?? null : null,
      },
      committed: null,
    }
  }

  // Positively recognized dynamic gesture candidate
  const releasedLock =
    state.awaitingNeutralFor !== null && state.awaitingNeutralFor !== gesture.label
      ? null
      : state.awaitingNeutralFor

  if (config.requireNeutralReturn && releasedLock === gesture.label) {
    return {
      state: {
        ...state,
        phase: 'cooldown',
        lifecycleState: 'confirmed',
        candidateLabel: gesture.label,
        confirmCount: 0,
        lastTimestampMs: timestampMs,
        awaitingNeutralFor: releasedLock,
        interruptionReason: null,
      },
      committed: null,
    }
  }

  const sameCandidate = state.candidateLabel === gesture.label
  const confirmCount = sameCandidate ? state.confirmCount + 1 : 1
  if (confirmCount < config.requiredConfirmations) {
    return {
      state: {
        ...state,
        phase: 'candidate',
        lifecycleState: 'candidate_recognized',
        candidateLabel: gesture.label,
        confirmCount,
        lastTimestampMs: timestampMs,
        awaitingNeutralFor: releasedLock,
        interruptionReason: null,
      },
      committed: null,
    }
  }

  if (
    state.lastCommitted !== null &&
    state.lastCommitted.label === gesture.label &&
    timestampMs - state.lastCommitted.at < config.cooldownMs
  ) {
    return {
      state: {
        ...state,
        phase: 'cooldown',
        lifecycleState: 'confirmed',
        candidateLabel: gesture.label,
        confirmCount,
        lastTimestampMs: timestampMs,
        awaitingNeutralFor: gesture.label,
        interruptionReason: null,
      },
      committed: null,
    }
  }

  const sep = state.text.length === 0 || state.text.endsWith(' ') ? '' : ' '
  const nextText = (state.text + sep + gesture.display).slice(0, config.maxLength)
  const event: TemporalCommitEvent = {
    label: gesture.label,
    display: gesture.display,
    at: timestampMs,
    text: nextText,
  }

  return {
    state: {
      phase: 'recognized',
      lifecycleState: 'confirmed',
      text: nextText,
      candidateLabel: gesture.label,
      confirmCount: 0,
      lastTimestampMs: timestampMs,
      lastCommitted: { label: gesture.label, at: timestampMs },
      awaitingNeutralFor: config.requireNeutralReturn ? gesture.label : null,
      lastEvent: event,
      interruptionReason: null,
    },
    committed: event,
  }
}
