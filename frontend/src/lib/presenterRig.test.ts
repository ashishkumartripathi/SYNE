import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'
import {
  REQUIRED_LEFT_FINGER_BONES,
  REQUIRED_PRESENTER_BONES,
  auditAllValidatedPoses,
  disposeObject3DResources,
  indexMixamoBones,
  normalizeMixamoBoneName,
  poseL2Distance,
} from './presenterRig'
import { getSignSequence } from './signAnimations'

function buildSyntheticRig(boneNames: string[]): THREE.Group {
  const root = new THREE.Group()
  for (const name of boneNames) {
    const obj = new THREE.Object3D()
    obj.name = name
    obj.quaternion.set(0.05, 0.1, 0.15, 0.98).normalize()
    root.add(obj)
  }
  return root
}

describe('presenterRig skeletal mapping, anatomical pose bounds, and GPU disposal', () => {
  it('normalizes both colon-delimited and Blender-sanitized Mixamo bone names', () => {
    expect(normalizeMixamoBoneName('mixamorig:RightHandIndex1')).toBe('RightHandIndex1')
    expect(normalizeMixamoBoneName('mixamorigRightHandIndex1')).toBe('RightHandIndex1')
    expect(normalizeMixamoBoneName('mixamorigSpine2.001')).toBe('Spine2')
    expect(normalizeMixamoBoneName('Hips')).toBe('Hips')
  })

  it('indexes complete 29 required presenter bones and 15 left-hand bones cleanly', () => {
    const fullNames = [
      ...REQUIRED_PRESENTER_BONES.map((n) => `mixamorig:${n}`),
      ...REQUIRED_LEFT_FINGER_BONES.map((n) => `mixamorig${n}`), // mixed style
    ]
    const rig = buildSyntheticRig(fullNames)
    const indexed = indexMixamoBones(rig)

    expect(indexed.report.compatible).toBe(true)
    expect(indexed.report.mappedRequiredCount).toBe(REQUIRED_PRESENTER_BONES.length)
    expect(indexed.report.missingRequired).toEqual([])
    expect(indexed.report.mappedLeftFingerCount).toBe(REQUIRED_LEFT_FINGER_BONES.length)

    // Lookup works identically with or without mixamorig: prefix
    expect(indexed.bones.get('mixamorig:RightHandIndex1')).toBeDefined()
    expect(indexed.bones.get('RightHandIndex1')).toBeDefined()
    expect(indexed.bones.get('mixamorig:LeftHandIndex1')).toBeDefined()
    expect(indexed.restQuats.get('mixamorig:RightArm')).toBeInstanceOf(THREE.Quaternion)
  })

  it('rejects incomplete rigs with explicit missing bone diagnostics', () => {
    const partial = buildSyntheticRig(
      REQUIRED_PRESENTER_BONES.filter((b) => !b.includes('Thumb')).map((n) => `mixamorig:${n}`),
    )
    const indexed = indexMixamoBones(partial)
    expect(indexed.report.compatible).toBe(false)
    expect(indexed.report.missingRequired).toEqual([
      'RightHandThumb1',
      'RightHandThumb2',
      'RightHandThumb3',
    ])
  })

  it('verifies anatomical limits, pairwise uniqueness, and gesture-profile alignment across all 12 signs', () => {
    const audit = auditAllValidatedPoses()
    const failed = audit.results.filter((r) => !r.valid)
    expect(failed).toEqual([])
    expect(audit.allValid).toBe(true)
    expect(audit.minPairwiseDistance).toBeGreaterThan(0.25)

    const up = getSignSequence('thumbs_up').pose!
    const down = getSignSequence('thumbs_down').pose!
    expect(poseL2Distance(up, down)).toBeGreaterThan(1.0)
    expect(Math.abs(up.forearmTwistY - down.forearmTwistY) + Math.abs(up.wristFlexX - down.wristFlexX)).toBeGreaterThan(1.0)

    const openPalm = getSignSequence('open_palm').pose!
    const fourFingers = getSignSequence('four_fingers').pose!
    expect(poseL2Distance(openPalm, fourFingers)).toBeGreaterThan(0.4)
  })

  it('disposes unique geometries, materials, and textures safely without double-disposal', () => {
    const tex = new THREE.Texture()
    const texDispose = vi.spyOn(tex, 'dispose')
    const geo = new THREE.BoxGeometry(1, 1, 1)
    const geoDispose = vi.spyOn(geo, 'dispose')
    const mat = new THREE.MeshStandardMaterial({ map: tex, normalMap: tex })
    const matDispose = vi.spyOn(mat, 'dispose')

    const group = new THREE.Group()
    const meshA = new THREE.Mesh(geo, mat)
    const meshB = new THREE.Mesh(geo, mat)
    group.add(meshA, meshB)

    const summary = disposeObject3DResources(group)
    expect(summary).toEqual({
      geometriesDisposed: 1,
      materialsDisposed: 1,
      texturesDisposed: 1,
    })
    expect(geoDispose).toHaveBeenCalledTimes(1)
    expect(matDispose).toHaveBeenCalledTimes(1)
    expect(texDispose).toHaveBeenCalledTimes(1)
  })
})
