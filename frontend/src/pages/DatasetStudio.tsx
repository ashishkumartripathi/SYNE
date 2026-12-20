import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import HandGlyphSvg from '../components/HandGlyphSvg'
import Logo from '../components/Logo'
import { ApiError, api } from '../lib/api'
import { getBackendEndpointConfig, isPackagedWrapper } from '../platform'
import type { DatasetSummary, GestureEntry, ModelRegistryManifest } from '../lib/types'

const TARGET_19_SIGNS = [
  { id: 'hello', label: 'HELLO (Dynamic)', twoHands: false },
  { id: 'my_name_is', label: 'MY NAME IS (Phrase)', twoHands: true },
  { id: 'thank_you', label: 'THANK YOU (Dynamic)', twoHands: false },
  { id: 'yes', label: 'YES (ASL Nod)', twoHands: false },
  { id: 'no', label: 'NO (Snap)', twoHands: false },
  { id: 'help', label: 'HELP (2-Hand Lift)', twoHands: true },
  { id: 'please', label: 'PLEASE (Chest)', twoHands: false },
  { id: 'sorry', label: 'SORRY (Chest)', twoHands: false },
  { id: 'stop', label: 'STOP', twoHands: false },
  { id: 'i_love_you', label: 'I LOVE YOU', twoHands: false },
  { id: 'pain', label: 'PAIN (2-Hand)', twoHands: true },
  { id: 'eat', label: 'EAT', twoHands: false },
  { id: 'drink', label: 'DRINK', twoHands: false },
  { id: 'more', label: 'MORE (2-Hand)', twoHands: true },
  { id: 'bathroom', label: 'BATHROOM', twoHands: false },
  { id: 'how', label: 'HOW (2-Hand)', twoHands: true },
  { id: 'what', label: 'WHAT (2-Hand)', twoHands: true },
  { id: 'where', label: 'WHERE', twoHands: false },
  { id: 'when', label: 'WHEN (2-Hand)', twoHands: true },
]

