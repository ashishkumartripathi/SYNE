import { motion, useReducedMotion } from 'framer-motion'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useOptionalAuth } from '../auth/AuthContext'
import ApiStatus from '../components/ApiStatus'
import BackendSettingsPanel from '../components/BackendSettingsPanel'
import { EverydayPhrasesBar, LanguageLibraryPanel } from '../components/LanguageAndPhrasesPanel'
import LiveDiagnosticsPanel from '../components/LiveDiagnosticsPanel'
import Logo from '../components/Logo'
import MvpSampleCapturePanel from '../components/MvpSampleCapturePanel'
import PersonalShortcutsPanel from '../components/PersonalShortcutsPanel'
import {
  HINT_DISMISSED_STORAGE_KEY,
  LanguageLibraryManager,
  type LanguageCode,
  type LanguageLibraryEntry,
} from '../libraries/languageLibraries'
import { detectPlatformKind, subscribeBackendConfig, subscribePlatformLifecycle } from '../platform'
import {
  configureLocalContinuousRuntime,
  getLastContinuousStep,
  getLatestObservedLocalHands,
  recognizeImageFileLocally,
} from '../recognition/mediapipeLocal'
import {
  DEFAULT_STATIC_DWELL_MS,
  translateSequenceToFiveLayers,
  type SignedTokenEvent,
} from '../recognition/linguisticTranslator'
import {
  PersonalShortcutStore,
  type PersonalShortcutRecord,
} from '../shortcuts/personalShortcuts'
import PresenterSwitcher from '../components/PresenterSwitcher'
import PresenterViewport from '../components/PresenterViewport'
import { ApiError, api } from '../lib/api'
import { usePresenter } from '../lib/presenter'
import { getSignSequence } from '../lib/signAnimations'
import {
  DEFAULT_TEMPORAL_COMMIT_CONFIG,
  advanceTemporal,
  confirmTemporalCandidate,
  initialTemporalCommitState,
  type TemporalCommitState,
} from '../lib/temporalCommitter'
import {
  DEFAULT_TRANSCRIPT_CONFIG,
  advance,
  initialTranscript,
  pendingProgress,
  type TranscriptState,
} from '../lib/transcript'
import type { GestureRef, Prediction, RecognitionEngineName } from '../lib/types'
import { useCamera } from '../lib/useCamera'
import { useRecognition } from '../lib/useRecognition'
import { useSpeech } from '../lib/useSpeech'
import ConfirmationCard, { type PendingConfirmation } from './ConfirmationCard'
import RecognitionPanel from './RecognitionPanel'
import Stage from './Stage'
import TranscriptPanel from './TranscriptPanel'
import VocabularyStrip from './VocabularyStrip'
import { useTranscript } from './useTranscript'

interface HistoryEntry {
  id: number
  label: string
  display: string
  confidence: number
  at: number
}

interface WalkthroughStep {
  step: string
  inputState: string
  modelState: string
  gateOutcome: string
  statusTone: 'ok' | 'hold' | 'warn'
}

const DEFAULT_THRESHOLDS = { confidence: 0.62, margin: 0.14 }

const SIMULATED_WALKTHROUGH: WalkthroughStep[] = [
  {
    step: '1. Input frame',
    inputState: 'Open Palm facing camera (simulated example)',
    modelState: 'landmark_core scores HELLO 92% vs FOUR 4%',
    gateOutcome: 'Accepted (frame 1 of 3 confirming)',
    statusTone: 'ok',
  },
  {
    step: '2. Stable commit',
    inputState: 'Open Palm held for 3 consecutive checks',
    modelState: 'Margin +88 pts clears threshold',
    gateOutcome: 'Committed "HELLO" to transcript',
    statusTone: 'ok',
  },
  {
    step: '3. Ambiguous rejection',
    inputState: 'Partially occluded fingers (simulated example)',
    modelState: 'Top score 44%, margin 6 pts below gate',
    gateOutcome: 'Rejected as Uncertain — nothing inserted',
    statusTone: 'hold',
  },
  {
    step: '4. No-hand state',
    inputState: 'Empty frame / hand out of view',
    modelState: 'MediaPipe returns 0 hands',
    gateOutcome: 'Reported cleanly as No Hand',
    statusTone: 'warn',
  },
]

