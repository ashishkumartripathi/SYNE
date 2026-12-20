import { useEffect, useState } from 'react'
import { ApiError, api } from '../lib/api'
import { getBackendEndpointConfig, subscribeBackendConfig } from '../platform'
import type { HealthResponse } from '../lib/types'

type Phase = 'checking' | 'online' | 'degraded' | 'offline' | 'unconfigured'

export default function ApiStatus({
  className = '',
  offlineIndependent = false,
}: {
  className?: string
  offlineIndependent?: boolean
}) {
  const [phase, setPhase] = useState<Phase>('checking')
  const [detail, setDetail] = useState<HealthResponse | null>(null)
  const [revision, setRevision] = useState(0)

  useEffect(() => subscribeBackendConfig(() => setRevision((r) => r + 1)), [])

  useEffect(() => {
    let cancelled = false
    let timer: number | undefined

    const check = async () => {
      if (getBackendEndpointConfig().requiresExplicitConfig) {
        if (!cancelled) {
          setPhase('unconfigured')
          setDetail(null)
        }
        return
      }
      try {
        const health = await api.health({ timeoutMs: 3500 })
        if (cancelled) return
        setDetail(health)
        setPhase(health.status === 'ok' ? 'online' : 'degraded')
      } catch (err) {
        if (cancelled) return
        setPhase(err instanceof ApiError && err.code === 'backend_unconfigured' ? 'unconfigured' : 'offline')
        setDetail(null)
      }
      timer = window.setTimeout(check, 20000)
    }

    void check()
    return () => {
      cancelled = true
      if (timer) window.clearTimeout(timer)
    }
  }, [revision])

  const label = offlineIndependent
    ? phase === 'online'
      ? 'On-device · Sync connected'
      : 'On-device · Offline ready'
    : phase === 'online'
      ? `API online${detail?.model ? ` · ${detail.model.id} v${detail.model.version}` : ''}`
      : phase === 'degraded'
        ? 'API degraded — model not loaded'
        : phase === 'unconfigured'
          ? 'Backend URL not set — open Backend setup'
          : phase === 'offline'
            ? 'API offline — start backend server'
            : 'Checking API…'

  const dot =
    offlineIndependent || phase === 'online'
      ? 'bg-success'
      : phase === 'degraded' || phase === 'unconfigured'
        ? 'bg-warn'
        : phase === 'offline'
          ? 'bg-danger'
          : 'bg-ink-faint'

  return (
    <span className={`inline-flex max-w-full flex-wrap items-center gap-2 font-mono text-[11px] uppercase tracking-[0.11em] text-ink-muted ${className}`}>
      <span className="relative flex h-2 w-2 shrink-0">
        <span className={`absolute inline-flex h-full w-full rounded-full ${dot} ${phase === 'online' ? 'animate-breathe' : ''}`} />
        <span className={`relative inline-flex h-2 w-2 rounded-full ${dot}`} />
      </span>
      {label}
    </span>
  )
}
