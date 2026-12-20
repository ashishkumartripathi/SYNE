import { useCallback, useEffect, useState } from 'react'
import SpeechWaveform from '../components/SpeechWaveform'
import { useSpeech } from '../lib/useSpeech'

interface Props {
  text: string
  onChange: (value: string) => void
  onUndo: () => void
  onClear: () => void
  onSpace: () => void
  lastEvent: { display: string; at: number } | null
  onSpeakText?: (value: string) => boolean | void
  onStopSpeech?: () => void
  speaking?: boolean
  speechSupported?: boolean
}

const MAX = 400

export default function TranscriptPanel({
  text,
  onChange,
  onUndo,
  onClear,
  onSpace,
  lastEvent,
  onSpeakText,
  onStopSpeech,
  speaking: externalSpeaking,
  speechSupported,
}: Props) {
  const [copied, setCopied] = useState(false)
  const [announcement, setAnnouncement] = useState('')
  const fallbackSpeech = useSpeech()

  useEffect(() => {
    if (lastEvent) setAnnouncement(`Inserted ${lastEvent.display.trim() || 'space'}`)
  }, [lastEvent])

  useEffect(() => {
    if (!copied) return
    const timer = window.setTimeout(() => setCopied(false), 1800)
    return () => window.clearTimeout(timer)
  }, [copied])

  const copy = useCallback(async () => {
    if (!text) return
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
    } catch {
      const area = document.getElementById('transcript-input') as HTMLTextAreaElement | null
      area?.select()
    }
  }, [text])

  const speechAvailable = speechSupported ?? fallbackSpeech.supported
  const isSpeaking = externalSpeaking ?? fallbackSpeech.speaking

  const speak = useCallback(() => {
    if (!text) return
    if (onSpeakText) {
      onSpeakText(text)
      return
    }
    fallbackSpeech.speak(text)
  }, [fallbackSpeech, onSpeakText, text])

  const stopSpeech = useCallback(() => {
    if (onStopSpeech) {
      onStopSpeech()
      return
    }
    fallbackSpeech.stop()
  }, [fallbackSpeech, onStopSpeech])

  return (
    <section className="card p-4 sm:p-5" aria-labelledby="transcript-heading">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <h2 id="transcript-heading" className="label-mono">
            Transcript
          </h2>
          <SpeechWaveform active={isSpeaking} bars={4} />
        </div>
        <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-muted tabular">
          {text.length}/{MAX}
        </span>
      </div>

      <label htmlFor="transcript-input" className="sr-only">
        Recognised text. You can edit this directly.
      </label>
      <textarea
        id="transcript-input"
        value={text}
        onChange={(event) => onChange(event.target.value.slice(0, MAX))}
        placeholder="Confirmed gestures build your message…"
        spellCheck={false}
        rows={3}
        className="mt-2.5 w-full resize-y rounded-xl border border-line bg-paper px-3.5 py-2.5 font-sans text-[1rem] leading-relaxed tracking-[0.015em] text-ink placeholder:text-ink-faint focus:border-brand-500 focus:bg-surface focus:outline-none"
      />

      <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          onClick={onSpace}
          className="btn-quiet border border-line bg-paper !px-2.5 !py-1.5 !text-[11.5px]"
          title="Insert a space"
        >
          Space
        </button>
        <button
          type="button"
          onClick={onUndo}
          disabled={text.length === 0}
          className="btn-quiet border border-line bg-paper !px-2.5 !py-1.5 !text-[11.5px]"
          title="Remove the last character"
        >
          Undo
        </button>
        <button
          type="button"
          onClick={onClear}
          disabled={text.length === 0}
          className="btn-quiet border border-line bg-paper !px-2.5 !py-1.5 !text-[11.5px]"
        >
          Clear
        </button>

        <span className="mx-1 h-4 w-px bg-line" aria-hidden="true" />

        <button
          type="button"
          onClick={() => void copy()}
          disabled={text.length === 0}
          className="btn-quiet border border-line bg-paper !px-2.5 !py-1.5 !text-[11.5px]"
        >
          {copied ? 'Copied' : 'Copy'}
        </button>
        <button
          type="button"
          onClick={isSpeaking ? stopSpeech : speak}
          disabled={(!isSpeaking && text.length === 0) || !speechAvailable}
          className="btn-quiet border border-brand-200 bg-brand-50 text-brand-700 !px-2.5 !py-1.5 !text-[11.5px] hover:bg-brand-100"
          title={
            isSpeaking
              ? 'Stop active speech playback'
              : 'Read or replay transcript aloud using your selected presenter voice'
          }
        >
          {isSpeaking ? 'Speaking… (Stop)' : 'Replay / Speak'}
        </button>
      </div>

      <p aria-live="polite" className="sr-only">
        {announcement}
      </p>

      <p className="mt-2.5 border-t border-line pt-2 font-mono text-[9.5px] uppercase tracking-[0.09em] text-ink-muted">
        Confirmed only · Editable · Web Speech TTS
      </p>
    </section>
  )
}
