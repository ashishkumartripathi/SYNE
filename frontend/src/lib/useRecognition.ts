import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, api } from './api'
import type { Prediction, RecognitionEngineName } from './types'
import { getLatestHolisticObservation, recognizeVideoFrameLocally } from '../recognition/mediapipeLocal'
import type { HolisticModalityAudit } from '../recognition/holisticExtractors'

export type RecognitionExecutionSource = 'local_wasm' | 'remote_api' | 'initializing'

export interface RecognitionLoopOptions {
  videoRef: React.RefObject<HTMLVideoElement>
  enabled: boolean
  paused?: boolean
  engine?: RecognitionEngineName
  mirrored?: boolean
  /** Prefer offline on-device WASM inference when available (default: true for landmark_core). */
  preferLocal?: boolean
  /** Target inference rate. 4 Hz is enough for static gestures; 5 Hz helps clapping cycles. */
  fps?: number
  /** Longest edge sent when falling back to optional backend HTTP inference. */
  maxEdge?: number
  onResult?: (prediction: Prediction) => void
}

export interface RecognitionTelemetry {
  targetFps: number
  actualFps: number
  avgLatencyMs: number | null
  lastLatencyMs: number | null
  framesSent: number
  droppedFrames: number
  consecutiveFailures: number
  executionSource: RecognitionExecutionSource
  sessionId: string
  sequenceIndex: number
  captureResolution: { width: number; height: number } | null
  sentResolution: { width: number; height: number } | null
  modalityAudit: HolisticModalityAudit | null
}

export interface RecognitionLoop {
  prediction: Prediction | null
  error: string | null
  latencyMs: number | null
  framesSent: number
  isBusy: boolean
  executionSource: RecognitionExecutionSource
  telemetry: RecognitionTelemetry
}

const sleep = (ms: number) => new Promise<void>((resolve) => window.setTimeout(resolve, ms))

interface CapturedPayload {
  dataUrl: string
  captureResolution: { width: number; height: number }
  sentResolution: { width: number; height: number }
}

