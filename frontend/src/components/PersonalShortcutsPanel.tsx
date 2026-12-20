import { useRef, useState } from 'react'
import {
  detectShortcutCollisions,
  extractSignatureFromFrames,
  type GestureSignatureDescriptor,
  type PersonalShortcutRecord,
  type ShortcutCollisionWarning,
  type ShortcutPriority,
} from '../shortcuts/personalShortcuts'
import type { LocalDetectedHandInput } from '../recognition/localClassifiers'

interface PersonalShortcutsPanelProps {
  open: boolean
  shortcuts: PersonalShortcutRecord[]
  latestHands: LocalDetectedHandInput[]
  onClose: () => void
  onSaveShortcut: (input: {
    id?: string
    phrase: string
    category?: string
    priority: ShortcutPriority
    signature: GestureSignatureDescriptor
  }) => Promise<{ record: PersonalShortcutRecord; collisions: ShortcutCollisionWarning[] }>
  onUpdateShortcut: (id: string, phrase: string, priority: ShortcutPriority) => Promise<void>
  onDeleteShortcut: (id: string) => Promise<void>
  onExportJson: () => Promise<string>
  onImportJson: (raw: string) => Promise<{ importedCount: number; collisions: ShortcutCollisionWarning[] }>
  onSpeakPhrase: (phrase: string) => void
}

