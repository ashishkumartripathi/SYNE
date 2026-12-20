/**
 * Validated static gesture pose definitions aligned 1-to-1 with backend
 * `CORE_LANDMARK_VOCABULARY` (12 static gestures) and explicit unavailable entries
 * from `REFERENCE_VOCABULARY_19`.
 *
 * No random hand movement is generated: dynamic phrases that require multi-frame
 * temporal trajectories, two-hand interaction, or body-anchor tracking are explicitly
 * marked `available: false` with a technical reason.
 */

export interface FingerRigPose {
  /** Base MCP flexion in radians (+ curls finger toward palm). */
  mcpCurl: number
  /** Middle PIP flexion in radians (+ curls toward palm). */
  pipCurl: number
  /** Distal DIP flexion in radians (+ curls toward palm). */
  dipCurl: number
  /** Lateral spread / abduction at MCP in radians. */
  splay?: number
}

export interface ThumbRigPose {
  /** CMC flexion across palm. */
  cmcCurl: number
  /** CMC yaw / opposition rotation toward fingers. */
  opposition: number
  /** MCP flexion. */
  mcpCurl: number
  /** IP distal flexion. */
  ipCurl: number
}

export interface ArmAndHandPose {
  /** Right shoulder drop/lift delta around local X (+ lowers toward hip, lower value raises). */
  shoulderDropX: number
  /** Right shoulder swing forward around local Z (- swings forward into camera space). */
  shoulderForwardZ: number
  /** Right shoulder twist around local Y (+ turns arm outward). */
  shoulderTwistY: number
  /** Right elbow bend around local Z (- flexes elbow forward/up). */
  elbowFlexZ: number
  /** Right forearm pronation/supination around local Y. */
  forearmTwistY: number
  /** Right wrist flexion/extension around local X (+ flexes palm inward). */
  wristFlexX: number
  /** Right wrist radial/ulnar tilt around local Z. */
  wristTiltZ: number
  /** Right wrist twist around local Y (+ supinates palm to face viewer). */
  wristTwistY: number
  thumb: ThumbRigPose
  index: FingerRigPose
  middle: FingerRigPose
  ring: FingerRigPose
  pinky: FingerRigPose
}

export interface SignSequenceSpec {
  id: string
  label: string
  display: string
  category: 'static_validated' | 'dynamic_unavailable'
  available: boolean
  unavailableReason?: string
  handConfiguration: string
  limitations: string
  /** Duration to reach pose, hold clearly, and settle (seconds at 1.0x speed). */
  durationSec: number
  pose?: ArmAndHandPose
}

const EXTENDED_FINGER: FingerRigPose = { mcpCurl: 0.04, pipCurl: 0.05, dipCurl: 0.04, splay: 0 }
const CURLED_FINGER: FingerRigPose = { mcpCurl: 1.25, pipCurl: 1.48, dipCurl: 1.12, splay: 0 }

/** Natural relaxed standing right hand & arm beside torso. */
export const RELAXED_RIGHT_POSE: ArmAndHandPose = {
  shoulderDropX: 1.28,
  shoulderForwardZ: -0.06,
  shoulderTwistY: 0.12,
  elbowFlexZ: -0.22,
  forearmTwistY: 0.2,
  wristFlexX: 0.06,
  wristTiltZ: 0,
  wristTwistY: 0.15,
  thumb: { cmcCurl: 0.25, opposition: 0.35, mcpCurl: 0.18, ipCurl: 0.15 },
  index: { mcpCurl: 0.24, pipCurl: 0.32, dipCurl: 0.22, splay: 0 },
  middle: { mcpCurl: 0.28, pipCurl: 0.36, dipCurl: 0.24, splay: 0 },
  ring: { mcpCurl: 0.32, pipCurl: 0.4, dipCurl: 0.28, splay: 0 },
  pinky: { mcpCurl: 0.35, pipCurl: 0.44, dipCurl: 0.3, splay: 0 },
}

const PRESENT_ARM: Omit<ArmAndHandPose, 'thumb' | 'index' | 'middle' | 'ring' | 'pinky'> = {
  shoulderDropX: 0.8,
  shoulderForwardZ: -0.5,
  shoulderTwistY: 0,
  elbowFlexZ: -2.1,
  forearmTwistY: 0.4,
  wristFlexX: -0.5,
  wristTiltZ: 0,
  wristTwistY: -0.8,
}

