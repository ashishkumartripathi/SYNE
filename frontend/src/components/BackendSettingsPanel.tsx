import { useEffect, useState } from 'react'
import { ApiError, api } from '../lib/api'
import {
  clearSavedBackendUrl,
  detectPlatformKind,
  getBackendEndpointConfig,
  getPlatformDisplayName,
  setSavedBackendUrl,
  subscribeBackendConfig,
  validateBackendUrl,
} from '../platform'

interface Props {
  open: boolean
  onClose: () => void
  onConnected?: () => void
}

export default function BackendSettingsPanel({ open, onClose, onConnected }: Props) {
  const kind = detectPlatformKind()
  const [config, setConfig] = useState(() => getBackendEndpointConfig())
  const [inputUrl, setInputUrl] = useState(() => getBackendEndpointConfig().url)
  const [testing, setTesting] = useState(false)
  const [status, setStatus] = useState<{ kind: 'ok' | 'warn' | 'err'; text: string } | null>(null)

  useEffect(() => {
    return subscribeBackendConfig(() => {
      const next = getBackendEndpointConfig()
      setConfig(next)
      if (next.url) setInputUrl(next.url)
    })
  }, [])

  if (!open) return null

  const handleTestAndSave = async () => {
    const check = validateBackendUrl(inputUrl)
    if (!check.valid) {
      setStatus({ kind: 'err', text: check.error ?? 'Invalid URL' })
      return
    }
    setTesting(true)
    setStatus(null)
    try {
      setSavedBackendUrl(check.normalized)
      const h = await api.health({ timeoutMs: 5000 })
      setStatus({
        kind: check.isInsecureRemoteHttp ? 'warn' : 'ok',
        text: `Connected (${h.status}) · ${h.model?.id ?? 'Syne API'} v${h.version}${
          check.isInsecureRemoteHttp ? ' — Note: HTTPS is recommended for remote production servers.' : ''
        }`,
      })
      onConnected?.()
    } catch (err) {
      setStatus({
        kind: 'err',
        text:
          err instanceof ApiError
            ? `Saved URL, but server unreachable: ${err.message}`
            : 'Saved URL, but health check failed. Ensure the FastAPI backend is running and reachable.',
      })
    } finally {
      setTesting(false)
    }
  }

  const handleReset = () => {
    clearSavedBackendUrl()
    const fresh = getBackendEndpointConfig()
    setInputUrl(fresh.url)
    setStatus({
      kind: 'warn',
      text: fresh.requiresExplicitConfig
        ? 'Cleared saved backend URL. Enter your FastAPI server endpoint to enable online recognition.'
        : 'Restored default backend connection.',
    })
  }

  return (
    <section
      id="backend-settings-panel"
      aria-label="Backend connection settings"
      className="mb-4 rounded-xl2 border border-brand-200 bg-surface p-4 shadow-card"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2.5">
        <div>
          <h2 className="label-mono">Backend connection · {getPlatformDisplayName(kind)}</h2>
          <p className="mt-0.5 text-[11px] text-ink-muted">
            SYNE optionally connects to a local or private FastAPI backend for optional account sync and cloud-free ML extensions. Local hand recognition stays available offline.
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="btn-quiet border border-line bg-paper !px-2.5 !py-1 !text-[11px]"
        >
          Close
        </button>
      </div>

      <div className="mt-3 grid gap-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="backend-url-input">
            Backend API base URL
          </label>
          <input
            id="backend-url-input"
            type="url"
            value={inputUrl}
            onChange={(e) => setInputUrl(e.target.value)}
            placeholder={kind === 'android_capacitor' ? 'https://your-server.example.com (or http://10.0.2.2:8088 for emulator)' : 'https://your-server.example.com (or http://127.0.0.1:8088 for local PC)'}
            className="min-w-[260px] flex-1 rounded-lg border border-line bg-paper px-3 py-1.5 font-mono text-xs text-ink"
          />
          <button
            type="button"
            onClick={() => void handleTestAndSave()}
            disabled={testing}
            className="btn-accent !px-4 !py-1.5 !text-xs disabled:opacity-50"
          >
            {testing ? 'Testing…' : 'Connect & test'}
          </button>
          <button
            type="button"
            onClick={handleReset}
            className="btn-quiet border border-line bg-paper !px-3 !py-1.5 !text-xs"
          >
            Reset
          </button>
        </div>

        <p className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
          Source: {config.source} · Active: {config.url || (config.requiresExplicitConfig ? 'Not configured' : 'Same origin (/api/v1)')}
        </p>

        {status && (
          <p
            role="status"
            className={`rounded-lg border px-3 py-2 text-[11.5px] ${
              status.kind === 'ok'
                ? 'border-success/30 bg-success-soft text-success'
                : status.kind === 'warn'
                  ? 'border-warn/30 bg-warn-soft text-warn'
                  : 'border-danger/30 bg-danger-soft text-danger'
            }`}
          >
            {status.text}
          </p>
        )}
      </div>
    </section>
  )
}