export default function PersonalShortcutsPanel({
  open,
  shortcuts,
  latestHands,
  onClose,
  onSaveShortcut,
  onUpdateShortcut,
  onDeleteShortcut,
  onExportJson,
  onImportJson,
  onSpeakPhrase,
}: PersonalShortcutsPanelProps) {
  const [phrase, setPhrase] = useState('')
  const [category, setCategory] = useState('Personal')
  const [priority, setPriority] = useState<ShortcutPriority>('personal_first')
  const [capturedSig, setCapturedSig] = useState<GestureSignatureDescriptor | null>(null)
  const [collisions, setCollisions] = useState<ShortcutCollisionWarning[]>([])
  const [statusMessage, setStatusMessage] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editPhrase, setEditPhrase] = useState('')
  const [editPriority, setEditPriority] = useState<ShortcutPriority>('personal_first')
  const fileRef = useRef<HTMLInputElement>(null)

  if (!open) return null

  const handleCaptureFromLiveHand = () => {
    setErrorMessage(null)
    setStatusMessage(null)
    if (!latestHands.length) {
      setErrorMessage('Show one or both hands clearly in the camera first, then tap Capture Gesture.')
      return
    }
    try {
      const sig = extractSignatureFromFrames(
        latestHands.slice(0, 1).map((h) => ({
          landmarks: h.landmarks,
          handedness: h.handedness,
          handCount: latestHands.length,
        })),
      )
      setCapturedSig(sig)
      const detected = detectShortcutCollisions(sig, shortcuts)
      setCollisions(detected)
      setStatusMessage(
        detected.length
          ? 'Gesture captured — notice the similarity note below before saving.'
          : 'Gesture captured cleanly. Give it a phrase and save.',
      )
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Unable to capture gesture.')
    }
  }

  const handleSave = async () => {
    setErrorMessage(null)
    if (!phrase.trim()) {
      setErrorMessage('Enter the phrase you want this gesture to speak or type.')
      return
    }
    if (!capturedSig) {
      setErrorMessage('Capture your gesture from the camera first.')
      return
    }
    try {
      const res = await onSaveShortcut({
        phrase: phrase.trim(),
        category,
        priority,
        signature: capturedSig,
      })
      setPhrase('')
      setCapturedSig(null)
      setCollisions(res.collisions)
      setStatusMessage(`Saved personal shortcut: "${res.record.phrase}".`)
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Could not save shortcut.')
    }
  }

  const handleExport = async () => {
    setErrorMessage(null)
    try {
      const json = await onExportJson()
      const blob = new Blob([json], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'syne-personal-shortcuts.json'
      a.click()
      URL.revokeObjectURL(url)
      setStatusMessage('Exported encrypted backup JSON with checksum verification.')
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Export failed.')
    }
  }

  const handleImportFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setErrorMessage(null)
    try {
      const text = await file.text()
      const res = await onImportJson(text)
      setCollisions(res.collisions)
      setStatusMessage(`Imported ${res.importedCount} shortcut(s).`)
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Import failed checksum validation.')
    } finally {
      e.target.value = ''
    }
  }

  return (
    <section
      id="personal-shortcuts-panel"
      aria-label="My personal gesture shortcuts"
      className="mb-4 rounded-xl2 border border-line bg-surface p-4 shadow-sm sm:p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-brand-700">
            Personal shortcuts · Local encrypted vault
          </span>
          <h2 className="mt-0.5 text-base font-semibold text-ink">
            My Gestures
          </h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            Create custom gesture-to-phrase shortcuts stored privately on this device, separate from ASL and ISL dictionaries.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleExport()}
            className="btn-quiet border border-line bg-paper !px-3 !py-1 !text-xs"
          >
            Export
          </button>
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            className="btn-quiet border border-line bg-paper !px-3 !py-1 !text-xs"
          >
            Import
          </button>
          <input
            ref={fileRef}
            type="file"
            accept="application/json,.json"
            onChange={(e) => void handleImportFile(e)}
            className="hidden"
          />
          <button
            type="button"
            onClick={onClose}
            className="btn-quiet border border-line bg-paper !px-3 !py-1 !text-xs"
          >
            Close
          </button>
        </div>
      </div>

      {/* Create form */}
      <div className="mt-4 rounded-xl border border-line bg-paper p-3.5">
        <p className="text-xs font-semibold text-ink">Add a personal shortcut</p>
        <div className="mt-2.5 grid gap-3 sm:grid-cols-2">
          <label className="text-xs text-ink-muted">
            Phrase to speak or insert
            <input
              type="text"
              value={phrase}
              onChange={(e) => setPhrase(e.target.value)}
              placeholder="e.g., Please give me a moment."
              className="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink"
            />
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs text-ink-muted">
              Group
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs text-ink"
              >
                <option value="Personal">Personal</option>
                <option value="Introductions">Introductions</option>
                <option value="Assistance">Assistance</option>
                <option value="Work">Work</option>
              </select>
            </label>
            <label className="text-xs text-ink-muted">
              Priority if similar
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value as ShortcutPriority)}
                className="mt-1 w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs text-ink"
              >
                <option value="personal_first">My shortcut wins</option>
                <option value="language_first">ASL / ISL sign wins</option>
              </select>
            </label>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleCaptureFromLiveHand}
            className="btn-quiet border border-brand-500 bg-surface !px-3 !py-1.5 !text-xs text-brand-700"
          >
            {capturedSig ? 'Re-capture live gesture' : 'Capture gesture from camera'}
          </button>
          <button
            type="button"
            onClick={() => void handleSave()}
            className="btn-accent !px-3.5 !py-1.5 !text-xs"
          >
            Save Shortcut
          </button>
          {capturedSig && (
            <span className="font-mono text-[10.5px] text-ok">
              Ready · {capturedSig.handCount}-hand {capturedSig.isDynamic ? 'dynamic' : 'pose'}
            </span>
          )}
        </div>

        {collisions.map((c, idx) => (
          <p
            key={`${c.targetId}-${idx}`}
            role="status"
            className="mt-2 rounded-lg border border-warn/40 bg-warn/10 px-3 py-1.5 text-xs text-ink"
          >
            {c.message}
          </p>
        ))}
        {errorMessage && (
          <p role="alert" className="mt-2 text-xs text-danger">
            {errorMessage}
          </p>
        )}
        {statusMessage && (
          <p role="status" className="mt-2 text-xs text-ok">
            {statusMessage}
          </p>
        )}
      </div>

      {/* Saved shortcuts list */}
      <div className="mt-3 space-y-2">
        {shortcuts.length === 0 ? (
          <p className="rounded-xl border border-dashed border-line bg-paper px-3.5 py-4 text-center text-xs text-ink-muted">
            No personal shortcuts saved yet. Show a gesture to the camera above and bind any everyday sentence.
          </p>
        ) : (
          shortcuts.map((sc) => (
            <div
              key={sc.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-paper px-3.5 py-2.5"
            >
              {editingId === sc.id ? (
                <div className="flex flex-1 flex-wrap items-center gap-2">
                  <input
                    type="text"
                    value={editPhrase}
                    onChange={(e) => setEditPhrase(e.target.value)}
                    className="min-w-[180px] flex-1 rounded-lg border border-line bg-surface px-2.5 py-1 text-xs text-ink"
                  />
                  <select
                    value={editPriority}
                    onChange={(e) => setEditPriority(e.target.value as ShortcutPriority)}
                    className="rounded-lg border border-line bg-surface px-2 py-1 text-xs text-ink"
                  >
                    <option value="personal_first">Shortcut priority</option>
                    <option value="language_first">ASL/ISL priority</option>
                  </select>
                  <button
                    type="button"
                    onClick={async () => {
                      await onUpdateShortcut(sc.id, editPhrase, editPriority)
                      setEditingId(null)
                    }}
                    className="btn-accent !px-3 !py-1 !text-xs"
                  >
                    Save
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditingId(null)}
                    className="btn-quiet border border-line bg-surface !px-2.5 !py-1 !text-xs"
                  >
                    Cancel
                  </button>
                </div>
              ) : (
                <>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-ink">{sc.phrase}</p>
                    <p className="font-mono text-[10.5px] text-ink-muted">
                      {sc.category} · {sc.signature.handCount}-hand ·{' '}
                      {sc.priority === 'personal_first' ? 'My shortcut priority' : 'Standard sign priority'}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => onSpeakPhrase(sc.phrase)}
                      className="btn-quiet border border-line bg-surface !px-2.5 !py-1 !text-xs"
                    >
                      Test speak
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setEditingId(sc.id)
                        setEditPhrase(sc.phrase)
                        setEditPriority(sc.priority)
                      }}
                      className="btn-quiet border border-line bg-surface !px-2.5 !py-1 !text-xs"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => void onDeleteShortcut(sc.id)}
                      className="btn-quiet border border-line bg-surface !px-2.5 !py-1 !text-xs text-danger"
                    >
                      Delete
                    </button>
                  </div>
                </>
              )}
            </div>
          ))
        )}
      </div>
    </section>
  )
}