export default function DatasetStudio() {
  const [studioMode, setStudioMode] = useState<'static' | 'temporal'>('static')
  const [consentGranted, setConsentGranted] = useState(false)
  const [consentClauses, setConsentClauses] = useState<Record<string, boolean>>({
    recording_permission: false,
    storage_and_processing: false,
    commercial_model_training: false,
    feature_extraction_and_landmarks: false,
    research_and_evaluation: false,
    withdrawal_procedure: false,
    retention_and_deletion: false,
    demonstration_usage: false,
  })
  const [consentVersion, setConsentVersion] = useState('1.0')
  const [operatorToken, setOperatorToken] = useState('')
  const [datasetId, setDatasetId] = useState('local_custom')
  const [label, setLabel] = useState('open_palm')
  const [customLabelMode, setCustomLabelMode] = useState(false)
  const [customLabelInput, setCustomLabelInput] = useState('')
  const [temporalSignId, setTemporalSignId] = useState('where')
  const [temporalLanguage, setTemporalLanguage] = useState<'ASL' | 'ISL'>('ASL')
  const [temporalSeqType, setTemporalSeqType] = useState<'isolated' | 'continuous_multi_sign' | 'idle_negative'>('isolated')
  const [twoHandsMeta, setTwoHandsMeta] = useState(false)
  const [subjectId, setSubjectId] = useState('user_1')
  const [sessionId, setSessionId] = useState('session_1')
  const [annotatorId, setAnnotatorId] = useState('ann_1')
  const [verifierId, setVerifierId] = useState('ver_1')
  const [versionInput, setVersionInput] = useState('v1_eval')
  const [retentionDaysInput, setRetentionDaysInput] = useState('30')
  const [activeTemporalSession, setActiveTemporalSession] = useState<string | null>(null)
  const [recordingSeq, setRecordingSeq] = useState(false)
  const [seqFramesCollected, setSeqFramesCollected] = useState(0)

  const [gestures, setGestures] = useState<GestureEntry[]>([])
  const [datasets, setDatasets] = useState<DatasetSummary[]>([])
  const [manifest, setManifest] = useState<ModelRegistryManifest | null>(null)
  const [policyDisclosure, setPolicyDisclosure] = useState<Record<string, unknown> | null>(null)
  const [participants, setParticipants] = useState<Record<string, unknown>[]>([])
  const [sessions, setSessions] = useState<Record<string, unknown>[]>([])
  const [temporalSamples, setTemporalSamples] = useState<Record<string, unknown>[]>([])
  const [versions, setVersions] = useState<Record<string, unknown>[]>([])
  const [versionValidation, setVersionValidation] = useState<Record<string, unknown> | null>(null)
  const [evalReadiness, setEvalReadiness] = useState<Record<string, unknown> | null>(null)
  const [captureEnabled, setCaptureEnabled] = useState(true)
  const [cameraActive, setCameraActive] = useState(false)
  const [feedback, setFeedback] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null)
  const [trainingReport, setTrainingReport] = useState<Record<string, unknown> | null>(null)
  const [temporalReport, setTemporalReport] = useState<Record<string, unknown> | null>(null)
  const [isTraining, setIsTraining] = useState(false)

  const videoRef = useRef<HTMLVideoElement | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const seqRecordAbortRef = useRef(false)

  const refreshAll = useCallback(async () => {
    try {
      const [reg, vocab] = await Promise.all([
        api.models(),
        api.vocabulary({ engine: 'landmark_core' }),
      ])
      setManifest(reg)
      setGestures(vocab.gestures)
    } catch {
      setFeedback({ kind: 'err', text: 'Failed to load model registry and vocabulary.' })
    }

    try {
      const tokenOpt = { operatorToken: operatorToken || undefined }
      const ds = await api.listDatasets(tokenOpt)
      setDatasets(Array.isArray(ds?.datasets) ? ds.datasets : [])
      setCaptureEnabled(true)
      const [polRes, partRes, sessRes, sampRes, verRes, evalRes] = await Promise.allSettled([
        api.getConsentPolicy(tokenOpt),
        api.listParticipants(datasetId, tokenOpt),
        api.listSessions(datasetId, tokenOpt),
        api.listTemporalSamples(datasetId, tokenOpt),
        api.listTemporalVersions(datasetId, tokenOpt),
        api.getEvaluationReadiness(datasetId, tokenOpt),
      ])
      if (polRes.status === 'fulfilled' && polRes.value && typeof polRes.value === 'object') {
        setPolicyDisclosure(polRes.value)
      }
      if (partRes.status === 'fulfilled') {
        setParticipants(Array.isArray(partRes.value?.participants) ? partRes.value.participants : [])
      }
      if (sessRes.status === 'fulfilled') {
        setSessions(Array.isArray(sessRes.value?.sessions) ? sessRes.value.sessions : [])
      }
      if (sampRes.status === 'fulfilled') {
        setTemporalSamples(Array.isArray(sampRes.value?.samples) ? sampRes.value.samples : [])
      }
      if (verRes.status === 'fulfilled') {
        setVersions(Array.isArray(verRes.value?.versions) ? verRes.value.versions : [])
      }
      if (evalRes.status === 'fulfilled' && evalRes.value && typeof evalRes.value === 'object') {
        setEvalReadiness(evalRes.value)
      }
    } catch (err) {
      if (err instanceof ApiError && err.code === 'dataset_capture_disabled') {
        setCaptureEnabled(false)
      } else if (err instanceof ApiError && err.code === 'operator_auth_required') {
        setFeedback({ kind: 'err', text: err.message })
      }
    }
  }, [datasetId, operatorToken])

  useEffect(() => {
    void refreshAll()
    return () => {
      streamRef.current?.getTracks().forEach((t) => t.stop())
    }
  }, [refreshAll])

  const toggleCamera = async () => {
    if (cameraActive) {
      streamRef.current?.getTracks().forEach((t) => t.stop())
      streamRef.current = null
      setCameraActive(false)
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
      })
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play()
      }
      setCameraActive(true)
    } catch {
      setFeedback({ kind: 'err', text: 'Could not open webcam for sample capture.' })
    }
  }

  const effectiveStaticLabel = (customLabelMode ? customLabelInput : label).trim().replace(/[^a-zA-Z0-9_-]+/g, '_')

  const submitBase64Sample = async (b64: string) => {
    setFeedback(null)
    if (!effectiveStaticLabel) {
      setFeedback({ kind: 'err', text: 'Enter a valid gesture label (letters, digits, underscores, or hyphens).' })
      return
    }
    try {
      const res = await api.saveDatasetSample(
        {
          dataset_id: datasetId,
          label: effectiveStaticLabel,
          subject_id: subjectId,
          session_id: sessionId,
          consent_granted: consentGranted,
          image_base64: b64,
        },
        { operatorToken: operatorToken || undefined },
      )
      setFeedback({
        kind: 'ok',
        text: `Saved ${res.saved.sample_id} (${res.saved.handedness} hand) to '${datasetId}'.`,
      })
      await refreshAll()
    } catch (err) {
      setFeedback({
        kind: 'err',
        text: err instanceof ApiError ? err.message : 'Sample capture failed.',
      })
    }
  }

  const handleCaptureFrame = async () => {
    const video = videoRef.current
    if (!video || video.readyState < 2) return
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.drawImage(video, 0, 0)
    await submitBase64Sample(canvas.toDataURL('image/png'))
  }

  const handleUploadSample = (file: File) => {
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        void submitBase64Sample(reader.result)
      }
    }
    reader.readAsDataURL(file)
  }

  const handleTrain = async () => {
    setIsTraining(true)
    setFeedback(null)
    try {
      const res = await api.trainDataset(
        datasetId,
        { min_test_f1: 0.7, auto_promote: false },
        { operatorToken: operatorToken || undefined },
      )
      setTrainingReport(res.metrics)
      setFeedback({
        kind: res.validated ? 'ok' : 'err',
        text: res.validated
          ? 'Training complete. Validation gate passed — review metrics before promoting.'
          : 'Training complete, but model failed the F1 gate and cannot be promoted.',
      })
      await refreshAll()
    } catch (err) {
      setFeedback({
        kind: 'err',
        text: err instanceof ApiError ? err.message : 'Training failed.',
      })
    } finally {
      setIsTraining(false)
    }
  }

  const allCoreClausesChecked =
    consentClauses.recording_permission &&
    consentClauses.storage_and_processing &&
    consentClauses.commercial_model_training &&
    consentClauses.feature_extraction_and_landmarks &&
    consentClauses.research_and_evaluation &&
    consentClauses.withdrawal_procedure &&
    consentClauses.retention_and_deletion

  const handleEnrollAndCreateTemporalSession = async () => {
    setFeedback(null)
    if (!consentGranted || !allCoreClausesChecked) {
      setFeedback({
        kind: 'err',
        text: 'Please review and explicitly check all mandatory consent items before authorizing a session.',
      })
      return
    }
    try {
      const tokenOpt = { operatorToken: operatorToken || undefined }
      await api.enrollParticipant({ participant_id: subjectId }, tokenOpt).catch(() => undefined)
      await api.grantConsent(
        {
          subject_id: subjectId,
          purpose: 'temporal_training',
          consent_version: consentVersion || '1.0',
          dataset_id: datasetId,
          consent_granted: true,
          allow_reconsent: true,
          consent_clauses: consentClauses,
          require_all_clauses: true,
        },
        tokenOpt,
      )
      const sessRes = await api.createRecordingSession(
        {
          dataset_id: datasetId,
          participant_id: subjectId,
          vocabulary_id: temporalSeqType === 'idle_negative' ? 'negative_idle' : 'signary_19_ref',
          sign_language: temporalLanguage,
          consent_purpose: 'temporal_training',
          recording_metadata: { two_hands_target: twoHandsMeta, sequence_type: temporalSeqType },
        },
        tokenOpt,
      )
      setActiveTemporalSession(sessRes.session.session_id)
      setFeedback({
        kind: 'ok',
        text: `Temporal session ${sessRes.session.session_id} authorized for ${subjectId}.`,
      })
    } catch (err) {
      setFeedback({
        kind: 'err',
        text: err instanceof ApiError ? err.message : 'Could not authorize temporal session.',
      })
    }
  }

  const handleRecordSequence = async () => {
    if (recordingSeq) {
      seqRecordAbortRef.current = true
      setRecordingSeq(false)
      return
    }
    const video = videoRef.current
    if (!video || video.readyState < 2) {
      setFeedback({ kind: 'err', text: 'Start the camera before recording a sequence.' })
      return
    }
    if (!activeTemporalSession) {
      setFeedback({ kind: 'err', text: 'Authorize a temporal participant session first.' })
      return
    }

    setRecordingSeq(true)
    setSeqFramesCollected(0)
    setFeedback(null)
    seqRecordAbortRef.current = false
    const capturedFrames: {
      timestamp_ms: number
      frame_width: number
      frame_height: number
      hands: unknown[]
      pose?: Record<string, unknown> | null
      non_manual?: Record<string, unknown> | null
    }[] = []
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth || 640
    canvas.height = video.videoHeight || 480
    const ctx = canvas.getContext('2d')

    try {
      const targetFrames = 16
      let lastTs = 0
      for (let i = 0; i < targetFrames; i += 1) {
        if (seqRecordAbortRef.current || !ctx) break
        const ts = Math.max(lastTs + 1, Math.round(performance.now()))
        lastTs = ts
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
        const b64 = canvas.toDataURL('image/jpeg', 0.72)
        // Extract up to 2 hands + upper-body pose anchors + facial NMS via operator endpoint
        const extracted = await api.detectTemporalFrame(b64, {
          operatorToken: operatorToken || undefined,
          timestampMs: ts,
          sessionId: activeTemporalSession,
          includeHolistic: true,
        })
        const normalizedHands = Array.isArray(extracted.hands)
          ? extracted.hands.slice(0, 2).map((hand) => ({
              handedness: hand.handedness,
              score: hand.score,
              landmarks: hand.landmarks.map((pt) => [pt[0], pt[1], pt[2]]),
            }))
          : []
        capturedFrames.push({
          timestamp_ms: ts,
          frame_width: extracted.frame_width || canvas.width,
          frame_height: extracted.frame_height || canvas.height,
          hands: normalizedHands,
          ...(extracted.pose ? { pose: extracted.pose } : {}),
          ...(extracted.non_manual ? { non_manual: extracted.non_manual } : {}),
        })
        setSeqFramesCollected(capturedFrames.length)
        await new Promise((r) => window.setTimeout(r, 90))
      }

      if (capturedFrames.length >= 8) {
        const effectiveVocab = temporalSeqType === 'idle_negative' ? 'negative_idle' : 'signary_19_ref'
        const effectiveSign = temporalSeqType === 'idle_negative' ? 'stationary_idle' : temporalSignId
        await api.addTemporalSample(
          {
            dataset_id: datasetId,
            session_id: activeTemporalSession,
            participant_id: subjectId,
            sign_id: effectiveSign,
            vocabulary_id: effectiveVocab,
            sign_language: temporalLanguage,
            consent_purpose: 'temporal_training',
            two_hands_required: twoHandsMeta,
            sequence_type: temporalSeqType,
            frames: capturedFrames,
          },
          { operatorToken: operatorToken || undefined },
        )
        const poseCnt = capturedFrames.filter((f) => Boolean(f.pose)).length
        const nmsCnt = capturedFrames.filter((f) => Boolean(f.non_manual)).length
        setFeedback({
          kind: 'ok',
          text: `Saved ${capturedFrames.length}-frame ${temporalLanguage} sequence for '${effectiveSign}' (pose: ${poseCnt}/${capturedFrames.length}, face NMS: ${nmsCnt}/${capturedFrames.length}). Technical capture does not claim linguistic correctness until reviewed.`,
        })
        await refreshAll()
      } else {
        setFeedback({ kind: 'err', text: 'Sequence stopped early (fewer than 8 frames).' })
      }
    } catch (err) {
      setFeedback({
        kind: 'err',
        text: err instanceof ApiError ? err.message : 'Temporal sequence capture failed.',
      })
    } finally {
      setRecordingSeq(false)
    }
  }

  const handleTrainTemporal = async () => {
    setIsTraining(true)
    setFeedback(null)
    try {
      const res = await api.trainTemporalDataset(
        datasetId,
        { min_test_macro_f1: 0.75, min_class_f1: 0.7, auto_promote: false },
        { operatorToken: operatorToken || undefined },
      )
      setTemporalReport(res.metrics)
      setFeedback({
        kind: res.validated ? 'ok' : 'err',
        text: res.validated
          ? 'Temporal evaluation passed per-class and held-out gates — inspect confusion matrix below.'
          : 'Temporal model failed per-class F1 or OOD gate and cannot be promoted.',
      })
      await refreshAll()
    } catch (err) {
      setFeedback({
        kind: 'err',
        text: err instanceof ApiError ? err.message : 'Temporal training failed.',
      })
    } finally {
      setIsTraining(false)
    }
  }

  const handleWithdrawParticipant = async (targetSubject: string) => {
    setFeedback(null)
    try {
      const res = await api.withdrawConsent(
        {
          subject_id: targetSubject,
          dataset_id: datasetId,
          reason: 'operator_or_participant_withdrawal',
          delete_existing_data: true,
          delete_participant_profile: false,
        },
        { operatorToken: operatorToken || undefined },
      )
      setActiveTemporalSession(null)
      setFeedback({
        kind: 'ok',
        text: `Consent withdrawn and samples removed for '${targetSubject}' (withdrawal ${(res.withdrawal as Record<string, unknown>)?.consent_id ?? 'recorded'}).`,
      })
      await refreshAll()
    } catch (err) {
      setFeedback({
        kind: 'err',
        text: err instanceof ApiError ? err.message : 'Consent withdrawal failed.',
      })
    }
  }

  const handleRetentionPurge = async (dryRun: boolean) => {
    setFeedback(null)
    const days = Math.max(1, Number.parseInt(retentionDaysInput, 10) || 30)
    try {
      const res = await api.purgeRetention(
        { retention_days: days, dataset_id: datasetId, dry_run: dryRun },
        { operatorToken: operatorToken || undefined },
      )
      const tRes = (res.temporal as Record<string, unknown>) || {}
      setFeedback({
        kind: 'ok',
        text: dryRun
          ? `Retention dry-run (${days}d): ${String(res.expired_samples ?? 0)} static / ${String(tRes.expired_samples ?? 0)} temporal samples expired.`
          : `Retention purge (${days}d): deleted ${String(res.deleted_samples ?? 0)} static / ${String(tRes.deleted_samples ?? 0)} temporal samples.`,
      })
      if (!dryRun) await refreshAll()
    } catch (err) {
      setFeedback({
        kind: 'err',
        text: err instanceof ApiError ? err.message : 'Retention check failed.',
      })
    }
  }

  const handleAdvanceAnnotation = async (sampleId: string, nextStatus: string) => {
    setFeedback(null)
    try {
      await api.annotateTemporalSample(
        datasetId,
        sampleId,
        {
          target_status: nextStatus,
          source: 'human',
          annotator_id: nextStatus === 'annotated' ? annotatorId : undefined,
          verifier_id:
            nextStatus === 'independently_verified' || nextStatus === 'accepted' ? verifierId : undefined,
          dominant_hand: nextStatus === 'annotated' ? 'right' : undefined,
          rejection_reason: nextStatus === 'rejected' ? 'contributor_review_rejected' : undefined,
        },
        { operatorToken: operatorToken || undefined },
      )
      setFeedback({ kind: 'ok', text: `Updated sample '${sampleId}' annotation to '${nextStatus}'.` })
      await refreshAll()
    } catch (err) {
      setFeedback({
        kind: 'err',
        text: err instanceof ApiError ? err.message : 'Annotation transition rejected.',
      })
    }
  }

  const handleCreateVersion = async () => {
    setFeedback(null)
    try {
      const res = await api.createTemporalVersion(
        datasetId,
        {
          version_id: versionInput.trim() || 'v1_eval',
          include_split: true,
          require_accepted_annotation: true,
        },
        { operatorToken: operatorToken || undefined },
      )
      setFeedback({
        kind: 'ok',
        text: `Minted immutable dataset version '${String(res.version.version_id)}' (${String(res.version.sample_count)} samples, ${String(res.version.participant_count)} participants).`,
      })
      await refreshAll()
    } catch (err) {
      setFeedback({
        kind: 'err',
        text: err instanceof ApiError ? err.message : 'Could not create dataset version.',
      })
    }
  }

  const handleValidateVersion = async (verId: string) => {
    setFeedback(null)
    try {
      const res = await api.validateTemporalVersion(datasetId, verId, {
        operatorToken: operatorToken || undefined,
      })
      setVersionValidation(res)
    } catch (err) {
      setFeedback({
        kind: 'err',
        text: err instanceof ApiError ? err.message : 'Version integrity check failed.',
      })
    }
  }

  const currentDataset = datasets.find((d) => d.dataset_id === datasetId)

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="sticky top-0 z-40 border-b border-line bg-surface/95 backdrop-blur-md">
        <div className="container-page flex h-14 items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Link to="/" aria-label="Syne home">
              <Logo size={26} />
            </Link>
            <span className="hidden h-4 w-px bg-line sm:block" aria-hidden="true" />
            <span className="hidden font-mono text-[10px] uppercase tracking-[0.14em] text-brand-700 sm:block">
              Dataset & Model Registry
            </span>
          </div>
          <nav className="flex flex-wrap items-center gap-1.5" aria-label="Studio navigation">
            <Link to="/app" className="btn-quiet !px-2.5 !py-1.5 !text-[11.5px]">
              Recogniser
            </Link>
            <a href="/#vocabulary" className="btn-quiet hidden !px-2.5 !py-1.5 !text-[11.5px] sm:inline-flex">
              Vocabulary
            </a>
            <a href="/#accessibility-privacy" className="btn-quiet hidden !px-2.5 !py-1.5 !text-[11.5px] md:inline-flex">
              Privacy
            </a>
            <a
              href={
                isPackagedWrapper() && getBackendEndpointConfig().url
                  ? `${getBackendEndpointConfig().url}/docs/AI_MODEL_CARD.md`
                  : '/docs/AI_MODEL_CARD.md'
              }
              target={isPackagedWrapper() ? '_blank' : undefined}
              rel={isPackagedWrapper() ? 'noreferrer' : undefined}
              className="btn-quiet hidden !px-2.5 !py-1.5 !text-[11.5px] lg:inline-flex"
            >
              Docs
            </a>
            <Link to="/" className="btn-quiet !px-2.5 !py-1.5 !text-[11.5px]">
              Home
            </Link>
          </nav>
        </div>
      </header>

      <main id="main" className="container-page space-y-6 py-8">
        <section className="card p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <span className="eyebrow">Operator-Gated Local Curation</span>
              <h1 className="mt-2 font-display text-3xl text-ink">Dataset Collection & Registry</h1>
            </div>
            <div className="flex rounded-full border border-line bg-paper p-0.5" role="tablist" aria-label="Dataset capture mode">
              {[
                { id: 'static', label: 'Static Frames (12)' },
                { id: 'temporal', label: 'Motion Sequences (19)' },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={studioMode === t.id}
                  onClick={() => setStudioMode(t.id as 'static' | 'temporal')}
                  className={`rounded-full px-3.5 py-1 text-[11px] font-medium transition-colors ${
                    studioMode === t.id ? 'bg-brand-500 text-surface' : 'text-ink-muted hover:text-ink'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </div>
          <p className="mt-2 max-w-[68ch] text-sm text-ink-muted">
            Participant-disjoint dataset curation with explicit consent gating, quality checks, and F1 promotion controls.
          </p>

          {!captureEnabled && (
            <div className="mt-4 rounded-xl border border-warn/30 bg-warn-soft px-4 py-3 text-xs text-warn">
              <strong>Dataset capture disabled on server:</strong> Restart the backend with{' '}
              <code>SIGNARY_ENABLE_DATA_CAPTURE=true</code> (and optionally{' '}
              <code>SIGNARY_OPERATOR_TOKEN</code> for non-local operators) to collect samples or train.
              Read-only model registry inspection remains available below.
            </div>
          )}

          {/* Visual Consent -> Capture -> Group-Split -> Promotion Gate pipeline */}
          <div className="mt-5 grid gap-2.5 sm:grid-cols-4">
            {[
              {
                step: '01',
                title: 'Consent gate',
                detail: consentGranted ? 'Explicit local consent active' : 'Checkbox consent required',
                ok: consentGranted,
              },
              {
                step: '02',
                title: 'Subject capture',
                detail: currentDataset ? `${currentDataset.total_samples} stored samples` : 'Local image collection',
                ok: Boolean(currentDataset && currentDataset.total_samples > 0),
              },
              {
                step: '03',
                title: 'Group-split eval',
                detail: 'Participant-disjoint validation',
                ok: Boolean(trainingReport),
              },
              {
                step: '04',
                title: 'Promotion gate',
                detail: 'Blocks failed/OOD models',
                ok: true,
              },
            ].map((item) => (
              <div
                key={item.step}
                className={`rounded-xl border px-3 py-2.5 text-xs ${
                  item.ok
                    ? 'border-brand-200 bg-brand-50/50'
                    : 'border-line bg-paper'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[9.5px] uppercase tracking-[0.12em] text-signal">
                    {item.step}
                  </span>
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${item.ok ? 'bg-success' : 'bg-line-strong'}`}
                    aria-hidden="true"
                  />
                </div>
                <div className="mt-1 font-medium text-ink">{item.title}</div>
                <div className="text-[11px] text-ink-muted">{item.detail}</div>
              </div>
            ))}
          </div>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-line bg-paper p-3.5 text-xs text-ink-soft">
              <input
                type="checkbox"
                checked={consentGranted}
                onChange={(e) => setConsentGranted(e.target.checked)}
                className="mt-0.5 rounded border-line-strong text-brand-600 focus:ring-brand-500"
              />
              <span>
                <strong className="text-ink">Explicit local research consent (v{consentVersion}):</strong> I consent
                to storing pseudonymous landmark data locally under <code>backend/data/</code> for dataset evaluation
                and research. Ordinary webcam permission alone never authorizes dataset collection.
              </span>
            </label>

            <div className="grid gap-2 rounded-xl border border-line bg-paper p-3.5 sm:grid-cols-2">
              <div>
                <label className="block font-mono text-[10px] uppercase tracking-[0.12em] text-ink-muted">
                  Operator Bearer Token
                </label>
                <input
                  type="password"
                  value={operatorToken}
                  onChange={(e) => setOperatorToken(e.target.value)}
                  placeholder="SIGNARY_OPERATOR_TOKEN"
                  className="mt-1.5 w-full rounded-lg border border-line bg-surface px-3 py-1.5 font-mono text-xs text-ink focus:border-brand-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block font-mono text-[10px] uppercase tracking-[0.12em] text-ink-muted">
                  Consent Version
                </label>
                <input
                  value={consentVersion}
                  onChange={(e) => setConsentVersion(e.target.value)}
                  placeholder="1.0"
                  className="mt-1.5 w-full rounded-lg border border-line bg-surface px-3 py-1.5 font-mono text-xs text-ink focus:border-brand-500 focus:outline-none"
                />
              </div>
            </div>
          </div>

          {policyDisclosure && (
            <div className="mt-4 rounded-xl border border-brand-200 bg-brand-50/45 p-3.5 text-xs text-ink-soft">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="label-mono text-brand-700">Consent, Privacy &amp; Retention Disclosure</span>
                <span className="font-mono text-[10px] text-ink-muted">
                  Retention: {String(policyDisclosure.retentionPolicyDays ?? 30)} days · Camera != Dataset Consent
                </span>
              </div>
              <p className="mt-1.5">{String(policyDisclosure.whyRecordingsAreUsed ?? '')}</p>
            </div>
          )}
        </section>

        {feedback && (
          <div
            role="status"
            className={`rounded-xl border px-4 py-3 text-xs ${
              feedback.kind === 'ok'
                ? 'border-success/25 bg-success-soft text-success'
                : 'border-danger/30 bg-danger-soft text-danger'
            }`}
          >
            {feedback.text}
          </div>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          <section className="card space-y-4 p-6">
            <h2 className="font-display text-xl text-ink">1. Controlled Sample Capture</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="label-mono">Dataset ID</label>
                <input
                  value={datasetId}
                  onChange={(e) => setDatasetId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 font-mono text-xs text-ink focus:border-brand-500 focus:bg-surface focus:outline-none"
                />
              </div>
              <div>
                <label className="label-mono">
                  {studioMode === 'temporal' ? 'Target 19-Sign Expression' : 'Gesture Label'}
                </label>
                {studioMode === 'temporal' ? (
                  <div className="space-y-2">
                    <select
                      value={temporalSignId}
                      onChange={(e) => {
                        const nextId = e.target.value
                        setTemporalSignId(nextId)
                        const found = TARGET_19_SIGNS.find((s) => s.id === nextId)
                        if (found) setTwoHandsMeta(found.twoHands)
                      }}
                      className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-xs text-ink focus:border-brand-500 focus:bg-surface focus:outline-none"
                    >
                      {TARGET_19_SIGNS.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.label}
                        </option>
                      ))}
                    </select>
                    <div className="grid grid-cols-2 gap-2">
                      <select
                        aria-label="Sign Language Namespace"
                        value={temporalLanguage}
                        onChange={(e) => setTemporalLanguage(e.target.value as 'ASL' | 'ISL')}
                        className="w-full rounded-lg border border-line bg-paper px-2.5 py-1.5 font-mono text-[11px] text-ink"
                      >
                        <option value="ASL">ASL (Separate Cohort)</option>
                        <option value="ISL">ISL (Separate Cohort)</option>
                      </select>
                      <select
                        aria-label="Sequence Capture Type"
                        value={temporalSeqType}
                        onChange={(e) =>
                          setTemporalSeqType(e.target.value as 'isolated' | 'continuous_multi_sign' | 'idle_negative')
                        }
                        className="w-full rounded-lg border border-line bg-paper px-2.5 py-1.5 font-mono text-[11px] text-ink"
                      >
                        <option value="isolated">Isolated Sign</option>
                        <option value="continuous_multi_sign">Continuous Multi-Sign</option>
                        <option value="idle_negative">Idle / Negative Control</option>
                      </select>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-1.5">
                    <select
                      value={customLabelMode ? '__custom__' : label}
                      onChange={(e) => {
                        if (e.target.value === '__custom__') {
                          setCustomLabelMode(true)
                        } else {
                          setCustomLabelMode(false)
                          setLabel(e.target.value)
                        }
                      }}
                      className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-xs text-ink focus:border-brand-500 focus:bg-surface focus:outline-none"
                    >
                      {gestures.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.label} ({g.id})
                        </option>
                      ))}
                      <option value="__custom__">Custom label (new gesture)…</option>
                    </select>
                    {customLabelMode && (
                      <input
                        value={customLabelInput}
                        onChange={(e) => setCustomLabelInput(e.target.value)}
                        placeholder="e.g. wave_hi"
                        aria-label="Custom gesture label"
                        className="w-full rounded-lg border border-brand-200 bg-paper px-3 py-1.5 font-mono text-xs text-ink focus:border-brand-500 focus:bg-surface focus:outline-none"
                      />
                    )}
                  </div>
                )}
              </div>
              <div>
                <label className="label-mono">Subject ID</label>
                <input
                  value={subjectId}
                  onChange={(e) => setSubjectId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 font-mono text-xs text-ink focus:border-brand-500 focus:bg-surface focus:outline-none"
                />
              </div>
              <div>
                <label className="label-mono">Session ID</label>
                <input
                  value={sessionId}
                  onChange={(e) => setSessionId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 font-mono text-xs text-ink focus:border-brand-500 focus:bg-surface focus:outline-none"
                />
              </div>
            </div>

            <div
              className={`aspect-[4/3] w-full overflow-hidden rounded-xl border border-line ${
                cameraActive
                  ? 'bg-[#0F1E33]'
                  : 'bg-gradient-to-b from-[#F9FBFE] via-[#F3F7FC] to-[#EAF1F9]'
              }`}
            >
              <video
                ref={videoRef}
                muted
                playsInline
                className={`h-full w-full object-cover ${cameraActive ? 'block' : 'hidden'}`}
              />
              {!cameraActive && (
                <div className="flex h-full flex-col items-center justify-center gap-2.5 px-4 text-center">
                  <HandGlyphSvg gestureId={label || 'open_palm'} className="h-16 w-16" />
                  <p className="max-w-[34ch] text-xs text-ink-muted">
                    Camera off — start camera or upload a sample image below
                  </p>
                </div>
              )}
            </div>

            {studioMode === 'temporal' ? (
              <div className="space-y-3">
                <p className="rounded-lg border border-line bg-paper px-3 py-2 text-[11.5px] text-ink-muted">
                  <strong>Contributor guide:</strong> Keep shoulders, upper body, and both hands visible. Choose ASL or
                  ISL independently, pick <em>Isolated Sign</em>, <em>Continuous Multi-Sign</em>, or{' '}
                  <em>Idle / Negative Control</em>, and use a non-identifying code as Participant ID. You can retake or
                  withdraw &amp; delete your recordings at any time.
                </p>
                <div className="rounded-xl border border-line bg-paper p-3 text-[11.5px] space-y-1.5">
                  <p className="font-semibold text-ink">
                    Explicit Contributor Consent Checklist (none preselected)
                  </p>
                  <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
                    {[
                      ['recording_permission', 'Recording permission (hands, posture, face cues)'],
                      ['storage_and_processing', 'Local SYNE dataset storage & processing'],
                      ['commercial_model_training', 'Commercial SYNE model-training permission'],
                      ['feature_extraction_and_landmarks', '48D landmark feature extraction & retention'],
                      ['research_and_evaluation', 'Unseen-signer evaluation & research use'],
                      ['withdrawal_procedure', 'Withdrawal & training invalidation rights'],
                      ['retention_and_deletion', 'Retention schedule & deletion policy'],
                      ['demonstration_usage', 'Optional: allow clips in SYNE demos'],
                    ].map(([key, labelText]) => (
                      <label key={key} className="flex items-start gap-2 text-ink-soft cursor-pointer">
                        <input
                          type="checkbox"
                          checked={Boolean(consentClauses[key])}
                          onChange={(e) =>
                            setConsentClauses((prev) => ({ ...prev, [key]: e.target.checked }))
                          }
                          className="mt-0.5"
                        />
                        <span>{labelText}</span>
                      </label>
                    ))}
                  </div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-paper p-3 text-xs">
                  <label className="flex items-center gap-2 text-ink-soft">
                    <input
                      type="checkbox"
                      checked={twoHandsMeta}
                      onChange={(e) => setTwoHandsMeta(e.target.checked)}
                    />
                    Requires two hands ({twoHandsMeta ? '2-Hand metadata' : '1-Hand metadata'})
                  </label>
                  <button
                    type="button"
                    disabled={!consentGranted || !allCoreClausesChecked || !captureEnabled}
                    onClick={handleEnrollAndCreateTemporalSession}
                    className="btn-quiet border border-brand-200 bg-brand-50 text-brand-700 !px-3 !py-1 !text-[11px] disabled:opacity-40"
                  >
                    {activeTemporalSession ? `Session Ready (${activeTemporalSession})` : '1. Authorize Session'}
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" onClick={toggleCamera} className="btn-quiet border border-line bg-paper">
                    {cameraActive ? 'Stop camera' : 'Start camera'}
                  </button>
                  <button
                    type="button"
                    disabled={!cameraActive || !consentGranted || !captureEnabled || !activeTemporalSession}
                    onClick={handleRecordSequence}
                    className="btn-accent !px-4 !py-2 !text-xs disabled:opacity-40"
                  >
                    {recordingSeq ? `Stop Recording (${seqFramesCollected}/16)` : '2. Start & Record Sequence (16f)'}
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={toggleCamera} className="btn-quiet border border-line bg-paper">
                  {cameraActive ? 'Stop camera' : 'Start camera'}
                </button>
                <button
                  type="button"
                  disabled={!cameraActive || !consentGranted || !captureEnabled}
                  onClick={handleCaptureFrame}
                  className="btn-primary disabled:opacity-40"
                >
                  Capture sample
                </button>
                <label
                  className={`btn-quiet border border-line bg-paper ${
                    consentGranted && captureEnabled ? 'cursor-pointer' : 'cursor-not-allowed opacity-40'
                  }`}
                >
                  Upload sample
                  <input
                    type="file"
                    disabled={!consentGranted || !captureEnabled}
                    accept="image/png,image/jpeg,image/webp,image/bmp"
                    className="sr-only"
                    onChange={(e) => {
                      const f = e.target.files?.[0]
                      if (f) handleUploadSample(f)
                      e.currentTarget.value = ''
                    }}
                  />
                </label>
              </div>
            )}
          </section>

          <section className="space-y-6">
            <div className="card p-6">
              <div className="flex items-center justify-between gap-2">
                <h2 className="font-display text-xl text-ink">
                  2. {studioMode === 'temporal' ? 'Participant-Disjoint Temporal Evaluation' : 'Group-Split Training'}
                </h2>
                {studioMode === 'temporal' ? (
                  <button
                    type="button"
                    disabled={isTraining || !captureEnabled}
                    onClick={handleTrainTemporal}
                    className="btn-primary !px-4 !py-2 !text-xs disabled:opacity-40"
                  >
                    {isTraining ? 'Evaluating…' : 'Train & Eval Temporal'}
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={
                      isTraining ||
                      !captureEnabled ||
                      !currentDataset ||
                      currentDataset.total_samples < 6
                    }
                    onClick={handleTrain}
                    className="btn-primary !px-4 !py-2 !text-xs disabled:opacity-40"
                  >
                    {isTraining ? 'Training…' : 'Train & evaluate'}
                  </button>
                )}
              </div>
              {studioMode === 'temporal' ? (
                temporalReport ? (
                  <div className="mt-3 space-y-2 rounded-xl border border-line bg-paper p-3 font-mono text-[11px] text-ink">
                    <div>
                      Accuracy: {String(temporalReport.accuracy ?? 'n/a')} · Macro F1:{' '}
                      {String(temporalReport.macro_f1 ?? 'n/a')} · OOD FAR:{' '}
                      {String(temporalReport.ood_false_acceptance_rate ?? 'n/a')}
                    </div>
                    <div>Split strategy: {String(temporalReport.split_strategy ?? 'participant_level_disjoint_split')}</div>
                    {temporalReport.per_class && typeof temporalReport.per_class === 'object' ? (
                      <div className="grid gap-1 pt-1">
                        {Object.entries(temporalReport.per_class as Record<string, { f1: number; precision: number; recall: number; meets_gate: boolean }>).map(([cls, m]) => (
                          <div key={cls} className="flex justify-between">
                            <span>{cls}</span>
                            <span className={m.meets_gate ? 'text-success' : 'text-danger'}>
                              P {(m.precision * 100).toFixed(0)}% · R {(m.recall * 100).toFixed(0)}% · F1 {(m.f1 * 100).toFixed(0)}% {m.meets_gate ? 'PASS' : 'BLOCK'}
                            </span>
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ) : (
                  <p className="mt-3 text-xs text-ink-muted">
                    Requires accepted consented sequences from at least 3+ independent participants across train/val/test splits.
                  </p>
                )
              ) : (
                <>
                  {currentDataset && currentDataset.total_samples > 0 ? (
                    <div className="mt-3 space-y-2 text-xs">
                      <div className="font-mono text-ink-muted">
                        Samples: {currentDataset.total_samples} · Subjects: {currentDataset.subject_count}
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {Object.entries(currentDataset.class_counts).map(([cls, count]) => (
                          <span key={cls} className="rounded border border-line bg-paper px-2 py-0.5 font-mono text-ink-soft">
                            {cls}: {count}
                          </span>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <p className="mt-3 text-xs text-ink-muted">
                      No local samples recorded for <code>{datasetId}</code>.
                    </p>
                  )}
                  {trainingReport && (
                    <div className="mt-3 rounded-xl border border-line bg-paper p-3 font-mono text-[11px] text-ink">
                      <div>Accuracy: {String(trainingReport.accuracy ?? 'n/a')}</div>
                      <div>Macro F1: {String(trainingReport.macro_f1 ?? 'n/a')}</div>
                      <div>OOD FAR: {String(trainingReport.ood_false_acceptance_rate ?? 'n/a')}</div>
                    </div>
                  )}
                </>
              )}
            </div>

            <div className="card p-6">
              <div className="flex items-center justify-between gap-2">
                <h2 className="font-display text-xl text-ink">3. Model Registry</h2>
                <button
                  type="button"
                  disabled={!captureEnabled}
                  onClick={async () => {
                    try {
                      await api.rollbackModel('landmark_ml', {
                        operatorToken: operatorToken || undefined,
                      })
                      setFeedback({ kind: 'ok', text: 'Rolled back landmark_ml.' })
                      await refreshAll()
                    } catch (err) {
                      setFeedback({
                        kind: 'err',
                        text: err instanceof ApiError ? err.message : 'Rollback unavailable.',
                      })
                    }
                  }}
                  className="btn-quiet border border-line bg-paper !text-xs disabled:opacity-40"
                >
                  Rollback ML
                </button>
              </div>

              <div className="mt-4 space-y-2.5">
                {manifest?.models.map((m) => (
                  <div
                    key={m.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-paper p-3 text-xs"
                  >
                    <div>
                      <div className="font-mono font-semibold text-ink">{m.id}</div>
                      <div className="mt-0.5 text-[11px] text-ink-muted">
                        {m.engineType} ·{' '}
                        <span className={m.usable ? 'text-success font-medium' : 'text-danger font-medium'}>
                          {m.usable ? 'Usable' : 'Unusable / Blocked'}
                        </span>{' '}
                        · {m.status}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {m.status !== 'active' && m.usable && m.validated && captureEnabled && (
                        <button
                          type="button"
                          onClick={async () => {
                            await api.promoteModel(m.id, {
                              operatorToken: operatorToken || undefined,
                            })
                            await refreshAll()
                          }}
                          className="btn-primary !px-3 !py-1 !text-[11px]"
                        >
                          Promote
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </section>
        </div>

        {/* Mission 10: Governance, Annotation Review, Dataset Integrity & Retention */}
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="card space-y-4 p-6" aria-label="Participant and consent governance">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-xl text-ink">4. Pseudonymous Participants &amp; Retention</h2>
              <span className="font-mono text-[10.5px] text-ink-muted">
                {participants.length} enrolled · {sessions.length} sessions
              </span>
            </div>

            {participants.length === 0 ? (
              <p className="text-xs text-ink-muted">
                No pseudonymous participants enrolled yet. Use Authorise Session after checking explicit consent.
              </p>
            ) : (
              <div className="space-y-2">
                {participants.map((p) => {
                  const pid = String(p.participant_id)
                  const withdrawn = Boolean(p.withdrawn)
                  return (
                    <div
                      key={pid}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-paper px-3 py-2 text-xs"
                    >
                      <div>
                        <span className="font-mono font-semibold text-ink">{pid}</span>
                        <span className="ml-2 font-mono text-[10px] text-ink-muted">
                          status: {String(p.consent_status)} · purposes:{' '}
                          {Array.isArray(p.active_purposes) && p.active_purposes.length > 0
                            ? p.active_purposes.join(', ')
                            : 'none'}
                        </span>
                      </div>
                      <button
                        type="button"
                        disabled={!captureEnabled || withdrawn}
                        onClick={() => void handleWithdrawParticipant(pid)}
                        className="btn-quiet border border-danger/30 bg-danger-soft/50 !px-2.5 !py-1 !text-[10.5px] text-danger disabled:opacity-40"
                      >
                        {withdrawn ? 'Withdrawn' : 'Withdraw & Delete'}
                      </button>
                    </div>
                  )
                })}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3 text-xs">
              <label htmlFor="retention-days" className="label-mono">
                Retention (days)
              </label>
              <input
                id="retention-days"
                type="number"
                min={1}
                max={3650}
                value={retentionDaysInput}
                onChange={(e) => setRetentionDaysInput(e.target.value)}
                className="w-20 rounded-lg border border-line bg-paper px-2.5 py-1 font-mono text-xs text-ink"
              />
              <button
                type="button"
                disabled={!captureEnabled}
                onClick={() => void handleRetentionPurge(true)}
                className="btn-quiet border border-line bg-paper !px-3 !py-1 !text-[11px]"
              >
                Dry-run Check
              </button>
              <button
                type="button"
                disabled={!captureEnabled}
                onClick={() => void handleRetentionPurge(false)}
                className="btn-quiet border border-warn/30 bg-warn-soft/50 !px-3 !py-1 !text-[11px] text-warn"
              >
                Purge Expired
              </button>
            </div>
          </section>

          <section className="card space-y-4 p-6" aria-label="Annotation and immutable dataset versions">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-xl text-ink">5. Annotation &amp; Version Integrity</h2>
              <span className="font-mono text-[10.5px] text-ink-muted">
                {temporalSamples.length} sequences · {versions.length} versions
              </span>
            </div>

            <div className="grid gap-2 sm:grid-cols-3 text-xs">
              <div>
                <label className="label-mono">Annotator ID</label>
                <input
                  value={annotatorId}
                  onChange={(e) => setAnnotatorId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-line bg-paper px-2.5 py-1 font-mono text-xs"
                />
              </div>
              <div>
                <label className="label-mono">Verifier ID (distinct)</label>
                <input
                  value={verifierId}
                  onChange={(e) => setVerifierId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-line bg-paper px-2.5 py-1 font-mono text-xs"
                />
              </div>
              <div>
                <label className="label-mono">New Version ID</label>
                <div className="mt-1 flex gap-1.5">
                  <input
                    value={versionInput}
                    onChange={(e) => setVersionInput(e.target.value)}
                    className="min-w-0 flex-1 rounded-lg border border-line bg-paper px-2.5 py-1 font-mono text-xs"
                  />
                  <button
                    type="button"
                    disabled={!captureEnabled}
                    onClick={() => void handleCreateVersion()}
                    className="btn-primary !px-2.5 !py-1 !text-[10.5px]"
                  >
                    Mint
                  </button>
                </div>
              </div>
            </div>

            {temporalSamples.length > 0 && (
              <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1 text-xs">
                {temporalSamples.slice(0, 20).map((s) => {
                  const sid = String(s.sample_id)
                  const ann = (s.annotation as Record<string, unknown>) || {}
                  const st = String(ann.status ?? 'unannotated')
                  const nextAction =
                    st === 'unannotated'
                      ? 'pending_review'
                      : st === 'pending_review'
                        ? 'annotated'
                        : st === 'annotated'
                          ? 'independently_verified'
                          : st === 'independently_verified'
                            ? 'accepted'
                            : null
                  const missingList = Array.isArray(s.missing_metadata) ? (s.missing_metadata as string[]) : []
                  return (
                    <div
                      key={sid}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-paper px-2.5 py-1.5"
                    >
                      <div className="min-w-0">
                        <span className="font-mono font-medium text-ink">{String(ann.target_sign_id ?? s.sign_id)}</span>{' '}
                        <span className="font-mono text-[10px] text-ink-muted">
                          ({sid}) · {st}
                          {missingList.length > 0 ? ` · missing: ${missingList.length}` : ''}
                        </span>
                      </div>
                      {nextAction && (
                        <button
                          type="button"
                          disabled={!captureEnabled}
                          onClick={() => void handleAdvanceAnnotation(sid, nextAction)}
                          className="rounded border border-brand-200 bg-brand-50 px-2 py-0.5 font-mono text-[10px] text-brand-700"
                        >
                          → {nextAction}
                        </button>
                      )}
                    </div>
                  )
                })}
              </div>
            )}

            {versions.length > 0 && (
              <div className="space-y-1.5 border-t border-line pt-3 text-xs">
                {versions.map((v) => {
                  const vid = String(v.version_id)
                  return (
                    <div key={vid} className="flex items-center justify-between gap-2 rounded-lg border border-line bg-paper px-2.5 py-1.5">
                      <span className="font-mono text-ink">
                        {vid} ({String(v.sample_count)} samples · {String(v.content_sha256).slice(0, 10)}…)
                      </span>
                      <button
                        type="button"
                        onClick={() => void handleValidateVersion(vid)}
                        className="rounded border border-line bg-surface px-2 py-0.5 font-mono text-[10px] text-ink-soft hover:border-brand-300"
                      >
                        Verify Integrity
                      </button>
                    </div>
                  )
                })}
              </div>
            )}

            {versionValidation && (
              <div className="rounded-xl border border-line bg-paper p-3 font-mono text-[10.5px] text-ink">
                <div>
                  Distribution allowed:{' '}
                  <strong>{String((versionValidation.validation as Record<string, unknown>)?.distribution_allowed)}</strong>{' '}
                  · Integrity ok:{' '}
                  <strong>{String((versionValidation.validation as Record<string, unknown>)?.integrity_ok)}</strong>
                </div>
                <div>
                  Participants: {String((versionValidation.manifest as Record<string, unknown>)?.participant_count ?? 'n/a')} ·{' '}
                  Schema: {String((versionValidation.manifest as Record<string, unknown>)?.schema_version ?? '1.0.0')}
                </div>
              </div>
            )}

            {evalReadiness && (
              <div className="rounded-xl border border-brand-200 bg-brand-50/40 p-3 text-xs">
                <div className="flex items-center justify-between font-mono text-[10.5px]">
                  <span className="text-brand-700">Held-Out Human Evaluation Status</span>
                  <span>{evalReadiness.ready_for_evaluation ? 'Ready' : 'Pending Data'}</span>
                </div>
                <p className="mt-1 text-[11.5px] text-ink-muted">
                  Accepted consented sequences: {String(evalReadiness.verified_accepted_sample_count ?? 0)} across{' '}
                  {String(evalReadiness.participant_count ?? 0)} participant(s). {String(evalReadiness.notice ?? '')}
                </p>
              </div>
            )}
          </section>
        </div>
      </main>
    </div>
  )
}
