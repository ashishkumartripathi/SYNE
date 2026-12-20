import { useCallback, useEffect, useLayoutEffect, useRef, useState, type DragEvent } from 'react'
import HandGlyphSvg from '../components/HandGlyphSvg'
import StatusChip from '../components/StatusChip'
import { EDGES, FINGERTIPS } from '../lib/handLandmarks'
import { rejectionReason } from '../lib/status'
import type { Prediction } from '../lib/types'
import type { CameraController } from '../lib/useCamera'

interface StageProps {
  camera: CameraController
  prediction: Prediction | null
  mode: 'camera' | 'upload'
  paused: boolean
  targetFps?: number
  mirrored?: boolean
  onToggleMirror?: () => void
  uploadedPreview: string | null
  uploading: boolean
  error: string | null
  onTogglePause: () => void
  onPickFile: () => void
  onDropFile?: (file: File) => void
  onClearUpload: () => void
  onRequestCamera: () => void
}

function LandmarkOverlay({ prediction, mirrored }: { prediction: Prediction | null; mirrored: boolean }) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const boxRef = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ w: 0, h: 0 })

  useLayoutEffect(() => {
    const element = boxRef.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect
      setSize({ w: Math.round(width), h: Math.round(height) })
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas || size.w === 0) return
    const dpr = Math.min(2, window.devicePixelRatio || 1)
    canvas.width = size.w * dpr
    canvas.height = size.h * dpr
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, size.w, size.h)

    const rawHands =
      prediction?.hand?.hands && prediction.hand.hands.length > 0
        ? prediction.hand.hands
        : prediction?.hand?.landmarks
          ? [
              {
                handedness: prediction.hand.handedness,
                score: prediction.hand.score,
                bbox: prediction.hand.bbox,
                tooSmall: prediction.hand.tooSmall,
                landmarks: prediction.hand.landmarks,
              },
            ]
          : []
    if (rawHands.length === 0) return

    const frameW = prediction?.frame?.width || size.w
    const frameH = prediction?.frame?.height || size.h
    const containerAspect = size.w / Math.max(1, size.h)
    const contentAspect = frameW / Math.max(1, frameH)
    let drawW = size.w
    let drawH = size.h
    let offsetX = 0
    let offsetY = 0
    if (contentAspect > containerAspect) {
      drawH = size.w / contentAspect
      offsetY = (size.h - drawH) / 2
    } else if (contentAspect < containerAspect) {
      drawW = size.h * contentAspect
      offsetX = (size.w - drawW) / 2
    }

    const palette = [
      { stroke: 'rgba(218, 233, 248, 0.88)', tip: '#F28C28', box: 'rgba(59, 130, 246, 0.72)' },
      { stroke: 'rgba(186, 230, 253, 0.88)', tip: '#38BDF8', box: 'rgba(14, 165, 233, 0.72)' },
    ]

    rawHands.forEach((handItem, handIdx) => {
      const landmarks = handItem.landmarks
      if (!landmarks || landmarks.length !== 21) return
      const colors = palette[handIdx % palette.length]
      const point = (index: number): [number, number] => {
        const [x, y] = landmarks[index]
        return [offsetX + (mirrored ? (1 - x) * drawW : x * drawW), offsetY + y * drawH]
      }

      ctx.lineCap = 'round'
      ctx.strokeStyle = colors.stroke
      ctx.lineWidth = 1.7
      ctx.beginPath()
      for (const [a, b] of EDGES) {
        const [x1, y1] = point(a)
        const [x2, y2] = point(b)
        ctx.moveTo(x1, y1)
        ctx.lineTo(x2, y2)
      }
      ctx.stroke()

      for (let i = 0; i < 21; i += 1) {
        const [x, y] = point(i)
        const tip = FINGERTIPS.has(i)
        ctx.beginPath()
        ctx.arc(x, y, tip ? 4.4 : 2.8, 0, Math.PI * 2)
        ctx.fillStyle = tip ? colors.tip : '#FFFFFF'
        ctx.fill()
      }

      const box = handItem.bbox
      if (box) {
        const x = offsetX + (mirrored ? 1 - box.x - box.w : box.x) * drawW
        ctx.strokeStyle = colors.box
        ctx.lineWidth = 1.2
        ctx.setLineDash([4, 5])
        ctx.strokeRect(x, offsetY + box.y * drawH, box.w * drawW, box.h * drawH)
        ctx.setLineDash([])
        if (handItem.handedness) {
          ctx.font = '600 10px ui-monospace, SFMono-Regular, monospace'
          ctx.fillStyle = '#FFFFFF'
          ctx.fillText(
            `${handItem.handedness} ${(handItem.score * 100).toFixed(0)}%`,
            x + 4,
            Math.max(12, offsetY + box.y * drawH + 12),
          )
        }
      }
    })
  }, [prediction, size, mirrored])

  return (
    <div ref={boxRef} className="pointer-events-none absolute inset-0">
      <canvas ref={canvasRef} style={{ width: '100%', height: '100%' }} aria-hidden="true" />
    </div>
  )
}

