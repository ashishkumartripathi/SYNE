/**
 * Offline-persisted downloadable ASL and ISL language library manager and
 * categorized Everyday Conversation Library for Syne.
 *
 * ASL and ISL namespaces remain strictly isolated and honestly disclose their
 * validation tier (prototype starter vs future linguistically validated packs).
 */

export type LanguageCode = 'asl' | 'isl'

export type LibraryInstallStatus =
  | 'not_installed'
  | 'downloading'
  | 'paused'
  | 'verifying'
  | 'installed'
  | 'error'

export type ValidationTier =
  | 'prototype_core_starter'
  | 'community_cohort_pending'
  | 'linguistically_validated'

export interface LanguageLibraryEntry {
  id: string
  languageCode: LanguageCode
  name: string
  version: string
  sizeBytes: number
  sha256: string
  builtInStarter: boolean
  validationTier: ValidationTier
  scopeDisclosure: string
  status: LibraryInstallStatus
  progress: number
  bytesDownloaded: number
  errorMessage: string | null
  installedAt: string | null
}

export interface EverydayPhrase {
  id: string
  category: 'Greetings' | 'Requests' | 'Responses' | 'Emergency'
  text: string
}

export const EVERYDAY_PHRASES: readonly EverydayPhrase[] = [
  { id: 'greet_hello', category: 'Greetings', text: 'Hello, nice to meet you.' },
  { id: 'greet_thank', category: 'Responses', text: 'Thank you.' },
  { id: 'req_help', category: 'Requests', text: 'Could you please help me?' },
  { id: 'req_repeat', category: 'Requests', text: 'Please repeat that slowly.' },
  { id: 'resp_yes', category: 'Responses', text: 'Yes, I agree.' },
  { id: 'resp_no', category: 'Responses', text: 'No, thank you.' },
  { id: 'emerg_assist', category: 'Emergency', text: 'I need medical assistance.' },
]

export const LIBRARIES_STORAGE_KEY = 'syne.language_libraries.v1'
export const ACTIVE_LANGUAGE_STORAGE_KEY = 'syne.active_language.v1'
export const HINT_DISMISSED_STORAGE_KEY = 'syne.onboarding_hint_dismissed.v1'

export function createDefaultLanguageCatalog(): LanguageLibraryEntry[] {
  return [
    {
      id: 'asl-starter-v1',
      languageCode: 'asl',
      name: 'American Sign Language (ASL)',
      version: '1.0.0',
      sizeBytes: 7_820_000,
      sha256: '8e092497e197f565ec91b92e8dceb1c9ec9c84f75c0956c874045d02515fb627',
      builtInStarter: true,
      validationTier: 'prototype_core_starter',
      scopeDisclosure:
        'Includes the offline 12-pose static starter vocabulary. Full continuous ASL grammar & vocabulary pack will ship as a future validated download.',
      status: 'installed',
      progress: 100,
      bytesDownloaded: 7_820_000,
      errorMessage: null,
      installedAt: '2026-12-07T00:00:00Z',
    },
    {
      id: 'isl-foundation-v1',
      languageCode: 'isl',
      name: 'Indian Sign Language (ISL)',
      version: '1.0.0-alpha',
      sizeBytes: 18_400_000,
      sha256: '1bac47cbfeba9aaea9aea5a9e1132c7f2d977f2e24d2f3c0dd1260d0648fc055',
      builtInStarter: false,
      validationTier: 'community_cohort_pending',
      scopeDisclosure:
        'Separate ISL namespace. Optional downloadable foundation library; requires multi-signer ISL validation before complete language claims.',
      status: 'not_installed',
      progress: 0,
      bytesDownloaded: 0,
      errorMessage: null,
      installedAt: null,
    },
  ]
}

export async function computeSha256Hex(data: Uint8Array): Promise<string> {
  const copy = new Uint8Array(data.byteLength)
  copy.set(data)
  if (typeof globalThis.crypto?.subtle !== 'undefined') {
    const digest = await globalThis.crypto.subtle.digest('SHA-256', copy.buffer)
    return Array.from(new Uint8Array(digest))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('')
  }
  throw new Error('SHA-256 verification requires WebCrypto crypto.subtle support.')
}

export class LanguageLibraryManager {
  private entries: Map<string, LanguageLibraryEntry> = new Map()
  private activeLanguage: LanguageCode = 'asl'

  constructor(private readonly storage: Storage | null = typeof window !== 'undefined' ? window.localStorage : null) {
    this.load()
  }

  private load(): void {
    const defaults = createDefaultLanguageCatalog()
    this.entries = new Map(defaults.map((e) => [e.id, { ...e }]))

    if (!this.storage) return
    try {
      const savedLang = this.storage.getItem(ACTIVE_LANGUAGE_STORAGE_KEY)
      if (savedLang === 'asl' || savedLang === 'isl') {
        this.activeLanguage = savedLang
      }
      const raw = this.storage.getItem(LIBRARIES_STORAGE_KEY)
      if (raw) {
        const parsed = JSON.parse(raw) as Partial<LanguageLibraryEntry>[]
        for (const item of parsed) {
          if (item.id && this.entries.has(item.id)) {
            const base = this.entries.get(item.id)!
            this.entries.set(item.id, {
              ...base,
              status: item.status ?? base.status,
              progress: typeof item.progress === 'number' ? item.progress : base.progress,
              bytesDownloaded:
                typeof item.bytesDownloaded === 'number' ? item.bytesDownloaded : base.bytesDownloaded,
              errorMessage: item.errorMessage ?? null,
              installedAt: item.installedAt ?? base.installedAt,
            })
          }
        }
      }
    } catch {
      // Fall back safely to defaults on malformed storage
    }
  }

