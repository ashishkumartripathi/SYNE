import { useState } from 'react'
import {
  EVERYDAY_PHRASES,
  type LanguageCode,
  type LanguageLibraryEntry,
} from '../libraries/languageLibraries'

interface LanguagePanelProps {
  open: boolean
  activeLanguage: LanguageCode
  libraries: LanguageLibraryEntry[]
  onClose: () => void
  onSwitchLanguage: (code: LanguageCode) => void
  onDownload: (id: string) => void
  onPause: (id: string) => void
  onResume: (id: string) => void
  onCancel: (id: string) => void
  onRemove: (id: string) => void
}

function formatMb(bytes: number): string {
  return `${(bytes / 1_000_000).toFixed(1)} MB`
}

export function LanguageLibraryPanel({
  open,
  activeLanguage,
  libraries,
  onClose,
  onSwitchLanguage,
  onDownload,
  onPause,
  onResume,
  onCancel,
  onRemove,
}: LanguagePanelProps) {
  if (!open) return null

  return (
    <section
      id="language-library-panel"
      aria-label="Sign language libraries"
      className="mb-4 rounded-xl2 border border-line bg-surface p-4 shadow-sm sm:p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-brand-700">
            Language libraries (Offline-capable)
          </span>
          <h2 className="mt-0.5 text-base font-semibold text-ink">
            Independent ASL &amp; ISL Packages
          </h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            ASL and ISL are managed separately. Installed packs run locally without internet or an account.
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="btn-quiet border border-line bg-paper !px-3 !py-1 !text-xs"
        >
          Close
        </button>
      </div>

      <div className="mt-3 grid gap-3 md:grid-cols-2">
        {libraries.map((lib) => {
          const isActive = activeLanguage === lib.languageCode
          const isInstalled = lib.status === 'installed'
          return (
            <div
              key={lib.id}
              className={`rounded-xl border p-3.5 ${
                isActive ? 'border-brand-500 bg-brand-50/40' : 'border-line bg-paper'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-ink">{lib.name}</span>
                    {isActive && (
                      <span className="rounded-full bg-brand-500 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.08em] text-white">
                        Active
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 font-mono text-[10.5px] text-ink-muted">
                    v{lib.version} · {formatMb(lib.sizeBytes)} ·{' '}
                    {isInstalled ? 'Installed offline' : lib.status.replace('_', ' ')}
                  </p>
                </div>

                {isInstalled && !isActive && (
                  <button
                    type="button"
                    onClick={() => onSwitchLanguage(lib.languageCode)}
                    className="btn-quiet border border-brand-500 bg-surface !px-3 !py-1 !text-xs text-brand-700"
                  >
                    Use {lib.languageCode.toUpperCase()}
                  </button>
                )}
              </div>

              <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">
                {lib.scopeDisclosure}
              </p>

              {lib.errorMessage && (
                <p role="alert" className="mt-2 text-xs text-danger">
                  {lib.errorMessage}
                </p>
              )}

              {(lib.status === 'downloading' || lib.status === 'paused') && (
                <div className="mt-2">
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-line">
                    <div
                      className="h-full bg-brand-500 transition-all"
                      style={{ width: `${lib.progress}%` }}
                    />
                  </div>
                  <p className="mt-1 font-mono text-[10px] text-ink-muted">
                    {lib.status === 'paused' ? 'Paused' : 'Downloading'} · {lib.progress}%
                  </p>
                </div>
              )}

              <div className="mt-3 flex flex-wrap gap-2">
                {(lib.status === 'not_installed' || lib.status === 'error') && (
                  <button
                    type="button"
                    onClick={() => onDownload(lib.id)}
                    className="btn-accent !px-3 !py-1.5 !text-xs"
                  >
                    {lib.status === 'error' ? 'Retry download' : 'Download'}
                  </button>
                )}
                {lib.status === 'downloading' && (
                  <>
                    <button
                      type="button"
                      onClick={() => onPause(lib.id)}
                      className="btn-quiet border border-line bg-surface !px-3 !py-1 !text-xs"
                    >
                      Pause
                    </button>
                    <button
                      type="button"
                      onClick={() => onCancel(lib.id)}
                      className="btn-quiet border border-line bg-surface !px-3 !py-1 !text-xs text-danger"
                    >
                      Cancel
                    </button>
                  </>
                )}
                {lib.status === 'paused' && (
                  <>
                    <button
                      type="button"
                      onClick={() => onResume(lib.id)}
                      className="btn-accent !px-3 !py-1 !text-xs"
                    >
                      Resume
                    </button>
                    <button
                      type="button"
                      onClick={() => onCancel(lib.id)}
                      className="btn-quiet border border-line bg-surface !px-3 !py-1 !text-xs text-danger"
                    >
                      Cancel
                    </button>
                  </>
                )}
                {isInstalled && !lib.builtInStarter && (
                  <button
                    type="button"
                    onClick={() => onRemove(lib.id)}
                    className="btn-quiet border border-line bg-surface !px-3 !py-1 !text-xs text-danger"
                  >
                    Remove pack
                  </button>
                )}
              </div>
            </div>
          )
        })}
      </div>
    </section>
  )
}

export function EverydayPhrasesBar({
  onSelectPhrase,
}: {
  onSelectPhrase: (phraseText: string) => void
}) {
  const [selectedCategory, setSelectedCategory] = useState<string>('All')
  const categories = ['All', 'Greetings', 'Requests', 'Responses', 'Emergency']
  const visible =
    selectedCategory === 'All'
      ? EVERYDAY_PHRASES
      : EVERYDAY_PHRASES.filter((p) => p.category === selectedCategory)

  return (
    <section
      aria-label="Everyday quick conversation phrases"
      className="card p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="label-mono">Everyday Phrases (Offline)</span>
        <div className="flex flex-wrap gap-1">
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] transition-colors ${
                selectedCategory === cat
                  ? 'border-brand-500 bg-brand-50 text-brand-700'
                  : 'border-line bg-paper text-ink-muted hover:text-ink'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>
      <div className="mt-2.5 flex flex-wrap gap-2">
        {visible.map((phrase) => (
          <button
            key={phrase.id}
            type="button"
            onClick={() => onSelectPhrase(phrase.text)}
            className="rounded-lg border border-line bg-paper px-3 py-1.5 text-left text-xs text-ink transition-colors hover:border-brand-400 hover:bg-brand-50/40"
          >
            {phrase.text}
          </button>
        ))}
      </div>
    </section>
  )
}
