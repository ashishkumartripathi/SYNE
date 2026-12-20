export type SignLanguageCode = 'asl' | 'isl'
export type TokenOrigin = 'static_dwell' | 'dynamic_motion' | 'personal_shortcut' | 'manual_edit'
export type DraftAttribution = 'recognized_raw' | 'structured_linguistic_draft'

export const DEFAULT_STATIC_DWELL_MS = 1600
export const MIN_STATIC_DWELL_MS = 1000
export const MAX_STATIC_DWELL_MS = 2500

export interface SignedTokenEvent {
  tokenId: string
  gloss: string
  displayText: string
  kind: 'word' | 'letter' | 'control' | 'shortcut' | 'pause'
  origin: TokenOrigin
  confidence: number
  timestampMs: number
  language: SignLanguageCode
  uncertain?: boolean
  questionNms?: boolean
  negationNms?: boolean
  affirmationNms?: boolean
}

export interface FiveLayerTranslationResult {
  language: SignLanguageCode
  layers: {
    poseStatus: string
    completedSigns: SignedTokenEvent[]
    sequenceTokens: string[]
    linguisticClauses: string[]
    sentenceDraft: string
  }
  rawTokenSummary: string
  translatedText: string
  attribution: DraftAttribution
  confidence: number
  hasUncertainTokens: boolean
  requiresHumanConfirmation: true
  linguisticTier: 'experimental_structured_translator'
  linguisticValidated: false
}

const CORRECTION_TOKENS = new Set(['del', 'undo', 'correction', 'cancel_last'])
const WH_WORDS = new Set(['WHAT', 'WHERE', 'WHEN', 'WHO', 'WHY', 'HOW', 'WHICH'])
const PRONOUN_MAP: Record<string, string> = {
  ME: 'I',
  MYSELF: 'I',
  I: 'I',
  YOU: 'You',
  HE: 'He',
  SHE: 'She',
  WE: 'We',
  THEY: 'They',
}
const TIME_WORDS = new Set(['NOW', 'TODAY', 'TOMORROW', 'YESTERDAY', 'MORNING', 'NIGHT', 'SOON'])

export function clampStaticDwellMs(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_STATIC_DWELL_MS
  return Math.max(MIN_STATIC_DWELL_MS, Math.min(MAX_STATIC_DWELL_MS, Math.round(value)))
}

export function normalizeSequenceEvents(
  events: readonly SignedTokenEvent[],
  pauseBoundaryMs = 950,
): { resolved: SignedTokenEvent[]; clauses: SignedTokenEvent[][]; hasUncertainTokens: boolean } {
  const resolved: SignedTokenEvent[] = []
  let hasUncertainTokens = false

  for (const ev of events) {
    if (ev.uncertain) {
      hasUncertainTokens = true
      continue
    }
    const normGloss = ev.gloss.trim().toLowerCase()
    if (ev.kind === 'control' && CORRECTION_TOKENS.has(normGloss)) {
      resolved.pop()
      continue
    }
    if (ev.kind === 'control' && (normGloss === 'clear' || normGloss === 'reset')) {
      resolved.length = 0
      continue
    }
    const prev = resolved[resolved.length - 1]
    if (
      prev &&
      prev.kind !== 'letter' &&
      prev.kind !== 'pause' &&
      ev.kind !== 'letter' &&
      prev.gloss.toUpperCase() === ev.gloss.toUpperCase() &&
      ev.timestampMs - prev.timestampMs <= 450
    ) {
      continue
    }
    resolved.push(ev)
  }

  const clauses: SignedTokenEvent[][] = []
  let current: SignedTokenEvent[] = []
  let letters: SignedTokenEvent[] = []

  const flushLetters = () => {
    if (!letters.length) return
    const word = letters.map((l) => l.displayText.trim()).join('')
    const first = letters[0]
    const last = letters[letters.length - 1]
    current.push({
      tokenId: `fs_${first.tokenId}`,
      gloss: word.toUpperCase(),
      displayText: word,
      kind: 'word',
      origin: first.origin,
      confidence: Math.min(...letters.map((l) => l.confidence)),
      timestampMs: last.timestampMs,
      language: first.language,
      questionNms: letters.some((l) => Boolean(l.questionNms)),
      negationNms: letters.some((l) => Boolean(l.negationNms)),
      affirmationNms: letters.some((l) => Boolean(l.affirmationNms)),
    })
    letters = []
  }

  for (const ev of resolved) {
    if (ev.kind === 'pause') {
      flushLetters()
      if (current.length) {
        clauses.push(current)
        current = []
      }
      continue
    }
    const prev = current[current.length - 1]
    if (prev && ev.timestampMs - prev.timestampMs >= pauseBoundaryMs) {
      flushLetters()
      clauses.push(current)
      current = []
    }
    if (ev.kind === 'letter') {
      letters.push(ev)
    } else if (ev.kind === 'control' && (ev.gloss.toLowerCase() === 'space' || ev.gloss.toLowerCase() === 'l_sign')) {
      flushLetters()
    } else {
      flushLetters()
      current.push(ev)
    }
  }
  flushLetters()
  if (current.length) clauses.push(current)

  return { resolved, clauses, hasUncertainTokens }
}

