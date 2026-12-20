import { useEffect, useState } from 'react'

interface SpeechWaveformProps {
  active: boolean
  className?: string
  bars?: number
}

/**
 * Lightweight SVG/CSS speech cadence visualizer for active browser TTS synthesis.
 * Collapses cleanly to calm low bars when idle or when `prefers-reduced-motion` is enabled.
 */
export default function SpeechWaveform({ active, className = '', bars = 5 }: SpeechWaveformProps) {
  const [reduced, setReduced] = useState(false)

  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    setReduced(mq?.matches ?? false)
    const onChange = (e: MediaQueryListEvent) => setReduced(e.matches)
    mq?.addEventListener?.('change', onChange)
    return () => mq?.removeEventListener?.('change', onChange)
  }, [])

  const animate = active && !reduced
  const heights = [35, 72, 100, 64, 42]

  return (
    <span className={`inline-flex h-3.5 items-center gap-[2px] ${className}`} aria-hidden="true">
      {Array.from({ length: bars }, (_, idx) => {
        const pct = heights[idx % heights.length]
        return (
          <span
            key={idx}
            className={`w-[2.5px] rounded-full transition-all duration-300 ${
              active ? 'bg-signal' : 'bg-brand-300/70'
            } ${animate ? 'animate-pulse' : ''}`}
            style={{
              height: active ? `${pct}%` : '28%',
              animationDelay: animate ? `${idx * 90}ms` : undefined,
            }}
          />
        )
      })}
    </span>
  )
}
