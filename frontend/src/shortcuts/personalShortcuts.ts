import {
  extractLandmarkFeatures,
  LandmarkValidationError,
  type NormalizedHandFeatures,
} from '../recognition/landmarkFeatures'
import { CORE_LANDMARK_SPECS, LandmarkCoreLocalClassifier } from '../recognition/localClassifiers'

export type ShortcutPriority = 'personal_first' | 'language_first'

export interface GestureSignatureDescriptor {
  version: 1
  handCount: 1 | 2
  isDynamic: boolean
  featureVector: number[] // 79-dim normalized primary hand shape centroid
  motionMagnitude: number
}

export interface PersonalShortcutRecord {
  id: string
  phrase: string
  category: string
  priority: ShortcutPriority
  signature: GestureSignatureDescriptor
  createdAt: string
  updatedAt: string
}

export interface ShortcutCollisionWarning {
  targetType: 'standardized_sign' | 'personal_shortcut'
  targetId: string
  targetLabel: string
  similarity: number
  message: string
}

export interface PersonalShortcutExportBundle {
  schema: 'syne.personal_shortcuts.v1'
  exportedAt: string
  checksumSha256: string
  shortcuts: PersonalShortcutRecord[]
}

const VAULT_STORAGE_KEY = 'syne.personal_shortcuts.vault.v1'
const VAULT_KEY_STORAGE = 'syne.personal_shortcuts.key.v1'
const LEGACY_FALLBACK_SALT = 'syne.local.shortcuts.aesgcm.v1'

export function cosineSimilarity(a: readonly number[], b: readonly number[]): number {
  const len = Math.min(a.length, b.length)
  if (len === 0) return 0
  let dot = 0
  let normA = 0
  let normB = 0
  for (let i = 0; i < len; i += 1) {
    dot += a[i] * b[i]
    normA += a[i] * a[i]
    normB += b[i] * b[i]
  }
  const denom = Math.sqrt(normA) * Math.sqrt(normB)
  if (denom < 1e-8) return 0
  return dot / denom
}

async function computeHexSha256(text: string): Promise<string> {
  const bytes = new TextEncoder().encode(text)
  if (typeof globalThis.crypto?.subtle !== 'undefined') {
    const digest = await globalThis.crypto.subtle.digest('SHA-256', bytes)
    return Array.from(new Uint8Array(digest))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('')
  }
  throw new Error('WebCrypto SHA-256 unavailable for shortcut integrity verification.')
}

function toBase64(bytes: Uint8Array): string {
  let bin = ''
  for (let i = 0; i < bytes.length; i += 1) bin += String.fromCharCode(bytes[i])
  return btoa(bin)
}

function fromBase64(b64: string): Uint8Array {
  const bin = atob(b64)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i += 1) out[i] = bin.charCodeAt(i)
  return out
}

async function getOrCreateAesKey(): Promise<CryptoKey> {
  const subtle = globalThis.crypto?.subtle
  if (!subtle) {
    throw new Error('WebCrypto subtle API unavailable for encrypted shortcut vault.')
  }
  let rawKeyB64: string | null = null
  try {
    rawKeyB64 = window.localStorage.getItem(VAULT_KEY_STORAGE)
  } catch {
    rawKeyB64 = null
  }
  if (!rawKeyB64) {
    const raw = new Uint8Array(32)
    globalThis.crypto.getRandomValues(raw)
    rawKeyB64 = toBase64(raw)
    try {
      window.localStorage.setItem(VAULT_KEY_STORAGE, rawKeyB64)
    } catch {
      // Ephemeral in-memory fallback when storage quota locked
    }
  }
  const keyBytes = fromBase64(rawKeyB64)
  const keyBuf = keyBytes.buffer.slice(keyBytes.byteOffset, keyBytes.byteOffset + keyBytes.byteLength) as ArrayBuffer
  return subtle.importKey('raw', keyBuf, { name: 'AES-GCM' }, false, ['encrypt', 'decrypt'])
}

