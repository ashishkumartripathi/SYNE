import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { rejectionReason } from '../lib/status'
import type { HealthResponse, Prediction, RecognitionEngineName } from '../lib/types'
import type { CameraController } from '../lib/useCamera'
import type { RecognitionTelemetry } from '../lib/useRecognition'

interface LiveDiagnosticsPanelProps {
  open: boolean
  onClose: () => void
  mode: 'camera' | 'upload'
  paused: boolean
  mirrored: boolean
  engine: RecognitionEngineName
  camera: CameraController
  prediction: Prediction | null
  telemetry: RecognitionTelemetry
  streakInfo: { ratio: number; label: string | null; holding: boolean }
  pendingConfirmLabel: string | null
  lastConfirmedLabel: string | null
  speaking: boolean
  recognitionError: string | null
}

function formatRes(res: { width: number | null; height: number | null } | null | undefined): string {
  if (!res || !res.width || !res.height) return '—'
  return `${res.width}×${res.height}`
}

export default function LiveDiagnosticsPanel({
  open,
  onClose,
  mode,
  paused,
  mirrored,
  engine,
  camera,
  prediction,
  telemetry,
  streakInfo,
  pendingConfirmLabel,
  lastConfirmedLabel,
  speaking,
  recognitionError,
}: LiveDiagnosticsPanelProps) {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthOnline, setHealthOnline] = useState<boolean | null>(null)
  const [healthCheckedAt, setHealthCheckedAt] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    let cancelled = false
    const check = async () => {
      try {
        const res = await api.health()
        if (cancelled) return
        setHealth(res)
        setHealthOnline(res.status === 'ok')
        setHealthCheckedAt(new Date().toLocaleTimeString([], { hour12: false }))
      } catch {
        if (cancelled) return
        setHealth(null)
        setHealthOnline(false)
        setHealthCheckedAt(new Date().toLocaleTimeString([], { hour12: false }))
      }
    }
    void check()
    const timer = window.setInterval(() => {
      void check()
    }, 5000)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [open])

  if (!open) return null

  const detectedHands = prediction?.hand?.hands ?? []
  const handednessSummary =
    detectedHands.length > 0
      ? detectedHands
          .map((h) => `${h.handedness ?? '?'} (${(h.score * 100).toFixed(0)}%${h.tooSmall ? ', small' : ''})`)
          .join(' · ')
      : prediction?.hand?.detected
        ? `${prediction.hand.handedness ?? '?'} (${(prediction.hand.score * 100).toFixed(0)}%)`
        : '—'

  const backendStatusText =
    healthOnline === null
      ? 'Checking…'
      : healthOnline
        ? `Connected (${health?.status ?? 'ok'})`
        : health
          ? `Degraded (${health.status})`
          : 'Disconnected / unreachable'

  const windowStats = prediction?.windowStats
  const rawRejection = prediction?.rejection?.reason ?? null
  const mappedRejection = rejectionReason(rawRejection)

  return (
    <section
      id="live-diagnostics-panel"
      aria-label="Developer live diagnostics"
      className="mb-4 rounded-xl2 border border-brand-300 bg-[#0F172A] p-4 text-slate-100 shadow-card"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-700/80 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <span
              className={`h-2 w-2 rounded-full ${
                healthOnline === true ? 'bg-emerald-400' : healthOnline === false ? 'bg-rose-400' : 'bg-amber-400'
              }`}
              aria-hidden="true"
            />
            <h2 className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-amber-300">
              Operator / Developer Live Diagnostics
            </h2>
          </div>
          <p className="mt-0.5 text-[11px] text-slate-400">
            Actual measured runtime telemetry only — no fabricated FPS, confidence, or latency values.
          </p>
        </div>

        <button
          type="button"
          onClick={onClose}
          className="rounded-full border border-slate-600 bg-slate-800 px-3 py-1 font-mono text-[10.5px] uppercase tracking-[0.08em] text-slate-200 hover:border-amber-400 hover:text-white"
        >
          Close diagnostics
        </button>
      </div>

      <div className="mt-3 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
        <DiagTile
          label="Camera status"
          value={mode === 'upload' ? 'Upload mode' : camera.state}
          detail={`${camera.activeDeviceLabel ?? 'No active device'} · Track ${formatRes(camera.streamStats)} ${
            camera.streamStats.frameRate ? `@ ${camera.streamStats.frameRate} Hz` : ''
          }`}
        />
        <DiagTile
          label="Backend connection"
          value={backendStatusText}
          detail={`Failures: ${telemetry.consecutiveFailures} · Poll: ${healthCheckedAt ?? '—'}${
            recognitionError ? ` · ${recognitionError}` : ''
          }`}
        />
        <DiagTile
          label="Stream FPS & queue"
          value={`${telemetry.actualFps} req/s`}
          detail={`Target ${telemetry.targetFps} Hz · Sent ${telemetry.framesSent} · Dropped ${telemetry.droppedFrames} · ${
            paused ? 'Paused' : mirrored ? 'Mirrored preview' : 'Raw preview'
          }`}
        />
        <DiagTile
          label="Inference latency"
          value={telemetry.avgLatencyMs !== null ? `${telemetry.avgLatencyMs} ms avg` : '—'}
          detail={`RTT last: ${telemetry.lastLatencyMs !== null ? `${telemetry.lastLatencyMs} ms` : '—'} · Server: ${
            prediction
              ? `${prediction.timing.total.toFixed(1)} ms (det ${prediction.timing.detect.toFixed(1)} + cls ${prediction.timing.classify.toFixed(1)})`
              : '—'
          }`}
        />
        <DiagTile
          label="Detected hands"
          value={prediction ? `${prediction.hand.count} hand${prediction.hand.count === 1 ? '' : 's'}` : '0 hands'}
          detail={`${handednessSummary} · Sent ${formatRes(telemetry.sentResolution)}`}
        />
        <DiagTile
          label="Tracking & window"
          value={windowStats ? `${windowStats.frameCount}/20 frames` : engine === 'landmark_mvp4' ? '0/20 frames' : 'Single frame'}
          detail={`Sess ${telemetry.sessionId} (#${telemetry.sequenceIndex}) · 2H ${
            windowStats ? `${(windowStats.twoHandFraction * 100).toFixed(0)}%` : '—'
          } · Motion: ${windowStats?.boundaries?.hasMotionSpan ? 'Yes' : 'No'}`}
        />
        <DiagTile
          label="Candidate & rejection"
          value={
            prediction?.gesture
              ? `${prediction.gesture.id} · ${prediction.gesture.label} (${(prediction.confidence * 100).toFixed(1)}%)`
              : prediction
                ? `${prediction.status} (${(prediction.confidence * 100).toFixed(1)}%)`
                : 'No frame yet'
          }
          detail={
            rawRejection
              ? `${rawRejection}: ${mappedRejection}`
              : `Margin ${(prediction ? prediction.margin * 100 : 0).toFixed(1)} pts · Engine ${engine}`
          }
        />
        <DiagTile
          label="Confirmation & speech"
          value={pendingConfirmLabel ? `Pending: ${pendingConfirmLabel}` : 'No pending candidate'}
          detail={`Streak ${(streakInfo.ratio * 100).toFixed(0)}%${streakInfo.label ? ` (${streakInfo.label})` : ''} · Last: ${
            lastConfirmedLabel ?? '—'
          } · Speech: ${speaking ? 'Speaking' : 'Idle'}`}
        />
        <DiagTile
          label="Holistic modalities"
          value={
            telemetry.modalityAudit
              ? `H:${telemetry.modalityAudit.handsObserved ? 'Yes' : 'No'} · P:${telemetry.modalityAudit.poseObserved ? 'Yes' : 'No'} · F:${telemetry.modalityAudit.faceObserved ? 'Yes' : 'No'}`
              : 'Remote / Not active'
          }
          detail={
            telemetry.modalityAudit
              ? `H ${telemetry.modalityAudit.handsLatencyMs}ms + P ${telemetry.modalityAudit.poseLatencyMs}ms + F ${telemetry.modalityAudit.faceLatencyMs}ms (skew ${telemetry.modalityAudit.syncSkewMs}ms)`
              : 'Live Pose & Face timings appear during on-device capture'
          }
        />
      </div>
    </section>
  )
}

function DiagTile({ label, value, detail }: { label: string; value: string; detail: string }) {
  return (
    <div className="rounded-xl border border-slate-700/90 bg-slate-900/90 px-3 py-2.5">
      <p className="font-mono text-[9.5px] uppercase tracking-[0.11em] text-slate-400">{label}</p>
      <p className="mt-1 truncate font-mono text-xs font-semibold text-white">{value}</p>
      <p className="mt-0.5 line-clamp-2 font-mono text-[10px] leading-snug text-slate-300">{detail}</p>
    </div>
  )
}
