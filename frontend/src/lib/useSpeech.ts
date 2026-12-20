import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { getNativePlugin } from '../platform'

export interface SpeechController {
  supported: boolean
  enabled: boolean
  setEnabled: (next: boolean) => void
  voices: SpeechSynthesisVoice[]
  selectedVoiceURI: string
  setSelectedVoiceURI: (uri: string) => void
  rate: number
  setRate: (rate: number) => void
  speaking: boolean
  lastSpoken: string | null
  speak: (text: string, opts?: { pitch?: number; genderHint?: 'female' | 'male' }) => boolean
  stop: () => void
}

function pickDefaultVoice(
  voices: SpeechSynthesisVoice[],
  genderHint: 'female' | 'male' = 'female',
): SpeechSynthesisVoice | undefined {
  if (voices.length === 0) return undefined
  const english = voices.filter((v) => v.lang.toLowerCase().startsWith('en'))
  const pool = english.length > 0 ? english : voices
  const femaleHints = /(female|zira|samantha|victoria|karen|aria|jenny|michelle|natural)/i
  const maleHints = /(male|david|mark|guy|daniel|alex|ryan|liam|christopher)/i
  const pattern = genderHint === 'male' ? maleHints : femaleHints
  return pool.find((v) => pattern.test(v.name)) ?? pool[0]
}

/**
 * Safe browser SpeechSynthesis hook with explicit unsupported-browser fallback
 * and speaking-state callback driving restrained 3D presenter speaking cadence.
 */
export function useSpeech(genderHint: 'female' | 'male' = 'female'): SpeechController {
  const nativePlugin = typeof window !== 'undefined' ? getNativePlugin() : null
  const webSupported =
    typeof window !== 'undefined' &&
    typeof window.speechSynthesis !== 'undefined' &&
    typeof window.SpeechSynthesisUtterance !== 'undefined'
  const [nativeAvailable, setNativeAvailable] = useState(Boolean(nativePlugin?.speak))
  const supported = webSupported || nativeAvailable

  const [enabled, setEnabled] = useState(true)
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([])
  const [selectedVoiceURI, setSelectedVoiceURI] = useState('')
  const [rate, setRate] = useState(0.96)
  const [speaking, setSpeaking] = useState(false)
  const [lastSpoken, setLastSpoken] = useState<string | null>(null)
  const timerRef = useRef<number | null>(null)

  const clearFallbackTimer = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current)
      timerRef.current = null
    }
  }, [])

  useEffect(() => {
    if (nativePlugin?.isSpeechAvailable) {
      void nativePlugin
        .isSpeechAvailable()
        .then((res) => setNativeAvailable(Boolean(res?.available)))
        .catch(() => undefined)
    }
    if (!webSupported) return
    const loadVoices = () => {
      try {
        const list = window.speechSynthesis.getVoices() ?? []
        setVoices(list)
      } catch {
        setVoices([])
      }
    }
    loadVoices()
    window.speechSynthesis.addEventListener?.('voiceschanged', loadVoices)
    return () => {
      window.speechSynthesis.removeEventListener?.('voiceschanged', loadVoices)
      clearFallbackTimer()
      try {
        window.speechSynthesis.cancel()
      } catch {
        /* ignore cleanup error */
      }
    }
  }, [clearFallbackTimer, nativePlugin, webSupported])

  const resolvedVoice = useMemo(() => {
    if (selectedVoiceURI) {
      const exact = voices.find((v) => v.voiceURI === selectedVoiceURI)
      if (exact) return exact
    }
    return pickDefaultVoice(voices, genderHint)
  }, [genderHint, selectedVoiceURI, voices])

  const stop = useCallback(() => {
    clearFallbackTimer()
    setSpeaking(false)
    if (nativePlugin?.stopSpeech) {
      void nativePlugin.stopSpeech().catch(() => undefined)
    }
    if (!webSupported) return
    try {
      window.speechSynthesis.cancel()
    } catch {
      /* ignore cancel failures */
    }
  }, [clearFallbackTimer, nativePlugin, webSupported])

  const speak = useCallback(
    (rawText: string, opts?: { pitch?: number; genderHint?: 'female' | 'male' }): boolean => {
      const cleaned = rawText.trim()
      if (!cleaned) return false

      setLastSpoken(cleaned)
      if (!enabled) return false

      clearFallbackTimer()
      setSpeaking(true)

      if (!webSupported && nativePlugin?.speak) {
        const pitchVal = opts?.pitch ?? (genderHint === 'male' ? 0.92 : 1.04)
        timerRef.current = window.setTimeout(() => setSpeaking(false), Math.max(1800, cleaned.length * 140))
        void nativePlugin
          .speak({ text: cleaned, rate, pitch: pitchVal })
          .then((res) => {
            if (!res?.started) {
              clearFallbackTimer()
              setSpeaking(false)
            }
          })
          .catch(() => {
            clearFallbackTimer()
            setSpeaking(false)
          })
        return true
      }

      if (!supported) {
        // Visually animate restrained speaking beat briefly even without Web Speech API
        timerRef.current = window.setTimeout(() => setSpeaking(false), 1400)
        return false
      }

      try {
        window.speechSynthesis.cancel()
        const utterance = new window.SpeechSynthesisUtterance(cleaned)
        const voice =
          selectedVoiceURI
            ? voices.find((v) => v.voiceURI === selectedVoiceURI)
            : pickDefaultVoice(voices, opts?.genderHint ?? genderHint) ?? resolvedVoice
        if (voice) utterance.voice = voice
        utterance.rate = rate
        utterance.pitch = opts?.pitch ?? (genderHint === 'male' ? 0.92 : 1.04)

        const done = () => {
          clearFallbackTimer()
          setSpeaking(false)
        }
        utterance.onend = done
        utterance.onerror = done
        // Safety cap in case browser never fires onend
        timerRef.current = window.setTimeout(done, Math.max(2500, cleaned.length * 140))

        window.speechSynthesis.speak(utterance)
        return true
      } catch {
        setSpeaking(false)
        return false
      }
    },
    [clearFallbackTimer, enabled, genderHint, nativePlugin, rate, resolvedVoice, selectedVoiceURI, supported, voices, webSupported],
  )

  return {
    supported,
    enabled,
    setEnabled,
    voices,
    selectedVoiceURI,
    setSelectedVoiceURI,
    rate,
    setRate,
    speaking,
    lastSpoken,
    speak,
    stop,
  }
}
