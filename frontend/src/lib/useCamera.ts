import { useCallback, useEffect, useRef, useState } from 'react'
import { ensureCameraPermission } from '../platform'

export type CameraState = 'idle' | 'requesting' | 'active' | 'denied' | 'unavailable' | 'insecure' | 'error'

export interface CameraDevice {
  deviceId: string
  label: string
}

export interface CameraStreamStats {
  width: number | null
  height: number | null
  frameRate: number | null
}

export interface CameraController {
  state: CameraState
  message: string | null
  videoRef: React.RefObject<HTMLVideoElement>
  devices: CameraDevice[]
  selectedDeviceId: string | null
  activeDeviceLabel: string | null
  streamStats: CameraStreamStats
  start: (deviceIdOverride?: string | null) => Promise<void>
  stop: () => void
  selectDevice: (deviceId: string | null) => Promise<void>
}

function describeError(error: unknown): { state: CameraState; message: string | null } {
  const name = (error as DOMException)?.name ?? ''
  switch (name) {
    case 'NotAllowedError':
    case 'SecurityError':
      return {
        state: 'denied',
        message:
          'Camera permission was blocked. Allow camera access for this site in your browser settings, then try again.',
      }
    case 'NotFoundError':
    case 'OverconstrainedError':
      return {
        state: 'unavailable',
        message: 'No camera was found on this device. You can still upload an image instead.',
      }
    case 'NotReadableError':
      return {
        state: 'unavailable',
        message: 'The camera is already in use by another application. Close it and try again.',
      }
    case 'AbortError':
      return { state: 'idle', message: null }
    default:
      return {
        state: 'error',
        message:
          'The camera could not be started. Check that no other app is using it, then reload the page.',
      }
  }
}

