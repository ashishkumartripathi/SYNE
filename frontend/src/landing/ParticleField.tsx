import { useEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'

export interface ParticleFieldProps {
  pointerRef: React.MutableRefObject<{ x: number; y: number; active: boolean }>
  reducedMotion: boolean
  count?: number
}

const PALETTE = [
  new THREE.Color('#FF5A1F'), // Vibrant Ember Orange
  new THREE.Color('#C83E16'), // Burnt Orange
  new THREE.Color('#961A12'), // Deep Crimson Red
  new THREE.Color('#A39C93'), // Warm Muted Ash
]

/**
 * Restrained, localized Three.js particle field surrounding the human figure.
 * Uses pre-allocated typed arrays and BufferAttributes so the render loop
 * performs zero heap allocations and triggers zero React re-renders.
 */
export default function ParticleField({ pointerRef, reducedMotion, count = 150 }: ParticleFieldProps) {
  const pointsRef = useRef<THREE.Points>(null)

  const { geometry, basePositions, phases, mapTex } = useMemo(() => {
    const pos = new Float32Array(count * 3)
    const base = new Float32Array(count * 3)
    const col = new Float32Array(count * 3)
    const ph = new Float32Array(count)

    // Deterministic seeded LCG so initial composition stays balanced and repeatable
    let seed = 42197
    const rand = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0
      return seed / 4294967296
    }

    for (let i = 0; i < count; i += 1) {
      // Elliptical halo strictly behind upper torso/shoulders so fingers & face stay clear
      const angle = rand() * Math.PI * 2
      const radiusX = 0.34 + rand() * 0.42
      const radiusY = 0.24 + rand() * 0.28
      const x = Math.cos(angle) * radiusX
      const y = 1.24 + Math.sin(angle) * radiusY
      const z = -0.56 + rand() * 0.36

      base[i * 3] = x
      base[i * 3 + 1] = y
      base[i * 3 + 2] = z
      pos[i * 3] = x
      pos[i * 3 + 1] = y
      pos[i * 3 + 2] = z
      ph[i] = rand() * Math.PI * 2

      const pick = rand()
      const color =
        pick < 0.44 ? PALETTE[0] : pick < 0.68 ? PALETTE[1] : pick < 0.84 ? PALETTE[3] : PALETTE[2]
      col[i * 3] = color.r
      col[i * 3 + 1] = color.g
      col[i * 3 + 2] = color.b
    }

    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3))
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3))

    // Soft circular dot texture rendered once in memory (null in jsdom test envs without 2D canvas)
    const canvas = typeof document !== 'undefined' ? document.createElement('canvas') : null
    let tex: THREE.CanvasTexture | null = null
    if (canvas) {
      canvas.width = 32
      canvas.height = 32
      const ctx = canvas.getContext('2d')
      if (ctx) {
        const grad = ctx.createRadialGradient(16, 16, 2, 16, 16, 15)
        grad.addColorStop(0, 'rgba(255,255,255,1)')
        grad.addColorStop(0.55, 'rgba(255,255,255,0.75)')
        grad.addColorStop(1, 'rgba(255,255,255,0)')
        ctx.fillStyle = grad
        ctx.fillRect(0, 0, 32, 32)
        tex = new THREE.CanvasTexture(canvas)
      }
    }

    return { geometry: geo, basePositions: base, phases: ph, mapTex: tex }
  }, [count])

  useEffect(() => {
    return () => {
      geometry.dispose()
      mapTex?.dispose()
    }
  }, [geometry, mapTex])

  useFrame((state, delta) => {
    if (reducedMotion || !pointsRef.current) return

    const posAttr = geometry.getAttribute('position') as THREE.BufferAttribute
    const arr = posAttr.array as Float32Array
    const t = state.clock.elapsedTime
    const step = Math.min(1, delta * 5.2)

    // Map normalized pointer (-1..1) onto upper-torso halo plane
    const pointerActive = pointerRef.current.active
    const ptrX = pointerRef.current.x * 0.85
    const ptrY = 1.24 - pointerRef.current.y * 0.52
    const radiusSq = 0.52 * 0.52

    for (let i = 0; i < count; i += 1) {
      const idx = i * 3
      const bx = basePositions[idx]
      const by = basePositions[idx + 1]
      const bz = basePositions[idx + 2]
      const phase = phases[i]

      // Subtle localized breathing float around home point
      let targetX = bx + Math.sin(t * 0.45 + phase) * 0.016
      let targetY = by + Math.cos(t * 0.38 + phase) * 0.018
      let targetZ = bz + Math.sin(t * 0.32 + phase * 1.3) * 0.014

      if (pointerActive) {
        const dx = targetX - ptrX
        const dy = targetY - ptrY
        const dSq = dx * dx + dy * dy
        if (dSq < radiusSq && dSq > 0.0001) {
          const dist = Math.sqrt(dSq)
          const falloff = 1 - dist / 0.54
          const strength = falloff * falloff * 0.24
          targetX += (dx / dist) * strength + Math.sin(phase * 7.1) * 0.012
          targetY += (dy / dist) * strength + Math.cos(phase * 5.3) * 0.012
          targetZ += falloff * 0.08
        }
      }

      arr[idx] += (targetX - arr[idx]) * step
      arr[idx + 1] += (targetY - arr[idx + 1]) * step
      arr[idx + 2] += (targetZ - arr[idx + 2]) * step
    }

    posAttr.needsUpdate = true
  })

  return (
    <points ref={pointsRef} geometry={geometry} frustumCulled={false}>
      <pointsMaterial
        size={0.025}
        vertexColors
        map={mapTex ?? undefined}
        transparent
        opacity={0.56}
        depthWrite={false}
        sizeAttenuation
      />
    </points>
  )
}