export default function Stage({
  camera,
  prediction,
  mode,
  paused,
  targetFps = 4,
  mirrored = true,
  onToggleMirror,
  uploadedPreview,
  uploading,
  error,
  onTogglePause,
  onPickFile,
  onDropFile,
  onClearUpload,
  onRequestCamera,
}: StageProps) {
  const [aspect, setAspect] = useState(4 / 3)
  const [dragging, setDragging] = useState(false)

  const onMetadata = useCallback(() => {
    const video = camera.videoRef.current
    if (video && video.videoWidth > 0) setAspect(video.videoWidth / video.videoHeight)
  }, [camera.videoRef])

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    if (!dragging) setDragging(true)
  }

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragging(false)
  }

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragging(false)
    const file = e.dataTransfer?.files?.[0]
    if (file && onDropFile) {
      onDropFile(file)
    } else if (file) {
      onPickFile()
    }
  }

  const showVideo = mode === 'camera'
  const active = Boolean(prediction)
  const hasLiveMedia =
    (showVideo && camera.state === 'active') || (!showVideo && Boolean(uploadedPreview))

  return (
    <div
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      className={`overflow-hidden rounded-2xl border bg-surface shadow-card transition-colors ${
        dragging ? 'border-brand-500 ring-2 ring-brand-300/60' : 'border-line'
      }`}
    >
      {/* Top workspace header bar — zero floating overlap with landmarks */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-paper px-4 py-2">
        <div className="flex items-center gap-2">
          <span
            className={`h-2 w-2 rounded-full ${
              showVideo && camera.state === 'active'
                ? paused
                  ? 'bg-warn'
                  : 'animate-breathe bg-signal'
                : 'bg-brand-500'
            }`}
            aria-hidden="true"
          />
          <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-brand-700">
            GESTURE DETECTION
          </span>
          {showVideo && camera.state === 'active' && (
            <span className="rounded-full bg-brand-900 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.1em] text-surface">
              {paused ? 'Paused' : `Live · ${targetFps} FPS`}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {prediction && <StatusChip status={prediction.status} size="sm" />}
          <span className="hidden font-mono text-[9.5px] uppercase tracking-[0.1em] text-ink-muted sm:inline">
            {prediction?.hand?.count && prediction.hand.count > 1
              ? `2-Hand (${prediction.hand.count} × 21pt)`
              : '21-pt MediaPipe'}
          </span>
        </div>
      </div>

      {/* Main recognition canvas */}
      <div
        className={`relative min-h-[240px] transition-colors sm:min-h-[300px] ${
          hasLiveMedia
            ? 'bg-[#0F1E33]'
            : 'bg-gradient-to-br from-[#F9FBFE] via-[#F2F6FC] to-[#E6EFFA]'
        }`}
        style={{ aspectRatio: String(aspect) }}
      >
        {showVideo ? (
          <>
            <video
              ref={camera.videoRef}
              playsInline
              muted
              autoPlay
              onLoadedMetadata={onMetadata}
              className={`h-full w-full object-contain ${mirrored ? 'scale-x-[-1]' : ''} ${
                camera.state === 'active' ? 'opacity-100' : 'opacity-0'
              }`}
              aria-label="Live camera preview"
            />
            {camera.state === 'active' && <LandmarkOverlay prediction={prediction} mirrored={mirrored} />}

            {camera.state !== 'active' && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-3.5 px-5 text-center">
                <div className="relative flex h-24 w-24 items-center justify-center rounded-2xl border border-brand-200 bg-surface p-2 shadow-sm">
                  <HandGlyphSvg gestureId="open_palm" className="h-20 w-20" />
                  <span
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-1 rounded-xl border border-dashed border-brand-300/70"
                  />
                </div>
                <div className="space-y-1">
                  <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-brand-700">
                    DROP IMAGE · UPLOAD · CAMERA
                  </p>
                  {camera.message ? (
                    <p className="mx-auto max-w-[40ch] text-[0.8rem] leading-relaxed text-ink-muted">
                      {camera.message}
                    </p>
                  ) : null}
                </div>
                <div className="flex flex-wrap items-center justify-center gap-2.5">
                  <button
                    type="button"
                    onClick={onRequestCamera}
                    className="rounded-full bg-signal px-5 py-2 text-xs font-medium text-surface shadow-sm transition-colors hover:bg-signal-deep disabled:opacity-50"
                    disabled={camera.state === 'requesting'}
                  >
                    {camera.state === 'requesting' ? 'Requesting access…' : 'Enable camera'}
                  </button>
                  <button
                    type="button"
                    onClick={onPickFile}
                    className="rounded-full border border-line-strong bg-surface px-4 py-2 text-xs font-medium text-ink transition-colors hover:border-brand-400 hover:text-brand-700"
                  >
                    Upload image
                  </button>
                </div>
                <p className="font-mono text-[9.5px] uppercase tracking-[0.1em] text-ink-muted">
                  Front light · clear palm · 0.8s hold
                </p>
              </div>
            )}
          </>
        ) : (
          <div className="absolute inset-0 flex items-center justify-center">
            {uploadedPreview ? (
              <img src={uploadedPreview} alt="Uploaded hand sign" className="h-full w-full object-contain" />
            ) : (
              <div className="flex flex-col items-center gap-3.5 px-5 text-center">
                <div className="relative flex h-24 w-24 items-center justify-center rounded-2xl border border-brand-200 bg-surface p-2 shadow-sm">
                  <HandGlyphSvg gestureId="peace_sign" className="h-20 w-20" />
                  <span
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-1 rounded-xl border border-dashed border-brand-300/70"
                  />
                </div>
                <div className="space-y-1">
                  <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-brand-700">
                    DROP IMAGE · UPLOAD · CAMERA
                  </p>
                  <p className="font-mono text-[9.5px] uppercase tracking-[0.1em] text-ink-muted">
                    PNG · JPEG · WebP · BMP
                  </p>
                </div>
                <button
                  type="button"
                  onClick={onPickFile}
                  className="rounded-full bg-signal px-5 py-2 text-xs font-medium text-surface shadow-sm hover:bg-signal-deep"
                >
                  Choose image
                </button>
              </div>
            )}
            {uploadedPreview && <LandmarkOverlay prediction={prediction} mirrored={false} />}
          </div>
        )}

        {dragging && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-brand-700/15 backdrop-blur-[1px]">
            <span className="rounded-full border border-brand-500 bg-surface px-4 py-1.5 font-mono text-[10.5px] font-semibold uppercase tracking-[0.12em] text-brand-700 shadow-card">
              Drop hand image to classify
            </span>
          </div>
        )}

        {uploading && (
          <div className="absolute inset-0 flex items-center justify-center bg-brand-900/60 backdrop-blur-[2px]">
            <span className="rounded-full border border-brand-300/40 bg-brand-900/90 px-4 py-1.5 font-mono text-[11px] uppercase tracking-[0.14em] text-surface">
              Classifying…
            </span>
          </div>
        )}

        {!active && !uploading && showVideo && camera.state === 'active' && (
          <div className="pointer-events-none absolute inset-x-0 bottom-0 flex justify-center pb-3">
            <span className="rounded-full bg-brand-900/80 px-3 py-1 font-mono text-[10px] uppercase tracking-[0.1em] text-brand-100">
              {paused ? 'Recognition paused — press Resume when ready' : 'Show gesture inside frame'}
            </span>
          </div>
        )}
      </div>

      {/* Action footer */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 border-t border-line bg-paper px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          {showVideo ? (
            camera.state === 'active' ? (
              <>
                <button
                  type="button"
                  onClick={onTogglePause}
                  className="btn-quiet border border-line bg-surface !px-3 !py-1.5 !text-[12px]"
                >
                  {paused ? 'Resume' : 'Pause'}
                </button>
                <button
                  type="button"
                  onClick={camera.stop}
                  className="btn-quiet border border-line bg-surface !px-3 !py-1.5 !text-[12px]"
                >
                  Stop camera
                </button>
                {onToggleMirror && (
                  <button
                    type="button"
                    onClick={onToggleMirror}
                    aria-pressed={mirrored}
                    className="btn-quiet border border-line bg-paper !px-2.5 !py-1.5 !text-[11px]"
                  >
                    {mirrored ? 'Mirror: On' : 'Mirror: Off'}
                  </button>
                )}
                {(camera.devices?.length ?? 0) > 1 && (
                  <select
                    aria-label="Select camera device"
                    value={camera.selectedDeviceId ?? ''}
                    onChange={(e) => {
                      void camera.selectDevice?.(e.target.value || null)
                    }}
                    className="max-w-[180px] truncate rounded-full border border-line bg-surface px-2.5 py-1 text-[11px] text-ink"
                  >
                    {camera.devices.map((dev) => (
                      <option key={dev.deviceId} value={dev.deviceId}>
                        {dev.label}
                      </option>
                    ))}
                  </select>
                )}
              </>
            ) : (
              <button
                type="button"
                onClick={onRequestCamera}
                className="btn-quiet border border-line bg-surface !px-3 !py-1.5 !text-[12px]"
              >
                Start camera
              </button>
            )
          ) : (
            <>
              <button
                type="button"
                onClick={onPickFile}
                className="btn-quiet border border-line bg-surface !px-3 !py-1.5 !text-[12px]"
              >
                {uploadedPreview ? 'Choose another' : 'Upload image'}
              </button>
              {uploadedPreview && (
                <button
                  type="button"
                  onClick={onClearUpload}
                  className="btn-quiet border border-line bg-surface !px-3 !py-1.5 !text-[12px]"
                >
                  Remove
                </button>
              )}
            </>
          )}
        </div>

        <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-muted">
          {mode === 'camera'
            ? paused
              ? 'recognition paused'
              : prediction
                ? `${prediction.timing.total.toFixed(0)} ms`
                : camera.state === 'active'
                  ? `${targetFps} fps active`
                  : 'camera idle'
            : prediction
              ? `${prediction.timing.total.toFixed(0)} ms · ${prediction.frame.width}×${prediction.frame.height}`
              : 'awaiting image'}
        </p>
      </div>

      {(error || (prediction && prediction.status !== 'recognized' && prediction.rejection.reason)) && (
        <div
          role={error ? 'alert' : 'status'}
          className={`border-t border-line px-4 py-2.5 ${error ? 'bg-danger-soft' : 'bg-paper'}`}
        >
          <p className={`text-[12px] leading-relaxed ${error ? 'text-danger' : 'text-ink-soft'}`}>
            {error ?? rejectionReason(prediction?.rejection.reason)}
          </p>
        </div>
      )}
    </div>
  )
}