export const SIGN_SEQUENCES: SignSequenceSpec[] = [
  {
    id: 'open_palm',
    label: 'Open Palm',
    display: 'HELLO',
    category: 'static_validated',
    available: true,
    handConfiguration: 'All five digits extended and comfortably spread, palm facing camera.',
    limitations: 'Static pose matching landmark_core rule; canonical ASL HELLO adds outward motion.',
    durationSec: 2.6,
    pose: {
      ...PRESENT_ARM,
      thumb: { cmcCurl: 0.06, opposition: -0.18, mcpCurl: 0.04, ipCurl: 0.03 },
      index: { ...EXTENDED_FINGER, splay: -0.14 },
      middle: { ...EXTENDED_FINGER, splay: -0.03 },
      ring: { ...EXTENDED_FINGER, splay: 0.06 },
      pinky: { ...EXTENDED_FINGER, splay: 0.15 },
    },
  },
  {
    id: 'closed_fist',
    label: 'Closed Fist',
    display: 'STOP',
    category: 'static_validated',
    available: true,
    handConfiguration: 'Index, middle, ring, and pinky curled into palm; thumb tucked neutrally.',
    limitations: 'Static pose matching landmark_core rule.',
    durationSec: 2.4,
    pose: {
      ...PRESENT_ARM,
      thumb: { cmcCurl: 0.58, opposition: 0.65, mcpCurl: 0.65, ipCurl: 0.48 },
      index: { ...CURLED_FINGER },
      middle: { ...CURLED_FINGER },
      ring: { ...CURLED_FINGER },
      pinky: { ...CURLED_FINGER },
    },
  },
  {
    id: 'thumbs_up',
    label: 'Thumbs Up',
    display: 'YES',
    category: 'static_validated',
    available: true,
    handConfiguration: 'Thumb extended upward above wrist; four fingers curled.',
    limitations: 'Static thumbs-up trigger; distinct from ASL head-nodding S-fist YES.',
    durationSec: 2.4,
    pose: {
      ...PRESENT_ARM,
      shoulderDropX: 0.72,
      shoulderForwardZ: -0.68,
      elbowFlexZ: -1.35,
      forearmTwistY: 0.9,
      wristFlexX: -0.15,
      wristTwistY: 0,
      wristTiltZ: -0.2,
      thumb: { cmcCurl: -0.22, opposition: 0.55, mcpCurl: -0.05, ipCurl: 0 },
      index: { ...CURLED_FINGER },
      middle: { ...CURLED_FINGER },
      ring: { ...CURLED_FINGER },
      pinky: { ...CURLED_FINGER },
    },
  },
  {
    id: 'thumbs_down',
    label: 'Thumbs Down',
    display: 'NO',
    category: 'static_validated',
    available: true,
    handConfiguration: 'Thumb extended downward below wrist; four fingers curled.',
    limitations: 'Static thumbs-down trigger; orientation-dependent.',
    durationSec: 2.4,
    pose: {
      ...PRESENT_ARM,
      shoulderDropX: 0.68,
      shoulderForwardZ: -0.72,
      elbowFlexZ: -1.05,
      forearmTwistY: -1.9,
      wristFlexX: -0.25,
      wristTwistY: 0,
      wristTiltZ: 0.45,
      thumb: { cmcCurl: -0.22, opposition: 0.55, mcpCurl: -0.05, ipCurl: 0 },
      index: { ...CURLED_FINGER },
      middle: { ...CURLED_FINGER },
      ring: { ...CURLED_FINGER },
      pinky: { ...CURLED_FINGER },
    },
  },
  {
    id: 'ok_sign',
    label: 'OK Sign',
    display: 'OK',
    category: 'static_validated',
    available: true,
    handConfiguration: 'Thumb tip and index tip pinched together; middle, ring, and pinky extended.',
    limitations: 'Requires clear thumb-index aperture.',
    durationSec: 2.6,
    pose: {
      ...PRESENT_ARM,
      thumb: { cmcCurl: 0.46, opposition: 0.68, mcpCurl: 0.42, ipCurl: 0.35 },
      index: { mcpCurl: 0.88, pipCurl: 1.05, dipCurl: 0.72, splay: 0.04 },
      middle: { ...EXTENDED_FINGER, splay: -0.05 },
      ring: { ...EXTENDED_FINGER, splay: 0.05 },
      pinky: { ...EXTENDED_FINGER, splay: 0.14 },
    },
  },
  {
    id: 'peace_sign',
    label: 'Peace / Two',
    display: 'PEACE',
    category: 'static_validated',
    available: true,
    handConfiguration: 'Index and middle fingers extended in a V shape; thumb, ring, pinky curled.',
    limitations: 'Requires visible V separation between index and middle.',
    durationSec: 2.5,
    pose: {
      ...PRESENT_ARM,
      thumb: { cmcCurl: 0.56, opposition: 0.72, mcpCurl: 0.55, ipCurl: 0.45 },
      index: { ...EXTENDED_FINGER, splay: -0.14 },
      middle: { ...EXTENDED_FINGER, splay: 0.14 },
      ring: { ...CURLED_FINGER },
      pinky: { ...CURLED_FINGER },
    },
  },
  {
    id: 'pointing_index',
    label: 'Pointing Index',
    display: 'ATTENTION',
    category: 'static_validated',
    available: true,
    handConfiguration: 'Index finger extended upward; thumb, middle, ring, and pinky curled.',
    limitations: 'Static single-hand pointing handshape.',
    durationSec: 2.4,
    pose: {
      ...PRESENT_ARM,
      thumb: { cmcCurl: 0.54, opposition: 0.68, mcpCurl: 0.55, ipCurl: 0.45 },
      index: { ...EXTENDED_FINGER },
      middle: { ...CURLED_FINGER },
      ring: { ...CURLED_FINGER },
      pinky: { ...CURLED_FINGER },
    },
  },
  {
    id: 'three_fingers',
    label: 'Three Fingers',
    display: 'THREE',
    category: 'static_validated',
    available: true,
    handConfiguration: 'Index, middle, and ring extended; thumb and pinky curled.',
    limitations: 'Thumb must remain tucked across palm.',
    durationSec: 2.5,
    pose: {
      ...PRESENT_ARM,
      thumb: { cmcCurl: 0.58, opposition: 0.74, mcpCurl: 0.55, ipCurl: 0.45 },
      index: { ...EXTENDED_FINGER, splay: -0.1 },
      middle: { ...EXTENDED_FINGER, splay: 0 },
      ring: { ...EXTENDED_FINGER, splay: 0.1 },
      pinky: { ...CURLED_FINGER },
    },
  },
  {
    id: 'four_fingers',
    label: 'Four Fingers',
    display: 'FOUR',
    category: 'static_validated',
    available: true,
    handConfiguration: 'Index, middle, ring, and pinky extended; thumb tucked across palm.',
    limitations: 'Thumb tuck distinguishes FOUR from Open Palm.',
    durationSec: 2.5,
    pose: {
      ...PRESENT_ARM,
      thumb: { cmcCurl: 0.72, opposition: 0.85, mcpCurl: 0.68, ipCurl: 0.52 },
      index: { ...EXTENDED_FINGER, splay: -0.1 },
      middle: { ...EXTENDED_FINGER, splay: -0.02 },
      ring: { ...EXTENDED_FINGER, splay: 0.05 },
      pinky: { ...EXTENDED_FINGER, splay: 0.13 },
    },
  },
  {
    id: 'i_love_you',
    label: 'ILY Sign',
    display: 'I LOVE YOU',
    category: 'static_validated',
    available: true,
    handConfiguration: 'Thumb, index, and pinky extended; middle and ring curled into palm.',
    limitations: 'Static single-hand ASL ILY sign.',
    durationSec: 2.6,
    pose: {
      ...PRESENT_ARM,
      thumb: { cmcCurl: 0.04, opposition: -0.22, mcpCurl: 0.03, ipCurl: 0.02 },
      index: { ...EXTENDED_FINGER, splay: -0.08 },
      middle: { ...CURLED_FINGER },
      ring: { ...CURLED_FINGER },
      pinky: { ...EXTENDED_FINGER, splay: 0.14 },
    },
  },
  {
    id: 'call_me',
    label: 'Call / Shaka',
    display: 'CALL',
    category: 'static_validated',
    available: true,
    handConfiguration: 'Thumb and pinky extended; index, middle, and ring curled.',
    limitations: 'Pinky must stay clearly extended.',
    durationSec: 2.5,
    pose: {
      ...PRESENT_ARM,
      thumb: { cmcCurl: 0.04, opposition: -0.2, mcpCurl: 0.02, ipCurl: 0.02 },
      index: { ...CURLED_FINGER },
      middle: { ...CURLED_FINGER },
      ring: { ...CURLED_FINGER },
      pinky: { ...EXTENDED_FINGER, splay: 0.16 },
    },
  },
  {
    id: 'l_sign',
    label: 'L Shape (Space)',
    display: 'SPACE',
    category: 'static_validated',
    available: true,
    handConfiguration: 'Thumb and index extended perpendicular; middle, ring, and pinky curled.',
    limitations: 'Used as transcript word separator in landmark_core.',
    durationSec: 2.4,
    pose: {
      ...PRESENT_ARM,
      thumb: { cmcCurl: 0.02, opposition: -0.28, mcpCurl: 0.02, ipCurl: 0.02 },
      index: { ...EXTENDED_FINGER },
      middle: { ...CURLED_FINGER },
      ring: { ...CURLED_FINGER },
      pinky: { ...CURLED_FINGER },
    },
  },
  {
    id: 'my_name_is',
    label: 'MY NAME IS (Phrase)',
    display: 'UNAVAILABLE',
    category: 'dynamic_unavailable',
    available: false,
    unavailableReason: 'Requires multi-sign temporal sequence, chest anchor, and two-handed H-tap.',
    handConfiguration: 'Unavailable in current static validation set.',
    limitations: 'Not animated to avoid fabricating non-validated continuous sign motion.',
    durationSec: 0,
  },
  {
    id: 'thank_you',
    label: 'THANK YOU (Dynamic)',
    display: 'UNAVAILABLE',
    category: 'dynamic_unavailable',
    available: false,
    unavailableReason: 'Requires chin anchor and calibrated outward trajectory not yet validated.',
    handConfiguration: 'Unavailable in current static validation set.',
    limitations: 'Shown explicitly as unvalidated rather than synthesized inaccurately.',
    durationSec: 0,
  },
]

export const VALIDATED_SIGN_SEQUENCES = SIGN_SEQUENCES.filter((s) => s.available && s.pose)

export function getSignSequence(id: string): SignSequenceSpec {
  return SIGN_SEQUENCES.find((s) => s.id === id) ?? SIGN_SEQUENCES[0]
}