export default function RecognitionApp() {
  const isDesktopApp = detectPlatformKind() === 'windows_tauri'
  const isDemoMode =
    typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('demo') === '1'
  const { presenter } = usePresenter()
  const auth = useOptionalAuth()
  const speech = useSpeech(presenter.gender)
  const reduceMotion = useReducedMotion()

  const [mode, setMode] = useState<'camera' | 'upload'>('camera')
  const [paused, setPaused] = useState(false)
  const [engine, setEngine] = useState<RecognitionEngineName>('landmark_core')
  const [mlAvailable, setMlAvailable] = useState(false)
  const [temporalValidated, setTemporalValidated] = useState(false)
  const [prediction, setPrediction] = useState<Prediction | null>(null)
  const [pendingConfirm, setPendingConfirm] = useState<PendingConfirmation | null>(null)
  const [lastConfirmed, setLastConfirmed] = useState<{ display: string; gestureId: string } | null>(null)
  const [presenterSignId, setPresenterSignId] = useState<string | null>(null)
  const [presenterSignLabel, setPresenterSignLabel] = useState<string | null>(null)
  const [presenterPlaying, setPresenterPlaying] = useState(true)
  const [presenterSlow, setPresenterSlow] = useState(false)
  const [presenterReplayNonce, setPresenterReplayNonce] = useState(0)
  const [liveAnnouncement, setLiveAnnouncement] = useState('')
  const [uploadPreview, setUploadPreview] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [history, setHistory] = useState<HistoryEntry[]>([])
  const [thresholds, setThresholds] = useState(DEFAULT_THRESHOLDS)
  const [showWalkthrough, setShowWalkthrough] = useState(false)
  const [walkIdx, setWalkIdx] = useState(0)
  const [showDiagnostics, setShowDiagnostics] = useState(false)
  const [showBackendSettings, setShowBackendSettings] = useState(false)
  const [showAdvanced, setShowAdvanced] = useState(() => !isDesktopApp && !isDemoMode)
  const [showLanguagePanel, setShowLanguagePanel] = useState(false)
  const [showShortcutsPanel, setShowShortcutsPanel] = useState(false)
  const [shortcutStore] = useState(() => new PersonalShortcutStore())
  const [shortcuts, setShortcuts] = useState<PersonalShortcutRecord[]>([])
  const [staticDwellMs, setStaticDwellMs] = useState(DEFAULT_STATIC_DWELL_MS)
  const [signedEvents, setSignedEvents] = useState<SignedTokenEvent[]>([])
  const [libraryMgr] = useState(() => new LanguageLibraryManager())
  const [libraries, setLibraries] = useState<LanguageLibraryEntry[]>(() => libraryMgr.list())
  const [activeLanguage, setActiveLanguage] = useState<LanguageCode>(() => libraryMgr.getActiveLanguage())
  const [showQuickTip, setShowQuickTip] = useState(() => {
    try {
      return window.localStorage.getItem(HINT_DISMISSED_STORAGE_KEY) !== '1'
    } catch {
      return true
    }
  })
  const [backendRevision, setBackendRevision] = useState(0)
  const [networkOnline, setNetworkOnline] = useState(() => (typeof navigator !== 'undefined' ? navigator.onLine : true))
  const [mirroredPreview, setMirroredPreview] = useState(true)

  const fileInputRef = useRef<HTMLInputElement>(null)
  const latestPrediction = useRef<Prediction | null>(null)
  const startGuard = useRef(false)
  const requestSeqRef = useRef(0)
  const uploadAbortRef = useRef<AbortController | null>(null)
  const staticStabilityRef = useRef<TranscriptState>(initialTranscript)
  const temporalStabilityRef = useRef<TemporalCommitState>(initialTemporalCommitState)
  const userSelectedEngineRef = useRef(false)
  const [streakInfo, setStreakInfo] = useState<{ ratio: number; label: string | null; holding: boolean }>({
    ratio: 0,
    label: null,
    holding: false,
  })

  const camera = useCamera()
  const transcript = useTranscript()

  const triggerPendingConfirmation = useCallback(
    (result: Prediction, sourceKind: 'camera' | 'upload' | 'sequence') => {
      if (result.status !== 'recognized' || !result.gesture) return
      if (result.gesture.kind === 'rest' || result.gesture.label === 'nothing') return

      setPendingConfirm({
        gesture: result.gesture,
        confidence: result.confidence,
        margin: result.margin,
        source: sourceKind,
        detectedAt: performance.now(),
      })

      const seq = getSignSequence(result.gesture.id)
      const spokenText = result.gesture.display.trim() || result.gesture.label
      setLiveAnnouncement(`Recognised candidate ready for confirmation: ${spokenText}.`)
      if (seq.available) {
        setPresenterSignId(seq.id)
        setPresenterSignLabel(seq.display)
        setPresenterPlaying(true)
        setPresenterReplayNonce((n) => n + 1)
      } else {
        setPresenterSignId(null)
        setPresenterSignLabel(null)
      }
    },
    [],
  )

  const onResult = useCallback(
    (result: Prediction) => {
      // Drop any late response whose engine does not match the active engine selection.
      if (result.model?.engine && result.model.engine !== engine) return
      latestPrediction.current = result
      setPrediction(result)
      const now = performance.now()

      if (engine === 'landmark_temporal' || engine === 'landmark_mvp4') {
        const res = advanceTemporal(
          temporalStabilityRef.current,
          {
            status: result.status,
            gesture: result.gesture,
            timestampMs: now,
            rejectionReason: result.rejection.reason,
            hasMotionSpan: result.windowStats?.boundaries?.hasMotionSpan,
            sequenceComplete:
              engine === 'landmark_mvp4'
                ? (result.windowStats?.frameCount ?? 0) >= 2
                : (result.windowStats?.frameCount ?? 0) >= 8,
            predictionCategory: result.predictionCategory,
          },
          DEFAULT_TEMPORAL_COMMIT_CONFIG,
        )
        temporalStabilityRef.current = res.state
        setStreakInfo({
          ratio:
            res.state.candidateLabel && res.state.confirmCount > 0
              ? Math.min(1, res.state.confirmCount / DEFAULT_TEMPORAL_COMMIT_CONFIG.requiredConfirmations)
              : 0,
          label: res.state.candidateLabel,
          holding: res.state.phase === 'cooldown' || res.state.phase === 'recognized',
        })
        if (res.committed && result.gesture) {
          triggerPendingConfirmation(result, 'sequence')
        }
        return
      }

      // Note: When local continuous engine drove this frame, honor calibrated static dwell or dynamic release
      if (engine === 'landmark_core' && result.model?.engineType === 'on_device_wasm_local') {
        const step = getLastContinuousStep()
        if (step) {
          setStreakInfo({
            ratio: step.dwellProgress,
            label: step.prediction.gesture?.display ?? step.prediction.gesture?.label ?? null,
            holding: step.origin === 'static_dwell' && step.dwellProgress > 0 && !step.readyToCommit,
          })
          if (step.readyToCommit && step.prediction.gesture) {
            triggerPendingConfirmation(step.prediction, step.origin === 'dynamic_motion' ? 'sequence' : 'camera')
          }
          return
        }
      }

      const step = advance(
        staticStabilityRef.current,
        { status: result.status, gesture: result.gesture },
        now,
        DEFAULT_TRANSCRIPT_CONFIG,
      )
      staticStabilityRef.current = step.state
      setStreakInfo({
        ratio: pendingProgress(step.state),
        label: step.state.pending?.label ?? null,
        holding: Boolean(step.state.heldWordLabel),
      })
      if (step.committed && result.gesture) {
        triggerPendingConfirmation(result, 'camera')
      }
    },
    [engine, triggerPendingConfirmation],
  )

  const targetFps = engine === 'landmark_mvp4' ? 5 : 4

  const loop = useRecognition({
    videoRef: camera.videoRef,
    enabled: mode === 'camera' && camera.state === 'active',
    paused,
    engine,
    fps: targetFps,
    onResult,
  })

  useEffect(() => {
    void shortcutStore.load().then((items) => setShortcuts(items))
  }, [shortcutStore])

  useEffect(() => {
    configureLocalContinuousRuntime({
      language: activeLanguage,
      staticDwellMs,
      shortcuts,
    })
  }, [activeLanguage, shortcuts, staticDwellMs])

  useEffect(() => subscribeBackendConfig(() => setBackendRevision((r) => r + 1)), [])

  useEffect(() => {
    return subscribePlatformLifecycle({
      onOnline: () => {
        setNetworkOnline(true)
        setBackendRevision((r) => r + 1)
      },
      onOffline: () => setNetworkOnline(false),
      onBackground: () => {
        // Release active camera stream & pause loop immediately when mobile/desktop app goes to background.
        if (camera.state === 'active' || camera.state === 'requesting') {
          camera.stop()
          setPaused(true)
        }
      },
    })
  }, [camera])

  useEffect(() => {
    let cancelled = false
    api
      .modelInfo({ timeoutMs: 5000 })
      .then((info) => {
        if (cancelled) return
        setThresholds({
          confidence: info.decisionPolicy.confidenceThreshold,
          margin: info.decisionPolicy.marginThreshold,
        })
        const mlInfo = info.engines?.landmark_ml as { available?: boolean } | undefined
        setMlAvailable(Boolean(mlInfo?.available))
        const temporalInfo = info.engines?.landmark_temporal as { validated?: boolean; usable?: boolean } | undefined
        setTemporalValidated(Boolean(temporalInfo?.validated && temporalInfo?.usable))
        const mvp4Info = info.engines?.landmark_mvp4 as { usable?: boolean } | undefined
        if (!userSelectedEngineRef.current && mvp4Info?.usable) {
          setEngine('landmark_mvp4')
        }
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [backendRevision])

  useEffect(() => {
    if (mode !== 'camera') return
    if (camera.state !== 'idle' && camera.state !== 'denied' && camera.state !== 'error') return
    if (startGuard.current) return
    startGuard.current = true
    void camera.start().finally(() => {
      window.setTimeout(() => {
        startGuard.current = false
      }, 800)
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode])

  useEffect(() => {
    if (mode === 'upload') {
      camera.stop()
      setPaused(false)
      transcript.resetPending()
      setPrediction(null)
      latestPrediction.current = null
    } else {
      uploadAbortRef.current?.abort()
      uploadAbortRef.current = null
      requestSeqRef.current += 1
      setUploading(false)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode])

  const recordConfirmedHistory = useCallback((gesture: GestureRef, confidence: number) => {
    const now = performance.now()
    setHistory((previous) => {
      const entry: HistoryEntry = {
        id: now + Math.random(),
        label: gesture.label,
        display: gesture.display.trim() || 'SPACE',
        confidence,
        at: now,
      }
      return [entry, ...previous].slice(0, 12)
    })
  }, [])

  const handleConfirmAndSpeak = useCallback(() => {
    if (!pendingConfirm) return
    const { gesture, confidence, source } = pendingConfirm
    transcript.commitGesture(gesture)
    const tokenOrigin =
      gesture.id.startsWith('shortcut_')
        ? 'personal_shortcut'
        : source === 'sequence' || gesture.id === 'G01' || gesture.id === 'wave_hello'
          ? 'dynamic_motion'
          : 'static_dwell'
    setSignedEvents((prev) => [
      ...prev,
      {
        tokenId: `tok_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
        gloss: gesture.label,
        displayText: gesture.display.trim() || gesture.label,
        kind: gesture.id.startsWith('shortcut_')
          ? 'shortcut'
          : gesture.kind === 'letter' || gesture.kind === 'control'
            ? gesture.kind
            : 'word',
        origin: tokenOrigin,
        confidence,
        timestampMs: performance.now(),
        language: activeLanguage,
      },
    ])
    if (engine === 'landmark_temporal' || engine === 'landmark_mvp4') {
      temporalStabilityRef.current = confirmTemporalCandidate(temporalStabilityRef.current)
    }
    recordConfirmedHistory(gesture, confidence)

    const spokenText = gesture.display.trim()
    if (spokenText) {
      setLastConfirmed({ display: spokenText, gestureId: gesture.id })
      setLiveAnnouncement(`Confirmed and speaking: ${spokenText}.`)
      speech.speak(spokenText, { pitch: presenter.voicePitch, genderHint: presenter.gender })
    }
    const seq = getSignSequence(gesture.id)
    if (seq.available) {
      setPresenterSignId(seq.id)
      setPresenterSignLabel(seq.display)
      setPresenterPlaying(true)
      setPresenterReplayNonce((n) => n + 1)
    }
    setPendingConfirm(null)
  }, [engine, pendingConfirm, presenter.gender, presenter.voicePitch, recordConfirmedHistory, speech, transcript])

  const handleRejectPending = useCallback(() => {
    setPendingConfirm(null)
    setLiveAnnouncement('Prediction rejected. Waiting for the next clear sign.')
  }, [])

  const handleRetryPending = useCallback(() => {
    setPendingConfirm(null)
    staticStabilityRef.current = initialTranscript
    temporalStabilityRef.current = initialTemporalCommitState
    setStreakInfo({ ratio: 0, label: null, holding: false })
    setLiveAnnouncement('Recognition streak reset. Ready to retry.')
  }, [])

  const handleReplayLast = useCallback(() => {
    if (!lastConfirmed) return
    setLiveAnnouncement(`Replaying: ${lastConfirmed.display}.`)
    speech.speak(lastConfirmed.display, { pitch: presenter.voicePitch, genderHint: presenter.gender })
    const seq = getSignSequence(lastConfirmed.gestureId)
    if (seq.available) {
      setPresenterSignId(seq.id)
      setPresenterSignLabel(seq.display)
      setPresenterPlaying(true)
      setPresenterReplayNonce((n) => n + 1)
    }
  }, [lastConfirmed, presenter.gender, presenter.voicePitch, speech])

  const pickFile = useCallback(() => {
    setMode('upload')
    fileInputRef.current?.click()
  }, [])

  const runUpload = useCallback(
    async (file: File) => {
      setUploadError(null)
      if (engine === 'landmark_temporal') {
        setUploadError(
          'Temporal sequence mode requires live multi-frame camera motion and never falls back to single-image static classification. Switch to Landmark Core or use Camera mode.',
        )
        return
      }
      if (!file.type.startsWith('image/')) {
        setUploadError('That file is not an image. Use PNG, JPEG, WebP or BMP.')
        return
      }
      if (file.size > 8 * 1024 * 1024) {
        setUploadError('That image is larger than the 8 MB limit. Resize it and try again.')
        return
      }
      uploadAbortRef.current?.abort()
      const controller = new AbortController()
      uploadAbortRef.current = controller
      requestSeqRef.current += 1
      const seq = requestSeqRef.current

      const url = URL.createObjectURL(file)
      setUploadPreview((previous) => {
        if (previous) URL.revokeObjectURL(previous)
        return url
      })
      setUploading(true)
      try {
        let result: Prediction | null = null
        if (engine === 'landmark_core') {
          result = await recognizeImageFileLocally(file)
        }
        if (!result) {
          result = await api.predictImage(file, {
            engine,
            signal: controller.signal,
          })
        }
        if (seq !== requestSeqRef.current) return
        latestPrediction.current = result
        setPrediction(result)
        if (result.status === 'recognized' && result.gesture) {
          triggerPendingConfirmation(result, 'upload')
        }
      } catch (error) {
        if ((error as DOMException)?.name === 'AbortError' || seq !== requestSeqRef.current) return
        setUploadError(
          error instanceof ApiError
            ? `${error.message}${error.requestId ? ` (request ${error.requestId.slice(0, 8)})` : ''}`
            : 'The image could not be processed.',
        )
      } finally {
        if (seq === requestSeqRef.current) setUploading(false)
      }
    },
    [engine, triggerPendingConfirmation],
  )

  const clearUpload = useCallback(() => {
    uploadAbortRef.current?.abort()
    uploadAbortRef.current = null
    requestSeqRef.current += 1
    setUploadPreview((previous) => {
      if (previous) URL.revokeObjectURL(previous)
      return null
    })
    setPrediction(null)
    setUploadError(null)
    setUploading(false)
    transcript.resetPending()
  }, [transcript])

  const togglePause = useCallback(() => {
    setPaused((prev) => {
      const next = !prev
      if (next) transcript.resetPending()
      return next
    })
  }, [transcript])

  useEffect(
    () => () => {
      if (uploadPreview) URL.revokeObjectURL(uploadPreview)
    },
    [uploadPreview],
  )

  const stageError = mode === 'upload' ? uploadError : loop.error
  const activeLabel = prediction?.gesture?.label ?? null

  const inputStageLabel =
    mode === 'upload'
      ? uploadPreview
        ? 'Image ready'
        : 'Select image'
      : camera.state === 'active'
        ? paused
          ? 'Stream paused'
          : `Camera active (${targetFps} fps)`
        : `Camera ${camera.state}`

  const outputStageLabel = !prediction
    ? 'Awaiting classification'
    : prediction.status === 'recognized'
      ? `Accepted · ${prediction.gesture?.display ?? ''}`
      : `Rejected (${prediction.status})`

  const metricConfidence = prediction ? `${(prediction.confidence * 100).toFixed(0)}%` : '—'
  const metricFrames = mode === 'camera' ? String(loop.framesSent) : prediction ? '1' : '0'
  const metricLatency =
    mode === 'camera'
      ? loop.latencyMs
        ? `${loop.latencyMs} ms`
        : '—'
      : prediction
        ? `${prediction.timing.total.toFixed(0)} ms`
        : '—'
  const metricModel = prediction
    ? `${prediction.model.id.replace('signary-', '')} v${prediction.model.version}`
    : engine
  const statusTone: 'brand' | 'ok' | 'warn' | 'neutral' =
    prediction?.status === 'recognized' ? 'ok' : prediction ? 'warn' : 'neutral'

  return (
    <div className="min-h-screen overflow-x-clip bg-paper text-ink">
      <header className="sticky top-0 z-40 border-b border-line bg-surface/95 backdrop-blur-md">
        <div className="mx-auto w-full max-w-[1280px] px-4 py-2.5 sm:px-6 lg:px-8">
          {/* Top navigation & status row */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex min-w-0 items-center gap-3">
              <Link to={isDesktopApp ? '/' : '/'} aria-label="Syne home" className="shrink-0">
                <Logo size={26} />
              </Link>
              <span className="hidden h-4 w-px bg-line sm:block" aria-hidden="true" />
              <span className="hidden rounded-full border border-brand-200 bg-brand-50 px-2.5 py-0.5 font-mono text-[9.5px] font-medium uppercase tracking-[0.12em] text-brand-700 sm:inline-block">
                {isDesktopApp ? 'Communication workspace' : 'Recognition studio'}
              </span>
              <ApiStatus className="hidden md:inline-flex" offlineIndependent />
            </div>

            <nav className="flex flex-wrap items-center gap-1" aria-label={isDesktopApp ? 'Workspace navigation' : 'Studio navigation'}>
              <button
                type="button"
                onClick={() => setShowLanguagePanel((v) => !v)}
                aria-expanded={showLanguagePanel}
                aria-controls="language-library-panel"
                className={`btn-quiet border !px-2.5 !py-1.5 !text-[11.5px] ${
                  showLanguagePanel
                    ? 'border-brand-500 bg-brand-50 text-brand-700'
                    : 'border-line bg-paper text-ink'
                }`}
              >
                Language: {activeLanguage.toUpperCase()}
              </button>
              <button
                type="button"
                onClick={() => setShowShortcutsPanel((v) => !v)}
                aria-expanded={showShortcutsPanel}
                aria-controls="personal-shortcuts-panel"
                className={`btn-quiet border !px-2.5 !py-1.5 !text-[11.5px] ${
                  showShortcutsPanel
                    ? 'border-brand-500 bg-brand-50 text-brand-700'
                    : 'border-line bg-paper text-ink'
                }`}
              >
                My Gestures ({shortcuts.length})
              </button>
              {!isDesktopApp && (
                <a href="/#vocabulary" className="btn-quiet hidden !px-2.5 !py-1.5 !text-[11.5px] sm:inline-flex">
                  Vocabulary
                </a>
              )}
              <Link to="/account" className="btn-quiet !px-2.5 !py-1.5 !text-[11.5px]">
                {auth?.isAuthenticated ? `Profile (${auth.user?.displayName})` : 'Account'}
              </Link>
              {showAdvanced && (
                <Link to="/dataset" className="btn-quiet !px-2.5 !py-1.5 !text-[11.5px]">
                  {isDesktopApp ? 'Evaluation & Dataset' : 'Evaluation & Dataset'}
                </Link>
              )}
              {!isDesktopApp && (
                <>
                  <a href="/docs/AI_MODEL_CARD.md" className="btn-quiet hidden !px-2.5 !py-1.5 !text-[11.5px] md:inline-flex">
                    Docs
                  </a>
                  <Link to="/" className="btn-quiet !px-2.5 !py-1.5 !text-[11.5px]">
                    Home
                  </Link>
                </>
              )}
              <button
                type="button"
                onClick={() => setShowAdvanced((v) => !v)}
                aria-expanded={showAdvanced}
                className={`btn-quiet border !px-2.5 !py-1.5 !text-[11.5px] ${
                  showAdvanced
                    ? 'border-brand-500 bg-brand-50 text-brand-700'
                    : 'border-line bg-paper text-ink-muted'
                }`}
              >
                {showAdvanced ? 'Simple mode' : 'Advanced'}
              </button>
            </nav>
          </div>

          {/* Controls toolbar */}
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-line/70 pt-2">
            <div className="flex min-w-0 flex-wrap items-center gap-2">
              <PresenterSwitcher compact />

              {showAdvanced && (
                <>
                  <label className="sr-only" htmlFor="engine-select">
                    Recognition engine
                  </label>
                  <select
                    id="engine-select"
                    value={engine}
                    onChange={(e) => {
                      userSelectedEngineRef.current = true
                      uploadAbortRef.current?.abort()
                      requestSeqRef.current += 1
                      setEngine(e.target.value as RecognitionEngineName)
                      setPrediction(null)
                      setPendingConfirm(null)
                      setUploadError(null)
                      staticStabilityRef.current = initialTranscript
                      temporalStabilityRef.current = initialTemporalCommitState
                      setStreakInfo({ ratio: 0, label: null, holding: false })
                    }}
                    className="max-w-full rounded-full border border-line bg-paper px-3 py-1 text-[11px] font-medium text-ink focus:border-brand-500 focus:outline-none"
                  >
                    <option value="landmark_mvp4">Four-Gesture MVP · G01–G04</option>
                    <option value="landmark_core">Landmark Core · 12 Static</option>
                    <option value="landmark_ml" disabled={!mlAvailable}>
                      Landmark ML {mlAvailable ? '(Trained Active)' : '(Untrained)'}
                    </option>
                    <option value="landmark_temporal">
                      Motion Seq. {temporalValidated ? '(Validated Active)' : '(Experimental Untrained)'}
                    </option>
                    <option value="asl_cnn">ASL CNN · Failed Eval 3.85%</option>
                  </select>
                  <label className="sr-only" htmlFor="static-dwell-select">
                    Static sign hold time
                  </label>
                  <select
                    id="static-dwell-select"
                    value={staticDwellMs}
                    onChange={(e) => setStaticDwellMs(Number(e.target.value))}
                    className="rounded-full border border-line bg-paper px-2.5 py-1 text-[11px] text-ink"
                  >
                    <option value={1200}>Hold: 1.2s</option>
                    <option value={1600}>Hold: 1.6s (Default)</option>
                    <option value={2000}>Hold: 2.0s</option>
                  </select>
                </>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="flex rounded-full border border-line bg-paper p-0.5" role="tablist" aria-label="Input mode">
                {(['camera', 'upload'] as const).map((value) => (
                  <button
                    key={value}
                    type="button"
                    role="tab"
                    aria-selected={mode === value}
                    onClick={() => setMode(value)}
                    className={`rounded-full px-3 py-1 text-[11px] font-medium capitalize transition-colors ${
                      mode === value ? 'bg-brand-500 text-surface shadow-sm' : 'text-ink-muted hover:text-ink'
                    }`}
                  >
                    {value}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={pickFile}
                className="btn-quiet border border-line bg-surface !px-2.5 !py-1 !text-[11px]"
              >
                Upload
              </button>
              {!showQuickTip && (
                <button
                  type="button"
                  onClick={() => {
                    setShowQuickTip(true)
                    try {
                      window.localStorage.removeItem(HINT_DISMISSED_STORAGE_KEY)
                    } catch {
                      // ignore storage restriction
                    }
                  }}
                  className="btn-quiet border border-line bg-paper !px-2.5 !py-1 !text-[11px]"
                >
                  Quick tips
                </button>
              )}
              {showAdvanced && (
                <>
                  <button
                    type="button"
                    onClick={() => setShowWalkthrough((v) => !v)}
                    aria-expanded={showWalkthrough}
                    className="btn-quiet border border-line bg-paper !px-2.5 !py-1 !text-[11px]"
                  >
                    {showWalkthrough ? 'Hide guide' : 'Evaluator guide'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowBackendSettings((v) => !v)}
                    aria-expanded={showBackendSettings}
                    aria-controls="backend-settings-panel"
                    className={`btn-quiet border !px-2.5 !py-1 !text-[11px] ${
                      showBackendSettings
                        ? 'border-brand-500 bg-brand-50 text-brand-700'
                        : 'border-line bg-paper text-ink'
                    }`}
                  >
                    Backend setup
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowDiagnostics((v) => !v)}
                    aria-expanded={showDiagnostics}
                    aria-controls="live-diagnostics-panel"
                    className={`btn-quiet border !px-2.5 !py-1 !text-[11px] ${
                      showDiagnostics
                        ? 'border-brand-500 bg-brand-900 text-surface'
                        : 'border-line bg-paper text-ink'
                    }`}
                  >
                    {showDiagnostics ? 'Hide diagnostics' : 'Live diagnostics'}
                  </button>
                </>
              )}
            </div>
          </div>
        </div>
      </header>

      <main id="main" className="mx-auto w-full max-w-[1280px] px-4 py-5 sm:px-6 lg:px-8">
        {showQuickTip && (
          <div
            role="note"
            aria-label="Quick start guide"
            className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-brand-200 bg-brand-50/60 px-4 py-2.5 text-xs text-ink-soft"
          >
            <span>
              <strong className="font-medium text-ink">Welcome to SYNE:</strong> Hold a sign (
              <em>Hello</em> open palm, <em>Yes</em> thumbs up, <em>Peace</em>, or wave / clap) in camera view, pick
              an everyday phrase, or add a custom shortcut in <strong>My Gestures</strong>. Review and confirm before
              SYNE speaks — 100% on-device.
            </span>
            <button
              type="button"
              onClick={() => {
                setShowQuickTip(false)
                try {
                  window.localStorage.setItem(HINT_DISMISSED_STORAGE_KEY, '1')
                } catch {
                  // ignore storage restriction
                }
              }}
              className="rounded-full border border-brand-300 bg-surface px-3 py-1 font-mono text-[10px] uppercase tracking-[0.08em] text-brand-700"
            >
              Got it
            </button>
          </div>
        )}

        <LanguageLibraryPanel
          open={showLanguagePanel}
          activeLanguage={activeLanguage}
          libraries={libraries}
          onClose={() => setShowLanguagePanel(false)}
          onSwitchLanguage={(code) => {
            const next = libraryMgr.switchActiveLanguage(code)
            setActiveLanguage(next)
            setSignedEvents([])
            setLibraries(libraryMgr.list())
            setLiveAnnouncement(`Switched active language pack to ${next.toUpperCase()}.`)
          }}
          onDownload={(id) => {
            if (!networkOnline) {
              libraryMgr.failDownload(
                id,
                'Offline: Connect to download new language packs. Installed packs continue working offline.',
              )
              setLibraries(libraryMgr.list())
              return
            }
            libraryMgr.beginDownload(id)
            libraryMgr.advanceProgress(id, 4_500_000)
            setLibraries(libraryMgr.list())
            const entry = libraryMgr.get(id)
            if (entry) {
              const packPayload = new TextEncoder().encode(`syne-pack:${entry.id}:${entry.version}`)
              void libraryMgr.verifyAndInstall(id, packPayload).then(() => {
                setLibraries(libraryMgr.list())
              })
            }
          }}
          onPause={(id) => {
            libraryMgr.pauseDownload(id)
            setLibraries(libraryMgr.list())
          }}
          onResume={(id) => {
            libraryMgr.resumeDownload(id)
            setLibraries(libraryMgr.list())
          }}
          onCancel={(id) => {
            libraryMgr.cancelDownload(id)
            setLibraries(libraryMgr.list())
          }}
          onRemove={(id) => {
            libraryMgr.removeLibrary(id)
            setActiveLanguage(libraryMgr.getActiveLanguage())
            setLibraries(libraryMgr.list())
          }}
        />

        <PersonalShortcutsPanel
          open={showShortcutsPanel}
          shortcuts={shortcuts}
          latestHands={getLatestObservedLocalHands()}
          onClose={() => setShowShortcutsPanel(false)}
          onSaveShortcut={async (input) => {
            const res = await shortcutStore.saveShortcut(input)
            setShortcuts(shortcutStore.list())
            return res
          }}
          onUpdateShortcut={async (id, phrase, priority) => {
            await shortcutStore.updatePhraseAndPriority(id, phrase, priority)
            setShortcuts(shortcutStore.list())
          }}
          onDeleteShortcut={async (id) => {
            await shortcutStore.remove(id)
            setShortcuts(shortcutStore.list())
          }}
          onExportJson={async () => {
            const bundle = await shortcutStore.exportBundle()
            return JSON.stringify(bundle, null, 2)
          }}
          onImportJson={async (raw) => {
            const res = await shortcutStore.importBundle(raw)
            setShortcuts(shortcutStore.list())
            return res
          }}
          onSpeakPhrase={(phrase) => {
            speech.speak(phrase, { pitch: presenter.voicePitch, genderHint: presenter.gender })
          }}
        />

        {showAdvanced && (
          <motion.div
            initial={reduceMotion ? false : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
            className="mb-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5"
            aria-label="Pipeline telemetry overview"
          >
            <MetricCard icon="frames" label="Frames" value={metricFrames} sub={inputStageLabel} tone="brand" />
            <MetricCard icon="latency" label="Latency" value={metricLatency} sub={loop.executionSource === 'local_wasm' ? 'on-device' : 'round-trip'} tone="neutral" />
            <MetricCard icon="model" label="Active model" value={metricModel} sub={loop.executionSource === 'local_wasm' ? 'offline local' : 'engine'} tone="neutral" mono />
            <MetricCard
              icon="confidence"
              label="Confidence"
              value={metricConfidence}
              sub={`gate ${(thresholds.confidence * 100).toFixed(0)}% · margin ${(thresholds.margin * 100).toFixed(0)}`}
              tone="neutral"
            />
            <MetricCard
              icon="status"
              label="Recognition status"
              value={prediction?.status ? prediction.status.replace('_', ' ') : 'idle'}
              sub={outputStageLabel}
              tone={statusTone}
              className="col-span-2 sm:col-span-1"
            />
          </motion.div>
        )}

        {!networkOnline && (
          <div role="status" className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-brand-200 bg-brand-50/70 px-4 py-2.5 text-xs text-ink-soft">
            <span>
              Offline mode · On-device recognition, installed language packs, and everyday phrases stay available.
            </span>
            {showAdvanced && (
              <button
                type="button"
                onClick={() => setBackendRevision((r) => r + 1)}
                className="rounded-full border border-line bg-surface px-3 py-1 font-mono text-[10.5px] uppercase tracking-[0.08em] text-ink"
              >
                Retry sync
              </button>
            )}
          </div>
        )}

        <BackendSettingsPanel
          open={showBackendSettings}
          onClose={() => setShowBackendSettings(false)}
          onConnected={() => setBackendRevision((r) => r + 1)}
        />

        <LiveDiagnosticsPanel
          open={showDiagnostics}
          onClose={() => setShowDiagnostics(false)}
          mode={mode}
          paused={paused}
          mirrored={mirroredPreview}
          engine={engine}
          camera={camera}
          prediction={prediction}
          telemetry={loop.telemetry}
          streakInfo={streakInfo}
          pendingConfirmLabel={pendingConfirm?.gesture.display ?? pendingConfirm?.gesture.label ?? null}
          lastConfirmedLabel={lastConfirmed?.display ?? null}
          speaking={speech.speaking}
          recognitionError={stageError}
        />

        {showWalkthrough && (
          <section
            className="mb-4 rounded-xl2 border border-brand-200 bg-brand-50/70 p-4 sm:p-5"
            aria-label="Simulated presentation walkthrough"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="inline-block rounded-full border border-warn/30 bg-warn-soft px-2.5 py-0.5 font-mono text-[9.5px] font-medium uppercase tracking-[0.1em] text-warn">
                  Predefined walkthrough · simulated demonstration data (not live model output)
                </span>
                <p className="mt-1.5 text-xs text-ink-soft">
                  Inspect accepted, confirming, rejected, and empty states without altering live transcripts.
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                {SIMULATED_WALKTHROUGH.map((s, idx) => (
                  <button
                    key={s.step}
                    type="button"
                    onClick={() => setWalkIdx(idx)}
                    className={`rounded-lg border px-2.5 py-1 font-mono text-[10.5px] ${
                      walkIdx === idx
                        ? 'border-brand-500 bg-brand-500 text-surface'
                        : 'border-line bg-surface text-ink-soft hover:border-brand-300'
                    }`}
                  >
                    Step {idx + 1}
                  </button>
                ))}
              </div>
            </div>
            <div className="mt-3 grid gap-3 rounded-xl border border-line bg-surface p-3.5 text-xs sm:grid-cols-3">
              <div>
                <span className="label-mono">Input</span>
                <p className="mt-1 text-ink">{SIMULATED_WALKTHROUGH[walkIdx].inputState}</p>
              </div>
              <div>
                <span className="label-mono">Classifier</span>
                <p className="mt-1 text-ink">{SIMULATED_WALKTHROUGH[walkIdx].modelState}</p>
              </div>
              <div>
                <span className="label-mono">Outcome</span>
                <p className="mt-1 font-medium text-brand-700">
                  {SIMULATED_WALKTHROUGH[walkIdx].gateOutcome}
                </p>
              </div>
            </div>
          </section>
        )}

        {mode === 'upload' && engine === 'landmark_temporal' && (
          <div
            role="status"
            className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-[12px] text-amber-900"
          >
            <span>
              <strong>Motion engine active:</strong> A single image cannot provide a motion sequence. No static
              fallback will run.
            </span>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => {
                  userSelectedEngineRef.current = true
                  setEngine('landmark_core')
                  setPrediction(null)
                  setUploadError(null)
                }}
                className="rounded-md border border-amber-400 bg-white px-2.5 py-1 text-[11px] font-medium text-amber-950 hover:bg-amber-100"
              >
                Switch to Static (Landmark Core)
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('camera')
                  setUploadError(null)
                  setPaused(false)
                  void camera.start()
                }}
                className="rounded-md bg-amber-900 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-amber-950"
              >
                Use Camera
              </button>
            </div>
          </div>
        )}
        {engine === 'asl_cnn' && (
          <div role="alert" className="mb-4 rounded-xl border border-danger/30 bg-danger-soft px-4 py-2.5 text-xs text-danger">
            <strong>Diagnostic mode only — Unusable model:</strong> <code>signary-cnn-v1</code> scored{' '}
            <strong>3.85% top-1 accuracy (1/26, chance-level)</strong> on external evaluation and is blocked from
            promotion.
          </div>
        )}
        {engine === 'landmark_temporal' && !temporalValidated && (
          <div role="status" className="mb-4 rounded-xl border border-warn/30 bg-warn-soft px-4 py-2.5 text-xs text-warn">
            <strong>Motion engine uncalibrated:</strong> Streaming 16–24 frame windows to{' '}
            <code>signary-temporal-foundation-v1</code>. Sequence predictions remain disabled until human-validated in{' '}
            <code>/dataset</code>.
          </div>
        )}

        <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.04fr)_minmax(0,0.96fr)]">
          <div className="grid min-w-0 gap-4">
            <Stage
              camera={camera}
              prediction={prediction}
              mode={mode}
              paused={paused}
              targetFps={targetFps}
              mirrored={mirroredPreview}
              onToggleMirror={() => setMirroredPreview((m) => !m)}
              uploadedPreview={uploadPreview}
              uploading={uploading}
              error={stageError}
              onTogglePause={togglePause}
              onPickFile={pickFile}
              onDropFile={(file) => {
                setMode('upload')
                void runUpload(file)
              }}
              onClearUpload={clearUpload}
              onRequestCamera={() => {
                setPaused(false)
                void camera.start()
              }}
            />

            <VocabularyStrip activeLabel={activeLabel} engine={engine} />
          </div>

          <div className="grid min-w-0 gap-4">
            {/* Integrated 3D Presenter + CONFIRM -> SPEAK Workspace: stacks below xl so 1024px keeps clean proportions */}
            <section className="card overflow-hidden p-4 sm:p-5" aria-label="Presenter communication output">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="h-2 w-2 rounded-full bg-brand-500" aria-hidden="true" />
                  <span className="label-mono">3D Presenter · {presenter.name}</span>
                </div>
                <PresenterSwitcher compact />
              </div>

              <div className="grid items-stretch gap-4 xl:grid-cols-[minmax(240px,0.92fr)_minmax(240px,1.08fr)]">
                <div className="min-w-0 min-h-[290px] sm:min-h-[320px]">
                  <PresenterViewport
                    activeSignId={presenterSignId}
                    activeSignLabel={presenterSignLabel}
                    playing={presenterPlaying}
                    slowMode={presenterSlow}
                    replayNonce={presenterReplayNonce}
                    speaking={speech.speaking}
                    spokenPhrase={speech.lastSpoken}
                    showControls
                    onTogglePlay={() => setPresenterPlaying((p) => !p)}
                    onReplay={() => {
                      setPresenterPlaying(true)
                      setPresenterReplayNonce((n) => n + 1)
                    }}
                    onToggleSlow={() => setPresenterSlow((s) => !s)}
                  />
                </div>

                <div className="min-w-0 flex flex-col justify-between gap-3">
                  <ConfirmationCard
                    pending={pendingConfirm}
                    lastConfirmed={lastConfirmed}
                    presenterName={presenter.name}
                    speech={speech}
                    onConfirmAndSpeak={handleConfirmAndSpeak}
                    onReject={handleRejectPending}
                    onRetry={handleRetryPending}
                    onReplayLast={handleReplayLast}
                  />
                </div>
              </div>
              <p aria-live="polite" className="sr-only">
                {liveAnnouncement}
              </p>
            </section>

            <RecognitionPanel
              prediction={prediction}
              pendingRatio={streakInfo.ratio}
              pendingLabel={streakInfo.label}
              holding={streakInfo.holding}
              confidenceThreshold={thresholds.confidence}
              marginThreshold={thresholds.margin}
              engine={engine}
            />

            {signedEvents.length > 0 && (() => {
              const translation = translateSequenceToFiveLayers(
                signedEvents,
                activeLanguage,
                prediction?.status ?? 'idle',
              )
              return (
                <section
                  aria-label="Continuous sentence translation draft"
                  className="card border-brand-200 bg-brand-50/40 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-brand-700">
                      {activeLanguage.toUpperCase()} Sequence Draft ·{' '}
                      {translation.attribution === 'structured_linguistic_draft'
                        ? 'Draft phrasing (Review before speak)'
                        : 'Direct recognized signs'}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => setSignedEvents((prev) => prev.slice(0, -1))}
                        className="btn-quiet border border-line bg-surface !px-2.5 !py-1 !text-[11px]"
                      >
                        Undo sign
                      </button>
                      <button
                        type="button"
                        onClick={() => setSignedEvents([])}
                        className="btn-quiet border border-line bg-surface !px-2.5 !py-1 !text-[11px]"
                      >
                        Reset sequence
                      </button>
                    </div>
                  </div>
                  <p className="mt-2 text-xs text-ink-muted">
                    Direct signs: <span className="font-mono text-ink">{translation.rawTokenSummary}</span>
                  </p>
                  <p className="mt-1 text-base font-semibold text-ink">{translation.translatedText}</p>
                  <div className="mt-2.5 flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        transcript.setText(translation.translatedText)
                        setLiveAnnouncement(`Applied ${activeLanguage.toUpperCase()} draft sentence.`)
                      }}
                      className="btn-quiet border border-brand-400 bg-surface !px-3 !py-1 !text-xs text-brand-700"
                    >
                      Use draft in composer
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        speech.speak(translation.translatedText, {
                          pitch: presenter.voicePitch,
                          genderHint: presenter.gender,
                        })
                      }}
                      className="btn-accent !px-3 !py-1 !text-xs"
                    >
                      Confirm &amp; Speak sentence
                    </button>
                  </div>
                </section>
              )
            })()}

            <TranscriptPanel
              text={transcript.text}
              onChange={transcript.setText}
              onUndo={transcript.undo}
              onClear={transcript.clear}
              onSpace={transcript.appendSpace}
              lastEvent={transcript.lastEvent}
              speaking={speech.speaking}
              speechSupported={speech.supported}
              onStopSpeech={speech.stop}
              onSpeakText={(spoken) => {
                setLiveAnnouncement(`Speaking transcript: ${spoken}.`)
                return speech.speak(spoken, {
                  pitch: presenter.voicePitch,
                  genderHint: presenter.gender,
                })
              }}
            />

            <EverydayPhrasesBar
              onSelectPhrase={(phraseText) => {
                transcript.setText(transcript.text ? `${transcript.text.trimEnd()} ${phraseText}` : phraseText)
                setLiveAnnouncement(`Inserted everyday phrase: ${phraseText}`)
              }}
            />

            <details className="card group p-4" aria-labelledby="history-heading">
              <summary className="flex cursor-pointer list-none items-center justify-between">
                <h2 id="history-heading" className="label-mono">
                  Session history ({history.length} confirmed)
                </h2>
                <span className="font-mono text-[10px] uppercase tracking-[0.09em] text-brand-700 group-open:hidden">
                  Expand
                </span>
                <span className="hidden font-mono text-[10px] uppercase tracking-[0.09em] text-ink-muted group-open:inline">
                  Collapse
                </span>
              </summary>
              {history.length === 0 ? (
                <p className="mt-2.5 text-[11.5px] text-ink-muted">
                  Confirmed gestures appear here.
                </p>
              ) : (
                <ul className="mt-3 grid gap-1.5">
                  {history.map((entry) => (
                    <li
                      key={entry.id}
                      className="flex items-center justify-between gap-3 rounded-lg border border-line bg-paper px-3 py-1.5"
                    >
                      <span className="flex items-center gap-2.5">
                        <span className="font-mono text-xs font-semibold text-ink">{entry.display}</span>
                        <span className="font-mono text-[9.5px] uppercase tracking-[0.1em] text-ink-muted">
                          {new Date(performance.timeOrigin + entry.at).toLocaleTimeString([], {
                            hour: '2-digit',
                            minute: '2-digit',
                            second: '2-digit',
                          })}
                        </span>
                      </span>
                      <span className="font-mono text-[10.5px] font-medium text-success">
                        {(entry.confidence * 100).toFixed(0)}%
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </details>
            {showAdvanced && (
              <MvpSampleCapturePanel
                latestPrediction={prediction}
                cameraActive={camera.state === 'active'}
                cameraStats={camera.streamStats}
              />
            )}
          </div>
        </div>

        <p className="mt-6 border-t border-line pt-4 text-[11px] leading-relaxed text-ink-muted">
          Syne currently recognises <strong className="font-medium text-ink">closed-vocabulary signs locally on-device</strong>{' '}
          with explicit confirmation — full continuous sign-language translation stays in active development. Live frames stay in memory only.
        </p>
      </main>

      <input
        ref={fileInputRef}
        type="file"
        accept="image/png,image/jpeg,image/webp,image/bmp"
        className="sr-only"
        onChange={(event) => {
          const file = event.target.files?.[0]
          if (file) void runUpload(file)
          event.target.value = ''
        }}
      />
    </div>
  )
}

function MetricIcon({ kind }: { kind: 'frames' | 'latency' | 'model' | 'confidence' | 'status' }) {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="shrink-0 text-brand-600">
      {kind === 'frames' && (
        <rect x="2" y="3" width="12" height="10" rx="2" stroke="currentColor" strokeWidth="1.4" />
      )}
      {kind === 'latency' && (
        <>
          <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.4" />
          <path d="M8 4.8V8l2.2 1.6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </>
      )}
      {kind === 'model' && (
        <path d="M8 2L13 5v6l-5 3-5-3V5l5-3z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
      )}
      {kind === 'confidence' && (
        <path d="M2.5 11.5L6.5 7.5l3 2.5L13.5 4.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      )}
      {kind === 'status' && (
        <circle cx="8" cy="8" r="4.5" stroke="currentColor" strokeWidth="1.5" />
      )}
    </svg>
  )
}

function MetricCard({
  icon,
  label,
  value,
  sub,
  tone,
  mono = false,
  className = '',
}: {
  icon: 'frames' | 'latency' | 'model' | 'confidence' | 'status'
  label: string
  value: string
  sub: string
  tone: 'brand' | 'ok' | 'warn' | 'neutral'
  mono?: boolean
  className?: string
}) {
  const border =
    tone === 'ok'
      ? 'border-success/30 bg-success-soft/45'
      : tone === 'warn'
        ? 'border-warn/30 bg-warn-soft/45'
        : tone === 'brand'
          ? 'border-brand-200 bg-brand-50/55'
          : 'border-line bg-surface'
  return (
    <div className={`min-w-0 rounded-xl border px-3 py-2.5 shadow-sm ${border} ${className}`}>
      <div className="flex items-center justify-between gap-1.5">
        <span className="truncate font-mono text-[9.5px] uppercase tracking-[0.1em] text-ink-muted">{label}</span>
        <MetricIcon kind={icon} />
      </div>
      <p
        className={`mt-1 truncate font-medium text-ink ${
          mono ? 'font-mono text-[0.78rem]' : 'text-[0.98rem] tabular'
        }`}
      >
        {value}
      </p>
      <p className="truncate font-mono text-[9px] uppercase tracking-[0.07em] text-ink-muted">{sub}</p>
    </div>
  )
}
