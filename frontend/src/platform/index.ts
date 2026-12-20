import {
  clearSavedBackendUrl,
  detectPlatformKind,
  getBackendEndpointConfig,
  isPackagedWrapper,
  setSavedBackendUrl,
  subscribeBackendConfig,
  validateBackendUrl,
} from './config'
import type {
  CameraPermissionState,
  PlatformKind,
  PlatformLifecycleCallbacks,
  SignaryNativePlugin,
} from './types'

export * from './types'
export {
  clearSavedBackendUrl,
  detectPlatformKind,
  getBackendEndpointConfig,
  isPackagedWrapper,
  setSavedBackendUrl,
  subscribeBackendConfig,
  validateBackendUrl,
}

export function getNativePlugin(): SignaryNativePlugin | null {
  if (typeof window === 'undefined') return null
  const cap = (window as unknown as { Capacitor?: { Plugins?: { SignaryNative?: SignaryNativePlugin } } }).Capacitor
  return cap?.Plugins?.SignaryNative ?? null
}

export function getPlatformDisplayName(kind: PlatformKind = detectPlatformKind()): string {
  switch (kind) {
    case 'windows_tauri':
      return 'Windows Desktop'
    case 'android_capacitor':
      return 'Android App'
    default:
      return 'Web Browser'
  }
}

export async function ensureCameraPermission(): Promise<{ granted: boolean; status: CameraPermissionState }> {
  const plugin = getNativePlugin()
  if (plugin?.ensureCameraPermission) {
    try {
      return await plugin.ensureCameraPermission()
    } catch {
      return { granted: false, status: 'denied' }
    }
  }
  if (typeof navigator !== 'undefined' && navigator.permissions?.query) {
    try {
      const res = await navigator.permissions.query({ name: 'camera' as PermissionName })
      if (res.state === 'granted') return { granted: true, status: 'granted' }
      if (res.state === 'denied') return { granted: false, status: 'denied' }
    } catch {
      /* Firefox/WebView2 may not implement camera PermissionDescriptor */
    }
  }
  return { granted: true, status: 'prompt' }
}

export function subscribePlatformLifecycle(callbacks: PlatformLifecycleCallbacks): () => void {
  if (typeof window === 'undefined') return () => undefined

  const handleOnline = () => callbacks.onOnline?.()
  const handleOffline = () => callbacks.onOffline?.()
  const handleVisibility = () => {
    if (document.visibilityState === 'hidden') {
      callbacks.onBackground?.()
    } else if (document.visibilityState === 'visible') {
      callbacks.onForeground?.()
    }
  }
  const handlePageHide = () => callbacks.onBackground?.()

  window.addEventListener('online', handleOnline)
  window.addEventListener('offline', handleOffline)
  window.addEventListener('pagehide', handlePageHide)
  document.addEventListener('visibilitychange', handleVisibility)

  // Wire Capacitor App pause/resume if running inside Capacitor WebView without extra hard failure
  let capRemove: (() => void) | null = null
  const capApp = (
    window as unknown as {
      Capacitor?: {
        Plugins?: {
          App?: {
            addListener?: (
              event: string,
              cb: (state: { isActive: boolean }) => void,
            ) => Promise<{ remove: () => Promise<void> | void }> | { remove: () => void }
          }
        }
      }
    }
  ).Capacitor?.Plugins?.App

  if (capApp?.addListener) {
    const sub = capApp.addListener('appStateChange', ({ isActive }) => {
      if (isActive) callbacks.onForeground?.()
      else callbacks.onBackground?.()
    })
    Promise.resolve(sub)
      .then((handle) => {
        capRemove = () => {
          void handle?.remove?.()
        }
      })
      .catch(() => undefined)
  }

  return () => {
    window.removeEventListener('online', handleOnline)
    window.removeEventListener('offline', handleOffline)
    window.removeEventListener('pagehide', handlePageHide)
    document.removeEventListener('visibilitychange', handleVisibility)
    capRemove?.()
  }
}