export function useCamera(): CameraController {
  const [state, setState] = useState<CameraState>('idle')
  const [message, setMessage] = useState<string | null>(null)
  const [devices, setDevices] = useState<CameraDevice[]>([])
  const [selectedDeviceId, setSelectedDeviceId] = useState<string | null>(null)
  const [activeDeviceLabel, setActiveDeviceLabel] = useState<string | null>(null)
  const [streamStats, setStreamStats] = useState<CameraStreamStats>({
    width: null,
    height: null,
    frameRate: null,
  })

  const videoRef = useRef<HTMLVideoElement>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const trackCleanupRef = useRef<(() => void) | null>(null)
  const mountIdRef = useRef(0)

  const refreshDevices = useCallback(async () => {
    if (!navigator.mediaDevices?.enumerateDevices) return
    try {
      const list = await navigator.mediaDevices.enumerateDevices()
      const videoInputs = list
        .filter((d) => d.kind === 'videoinput')
        .map((d, idx) => ({
          deviceId: d.deviceId,
          label: d.label.trim() || `Camera ${idx + 1}`,
        }))
      setDevices(videoInputs)
    } catch {
      /* Ignore device enumeration failures in locked-down contexts. */
    }
  }, [])

  const stopTracksOnly = useCallback(() => {
    trackCleanupRef.current?.()
    trackCleanupRef.current = null
    const stream = streamRef.current
    streamRef.current = null
    stream?.getTracks().forEach((track) => track.stop())
    const video = videoRef.current
    if (video) {
      video.srcObject = null
    }
  }, [])

  const stop = useCallback(() => {
    mountIdRef.current += 1
    stopTracksOnly()
    setActiveDeviceLabel(null)
    setStreamStats({ width: null, height: null, frameRate: null })
    setState('idle')
    setMessage(null)
  }, [stopTracksOnly])

  const start = useCallback(
    async (deviceIdOverride?: string | null) => {
      if (!window.isSecureContext) {
        // getUserMedia is only exposed in a secure context. Saying so is far more
        // useful than a generic "camera unavailable".
        setState('insecure')
        setMessage(
          'Camera access requires HTTPS or localhost. Open the app over localhost or HTTPS.',
        )
        return
      }
      if (!navigator.mediaDevices?.getUserMedia) {
        setState('unavailable')
        setMessage('This browser does not expose camera access. Try a recent Chrome, Edge, Firefox or Safari.')
        return
      }

      const myStartId = ++mountIdRef.current
      const chosenId = deviceIdOverride !== undefined ? deviceIdOverride : selectedDeviceId
      stopTracksOnly()
      setState('requesting')
      setMessage(null)

      const perm = await ensureCameraPermission()
      if (mountIdRef.current !== myStartId) return
      if (!perm.granted && perm.status === 'denied') {
        setState('denied')
        setMessage('Camera permission was denied by the OS/device settings. Enable Camera permission to use SYNE.')
        return
      }

      try {
        const videoConstraints: MediaTrackConstraints = chosenId
          ? {
              deviceId: { exact: chosenId },
              width: { ideal: 1280 },
              height: { ideal: 720 },
              frameRate: { ideal: 30, max: 30 },
            }
          : {
              facingMode: 'user',
              width: { ideal: 1280 },
              height: { ideal: 720 },
              frameRate: { ideal: 30, max: 30 },
            }

        const stream = await navigator.mediaDevices.getUserMedia({
          video: videoConstraints,
          audio: false,
        })

        // Guard against stop() or a newer start() having completed while awaiting permission.
        if (mountIdRef.current !== myStartId) {
          stream.getTracks().forEach((track) => track.stop())
          return
        }

        streamRef.current = stream
        const primaryTrack = stream.getVideoTracks?.()[0] ?? stream.getTracks?.()[0] ?? null
        const settings = primaryTrack?.getSettings?.() ?? {}
        const resolvedId = settings.deviceId || chosenId || null
        if (resolvedId) {
          setSelectedDeviceId(resolvedId)
        }
        setActiveDeviceLabel(primaryTrack?.label?.trim() || null)
        setStreamStats({
          width: typeof settings.width === 'number' ? settings.width : null,
          height: typeof settings.height === 'number' ? settings.height : null,
          frameRate: typeof settings.frameRate === 'number' ? Math.round(settings.frameRate) : null,
        })

        if (primaryTrack) {
          const onEnded = () => {
            if (streamRef.current !== stream) return
            stopTracksOnly()
            setActiveDeviceLabel(null)
            setStreamStats({ width: null, height: null, frameRate: null })
            setState('unavailable')
            setMessage('Camera stream ended or device was disconnected. Restart camera to resume.')
          }
          primaryTrack.addEventListener?.('ended', onEnded)
          trackCleanupRef.current = () => {
            primaryTrack.removeEventListener?.('ended', onEnded)
          }
        }

        const video = videoRef.current
        if (video) {
          video.srcObject = stream
          await Promise.resolve(video.play()).catch(() => undefined)
        }
        setState('active')
        void refreshDevices()
      } catch (error) {
        if (mountIdRef.current !== myStartId) return
        const described = describeError(error)
        setActiveDeviceLabel(null)
        setStreamStats({ width: null, height: null, frameRate: null })
        setState(described.state)
        setMessage(described.message)
      }
    },
    [refreshDevices, selectedDeviceId, stopTracksOnly],
  )

  const selectDevice = useCallback(
    async (deviceId: string | null) => {
      setSelectedDeviceId(deviceId)
      if (state === 'active' || state === 'requesting') {
        await start(deviceId)
      }
    },
    [start, state],
  )

  useEffect(() => {
    void refreshDevices()
    const md = navigator.mediaDevices
    if (!md?.addEventListener) return
    const onChange = () => {
      void refreshDevices()
    }
    md.addEventListener('devicechange', onChange)
    return () => {
      md.removeEventListener('devicechange', onChange)
    }
  }, [refreshDevices])

  // Tear the stream down on unmount, otherwise the camera light stays on after
  // navigating back to the landing page.
  useEffect(() => () => {
    mountIdRef.current += 1
    stopTracksOnly()
  }, [stopTracksOnly])

  return {
    state,
    message,
    videoRef,
    devices,
    selectedDeviceId,
    activeDeviceLabel,
    streamStats,
    start,
    stop,
    selectDevice,
  }
}
