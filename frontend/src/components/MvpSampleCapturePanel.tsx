import { useEffect, useRef, useState } from 'react'
import { ApiError, api } from '../lib/api'
import type { Prediction } from '../lib/types'
import type { CameraStreamStats } from '../lib/useCamera'

interface CapturedFrame {
  timestamp_ms: number
  frame_width: number
  frame_height: number
  hands: {
    handedness: string
    score: number
    landmarks: number[][]
  }[]
}

const MVP4_TARGETS = [
  { id: 'G01', label: 'G01 · Clapping', hint: 'Temporal approach & separation cycles' },
  { id: 'G02', label: 'G02 · Good Luck', hint: 'Crossed index fingers' },
  { id: 'G03', label: 'G03 · Good', hint: 'Both hands thumbs-up' },
  { id: 'G04', label: 'G04 · Triangle', hint: 'Hands forming triangle' },
] as const

export default function MvpSampleCapturePanel({
  latestPrediction,
  cameraActive,
  cameraStats,
}: {
  latestPrediction: Prediction | null
  cameraActive: boolean
  cameraStats?: CameraStreamStats
}) {
  const [gestureId, setGestureId] = useState<'G01' | 'G02' | 'G03' | 'G04'>('G01')
  const [participantId, setParticipantId] = useState('mvp_p1')
  const [splitRole, setSplitRole] = useState<'train' | 'val' | 'test'>('train')
  const [sessionId, setSessionId] = useState('mvp_sess_1')
  const [preferredHand, setPreferredHand] = useState<'unknown' | 'right' | 'left' | 'ambidextrous'>('unknown')
  const [lightingTag, setLightingTag] = useState('indoor_diffuse')
  const [distanceTag, setDistanceTag] = useState('arm_length')
  const [operatorToken, setOperatorToken] = useState('')
  const [consentConfirmed, setConsentConfirmed] = useState(false)
  const [recording, setRecording] = useState(false)
  const [captured, setCaptured] = useState<CapturedFrame[]>([])
  const [saving, setSaving] = useState(false)
  const [withdrawing, setWithdrawing] = useState(false)
  const [feedback, setFeedback] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null)
  const lastSampleTsRef = useRef<number>(0)

  // Accumulate landmark-only frames strictly in local browser memory while Recording is active.
  useEffect(() => {
    if (!recording || !latestPrediction) return
    const handsRaw = latestPrediction.hand?.hands ?? []
    const validHands = handsRaw
      .filter((h) => (h.landmarks3d?.length ?? 0) === 21 || (h.landmarks?.length ?? 0) === 21)
      .map((h) => ({
        handedness: h.handedness ?? 'Right',
        score: h.score,
        landmarks:
          h.landmarks3d && h.landmarks3d.length === 21
            ? h.landmarks3d
            : (h.landmarks ?? []).map(([x, y]) => [x, y, 0.0]),
      }))

    const nowTs = Math.max(Math.round(performance.now()), lastSampleTsRef.current + 1)
    lastSampleTsRef.current = nowTs
    setCaptured((prev) => [
      ...prev.slice(-47),
      {
        timestamp_ms: nowTs,
        frame_width: latestPrediction.frame.width || 640,
        frame_height: latestPrediction.frame.height || 480,
        hands: validHands,
      },
    ])
  }, [latestPrediction, recording])

  const twoHandFrames = captured.filter((f) => f.hands.length >= 2).length
  const canSave = consentConfirmed && !recording && captured.length >= 8

  const handleToggleRecord = () => {
    setFeedback(null)
    if (recording) {
      setRecording(false)
      return
    }
    if (!cameraActive) {
      setFeedback({ kind: 'err', text: 'Enable live camera before recording sample frames.' })
      return
    }
    lastSampleTsRef.current = 0
    setCaptured([])
    setRecording(true)
  }

  const handleSaveSample = async () => {
    if (!consentConfirmed) {
      setFeedback({ kind: 'err', text: 'Explicit participant consent is required before upload.' })
      return
    }
    if (captured.length < 8) {
      setFeedback({ kind: 'err', text: 'Record at least 8 frames before saving.' })
      return
    }
    const cleanPid = participantId.trim()
    const cleanSid = sessionId.trim()
    if (!cleanPid || !cleanSid) {
      setFeedback({ kind: 'err', text: 'Participant ID and Session ID are required.' })
      return
    }
    setSaving(true)
    setFeedback(null)
    const tokenOpt = { operatorToken: operatorToken.trim() || undefined }
    const dsId = 'mvp_four_gestures'
    const resolutionTag =
      cameraStats?.width && cameraStats?.height ? `${cameraStats.width}x${cameraStats.height}` : undefined
    const recordingMetadata = {
      split_role: splitRole,
      mvp_session: cleanSid,
      lighting: lightingTag.trim() || 'unspecified',
      distance_tag: distanceTag.trim() || 'unspecified',
      ...(cameraStats?.frameRate ? { camera_fps: cameraStats.frameRate } : {}),
      ...(resolutionTag ? { camera_resolution: resolutionTag } : {}),
    }

    try {
      try {
        await api.enrollParticipant(
          {
            participant_id: cleanPid,
            preferred_hand: preferredHand,
            protocol_version: '1.0',
          },
          tokenOpt,
        )
      } catch (err) {
        if (!(err instanceof ApiError && err.code === 'participant_already_enrolled')) {
          throw err
        }
      }

      await api.grantConsent(
        {
          subject_id: cleanPid,
          purpose: 'temporal_training',
          consent_version: '1.0',
          dataset_id: dsId,
          consent_granted: true,
        },
        tokenOpt,
      )

      try {
        await api.createRecordingSession(
          {
            dataset_id: dsId,
            session_id: cleanSid,
            participant_id: cleanPid,
            vocabulary_id: 'signary_mvp_4',
            sign_language: 'CUSTOM',
            consent_purpose: 'temporal_training',
            recording_metadata: recordingMetadata,
          },
          tokenOpt,
        )
      } catch (err) {
        if (!(err instanceof ApiError && err.code === 'duplicate_session_id')) {
          throw err
        }
      }

      const res = await api.addTemporalSample(
        {
          dataset_id: dsId,
          session_id: cleanSid,
          participant_id: cleanPid,
          sign_id: gestureId,
          vocabulary_id: 'signary_mvp_4',
          sign_language: 'CUSTOM',
          consent_purpose: 'temporal_training',
          two_hands_required: true,
          recording_metadata: recordingMetadata,
          frames: captured,
        },
        tokenOpt,
      )
      const savedId = String((res.sample as { sample_id?: string })?.sample_id ?? 'saved')
      setFeedback({
        kind: 'ok',
        text: `Saved ${captured.length}-frame consented recording (${savedId}) for ${gestureId} under participant '${cleanPid}' (${splitRole} split).`,
      })
      setCaptured([])
    } catch (err) {
      setFeedback({
        kind: 'err',
        text:
          err instanceof ApiError
            ? err.message
            : 'Sample upload failed. Check operator token and server capture settings.',
      })
    } finally {
      setSaving(false)
    }
  }

  const handleWithdrawAndDelete = async () => {
    const cleanPid = participantId.trim()
    if (!cleanPid) {
      setFeedback({ kind: 'err', text: 'Enter a participant ID to withdraw consent and delete data.' })
      return
    }
    setWithdrawing(true)
    setFeedback(null)
    try {
      await api.withdrawConsent(
        {
          subject_id: cleanPid,
          dataset_id: 'mvp_four_gestures',
          reason: 'participant_withdrawal_from_studio',
          delete_existing_data: true,
        },
        { operatorToken: operatorToken.trim() || undefined },
      )
      setConsentConfirmed(false)
      setCaptured([])
      setFeedback({
        kind: 'ok',
        text: `Withdrew consent and removed stored sequences for participant '${cleanPid}' in 'mvp_four_gestures'.`,
      })
    } catch (err) {
      setFeedback({
        kind: 'err',
        text: err instanceof ApiError ? err.message : 'Consent withdrawal request failed.',
      })
    } finally {
      setWithdrawing(false)
    }
  }

  return (
    <details className="card group p-4" aria-labelledby="mvp-capture-heading">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-2">
        <div>
          <h2 id="mvp-capture-heading" className="label-mono">
            Controlled real-data capture (G01–G04)
          </h2>
          <p className="mt-0.5 text-[11px] text-ink-muted">
            Consent-gated · participant-isolated splits · landmarks only (no raw video saved)
          </p>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-[0.09em] text-brand-700 group-open:hidden">
          Expand
        </span>
        <span className="hidden font-mono text-[10px] uppercase tracking-[0.09em] text-ink-muted group-open:inline">
          Collapse
        </span>
      </summary>

      <div className="mt-3 grid gap-3 border-t border-line pt-3 text-xs">
        <div className="grid gap-2 sm:grid-cols-2">
          <label className="grid gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
              Target gesture
            </span>
            <select
              value={gestureId}
              onChange={(e) => setGestureId(e.target.value as 'G01' | 'G02' | 'G03' | 'G04')}
              className="rounded-lg border border-line bg-paper px-2.5 py-1.5 text-xs text-ink"
            >
              {MVP4_TARGETS.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>

          <label className="grid gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
              Participant split role
            </span>
            <select
              value={splitRole}
              onChange={(e) => setSplitRole(e.target.value as 'train' | 'val' | 'test')}
              className="rounded-lg border border-line bg-paper px-2.5 py-1.5 text-xs text-ink"
            >
              <option value="train">Training participant</option>
              <option value="val">Validation participant</option>
              <option value="test">Held-out test participant</option>
            </select>
          </label>
        </div>

        <div className="grid gap-2 sm:grid-cols-3">
          <label className="grid gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
              Participant ID
            </span>
            <input
              type="text"
              value={participantId}
              onChange={(e) => setParticipantId(e.target.value)}
              className="rounded-lg border border-line bg-paper px-2.5 py-1 text-xs text-ink"
            />
          </label>
          <label className="grid gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
              Session ID
            </span>
            <input
              type="text"
              value={sessionId}
              onChange={(e) => setSessionId(e.target.value)}
              className="rounded-lg border border-line bg-paper px-2.5 py-1 text-xs text-ink"
            />
          </label>
          <label className="grid gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
              Operator token
            </span>
            <input
              type="password"
              value={operatorToken}
              onChange={(e) => setOperatorToken(e.target.value)}
              placeholder="Optional / bearer"
              className="rounded-lg border border-line bg-paper px-2.5 py-1 text-xs text-ink"
            />
          </label>
        </div>

        <div className="grid gap-2 sm:grid-cols-3">
          <label className="grid gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
              Handedness (voluntary)
            </span>
            <select
              value={preferredHand}
              onChange={(e) => setPreferredHand(e.target.value as 'unknown' | 'right' | 'left' | 'ambidextrous')}
              className="rounded-lg border border-line bg-paper px-2.5 py-1 text-xs text-ink"
            >
              <option value="unknown">Prefer not to say</option>
              <option value="right">Right-handed</option>
              <option value="left">Left-handed</option>
              <option value="ambidextrous">Ambidextrous</option>
            </select>
          </label>
          <label className="grid gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
              Lighting condition
            </span>
            <input
              type="text"
              value={lightingTag}
              onChange={(e) => setLightingTag(e.target.value)}
              className="rounded-lg border border-line bg-paper px-2.5 py-1 text-xs text-ink"
            />
          </label>
          <label className="grid gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
              Camera distance
            </span>
            <input
              type="text"
              value={distanceTag}
              onChange={(e) => setDistanceTag(e.target.value)}
              className="rounded-lg border border-line bg-paper px-2.5 py-1 text-xs text-ink"
            />
          </label>
        </div>

        <label className="flex items-start gap-2 rounded-lg border border-line bg-paper p-2.5">
          <input
            type="checkbox"
            checked={consentConfirmed}
            onChange={(e) => setConsentConfirmed(e.target.checked)}
            className="mt-0.5 h-3.5 w-3.5 accent-brand-500"
          />
          <span className="text-[11px] leading-snug text-ink-soft">
            Participant explicitly consents to saving reviewed landmark sequences (not raw video) for custom evaluation (`mvp_four_gestures`). Distinct participants are enforced per train/val/test split; frames remain local until Save is clicked.
          </span>
        </label>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleToggleRecord}
              className={recording ? 'btn-accent !bg-danger !px-3.5 !py-1.5 !text-xs' : 'btn-quiet border border-line bg-surface !px-3.5 !py-1.5 !text-xs'}
            >
              {recording ? 'Stop recording' : 'Record camera sample'}
            </button>
            <button
              type="button"
              onClick={handleSaveSample}
              disabled={!canSave || saving}
              className="btn-accent !px-3.5 !py-1.5 !text-xs disabled:opacity-45"
            >
              {saving ? 'Saving…' : 'Save approved sample'}
            </button>
            {captured.length > 0 && !recording && (
              <button
                type="button"
                onClick={() => setCaptured([])}
                className="btn-quiet border border-line bg-paper !px-2.5 !py-1.5 !text-xs"
              >
                Discard
              </button>
            )}
            <button
              type="button"
              onClick={handleWithdrawAndDelete}
              disabled={withdrawing || recording}
              className="btn-quiet border border-danger/30 bg-danger-soft/50 !px-2.5 !py-1.5 !text-[11px] text-danger disabled:opacity-45"
            >
              {withdrawing ? 'Withdrawing…' : 'Withdraw & delete'}
            </button>
          </div>

          <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted tabular">
            {captured.length} frames · {twoHandFrames} two-hand
          </span>
        </div>

        {feedback && (
          <p
            role="status"
            className={`rounded-lg border px-3 py-2 text-[11.5px] ${
              feedback.kind === 'ok'
                ? 'border-success/30 bg-success-soft text-success'
                : 'border-danger/30 bg-danger-soft text-danger'
            }`}
          >
            {feedback.text}
          </p>
        )}
      </div>
    </details>
  )
}
