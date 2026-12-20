import { describe, expect, it } from 'vitest'
import {
  extractNonManualFromFace,
  extractPoseAnchorsFromLandmarks,
  type NormalizedLandmark,
} from './holisticExtractors'

function makePoseLandmarks(): NormalizedLandmark[] {
  const pts: NormalizedLandmark[] = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5, z: 0, visibility: 0.9 }))
  pts[0] = { x: 0.5, y: 0.24, z: 0, visibility: 0.95 } // nose
  pts[11] = { x: 0.64, y: 0.44, z: 0, visibility: 0.94 } // left shoulder
  pts[12] = { x: 0.36, y: 0.44, z: 0, visibility: 0.92 } // right shoulder
  pts[23] = { x: 0.60, y: 0.78, z: 0, visibility: 0.88 } // left hip
  pts[24] = { x: 0.40, y: 0.78, z: 0, visibility: 0.88 } // right hip
  return pts
}

function makeFaceLandmarks(noseX = 0.5, noseY = 0.24): NormalizedLandmark[] {
  const pts: NormalizedLandmark[] = Array.from({ length: 468 }, () => ({ x: 0.5, y: 0.24, z: 0 }))
  pts[1] = { x: noseX, y: noseY, z: 0 } // nose tip
  pts[10] = { x: 0.5, y: 0.14, z: 0 } // forehead top
  pts[152] = { x: 0.5, y: 0.33, z: 0 } // chin
  pts[33] = { x: 0.44, y: 0.21, z: 0 } // left eye outer
  pts[263] = { x: 0.56, y: 0.21, z: 0 } // right eye outer
  pts[65] = { x: 0.46, y: 0.175, z: 0 }
  pts[159] = { x: 0.46, y: 0.21, z: 0 }
  pts[13] = { x: 0.5, y: 0.27, z: 0 }
  pts[14] = { x: 0.5, y: 0.285, z: 0 }
  return pts
}

describe('holisticExtractors', () => {
  it('extracts synchronized pose anchors fusing face chin and forehead cleanly', () => {
    const pose = extractPoseAnchorsFromLandmarks(makePoseLandmarks(), makeFaceLandmarks())
    expect(pose).not.toBeNull()
    expect(pose!.shoulder_center[0]).toBeCloseTo(0.5, 4)
    expect(pose!.shoulder_center[1]).toBeCloseTo(0.44, 4)
    expect(pose!.shoulder_width).toBeCloseTo(0.28, 3)
    expect(pose!.chin).toEqual([0.5, 0.33])
    expect(pose!.forehead).toEqual([0.5, 0.14])
    expect(pose!.chest![1]).toBeCloseTo(0.44 + 0.32 * (0.78 - 0.44), 3)
    expect(pose!.confidence).toBeCloseTo(0.93, 2)
  })

  it('returns null honestly when pose landmarks are absent or shoulder span invalid', () => {
    expect(extractPoseAnchorsFromLandmarks([])).toBeNull()
    const bad = makePoseLandmarks()
    bad[11] = { x: 0.5, y: 0.44, z: 0 }
    bad[12] = { x: 0.505, y: 0.44, z: 0 }
    expect(extractPoseAnchorsFromLandmarks(bad)).toBeNull()
  })

  it('extracts brow raise, mouth open blendshapes and head nod/shake velocities across frames', () => {
    const f1 = extractNonManualFromFace({
      faceLandmarks: makeFaceLandmarks(0.50, 0.24),
      blendshapes: [
        { categoryName: 'browInnerUp', score: 0.6 },
        { categoryName: 'browOuterUpLeft', score: 0.5 },
        { categoryName: 'browOuterUpRight', score: 0.5 },
        { categoryName: 'jawOpen', score: 0.4 },
      ],
      timestampMs: 1000,
      prevHead: null,
    })
    expect(f1.nms).not.toBeNull()
    expect(f1.nms!.brow_raise).toBeGreaterThan(0.5)
    expect(f1.nms!.mouth_open).toBeCloseTo(0.4, 2)
    expect(f1.nms!.head_nod_vel).toBe(0)

    const f2 = extractNonManualFromFace({
      faceLandmarks: makeFaceLandmarks(0.53, 0.24),
      blendshapes: [],
      timestampMs: 1200,
      prevHead: f1.nextHead,
    })
    expect(f2.nms!.head_shake_vel).toBeGreaterThan(0.5)
    expect(extractNonManualFromFace({ faceLandmarks: null, timestampMs: 1300 }).nms).toBeNull()
  })
})
