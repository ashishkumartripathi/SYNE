import { detectPlatformKind } from '../platform'
import type { DpapiVaultEnvelope, SecureCredentialVault } from './types'

function hasTauriInternals(): boolean {
  if (typeof window === 'undefined') return false
  const win = window as unknown as { __TAURI_INTERNALS__?: unknown }
  return Boolean(win.__TAURI_INTERNALS__)
}

export class TauriDpapiVault implements SecureCredentialVault {
  readonly storageKind = 'windows_dpapi' as const

  async load(): Promise<DpapiVaultEnvelope | null> {
    if (!hasTauriInternals()) return null
    const { invoke } = await import('@tauri-apps/api/core')
    return (await invoke<DpapiVaultEnvelope | null>('auth_load_vault')) ?? null
  }

  async save(envelope: DpapiVaultEnvelope): Promise<void> {
    if (!hasTauriInternals()) return
    const { invoke } = await import('@tauri-apps/api/core')
    await invoke('auth_store_vault', { envelope })
  }

  async clear(): Promise<void> {
    if (!hasTauriInternals()) return
    const { invoke } = await import('@tauri-apps/api/core')
    await invoke('auth_clear_vault')
  }
}

/**
 * Web browser fallback holds credentials strictly in JS memory (never localStorage/sessionStorage),
 * avoiding persistent plaintext token exposure in WebView storage.
 */
export class MemoryCredentialVault implements SecureCredentialVault {
  readonly storageKind = 'memory_only' as const
  private current: DpapiVaultEnvelope | null = null

  async load(): Promise<DpapiVaultEnvelope | null> {
    return this.current
  }

  async save(envelope: DpapiVaultEnvelope): Promise<void> {
    this.current = { ...envelope }
  }

  async clear(): Promise<void> {
    this.current = null
  }
}

export function createDefaultCredentialVault(): SecureCredentialVault {
  if (detectPlatformKind() === 'windows_tauri' && hasTauriInternals()) {
    return new TauriDpapiVault()
  }
  return new MemoryCredentialVault()
}
