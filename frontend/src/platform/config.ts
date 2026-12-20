import type { BackendEndpointConfig, PlatformKind } from './types'

const STORAGE_KEY = 'signary.backend_url'

type Listener = () => void
const listeners = new Set<Listener>()

export function detectPlatformKind(): PlatformKind {
  if (typeof window === 'undefined') return 'web'
  const w = window as unknown as {
    __TAURI_INTERNALS__?: unknown
    __TAURI__?: unknown
    Capacitor?: { isNativePlatform?: () => boolean; getPlatform?: () => string }
  }
  if (w.__TAURI_INTERNALS__ || w.__TAURI__ || window.location?.protocol === 'tauri:' || window.location?.hostname === 'tauri.localhost') {
    return 'windows_tauri'
  }
  if (w.Capacitor?.isNativePlatform?.() || window.location?.protocol === 'capacitor:') {
    return 'android_capacitor'
  }
  return 'web'
}

export function isPackagedWrapper(kind: PlatformKind = detectPlatformKind()): boolean {
  return kind === 'windows_tauri' || kind === 'android_capacitor'
}

export function normalizeBackendUrl(raw: string): string {
  return raw.trim().replace(/\/+$/, '')
}

export function validateBackendUrl(raw: string): { valid: boolean; normalized: string; error: string | null; isInsecureRemoteHttp: boolean } {
  const cleaned = normalizeBackendUrl(raw)
  if (!cleaned) {
    return { valid: false, normalized: '', error: 'Enter a backend URL (e.g. https://api.example.com or http://127.0.0.1:8088).', isInsecureRemoteHttp: false }
  }
  let parsed: URL
  try {
    parsed = new URL(cleaned)
  } catch {
    return { valid: false, normalized: cleaned, error: 'Invalid URL format. Include http:// or https://.', isInsecureRemoteHttp: false }
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return { valid: false, normalized: cleaned, error: 'Only http:// and https:// URLs are supported.', isInsecureRemoteHttp: false }
  }
  const host = parsed.hostname.toLowerCase()
  const isLoopback = host === 'localhost' || host === '127.0.0.1' || host === '::1' || host === '10.0.2.2'
  return {
    valid: true,
    normalized: `${parsed.origin}${parsed.pathname === '/' ? '' : parsed.pathname}`.replace(/\/+$/, ''),
    error: null,
    isInsecureRemoteHttp: parsed.protocol === 'http:' && !isLoopback,
  }
}

export function getSavedBackendUrl(): string {
  if (typeof window === 'undefined') return ''
  try {
    return normalizeBackendUrl(window.localStorage.getItem(STORAGE_KEY) ?? '')
  } catch {
    return ''
  }
}

export function setSavedBackendUrl(url: string): string {
  const v = validateBackendUrl(url)
  if (!v.valid) {
    throw new Error(v.error ?? 'Invalid backend URL')
  }
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(STORAGE_KEY, v.normalized)
  }
  listeners.forEach((fn) => fn())
  return v.normalized
}

export function clearSavedBackendUrl(): void {
  if (typeof window !== 'undefined') {
    window.localStorage.removeItem(STORAGE_KEY)
  }
  listeners.forEach((fn) => fn())
}

export function subscribeBackendConfig(listener: Listener): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function getBackendEndpointConfig(): BackendEndpointConfig {
  const kind = detectPlatformKind()
  const packaged = isPackagedWrapper(kind)
  const saved = getSavedBackendUrl()
  const envBase = normalizeBackendUrl((import.meta.env.VITE_API_BASE as string | undefined) ?? '')

  if (saved) {
    const check = validateBackendUrl(saved)
    return {
      url: check.normalized,
      source: 'user_saved',
      requiresExplicitConfig: false,
      isLoopbackHttp: check.valid && !check.isInsecureRemoteHttp && saved.startsWith('http://'),
      isInsecureRemoteHttp: check.isInsecureRemoteHttp,
    }
  }

  if (envBase) {
    const check = validateBackendUrl(envBase)
    return {
      url: check.normalized,
      source: 'env',
      requiresExplicitConfig: false,
      isLoopbackHttp: check.valid && !check.isInsecureRemoteHttp && envBase.startsWith('http://'),
      isInsecureRemoteHttp: check.isInsecureRemoteHttp,
    }
  }

  if (packaged) {
    // Do not hardcode development IPs into production desktop/mobile installers.
    return {
      url: '',
      source: 'unconfigured',
      requiresExplicitConfig: true,
      isLoopbackHttp: false,
      isInsecureRemoteHttp: false,
    }
  }

  return {
    url: '',
    source: 'same_origin',
    requiresExplicitConfig: false,
    isLoopbackHttp: false,
    isInsecureRemoteHttp: false,
  }
}
