import type { RecognitionStatus } from './types'

export interface StatusMeta {
  label: string
  /** One sentence the UI can show verbatim; explains what the state means. */
  description: string
  tone: 'ok' | 'hold' | 'warn' | 'idle'
}

/**
 * Single definition of how each recognition state is presented.
 *
 * These five states are the product's honesty contract: a camera that sees no
 * hand must not look like a camera that saw a letter, and "uncertain" must not be
 * disguised as "recognised with 51% confidence".
 */
export const STATUS_META: Record<RecognitionStatus, StatusMeta> = {
  recognized: {
    label: 'Recognised',
    description: 'A gesture was identified above the confidence and margin thresholds.',
    tone: 'ok',
  },
  uncertain: {
    label: 'Uncertain',
    description: 'A plausible gesture exists, but the decision is not safe enough to insert.',
    tone: 'hold',
  },
  unknown: {
    label: 'Not in vocabulary',
    description: 'A hand is visible, but no supported gesture explains it.',
    tone: 'warn',
  },
  rest: {
    label: 'Hand at rest',
    description: 'A hand is in frame but held in the rest position — nothing is inserted.',
    tone: 'idle',
  },
  no_hand: {
    label: 'No hand detected',
    description: 'The detector found no hand in this frame.',
    tone: 'idle',
  },
}

export const REJECTION_COPY: Record<string, string> = {
  low_confidence: 'Top score is below the acceptance threshold.',
  unsupported_or_low_confidence: 'Handshape is unsupported or below the acceptance certainty threshold.',
  low_margin: 'The top two candidates are too close to separate.',
  ambiguous_margin: 'The top two candidate gestures are too close to separate.',
  hand_too_small: 'The hand is too small in frame to read finger detail.',
  no_hand_detected: 'No hand in this frame.',
  rest_ambiguous: 'Possibly the rest pose, but not decisively.',
  no_candidates: 'The model returned no usable class.',
  single_hand_only: 'Only one hand detected — both hands are required for G01–G04.',
  low_hand_confidence: 'Hand detection confidence is too low on one or both hands. Improve lighting and framing.',
  clapping_requires_temporal_sequence: 'Clapping (G01) requires a multi-frame motion sequence rather than a single static image.',
  incomplete_two_hand_sequence: 'Keep both hands clearly visible across consecutive frames during the motion.',
  insufficient_clapping_duration: 'Perform a slightly longer clapping motion across consecutive frames.',
  invalid_clapping_hand_posture: 'Clapping requires open/flat palms rather than curled fists or thumbs-up.',
  clapping_requires_open_palms: 'Keep both palms open/flat while moving hands together and apart.',
  hands_never_approached_clap_proximity: 'Bring both palms closer together and apart repeatedly for Clapping.',
  insufficient_clapping_oscillation: 'Move palms clearly together and apart — static hands near each other are rejected.',
  requires_repeated_clap_cycles: 'Repeat the clapping approach-and-separation motion cleanly.',
  weak_clapping_pattern: 'Clapping cycle was too weak or irregular to confirm.',
  index_fingers_not_crossed: 'Cross both extended index fingers in an X for Good Luck (G02).',
  non_index_fingers_not_curled: 'Curl middle, ring, and pinky fingers while crossing your index fingers.',
  index_crossing_angle_invalid: 'Cross both index fingers clearly rather than holding them parallel.',
  hands_too_overlapping: 'Separate your wrists slightly so both hands remain distinct.',
  good_luck_geometry_incomplete: 'Crossing index geometry was incomplete or unclear.',
  thumbs_not_pointing_upward: 'Point both thumbs upward cleanly for Good (G03).',
  fingers_not_flexed: 'Curl your remaining four fingers into both palms for Good (G03).',
  hands_not_distinct: 'Keep both hands separated in frame so both thumbs-up are clearly tracked.',
  both_hands_thumbs_up_required: 'Both hands must display upward thumbs-up for Good (G03).',
  triangle_requires_open_hands: 'Keep both hands open along the sides and thumbs inward at the base for Triangle (G04).',
  triangle_apex_or_base_open: 'Touch index fingertips together at the top apex and thumbs at the bottom base for Triangle (G04).',
  hands_not_forming_triangle: 'Form a clear upper apex and wider lower base rather than holding palms vertical.',
  triangle_geometry_incomplete: 'Triangular geometry was incomplete or unstable across frames.',
}

export function rejectionReason(code: string | null | undefined): string | null {
  if (!code) return null
  return REJECTION_COPY[code] ?? code
}