export async function encryptShortcutPayload(records: readonly PersonalShortcutRecord[]): Promise<string> {
  const key = await getOrCreateAesKey()
  const iv = new Uint8Array(12)
  globalThis.crypto.getRandomValues(iv)
  const plaintext = new TextEncoder().encode(JSON.stringify({ salt: LEGACY_FALLBACK_SALT, records }))
  const cipherBuf = await globalThis.crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, plaintext)
  return `syne.aesgcm.v1:${toBase64(iv)}:${toBase64(new Uint8Array(cipherBuf))}`
}

export async function decryptShortcutPayload(envelope: string): Promise<PersonalShortcutRecord[] | null> {
  if (!envelope.startsWith('syne.aesgcm.v1:')) return null
  const parts = envelope.split(':')
  if (parts.length !== 3) return null
  try {
    const ivBytes = fromBase64(parts[1])
    const ctBytes = fromBase64(parts[2])
    const key = await getOrCreateAesKey()
    const ivBuf = ivBytes.buffer.slice(ivBytes.byteOffset, ivBytes.byteOffset + ivBytes.byteLength) as ArrayBuffer
    const ctBuf = ctBytes.buffer.slice(ctBytes.byteOffset, ctBytes.byteOffset + ctBytes.byteLength) as ArrayBuffer
    const plainBuf = await globalThis.crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: new Uint8Array(ivBuf) },
      key,
      ctBuf,
    )
    const parsed = JSON.parse(new TextDecoder().decode(plainBuf)) as { records?: PersonalShortcutRecord[] }
    if (!Array.isArray(parsed.records)) return null
    return parsed.records
  } catch {
    return null
  }
}

export function extractSignatureFromFrames(
  frames: ReadonlyArray<{
    landmarks: readonly (readonly [number, number, number])[]
    handedness: 'Left' | 'Right'
    handCount?: number
    aspectRatio?: number
  }>,
): GestureSignatureDescriptor {
  if (!frames.length) {
    throw new LandmarkValidationError('Record at least one valid hand frame to save a shortcut.')
  }
  const vecs: number[][] = []
  const wrists: Array<[number, number]> = []
  let maxHands: 1 | 2 = 1

  for (const frame of frames) {
    const feats = extractLandmarkFeatures(frame.landmarks, frame.handedness, frame.aspectRatio ?? 1.0)
    vecs.push([...feats.featureVector])
    const w = frame.landmarks[0]
    wrists.push([w[0], w[1]])
    if ((frame.handCount ?? 1) >= 2) maxHands = 2
  }

  const dim = vecs[0].length
  const centroid = new Array<number>(dim).fill(0)
  for (const v of vecs) {
    for (let i = 0; i < dim; i += 1) centroid[i] += v[i] / vecs.length
  }

  let totalDisp = 0
  for (let i = 1; i < wrists.length; i += 1) {
    const dx = wrists[i][0] - wrists[i - 1][0]
    const dy = wrists[i][1] - wrists[i - 1][1]
    totalDisp += Math.hypot(dx, dy)
  }

  return {
    version: 1,
    handCount: maxHands,
    isDynamic: totalDisp >= 0.08,
    featureVector: centroid.map((n) => Number(n.toFixed(6))),
    motionMagnitude: Number(totalDisp.toFixed(4)),
  }
}