  private persist(): void {
    if (!this.storage) return
    try {
      this.storage.setItem(ACTIVE_LANGUAGE_STORAGE_KEY, this.activeLanguage)
      this.storage.setItem(LIBRARIES_STORAGE_KEY, JSON.stringify(this.list()))
    } catch {
      // Ignore storage quota errors
    }
  }

  list(): LanguageLibraryEntry[] {
    return Array.from(this.entries.values()).map((e) => ({ ...e }))
  }

  get(id: string): LanguageLibraryEntry | null {
    const found = this.entries.get(id)
    return found ? { ...found } : null
  }

  getActiveLanguage(): LanguageCode {
    return this.activeLanguage
  }

  switchActiveLanguage(code: LanguageCode): LanguageCode {
    this.activeLanguage = code
    this.persist()
    return this.activeLanguage
  }

  beginDownload(id: string): LanguageLibraryEntry {
    const item = this.entries.get(id)
    if (!item) throw new Error(`Unknown library ${id}`)
    const next: LanguageLibraryEntry = {
      ...item,
      status: 'downloading',
      errorMessage: null,
      progress: item.status === 'paused' ? item.progress : 0,
      bytesDownloaded: item.status === 'paused' ? item.bytesDownloaded : 0,
    }
    this.entries.set(id, next)
    this.persist()
    return { ...next }
  }

  advanceProgress(id: string, bytesDownloaded: number): LanguageLibraryEntry {
    const item = this.entries.get(id)
    if (!item) throw new Error(`Unknown library ${id}`)
    const clamped = Math.max(0, Math.min(item.sizeBytes, bytesDownloaded))
    const pct = item.sizeBytes > 0 ? Math.min(99, Math.round((clamped / item.sizeBytes) * 100)) : 99
    const next: LanguageLibraryEntry = {
      ...item,
      status: 'downloading',
      bytesDownloaded: clamped,
      progress: pct,
    }
    this.entries.set(id, next)
    this.persist()
    return { ...next }
  }

  pauseDownload(id: string): LanguageLibraryEntry {
    const item = this.entries.get(id)
    if (!item) throw new Error(`Unknown library ${id}`)
    const next: LanguageLibraryEntry = {
      ...item,
      status: 'paused',
    }
    this.entries.set(id, next)
    this.persist()
    return { ...next }
  }

  resumeDownload(id: string): LanguageLibraryEntry {
    const item = this.entries.get(id)
    if (!item) throw new Error(`Unknown library ${id}`)
    if (item.status !== 'paused' && item.status !== 'error') {
      throw new Error(`Library ${id} is not paused or failed.`)
    }
    const next: LanguageLibraryEntry = {
      ...item,
      status: 'downloading',
      errorMessage: null,
    }
    this.entries.set(id, next)
    this.persist()
    return { ...next }
  }

  cancelDownload(id: string): LanguageLibraryEntry {
    const item = this.entries.get(id)
    if (!item) throw new Error(`Unknown library ${id}`)
    const next: LanguageLibraryEntry = {
      ...item,
      status: item.builtInStarter ? 'installed' : 'not_installed',
      progress: item.builtInStarter ? 100 : 0,
      bytesDownloaded: item.builtInStarter ? item.sizeBytes : 0,
      errorMessage: null,
    }
    this.entries.set(id, next)
    this.persist()
    return { ...next }
  }

  failDownload(id: string, message: string): LanguageLibraryEntry {
    const item = this.entries.get(id)
    if (!item) throw new Error(`Unknown library ${id}`)
    const next: LanguageLibraryEntry = {
      ...item,
      status: 'error',
      errorMessage: message,
    }
    this.entries.set(id, next)
    this.persist()
    return { ...next }
  }

  async verifyAndInstall(
    id: string,
    payload: Uint8Array,
    expectedSha256?: string,
  ): Promise<LanguageLibraryEntry> {
    const item = this.entries.get(id)
    if (!item) throw new Error(`Unknown library ${id}`)

    this.entries.set(id, { ...item, status: 'verifying', errorMessage: null })
    const actualHash = await computeSha256Hex(payload)
    const targetHash = (expectedSha256 ?? item.sha256).toLowerCase()

    if (actualHash !== targetHash) {
      const failed: LanguageLibraryEntry = {
        ...item,
        status: 'error',
        errorMessage: 'Integrity check failed (SHA-256 mismatch). Existing packs were left untouched.',
      }
      this.entries.set(id, failed)
      this.persist()
      return { ...failed }
    }

    const installed: LanguageLibraryEntry = {
      ...item,
      status: 'installed',
      progress: 100,
      bytesDownloaded: payload.byteLength,
      errorMessage: null,
      installedAt: new Date().toISOString(),
    }
    this.entries.set(id, installed)
    this.persist()
    return { ...installed }
  }

  removeLibrary(id: string): LanguageLibraryEntry {
    const item = this.entries.get(id)
    if (!item) throw new Error(`Unknown library ${id}`)
    if (item.builtInStarter) {
      throw new Error('Built-in offline starter pack cannot be removed cleanly without breaking fallback.')
    }
    const removed: LanguageLibraryEntry = {
      ...item,
      status: 'not_installed',
      progress: 0,
      bytesDownloaded: 0,
      errorMessage: null,
      installedAt: null,
    }
    this.entries.set(id, removed)
    if (this.activeLanguage === item.languageCode) {
      this.activeLanguage = 'asl'
    }
    this.persist()
    return { ...removed }
  }
}