export function useRecognition({
  videoRef,
  enabled,
  paused = false,
  engine = 'landmark_core',
  mirrored = false,
  preferLocal = true,
  fps = 4,
  maxEdge = 640,
  onResult,
}: RecognitionLoopOptions): RecognitionLoop {
  const [prediction, setPrediction] = useState<Prediction | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [latencyMs, setLatencyMs] = useState<number | null>(null)
  const [avgLatencyMs, setAvgLatencyMs] = useState<number | null>(null)
  const [actualFps, setActualFps] = useState<number>(0)
  const [framesSent, setFramesSent] = useState(0)
  const [droppedFrames, setDroppedFrames] = useState(0)
  const [consecutiveFailures, setConsecutiveFailures] = useState(0)
  const [executionSource, setExecutionSource] = useState<RecognitionExecutionSource>('initializing')
  const [sequenceIndex, setSequenceIndex] = useState(0)
  const [captureResolution, setCaptureResolution] = useState<{ width: number; height: number } | null>(null)
  const [sentResolution, setSentResolution] = useState<{ width: number; height: number } | null>(null)
  const [modalityAudit, setModalityAudit] = useState<HolisticModalityAudit | null>(null)
  const [isBusy, setIsBusy] = useState(false)

  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const generationRef = useRef(0)
  const requestSeqRef = useRef(0)
  const onResultRef = useRef(onResult)
  onResultRef.current = onResult
  const busyRef = useRef(false)
  const failuresRef = useRef(0)
  const seqSessionRef = useRef(`seq_${Math.random().toString(36).slice(2, 10)}`)
  const seqResetRef = useRef(true)
  const seqActiveRef = useRef(false)
  const lastSeqTsRef = useRef(0)
  const seqIndexRef = useRef(0)
  const latencyWindowRef = useRef<number[]>([])
  const completionTimesRef = useRef<number[]>([])

  useEffect(() => {
    seqResetRef.current = true
    seqIndexRef.current = 0
    setSequenceIndex(0)
    const isTemporal = engine === 'landmark_temporal' || engine === 'landmark_mvp4'
    if (seqActiveRef.current && (!isTemporal || paused || !enabled)) {
      seqActiveRef.current = false
      void api.clearSequenceSession(seqSessionRef.current).catch(() => undefined)
    }
  }, [engine, paused, enabled, mirrored])

  useEffect(() => {
    const sid = seqSessionRef.current
    return () => {
      if (seqActiveRef.current) {
        seqActiveRef.current = false
        void api.clearSequenceSession(sid).catch(() => undefined)
      }
    }
  }, [])

  const captureRemotePayload = useCallback((): CapturedPayload | null => {
    const video = videoRef.current
    if (!video || video.readyState < 2 || video.videoWidth === 0 || video.videoHeight === 0) return null
    const scale = Math.min(1, maxEdge / Math.max(video.videoWidth, video.videoHeight))
    const width = Math.round(video.videoWidth * scale)
    const height = Math.round(video.videoHeight * scale)

    if (!canvasRef.current) canvasRef.current = document.createElement('canvas')
    const canvas = canvasRef.current
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width
      canvas.height = height
    }
    const ctx = canvas.getContext('2d', { alpha: false })
    if (!ctx) return null
    ctx.drawImage(video, 0, 0, width, height)
    return {
      dataUrl: canvas.toDataURL('image/jpeg', 0.72),
      captureResolution: { width: video.videoWidth, height: video.videoHeight },
      sentResolution: { width, height },
    }
  }, [maxEdge, videoRef])

  useEffect(() => {
    generationRef.current += 1
    const myGen = generationRef.current
    const activeEngine = engine

    if (!enabled || paused) {
      abortRef.current?.abort()
      abortRef.current = null
      busyRef.current = false
      setIsBusy(false)
      setActualFps(0)
      if (!enabled) {
        setPrediction(null)
        setError(null)
        setCaptureResolution(null)
        setSentResolution(null)
      }
      return
    }

    let cancelled = false
    const interval = Math.max(120, Math.round(1000 / fps))

    const run = async () => {
      while (!cancelled && generationRef.current === myGen) {
        const started = performance.now()

        if (document.visibilityState !== 'visible') {
          await sleep(500)
          continue
        }
        if (busyRef.current) {
          setDroppedFrames((n) => n + 1)
          await sleep(interval)
          continue
        }

        const video = videoRef.current
        if (!video || video.readyState < 2 || video.videoWidth === 0 || video.videoHeight === 0) {
          setDroppedFrames((n) => n + 1)
          await sleep(interval)
          continue
        }

        busyRef.current = true
        setIsBusy(true)
        const controller = new AbortController()
        abortRef.current = controller
        const reqSeq = ++requestSeqRef.current
        const useSeq = activeEngine === 'landmark_temporal' || activeEngine === 'landmark_mvp4'
        const monotonicTs = Math.max(Math.round(performance.now()), lastSeqTsRef.current + 1)
        lastSeqTsRef.current = monotonicTs

        try {
          let result: Prediction | null = null
          let usedSource: RecognitionExecutionSource = 'remote_api'

          if (preferLocal && activeEngine === 'landmark_core') {
            result = await recognizeVideoFrameLocally(video, monotonicTs, mirrored)
            if (result) {
              usedSource = 'local_wasm'
              setCaptureResolution({ width: video.videoWidth, height: video.videoHeight })
              setSentResolution({ width: video.videoWidth, height: video.videoHeight })
              setModalityAudit(getLatestHolisticObservation()?.audit ?? null)
            }
          }

          if (!result) {
            const captured = captureRemotePayload()
            if (!captured) {
              setDroppedFrames((n) => n + 1)
              await sleep(interval)
              continue
            }
            setCaptureResolution(captured.captureResolution)
            setSentResolution(captured.sentResolution)

            result = useSeq
              ? await api.predictSequenceStep(
                  {
                    sessionId: seqSessionRef.current,
                    frame: captured.dataUrl,
                    timestampMs: monotonicTs,
                    windowSize: 20,
                    resetBuffer: seqResetRef.current,
                    engine: activeEngine,
                    mirrored,
                  },
                  { signal: controller.signal, timeoutMs: 11000 },
                )
              : await api.predictFrame(captured.dataUrl, {
                  signal: controller.signal,
                  timeoutMs: 9000,
                  engine: activeEngine,
                  mirrored,
                })
          }

          if (
            cancelled ||
            generationRef.current !== myGen ||
            reqSeq !== requestSeqRef.current ||
            (result.model?.engine && result.model.engine !== activeEngine)
          ) {
            break
          }

          seqResetRef.current = false
          if (useSeq) {
            seqActiveRef.current = true
            seqIndexRef.current += 1
            setSequenceIndex(seqIndexRef.current)
          }

          const nowPerf = performance.now()
          const rtt = Math.round(nowPerf - started)
          const latWindow = [...latencyWindowRef.current.slice(-11), rtt]
          latencyWindowRef.current = latWindow
          const avg = Math.round(latWindow.reduce((sum, v) => sum + v, 0) / latWindow.length)

          const recentCompletions = [...completionTimesRef.current.filter((t) => nowPerf - t <= 3000), nowPerf]
          completionTimesRef.current = recentCompletions
          const measuredFps =
            recentCompletions.length >= 2
              ? Number(
                  (
                    ((recentCompletions.length - 1) * 1000) /
                    Math.max(1, recentCompletions[recentCompletions.length - 1] - recentCompletions[0])
                  ).toFixed(1),
                )
              : recentCompletions.length === 1
                ? Number((1000 / Math.max(1, rtt)).toFixed(1))
                : 0

          failuresRef.current = 0
          setConsecutiveFailures(0)
          setExecutionSource(usedSource)
          setPrediction(result)
          setError(null)
          setLatencyMs(rtt)
          setAvgLatencyMs(avg)
          setActualFps(measuredFps)
          setFramesSent((n) => n + 1)
          onResultRef.current?.(result)
        } catch (err) {
          if (cancelled || generationRef.current !== myGen || (err as DOMException)?.name === 'AbortError') break
          failuresRef.current += 1
          setConsecutiveFailures(failuresRef.current)
          setActualFps(0)
          const message =
            err instanceof ApiError
              ? err.code === 'inference_busy'
                ? 'The recogniser is busy — slowing down.'
                : err.message
              : 'Local or connected recognition unavailable.'
          setError(message)
          if (failuresRef.current >= 3) {
            await sleep(Math.min(3000, 400 * failuresRef.current))
          }
        } finally {
          if (requestSeqRef.current === reqSeq || cancelled) {
            busyRef.current = false
            setIsBusy(false)
            abortRef.current = null
          }
        }

        const elapsed = performance.now() - started
        const wait = Math.max(0, interval - elapsed)
        await sleep(wait)
      }
    }

    void run()

    return () => {
      cancelled = true
      abortRef.current?.abort()
      abortRef.current = null
      busyRef.current = false
    }
  }, [captureRemotePayload, enabled, paused, engine, mirrored, preferLocal, fps, videoRef])

  return {
    prediction,
    error,
    latencyMs,
    framesSent,
    isBusy,
    executionSource,
    telemetry: {
      targetFps: fps,
      actualFps,
      avgLatencyMs,
      lastLatencyMs: latencyMs,
      framesSent,
      droppedFrames,
      consecutiveFailures,
      executionSource,
      sessionId: seqSessionRef.current,
      sequenceIndex,
      captureResolution,
      sentResolution,
      modalityAudit,
    },
  }
}