export function detectShortcutCollisions(
  signature: GestureSignatureDescriptor,
  existingShortcuts: readonly PersonalShortcutRecord[],
  ignoreShortcutId?: string,
): ShortcutCollisionWarning[] {
  const warnings: ShortcutCollisionWarning[] = []
  const classifier = new LandmarkCoreLocalClassifier(0.60, 0.12)

  // Check against built-in ASL/standard baseline shapes using exact 79-dim feature layout
  if (signature.featureVector.length === 79) {
    const v = signature.featureVector
    const fakeNormalized: NormalizedHandFeatures = {
      rawLandmarks: [],
      canonicalCoords: [],
      palmSize: 0.2,
      handedness: 'Right',
      bboxNorm: [0.3, 0.3, 0.7, 0.7],
      bboxArea: 0.16,
      edgeClipped: false,
      tiltCos: v[78] ?? 1.0,
      tiltSin: 0.0,
      palmNormal: [0, 0, -1],
      fingerExtension: {
        thumb: v[63] ?? 0.5,
        index: v[64] ?? 0.5,
        middle: v[65] ?? 0.5,
        ring: v[66] ?? 0.5,
        pinky: v[67] ?? 0.5,
      },
      fingerStraightness: {
        thumb: v[68] ?? 0.5,
        index: v[69] ?? 0.5,
        middle: v[70] ?? 0.5,
        ring: v[71] ?? 0.5,
        pinky: v[72] ?? 0.5,
      },
      thumbVerticalScore: v[73] ?? 0,
      thumbOutRatio: v[74] ?? 0.4,
      thumbIndexPinchRatio: v[75] ?? 0.5,
      indexMiddleSepRatio: v[76] ?? 0.2,
      fingerSpreadRatio: v[77] ?? 0.3,
      featureVector: v,
    }
    const coreOut = classifier.predict(fakeNormalized)
    if (!coreOut.rejected && coreOut.gestureId) {
      const spec = CORE_LANDMARK_SPECS[coreOut.gestureId]
      warnings.push({
        targetType: 'standardized_sign',
        targetId: coreOut.gestureId,
        targetLabel: spec ? `${spec.label} (${spec.display.trim() || 'Space'})` : coreOut.gestureId,
        similarity: coreOut.confidence,
        message: `Similar to standard sign "${spec?.label ?? coreOut.gestureId}". Choose whether your shortcut takes priority.`,
      })
    }
  }

  for (const item of existingShortcuts) {
    if (ignoreShortcutId && item.id === ignoreShortcutId) continue
    const sim = cosineSimilarity(signature.featureVector, item.signature.featureVector)
    if (sim >= 0.90 && signature.handCount === item.signature.handCount) {
      warnings.push({
        targetType: 'personal_shortcut',
        targetId: item.id,
        targetLabel: item.phrase,
        similarity: Number(sim.toFixed(4)),
        message: `Very close to your existing shortcut "${item.phrase}".`,
      })
    }
  }
  return warnings
}

export interface ShortcutMatchResult {
  matched: boolean
  shortcut: PersonalShortcutRecord | null
  similarity: number
}

export function matchPersonalShortcut(
  featureVector: readonly number[],
  handCount: number,
  shortcuts: readonly PersonalShortcutRecord[],
  minSimilarity = 0.92,
): ShortcutMatchResult {
  let best: PersonalShortcutRecord | null = null
  let bestSim = 0
  for (const sc of shortcuts) {
    if (sc.signature.handCount > handCount) continue
    const sim = cosineSimilarity(featureVector, sc.signature.featureVector)
    if (sim > bestSim) {
      bestSim = sim
      best = sc
    }
  }
  if (!best || bestSim < minSimilarity) {
    return { matched: false, shortcut: null, similarity: Number(bestSim.toFixed(4)) }
  }
  return { matched: true, shortcut: best, similarity: Number(bestSim.toFixed(4)) }
}

export class PersonalShortcutStore {
  private records: PersonalShortcutRecord[] = []

  async load(): Promise<PersonalShortcutRecord[]> {
    try {
      const raw = window.localStorage.getItem(VAULT_STORAGE_KEY)
      if (!raw) {
        this.records = []
        return []
      }
      const decrypted = await decryptShortcutPayload(raw)
      this.records = decrypted ?? []
      return [...this.records]
    } catch {
      this.records = []
      return []
    }
  }

  list(): PersonalShortcutRecord[] {
    return [...this.records]
  }