function formatSentenceCase(text: string, punctuation: '.' | '?' | '!' = '.'): string {
  const cleaned = text.trim().replace(/\s+/g, ' ')
  if (!cleaned) return ''
  const cap = cleaned.charAt(0).toUpperCase() + cleaned.slice(1)
  if (/[.?!]$/.test(cap)) return cap
  return `${cap}${punctuation}`
}

function translateClauseAsl(tokens: readonly SignedTokenEvent[]): { text: string; attribution: DraftAttribution } {
  if (tokens.length === 1 && tokens[0].kind === 'shortcut') {
    return { text: formatSentenceCase(tokens[0].displayText, '.'), attribution: 'recognized_raw' }
  }
  const words = tokens.map((t) => t.displayText.trim()).filter(Boolean)
  const upper = words.map((w) => w.toUpperCase())
  const hasQ = tokens.some((t) => Boolean(t.questionNms))
  const hasNeg = tokens.some((t) => Boolean(t.negationNms))
  if (!upper.length) return { text: '', attribution: 'recognized_raw' }

  if (tokens.length === 1 && words[0].split(/\s+/).length > 1) {
    return { text: formatSentenceCase(words[0], hasQ ? '?' : '.'), attribution: 'recognized_raw' }
  }

  if (upper.length >= 2 && WH_WORDS.has(upper[upper.length - 1])) {
    const wh = upper[upper.length - 1].charAt(0) + upper[upper.length - 1].slice(1).toLowerCase()
    const rest = upper.slice(0, -1).map((w) => PRONOUN_MAP[w] ?? w.toLowerCase())
    if (rest.join(' ') === 'You name' || rest.join(' ') === 'your name') {
      return { text: `${wh} is your name?`, attribution: 'structured_linguistic_draft' }
    }
    if (rest.length === 2 && rest[0].toLowerCase() === 'you') {
      return { text: `${wh} do you ${rest[1]}?`, attribution: 'structured_linguistic_draft' }
    }
    return { text: formatSentenceCase(`${wh} ${rest.join(' ')}`, '?'), attribution: 'structured_linguistic_draft' }
  }

  let prefix = ''
  let core = [...upper]
  if (core.length >= 3 && TIME_WORDS.has(core[0])) {
    prefix = `${core[0].charAt(0)}${core[0].slice(1).toLowerCase()}, `
    core = core.slice(1)
  }

  if (core.length === 3 && core[0] === 'NAME' && (core[1] === 'ME' || core[1] === 'MY')) {
    const person = words[words.length - 1]
    return {
      text: formatSentenceCase(`${prefix}my name is ${person}`),
      attribution: 'structured_linguistic_draft',
    }
  }

  const trailingNeg = core.length >= 2 && (core[core.length - 1] === 'NOT' || core[core.length - 1] === 'NO')
  const negated = hasNeg || trailingNeg
  if (trailingNeg) core = core.slice(0, -1)

  const mapped = core.map((w) => PRONOUN_MAP[w] ?? w.toLowerCase())
  if (negated && mapped.length >= 2) {
    const phrase = `${prefix}${mapped[0]} do not ${mapped[1]}${mapped.length > 2 ? ` ${mapped.slice(2).join(' ')}` : ''}`
    return { text: formatSentenceCase(phrase, hasQ ? '?' : '.'), attribution: 'structured_linguistic_draft' }
  }

  if (hasQ) {
    if (mapped.length === 2 && mapped[0].toLowerCase() === 'you') {
      return { text: formatSentenceCase(`${prefix}are you ${mapped[1]}`, '?'), attribution: 'structured_linguistic_draft' }
    }
    return { text: formatSentenceCase(`${prefix}${mapped.join(' ')}`, '?'), attribution: 'structured_linguistic_draft' }
  }

  if (mapped.length === 1) {
    return { text: formatSentenceCase(mapped[0]), attribution: 'recognized_raw' }
  }
  return { text: formatSentenceCase(`${prefix}${mapped.join(' ')}`), attribution: 'structured_linguistic_draft' }
}

