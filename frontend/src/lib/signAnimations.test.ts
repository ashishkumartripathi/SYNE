import { describe, expect, it } from 'vitest'
import {
  RELAXED_RIGHT_POSE,
  SIGN_SEQUENCES,
  VALIDATED_SIGN_SEQUENCES,
  getSignSequence,
} from './signAnimations'

const EXPECTED_CORE_IDS = [
  'open_palm',
  'closed_fist',
  'thumbs_up',
  'thumbs_down',
  'ok_sign',
  'peace_sign',
  'pointing_index',
  'three_fingers',
  'four_fingers',
  'i_love_you',
  'call_me',
  'l_sign',
]

describe('signAnimations validated pose catalog', () => {
  it('provides validated arm and finger joint poses for all 12 landmark_core static gestures', () => {
    expect(VALIDATED_SIGN_SEQUENCES).toHaveLength(12)
    for (const id of EXPECTED_CORE_IDS) {
      const seq = getSignSequence(id)
      expect(seq.id).toBe(id)
      expect(seq.available).toBe(true)
      expect(seq.category).toBe('static_validated')
      expect(seq.pose).toBeDefined()
      expect(Number.isFinite(seq.pose!.elbowFlexZ)).toBe(true)
      expect(Number.isFinite(seq.pose!.index.mcpCurl)).toBe(true)
      expect(Number.isFinite(seq.pose!.thumb.cmcCurl)).toBe(true)
    }
  })

  it('keeps relaxed baseline finite and marks unvalidated dynamic phrases unavailable', () => {
    expect(Number.isFinite(RELAXED_RIGHT_POSE.shoulderDropX)).toBe(true)
    const unavailable = SIGN_SEQUENCES.filter((s) => !s.available)
    expect(unavailable.length).toBeGreaterThanOrEqual(2)
    for (const item of unavailable) {
      expect(item.category).toBe('dynamic_unavailable')
      expect(item.pose).toBeUndefined()
      expect(item.unavailableReason).toBeTruthy()
    }
  })
})