  private async persist(): Promise<void> {
    const encrypted = await encryptShortcutPayload(this.records)
    try {
      window.localStorage.setItem(VAULT_STORAGE_KEY, encrypted)
    } catch {
      // ignore storage quota errors gracefully
    }
  }

  async saveShortcut(input: {
    id?: string
    phrase: string
    category?: string
    priority?: ShortcutPriority
    signature: GestureSignatureDescriptor
  }): Promise<{ record: PersonalShortcutRecord; collisions: ShortcutCollisionWarning[] }> {
    const trimmed = input.phrase.trim()
    if (!trimmed) {
      throw new Error('Please enter the phrase this gesture should say.')
    }
    const now = new Date().toISOString()
    const id = input.id ?? `sc_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`
    const collisions = detectShortcutCollisions(input.signature, this.records, id)
    const existingIdx = this.records.findIndex((r) => r.id === id)
    const record: PersonalShortcutRecord = {
      id,
      phrase: trimmed.slice(0, 160),
      category: (input.category ?? 'Personal').trim() || 'Personal',
      priority: input.priority ?? 'personal_first',
      signature: input.signature,
      createdAt: existingIdx >= 0 ? this.records[existingIdx].createdAt : now,
      updatedAt: now,
    }
    if (existingIdx >= 0) {
      this.records[existingIdx] = record
    } else {
      this.records = [record, ...this.records]
    }
    await this.persist()
    return { record, collisions }
  }

  async updatePhraseAndPriority(id: string, phrase: string, priority: ShortcutPriority): Promise<PersonalShortcutRecord | null> {
    const idx = this.records.findIndex((r) => r.id === id)
    if (idx < 0) return null
    const updated: PersonalShortcutRecord = {
      ...this.records[idx],
      phrase: phrase.trim().slice(0, 160) || this.records[idx].phrase,
      priority,
      updatedAt: new Date().toISOString(),
    }
    this.records[idx] = updated
    await this.persist()
    return updated
  }

  async remove(id: string): Promise<boolean> {
    const before = this.records.length
    this.records = this.records.filter((r) => r.id !== id)
    if (this.records.length !== before) {
      await this.persist()
      return true
    }
    return false
  }

  async exportBundle(): Promise<PersonalShortcutExportBundle> {
    const canonical = JSON.stringify(this.records)
    const checksumSha256 = await computeHexSha256(canonical)
    return {
      schema: 'syne.personal_shortcuts.v1',
      exportedAt: new Date().toISOString(),
      checksumSha256,
      shortcuts: [...this.records],
    }
  }

  async importBundle(rawJson: string): Promise<{ importedCount: number; collisions: ShortcutCollisionWarning[] }> {
    const parsed = JSON.parse(rawJson) as Partial<PersonalShortcutExportBundle>
    if (parsed.schema !== 'syne.personal_shortcuts.v1' || !Array.isArray(parsed.shortcuts)) {
      throw new Error('Unrecognized personal shortcuts backup format.')
    }
    if (!parsed.checksumSha256) {
      throw new Error('Shortcut backup missing integrity checksum.')
    }
    const expected = await computeHexSha256(JSON.stringify(parsed.shortcuts))
    if (expected !== parsed.checksumSha256.toLowerCase()) {
      throw new Error('Shortcut backup checksum mismatch — file may be altered or corrupted.')
    }
    const collisions: ShortcutCollisionWarning[] = []
    let importedCount = 0
    for (const item of parsed.shortcuts) {
      if (
        !item?.id ||
        !item?.phrase ||
        !item?.signature ||
        !Array.isArray(item.signature.featureVector) ||
        item.signature.featureVector.length !== 79
      ) {
        continue
      }
      collisions.push(...detectShortcutCollisions(item.signature, this.records, item.id))
      const idx = this.records.findIndex((r) => r.id === item.id)
      if (idx >= 0) this.records[idx] = item
      else this.records = [item, ...this.records]
      importedCount += 1
    }
    await this.persist()
    return { importedCount, collisions }
  }
}