function translateClauseIsl(tokens: readonly SignedTokenEvent[]): { text: string; attribution: DraftAttribution } {
  if (tokens.length === 1 && tokens[0].kind === 'shortcut') {
    return { text: formatSentenceCase(tokens[0].displayText, '.'), attribution: 'recognized_raw' }
  }
  const words = tokens.map((t) => t.displayText.trim()).filter(Boolean)
  const upper = words.map((w) => w.toUpperCase())
  const hasQ = tokens.some((t) => Boolean(t.questionNms))
  const hasNeg = tokens.some((t) => Boolean(t.negationNms))
  if (!upper.length) return { text: '', attribution: 'recognized_raw' }

  if (tokens.length === 1 && words[0].split(/\s+/).length > 1) {
    return { text: formatSentenceCase(words[0], hasQ ? '?' : '.'), attribution: 'recognized_raw' }
  }

  const trailingNeg = upper.length >= 2 && (upper[upper.length - 1] === 'NO' || upper[upper.length - 1] === 'NOT' || upper[upper.length - 1] === 'NEVER')
  const negated = hasNeg || trailingNeg
  const core = trailingNeg ? upper.slice(0, -1) : [...upper]

  if (core.length >= 2 && WH_WORDS.has(core[core.length - 1])) {
    const wh = core[core.length - 1].charAt(0) + core[core.length - 1].slice(1).toLowerCase()
    const rest = core.slice(0, -1).map((w) => PRONOUN_MAP[w] ?? w.toLowerCase())
    if (rest.join(' ').toLowerCase() === 'you name') {
      return { text: `${wh} is your name?`, attribution: 'structured_linguistic_draft' }
    }
    return { text: formatSentenceCase(`${wh} ${rest.join(' ')}`, '?'), attribution: 'structured_linguistic_draft' }
  }

  // ISL canonical SOV reordering: [Subject, Object, Verb] -> "Subject verb object."
  if (core.length === 3 && PRONOUN_MAP[core[0]]) {
    const subj = PRONOUN_MAP[core[0]]
    const obj = core[1].toLowerCase()
    const verb = core[2].toLowerCase()
    const phrase = negated ? `${subj} do not ${verb} ${obj}` : `${subj} ${verb} ${obj}`
    return { text: formatSentenceCase(phrase, hasQ ? '?' : '.'), attribution: 'structured_linguistic_draft' }
  }

  const mapped = core.map((w) => PRONOUN_MAP[w] ?? w.toLowerCase())
  if (negated && mapped.length >= 2) {
    return {
      text: formatSentenceCase(`${mapped[0]} do not ${mapped.slice(1).join(' ')}`, hasQ ? '?' : '.'),
      attribution: 'structured_linguistic_draft',
    }
  }
  if (mapped.length === 1) {
    return { text: formatSentenceCase(mapped[0], hasQ ? '?' : '.'), attribution: 'recognized_raw' }
  }
  return { text: formatSentenceCase(mapped.join(' '), hasQ ? '?' : '.'), attribution: 'structured_linguistic_draft' }
}

export function translateSequenceToFiveLayers(
  events: readonly SignedTokenEvent[],
  language: SignLanguageCode,
  poseStatus = 'idle',
): FiveLayerTranslationResult {
  const { resolved, clauses, hasUncertainTokens } = normalizeSequenceEvents(events)
  const clauseTexts: string[] = []
  let attribution: DraftAttribution = 'recognized_raw'
  const translator = language === 'asl' ? translateClauseAsl : translateClauseIsl

  for (const clause of clauses) {
    const out = translator(clause)
    if (out.text) {
      clauseTexts.push(out.text)
      if (out.attribution === 'structured_linguistic_draft') {
        attribution = 'structured_linguistic_draft'
      }
    }
  }

  const rawTokens = resolved.filter((e) => e.kind !== 'pause').map((e) => e.displayText.trim() || e.gloss)
  const confs = resolved.filter((e) => e.kind !== 'pause').map((e) => e.confidence)
  const meanConf = confs.length ? confs.reduce((a, b) => a + b, 0) / confs.length : 0

  return {
    language,
    layers: {
      poseStatus,
      completedSigns: resolved,
      sequenceTokens: rawTokens,
      linguisticClauses: clauseTexts,
      sentenceDraft: clauseTexts.join(' ').trim(),
    },
    rawTokenSummary: rawTokens.join(' '),
    translatedText: clauseTexts.join(' ').trim(),
    attribution,
    confidence: Number(meanConf.toFixed(4)),
    hasUncertainTokens,
    requiresHumanConfirmation: true,
    linguisticTier: 'experimental_structured_translator',
    linguisticValidated: false,
  }
}
