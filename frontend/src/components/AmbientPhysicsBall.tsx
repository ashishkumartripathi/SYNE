import { useEffect, useRef } from 'react'
import {
  DEFAULT_BALL_CONFIG,
  createInitialBallState,
  stepBallPhysics,
  type BallState,
} from '../lib/ballPhysics'

/**
 * Subtle ambient physics-driven roaming sphere rendered behind UI layers (`z-0`).
 * Automatically pauses when the browser tab is hidden and disables animation under
 * `prefers-reduced-motion: reduce`.
 */
export default function AmbientPhysicsBall() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    if (mq?.matches) return

    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    let width = window.innerWidth || 1280
    let height = window.innerHeight || 720
    const dpr = Math.min(2, window.devicePixelRatio || 1)

    const resize = () => {
      width = window.innerWidth || 1280
      height = window.innerHeight || 720
      canvas.width = Math.round(width * dpr)
      canvas.height = Math.round(height * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }
    resize()
    window.addEventListener('resize', resize)

    let ball: BallState = createInitialBallState({ width, height }, 14)
    let rafId = 0
    let lastTs = performance.now()
    let paused = document.visibilityState !== 'visible'

    const onVis = () => {
      paused = document.visibilityState !== 'visible'
      lastTs = performance.now()
    }
    document.addEventListener('visibilitychange', onVis)

    const renderFrame = (now: number) => {
      if (!paused) {
        const dt = (now - lastTs) / 1000
        lastTs = now
        ball = stepBallPhysics(ball, { width, height }, dt, DEFAULT_BALL_CONFIG)

        ctx.clearRect(0, 0, width, height)

        // Subtle floor shadow proximity cue when approaching viewport bottom
        const heightRatio = Math.max(0, Math.min(1, ball.y / Math.max(1, height)))
        if (heightRatio > 0.72) {
          const shadowAlpha = ((heightRatio - 0.72) / 0.28) * 0.08
          ctx.beginPath()
          ctx.ellipse(ball.x, height - 6, ball.radius * 1.1, ball.radius * 0.28, 0, 0, Math.PI * 2)
          ctx.fillStyle = `rgba(18, 17, 16, ${shadowAlpha.toFixed(3)})`
          ctx.fill()
        }

        // Translucent warm ivory/ember sphere
        ctx.save()
        ctx.globalAlpha = 0.24
        const grad = ctx.createRadialGradient(
          ball.x - ball.radius * 0.35,
          ball.y - ball.radius * 0.35,
          ball.radius * 0.12,
          ball.x,
          ball.y,
          ball.radius,
        )
        grad.addColorStop(0, '#FFFEFA')
        grad.addColorStop(0.55, '#F4BC9E')
        grad.addColorStop(0.88, '#D9380E')
        grad.addColorStop(1, 'rgba(163, 28, 20, 0.35)')

        ctx.beginPath()
        ctx.arc(ball.x, ball.y, ball.radius, 0, Math.PI * 2)
        ctx.fillStyle = grad
        ctx.fill()

        ctx.beginPath()
        ctx.arc(ball.x + ball.radius * 0.32, ball.y - ball.radius * 0.28, 2.4, 0, Math.PI * 2)
        ctx.fillStyle = 'rgba(255, 90, 31, 0.7)'
        ctx.fill()
        ctx.restore()
      } else {
        lastTs = now
      }
      rafId = window.requestAnimationFrame(renderFrame)
    }

    rafId = window.requestAnimationFrame(renderFrame)

    return () => {
      window.cancelAnimationFrame(rafId)
      window.removeEventListener('resize', resize)
      document.removeEventListener('visibilitychange', onVis)
    }
  }, [])

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 h-full w-full"
    />
  )
}
