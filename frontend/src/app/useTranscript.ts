import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  DEFAULT_TRANSCRIPT_CONFIG,
  advance,
  clear as clearText,
  isHolding,
  pendingProgress,
  undo as undoText,
  type CommitEvent,
  type TranscriptState,
  initialTranscript,
} from '../lib/transcript'
import type { GestureRef, Prediction } from '../lib/types'

export interface TranscriptApi {
  text: string
  pendingLabel: string | null
  pendingRatio: number
  holding: boolean
  lastEvent: CommitEvent | null
  feed: (prediction: Prediction) => void
  commitGesture: (gesture: GestureRef) => CommitEvent | null
  setText: (value: string) => void
  undo: () => void
  clear: () => void
  appendSpace: () => void
  resetPending: () => void
}

/**
 * Owns the transcript. Kept separate from the camera loop so the text survives a
 * camera restart, a mode switch, or a failed request.
 */
export function useTranscript(): TranscriptApi {
  const [state, setState] = useState<TranscriptState>(initialTranscript)
  const stateRef = useRef(state)
  useEffect(() => {
    stateRef.current = state
  }, [state])

  const feed = useCallback((prediction: Prediction) => {
    const now = performance.now()
    setState((previous) => {
      const next = advance(previous, { status: prediction.status, gesture: prediction.gesture }, now, DEFAULT_TRANSCRIPT_CONFIG).state
      stateRef.current = next
      return next
    })
  }, [])

  const commitGesture = useCallback((gesture: GestureRef): CommitEvent | null => {
    const now = performance.now()
    const previous = stateRef.current
    const cfg = DEFAULT_TRANSCRIPT_CONFIG
    if (gesture.kind === 'rest' || gesture.label === 'nothing') return null
    let nextText = previous.text
    let kind: CommitEvent['kind'] = 'insert'
    if (gesture.label === 'space' || gesture.id === 'space') {
      kind = 'space'
      nextText = previous.text.endsWith(' ') || previous.text.length === 0 ? previous.text : (previous.text + ' ').slice(0, cfg.maxLength)
    } else if (gesture.label === 'del' || gesture.id === 'del') {
      kind = 'delete'
      nextText = previous.text.slice(0, -1)
    } else if (previous.text.length < cfg.maxLength) {
      const prefix =
        gesture.kind === 'word' && previous.text.length > 0 && !previous.text.endsWith(' ')
          ? ' '
          : ''
      nextText = (previous.text + prefix + gesture.display).slice(0, cfg.maxLength)
    }
    const emitted: CommitEvent = {
      kind,
      label: gesture.label,
      display: gesture.display,
      at: now,
      text: nextText,
    }
    const nextState: TranscriptState = {
      ...previous,
      text: nextText,
      pending: null,
      lastCommitted: { label: gesture.label, at: now },
      lastEvent: emitted,
    }
    stateRef.current = nextState
    setState(nextState)
    return emitted
  }, [])

  const setText = useCallback((value: string) => {
    setState((previous) => ({ ...previous, text: value.slice(0, DEFAULT_TRANSCRIPT_CONFIG.maxLength) }))
  }, [])

  const undo = useCallback(() => {
    setState((previous) => ({ ...previous, text: undoText(previous.text), pending: null }))
  }, [])

  const clear = useCallback(() => {
    setState((previous) => ({ ...previous, text: clearText(), pending: null, lastCommitted: null, lastEvent: null, heldWordLabel: null }))
  }, [])

  const resetPending = useCallback(() => {
    setState((previous) => ({ ...previous, pending: null, heldWordLabel: null }))
  }, [])

  const appendSpace = useCallback(() => {
    setState((previous) => {
      if (previous.text.endsWith(' ') || previous.text.length === 0) return previous
      return {
        ...previous,
        text: (previous.text + ' ').slice(0, DEFAULT_TRANSCRIPT_CONFIG.maxLength),
        pending: null,
      }
    })
  }, [])

  return useMemo(
    () => ({
      text: state.text,
      pendingLabel: state.pending?.label ?? null,
      pendingRatio: pendingProgress(state),
      // performance.now() is only read during render for a display flag; the value
      // is advisory and the next prediction re-evaluates it.
      holding: isHolding(state, performance.now()),
      lastEvent: state.lastEvent,
      feed,
      commitGesture,
      setText,
      undo,
      clear,
      appendSpace,
      resetPending,
    }),
    [state, feed, commitGesture, setText, undo, clear, appendSpace, resetPending],
  )
}
