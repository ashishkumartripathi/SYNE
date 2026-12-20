import { STATUS_META } from '../lib/status'
import type { RecognitionStatus } from '../lib/types'

const TONES: Record<string, string> = {
  ok: 'border-success/25 bg-success-soft text-success',
  hold: 'border-warn/25 bg-warn-soft text-warn',
  warn: 'border-danger/25 bg-danger-soft text-danger',
  idle: 'border-line bg-paper-deep text-ink-muted',
}

const DOTS: Record<string, string> = {
  ok: 'bg-success',
  hold: 'bg-warn',
  warn: 'bg-danger',
  idle: 'bg-ink-faint',
}

const SYMBOLS: Record<string, string> = {
  ok: '✓',
  hold: '◐',
  warn: '!',
  idle: '○',
}

export default function StatusChip({
  status,
  className = '',
  size = 'md',
}: {
  status: RecognitionStatus
  className?: string
  size?: 'sm' | 'md'
}) {
  const meta = STATUS_META[status]
  const padding = size === 'sm' ? 'px-2.5 py-1 text-[10px]' : 'px-3 py-1.5 text-[11px]'
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-mono uppercase tracking-[0.1em] ${padding} ${TONES[meta.tone]} ${className}`}
      role="status"
      aria-live="polite"
    >
      <span className={`h-1.5 w-1.5 rounded-full ${DOTS[meta.tone]}`} aria-hidden="true" />
      <span aria-hidden="true" className="text-[9px] leading-none font-bold">
        {SYMBOLS[meta.tone]}
      </span>
      {meta.label}
    </span>
  )
}
