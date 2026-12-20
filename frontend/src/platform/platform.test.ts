import { renderHook, act } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../lib/api'
import { useSpeech } from '../lib/useSpeech'
import {
  clearSavedBackendUrl,
  detectPlatformKind,
  getBackendEndpointConfig,
  setSavedBackendUrl,
  validateBackendUrl,
} from '../platform'

describe('Shared platform adapters (config, speech, API endpoint resolution)', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.restoreAllMocks()
    delete (window as unknown as Record<string, unknown>).__TAURI_INTERNALS__
    delete (window as unknown as Record<string, unknown>).Capacitor
  })

  it('detects platform kind accurately across web, Tauri desktop, and Capacitor Android', () => {
    expect(detectPlatformKind()).toBe('web')
    expect(getBackendEndpointConfig().requiresExplicitConfig).toBe(false)

    ;(window as unknown as Record<string, unknown>).__TAURI_INTERNALS__ = {}
    expect(detectPlatformKind()).toBe('windows_tauri')
    expect(getBackendEndpointConfig().requiresExplicitConfig).toBe(true)

    delete (window as unknown as Record<string, unknown>).__TAURI_INTERNALS__
    ;(window as unknown as Record<string, unknown>).Capacitor = { isNativePlatform: () => true }
    expect(detectPlatformKind()).toBe('android_capacitor')
    expect(getBackendEndpointConfig().requiresExplicitConfig).toBe(true)
  })

  it('validates backend URLs and requires explicit config before making requests in packaged mode', async () => {
    expect(validateBackendUrl('ftp://bad').valid).toBe(false)
    expect(validateBackendUrl('https://signary.example.com/').normalized).toBe('https://signary.example.com')
    expect(validateBackendUrl('http://192.168.1.50:8088').isInsecureRemoteHttp).toBe(true)
    expect(validateBackendUrl('http://127.0.0.1:8088').isInsecureRemoteHttp).toBe(false)

    ;(window as unknown as Record<string, unknown>).__TAURI_INTERNALS__ = {}
    await expect(api.health()).rejects.toMatchObject({
      code: 'backend_unconfigured',
    } satisfies Partial<ApiError>)

    setSavedBackendUrl('http://127.0.0.1:8088/')
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ status: 'ok', version: '1.0.0', uptimeSeconds: 1, checks: {}, model: null, engines: 2 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    const h = await api.health()
    expect(h.status).toBe('ok')
    expect(fetchSpy).toHaveBeenCalledWith('http://127.0.0.1:8088/api/v1/health', expect.any(Object))

    clearSavedBackendUrl()
    expect(getBackendEndpointConfig().requiresExplicitConfig).toBe(true)
  })

  it('uses native Android Capacitor SignaryNative speech plugin cleanly when Web Speech API is absent', () => {
    const speakNative = vi.fn().mockResolvedValue({ started: true })
    const stopNative = vi.fn().mockResolvedValue(undefined)
    ;(window as unknown as Record<string, unknown>).Capacitor = {
      isNativePlatform: () => true,
      Plugins: { SignaryNative: { speak: speakNative, stopSpeech: stopNative } },
    }
    const origSynth = window.speechSynthesis
    Object.defineProperty(window, 'speechSynthesis', { value: undefined, configurable: true })

    try {
      const { result } = renderHook(() => useSpeech('female'))
      expect(result.current.supported).toBe(true)
      act(() => {
        expect(result.current.speak('Clapping')).toBe(true)
      })
      expect(speakNative).toHaveBeenCalledWith(expect.objectContaining({ text: 'Clapping' }))
      act(() => {
        result.current.stop()
      })
      expect(stopNative).toHaveBeenCalled()
    } finally {
      Object.defineProperty(window, 'speechSynthesis', { value: origSynth, configurable: true })
    }
  })
})
