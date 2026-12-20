import { copyFileSync, mkdirSync, readdirSync, existsSync } from 'node:fs'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))
const frontendDir = dirname(__dirname)
const repoRoot = dirname(frontendDir)

const wasmSrc = join(frontendDir, 'node_modules', '@mediapipe', 'tasks-vision', 'wasm')
const wasmDest = join(frontendDir, 'public', 'mediapipe', 'wasm')
const mpModelsSrcDir = join(repoRoot, 'backend', 'models', 'mediapipe')
const publicMpDir = join(frontendDir, 'public', 'mediapipe')

mkdirSync(wasmDest, { recursive: true })
if (existsSync(wasmSrc)) {
  for (const name of readdirSync(wasmSrc)) {
    if (name.endsWith('.js') || name.endsWith('.wasm')) {
      copyFileSync(join(wasmSrc, name), join(wasmDest, name))
    }
  }
}

for (const modelName of ['hand_landmarker.task', 'pose_landmarker_lite.task', 'face_landmarker.task']) {
  const srcPath = join(mpModelsSrcDir, modelName)
  if (existsSync(srcPath)) {
    copyFileSync(srcPath, join(publicMpDir, modelName))
  }
}
console.log('Synced local offline MediaPipe WASM + hand/pose/face .task models to frontend/public/mediapipe/')
