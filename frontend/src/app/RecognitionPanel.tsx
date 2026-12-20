import HandGlyphSvg from '../components/HandGlyphSvg'
import StatusChip from '../components/StatusChip'
import { STATUS_META, rejectionReason } from '../lib/status'
import type { Prediction, RecognitionEngineName } from '../lib/types'

interface Props {
  prediction: Prediction | null
  pendingRatio: number
  pendingLabel: string | null
  holding: boolean
  confidenceThreshold: number
  marginThreshold: number
  engine?: RecognitionEngineName
}

export default function RecognitionPanel({
  prediction,
  pendingRatio,
  pendingLabel,
  holding,
  confidenceThreshold,
  marginThreshold,
  engine,
}: Props) {
  const gesture = prediction?.gesture ?? null
  const confidence = prediction?.confidence ?? 0
  const margin = prediction?.margin ?? 0
  const meta = prediction ? STATUS_META[prediction.status] : null

  return (
    <section className="card p-4 sm:p-5" aria-labelledby="current-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="current-heading" className="label-mono">
          Recognition output
        </h2>
        {prediction ? (
          <StatusChip status={prediction.status} size="sm" />
        ) : (
          <span className="rounded-full border border-line bg-paper px-2.5 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.09em] text-ink-muted">
            idle
          </span>
        )}
      </div>

      <div className="mt-3.5 flex items-center gap-3.5">
        <div
          className={`flex h-[84px] min-w-[92px] shrink-0 items-center justify-center gap-2 rounded-xl border px-3 transition-colors ${
            prediction?.status === 'recognized'
              ? 'border-success/40 bg-success-soft/50'
              : prediction && prediction.hand.detected
                ? 'border-warn/35 bg-warn-soft/45'
                : 'border-line bg-paper'
          }`}
        >
          {gesture?.id && <HandGlyphSvg gestureId={gesture.id} className="h-11 w-11 shrink-0" />}
          <span className="font-display text-[1.95rem] leading-none text-ink">
            {gesture?.display?.trim() || '—'}
          </span>
        </div>

        <div className="min-w-0 flex-1">
          <p className="truncate text-[0.98rem] font-medium text-ink">
            {gesture?.meaning ?? 'No gesture recognised yet'}
          </p>
          <p className="mt-0.5 line-clamp-2 text-[11.5px] leading-relaxed text-ink-muted">
            {meta?.description ?? 'Camera or image input ready.'}
          </p>

          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
            <span className={confidence >= confidenceThreshold ? 'font-semibold text-success' : ''}>
              conf {(confidence * 100).toFixed(1)}%
            </span>
            <span className={margin >= marginThreshold ? 'font-semibold text-success' : ''}>
              margin {(margin * 100).toFixed(1)}
            </span>
            {prediction?.hand?.detected && <span>{prediction.hand.handedness ?? 'hand'}</span>}
            {prediction?.hand?.tooSmall && (
              <span className="text-warn">Hand small or dim · move closer &amp; check front light</span>
            )}
            {prediction?.hand?.detected && prediction.hand.count > 1 && (
              engine === 'landmark_mvp4' ||
              engine === 'landmark_temporal' ||
              prediction.model?.engine === 'landmark_mvp4' ||
              prediction.model?.engine === 'landmark_temporal' ? (
                <span className="font-semibold text-brand-700">
                  {prediction.hand.count} hands tracked
                  {prediction.hand.hands && prediction.hand.hands.length >= 2
                    ? ` (${prediction.hand.hands.map((h) => h.handedness ?? '?').join(' + ')})`
                    : ''}
                </span>
              ) : (
                <span className="text-warn">{prediction.hand.count} hands · primary only</span>
              )
            )}
            {prediction?.windowStats && (
              <span className="text-brand-700">
                window {prediction.windowStats.frameCount}/20 · 2H{' '}
                {(prediction.windowStats.twoHandFraction * 100).toFixed(0)}%
              </span>
            )}
            {prediction && <span>{prediction.timing.total.toFixed(0)} ms</span>}
          </div>
        </div>
      </div>

      {/* Cobalt-to-electric-blue confidence visualizer + gate pin */}
      <div className="mt-3.5">
        <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-paper-deep">
          <div
            className={`h-full rounded-full transition-[width] duration-300 ease-out ${
              prediction?.status === 'recognized'
                ? 'bg-success'
                : 'bg-gradient-to-r from-[#2463A6] to-[#2563EB]'
            }`}
            style={{ width: `${Math.max(2, Math.round(confidence * 100))}%` }}
          />
        </div>
        <div className="relative h-4">
          <span
            className="absolute top-0 h-2.5 w-0.5 bg-brand-700"
            style={{ left: `${confidenceThreshold * 100}%` }}
            title={`Acceptance threshold ${(confidenceThreshold * 100).toFixed(0)}%`}
          />
          <span
            className="absolute top-1.5 -translate-x-1/2 font-mono text-[8.5px] uppercase tracking-[0.1em] text-ink-muted"
            style={{ left: `${confidenceThreshold * 100}%` }}
          >
            gate {(confidenceThreshold * 100).toFixed(0)}%
          </span>
        </div>
        <p className="mt-1 text-[10.5px] leading-snug text-ink-muted">
          Score reflects uncalibrated geometric / temporal match strength relative to acceptance thresholds (not human-validated clinical accuracy).
        </p>
      </div>

      {prediction && prediction.alternatives.length > 1 && (
        <div className="mt-2.5">
          <p className="label-mono">Candidates</p>
          <ul className="mt-1.5 grid gap-1.5">
            {prediction.alternatives.slice(0, 4).map((alt) => (
              <li key={alt.id} className="flex items-center gap-2">
                <span className="w-16 shrink-0 truncate font-mono text-[10.5px] text-ink">
                  {alt.display.trim() || 'SPACE'}
                </span>
                <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-paper-deep">
                  <span
                    className="block h-full rounded-full bg-brand-400"
                    style={{ width: `${Math.max(1, Math.round(alt.confidence * 100))}%` }}
                  />
                </span>
                <span className="w-9 shrink-0 text-right font-mono text-[10px] text-ink-muted tabular">
                  {(alt.confidence * 100).toFixed(0)}%
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-3.5 border-t border-line pt-2.5">
        {holding ? (
          <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-warn">
            Holding — release pose before repeating “{pendingLabel}”
          </p>
        ) : pendingLabel ? (
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-brand-700">
              Confirming {pendingLabel}
            </span>
            <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-paper-deep">
              <span
                className="block h-full rounded-full bg-signal transition-[width] duration-200"
                style={{ width: `${Math.round(pendingRatio * 100)}%` }}
              />
            </span>
          </div>
        ) : (
          <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-muted">
            {prediction && prediction.status !== 'recognized'
              ? rejectionReason(prediction.rejection.reason) ?? 'Rejected — not inserted'
              : 'Hold 3 frames · confirm to speak'}
          </p>
        )}
      </div>
    </section>
  )
}
