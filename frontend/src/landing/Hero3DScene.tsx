import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { Suspense, useLayoutEffect, useRef } from 'react'
import * as THREE from 'three'
import HeroHumanModel from './HeroHumanModel'
import ParticleField from './ParticleField'

export interface Hero3DSceneProps {
  activeSignId: string | null
  playing: boolean
  slowMode: boolean
  replayNonce: number
  reducedMotion: boolean
  lowPerf: boolean
  speaking?: boolean
  modelUrl?: string
  showParticles?: boolean
  onCycleComplete?: () => void
}

const CAMERA_BASE = new THREE.Vector3(0.14, 1.07, 4.26)
const CAMERA_TARGET = new THREE.Vector3(0, 0.84, 0.02)

function CameraRig({
  pointerRef,
  reducedMotion,
}: {
  pointerRef: React.MutableRefObject<{ x: number; y: number; active: boolean }>
  reducedMotion: boolean
}) {
  const { camera } = useThree()

  useLayoutEffect(() => {
    camera.position.copy(CAMERA_BASE)
    camera.lookAt(CAMERA_TARGET)
    camera.updateProjectionMatrix()
  }, [camera])

  useFrame((_, delta) => {
    const dt = Math.min(0.05, delta)
    const offsetX = !reducedMotion && pointerRef.current.active ? pointerRef.current.x * 0.055 : 0
    const offsetY = !reducedMotion && pointerRef.current.active ? -pointerRef.current.y * 0.03 : 0
    const alpha = reducedMotion ? 1 : Math.min(1, dt * 4.5)

    camera.position.x += (CAMERA_BASE.x + offsetX - camera.position.x) * alpha
    camera.position.y += (CAMERA_BASE.y + offsetY - camera.position.y) * alpha
    camera.position.z = CAMERA_BASE.z
    camera.lookAt(CAMERA_TARGET)
  })

  return null
}

/**
 * Lazy-loaded WebGL studio canvas rendering the rigged 3D human character,
 * aimed camera rig, three-point soft studio lighting, floor grounding, and
 * localized interactive particle halo.
 */
export default function Hero3DScene({
  activeSignId,
  playing,
  slowMode,
  replayNonce,
  reducedMotion,
  lowPerf,
  speaking = false,
  modelUrl,
  showParticles = true,
  onCycleComplete,
}: Hero3DSceneProps) {
  const pointerRef = useRef({ x: 0, y: 0, active: false })

  return (
    <div
      className="relative h-full w-full touch-pan-y select-none"
      onPointerMove={(e) => {
        const rect = e.currentTarget.getBoundingClientRect()
        if (rect.width <= 0 || rect.height <= 0) return
        pointerRef.current.x = ((e.clientX - rect.left) / rect.width - 0.5) * 2
        pointerRef.current.y = ((e.clientY - rect.top) / rect.height - 0.5) * 2
        pointerRef.current.active = true
      }}
      onPointerLeave={() => {
        pointerRef.current.active = false
        pointerRef.current.x = 0
        pointerRef.current.y = 0
      }}
      aria-label="Interactive 3D SYNE character demonstrating static gestures"
      role="img"
    >
      <Canvas
        shadows
        dpr={lowPerf ? [1, 1.25] : [1, 1.75]}
        camera={{ position: [0.14, 1.07, 4.26], fov: 30, near: 0.1, far: 25 }}
        gl={{ antialias: true, alpha: true, powerPreference: 'high-performance' }}
      >
        <CameraRig pointerRef={pointerRef} reducedMotion={reducedMotion} />

        <ambientLight intensity={0.78} color="#F8FAFC" />
        <hemisphereLight args={['#FFFFFF', '#D5E2F1', 0.62]} />
        <directionalLight
          position={[2.2, 3.4, 2.8]}
          intensity={1.45}
          color="#FFFDF8"
          castShadow
          shadow-mapSize-width={1024}
          shadow-mapSize-height={1024}
          shadow-camera-near={0.5}
          shadow-camera-far={9}
          shadow-camera-left={-1.15}
          shadow-camera-right={1.15}
          shadow-camera-top={2.15}
          shadow-camera-bottom={-0.15}
          shadow-bias={-0.0004}
        />
        <directionalLight position={[-2.4, 1.8, 1.6]} intensity={0.62} color="#D6E7FA" />
        <directionalLight position={[0.45, 2.1, -2.2]} intensity={0.72} color="#FFFFFF" />

        {!lowPerf && showParticles && (
          <ParticleField
            pointerRef={pointerRef}
            reducedMotion={reducedMotion}
            count={112}
          />
        )}

        <Suspense fallback={null}>
          <HeroHumanModel
            key={modelUrl || 'default'}
            pointerRef={pointerRef}
            activeSignId={activeSignId}
            playing={playing}
            slowMode={slowMode}
            replayNonce={replayNonce}
            reducedMotion={reducedMotion}
            speaking={speaking}
            modelUrl={modelUrl}
            onCycleComplete={onCycleComplete}
          />
        </Suspense>
      </Canvas>
    </div>
  )
}
