export type PlatformKind = 'web' | 'windows_tauri' | 'android_capacitor'

export type CameraPermissionState = 'granted' | 'denied' | 'prompt' | 'unavailable'

export interface BackendEndpointConfig {
  url: string
  source: 'same_origin' | 'env' | 'user_saved' | 'unconfigured'
  requiresExplicitConfig: boolean
  isLoopbackHttp: boolean
  isInsecureRemoteHttp: boolean
}

export interface SpeechSpeakOptions {
  rate?: number
  pitch?: number
  voiceURI?: string
  genderHint?: 'female' | 'male'
  onStart?: () => void
  onEnd?: () => void
}

export interface SignaryNativePlugin {
  ensureCameraPermission?: () => Promise<{ granted: boolean; status: CameraPermissionState }>
  checkCameraPermission?: () => Promise<{ granted: boolean; status: CameraPermissionState }>
  speak?: (opts: { text: string; rate?: number; pitch?: number }) => Promise<{ started: boolean }>
  stopSpeech?: () => Promise<void>
  isSpeechAvailable?: () => Promise<{ available: boolean }>
}

export interface PlatformLifecycleCallbacks {
  onOnline?: () => void
  onOffline?: () => void
  onBackground?: () => void
  onForeground?: () => void
}
