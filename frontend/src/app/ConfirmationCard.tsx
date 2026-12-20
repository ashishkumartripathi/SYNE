import HandGlyphSvg from '../components/HandGlyphSvg'
import SpeechWaveform from '../components/SpeechWaveform'
import type { GestureRef } from '../lib/types'
import type { SpeechController } from '../lib/useSpeech'

const MVP4_REF_IMAGES: Record<string, string> = {
  G01: '/images/mvp4/clapping.jpeg',
  G02: '/images/mvp4/good-luck.jpeg',
  G03: '/images/mvp4/good.jpeg',
  G04: '/images/mvp4/triangle.jpeg',
}

export interface PendingConfirmation {
  gesture: GestureRef
  confidence: number
  margin: number
  source: 'camera' | 'upload' | 'sequence'
  detectedAt: number
}

interface ConfirmationCardProps {
  pending: PendingConfirmation | null
  lastConfirmed: { display: string; gestureId: string } | null
  presenterName: string
  speech: SpeechController
  onConfirmAndSpeak: () => void
  onReject: () => void
  onRetry: () => void
  onReplayLast: () => void
}

/**
 * Mandatory human confirmation gate & speech controller in Recognition Studio.
 * No raw prediction is ever spoken automatically until explicitly confirmed here.
 */
export default function ConfirmationCard({
  pending,
  lastConfirmed,
  presenterName,
  speech,
  onConfirmAndSpeak,
  onReject,
  onRetry,
  onReplayLast,
}: ConfirmationCardProps) {
  const spokenPreview = pending ? pending.gesture.display.trim() || 'space' : null

  return (
    <section
      className={`card flex h-full flex-col justify-between p-4 transition-colors sm:p-5 ${
        pending ? 'border-brand-500 bg-brand-50/45' : ''
      }`}
      aria-labelledby="confirm-heading"
    >
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <h2 id="confirm-heading" className="font-mono text-[10.5px] font-semibold uppercase tracking-[0.12em] text-brand-700">
              CONFIRM → SPEAK · {presenterName}
            </h2>
            <SpeechWaveform active={speech.speaking} bars={4} />
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              aria-pressed={speech.enabled}
              onClick={() => {
                if (speech.enabled) speech.stop()
                speech.setEnabled(!speech.enabled)
              }}
              className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.07em] transition-colors ${
                speech.enabled
                  ? 'border-brand-300 bg-brand-50 text-brand-700'
                  : 'border-line bg-paper text-ink-muted'
              }`}
            >
              {speech.enabled ? 'Speech on' : 'Speech muted'}
            </button>
            <button
              type="button"
              onClick={onReplayLast}
              disabled={!lastConfirmed}
              className="rounded-full border border-line bg-surface px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.07em] text-ink-soft hover:border-brand-300 disabled:opacity-40"
            >
              Replay last
            </button>
          </div>
        </div>

        {pending ? (
          <div className="mt-3 rounded-xl border border-brand-200 bg-surface p-3.5 shadow-sm">
            <div className="flex items-center gap-3">
              {MVP4_REF_IMAGES[pending.gesture.id] ? (
                <img
                  src={MVP4_REF_IMAGES[pending.gesture.id]}
                  alt={`${pending.gesture.label} reference`}
                  className="h-12 w-12 shrink-0 rounded-lg border border-line bg-paper object-cover"
                />
              ) : (
                <HandGlyphSvg gestureId={pending.gesture.id} className="h-12 w-12 shrink-0" />
              )}
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-display text-2xl leading-none text-ink">{spokenPreview}</span>
                  <span className="rounded-full border border-success/30 bg-success-soft px-2 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.08em] text-success">
                    Confirmed candidate
                  </span>
                </div>
                <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted tabular">
                  {(pending.confidence * 100).toFixed(0)}% conf · +{(pending.margin * 100).toFixed(0)} margin · {pending.source}
                </p>
              </div>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={onConfirmAndSpeak}
                className="btn-accent !px-4 !py-1.5 !text-xs"
              >
                {speech.enabled ? 'Confirm & speak' : 'Confirm text'}
              </button>
              <button
                type="button"
                onClick={onReject}
                className="btn-quiet border border-line bg-paper !px-3 !py-1.5 !text-xs"
              >
                Reject
              </button>
              <button
                type="button"
                onClick={onRetry}
                className="btn-quiet border border-line bg-paper !px-3 !py-1.5 !text-xs"
              >
                Retry
              </button>
            </div>
          </div>
        ) : (
          <div className="mt-3 flex items-center gap-3 rounded-xl border border-dashed border-line-strong bg-paper/75 px-3.5 py-3">
            <HandGlyphSvg
              gestureId={lastConfirmed?.gestureId ?? 'open_palm'}
              className="h-11 w-11 shrink-0 opacity-85"
            />
            <div className="min-w-0 flex-1">
              <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.1em] text-ink">
                {lastConfirmed ? `Spoken · ${lastConfirmed.display}` : 'Awaiting 3-frame match'}
              </p>
              <p className="mt-0.5 text-[11.5px] text-ink-muted">
                {lastConfirmed ? 'Sign or upload next gesture' : 'Hold pose briefly to queue speech'}
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Compact voice & rate bar */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-line/70 pt-2.5">
        {speech.supported ? (
          <>
            <div className="flex min-w-0 items-center gap-1.5">
              <label htmlFor="speech-voice" className="font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-muted">
                Voice
              </label>
              <select
                id="speech-voice"
                value={speech.selectedVoiceURI}
                onChange={(e) => speech.setSelectedVoiceURI(e.target.value)}
                className="max-w-[155px] truncate rounded-lg border border-line bg-paper px-2 py-0.5 text-[11px] text-ink focus:border-brand-500 focus:outline-none"
              >
                <option value="">Auto ({presenterName})</option>
                {speech.voices.slice(0, 20).map((v) => (
                  <option key={v.voiceURI} value={v.voiceURI}>
                    {v.name} ({v.lang})
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-center gap-1" role="group" aria-label="Speech speed">
              {[0.75, 0.96, 1.2].map((spd) => (
                <button
                  key={spd}
                  type="button"
                  aria-pressed={Math.abs(speech.rate - spd) < 0.02}
                  onClick={() => speech.setRate(spd)}
                  className={`rounded-md border px-1.5 py-0.5 font-mono text-[9.5px] ${
                    Math.abs(speech.rate - spd) < 0.02
                      ? 'border-brand-400 bg-brand-50 text-brand-700'
                      : 'border-line bg-paper text-ink-muted hover:text-ink'
                  }`}
                >
                  {spd === 0.96 ? '1.0×' : `${spd}×`}
                </button>
              ))}
            </div>
          </>
        ) : (
          <p className="text-[11px] text-ink-muted">
            Speech synthesis unavailable · confirms to transcript.
          </p>
        )}
      </div>
    </section>
  )
}
