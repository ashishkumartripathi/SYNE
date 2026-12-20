import { EDGES } from '../lib/handLandmarks'

type Pt = readonly [number, number]

interface GlyphPose {
  points: readonly Pt[]
  activeTips: readonly number[]
  wristRing?: boolean
}

const DEFAULT_PALM: readonly [Pt, Pt, Pt, Pt, Pt] = [
  [50, 86], // 0 wrist
  [27, 56], // 5 index mcp
  [41, 52], // 9 middle mcp
  [56, 54], // 13 ring mcp
  [70, 59], // 17 pinky mcp
]

function buildUpPose(opts: {
  thumb: readonly [Pt, Pt, Pt, Pt]
  index: readonly [Pt, Pt, Pt]
  middle: readonly [Pt, Pt, Pt]
  ring: readonly [Pt, Pt, Pt]
  pinky: readonly [Pt, Pt, Pt]
  activeTips: readonly number[]
}): GlyphPose {
  const [w, im, mm, rm, pm] = DEFAULT_PALM
  return {
    activeTips: opts.activeTips,
    points: [
      w,
      opts.thumb[0],
      opts.thumb[1],
      opts.thumb[2],
      opts.thumb[3],
      im,
      opts.index[0],
      opts.index[1],
      opts.index[2],
      mm,
      opts.middle[0],
      opts.middle[1],
      opts.middle[2],
      rm,
      opts.ring[0],
      opts.ring[1],
      opts.ring[2],
      pm,
      opts.pinky[0],
      opts.pinky[1],
      opts.pinky[2],
    ],
  }
}

const CURLED_IDX: readonly [Pt, Pt, Pt] = [
  [30, 62],
  [34, 70],
  [36, 63],
]
const CURLED_MID: readonly [Pt, Pt, Pt] = [
  [43, 60],
  [46, 70],
  [47, 63],
]
const CURLED_RNG: readonly [Pt, Pt, Pt] = [
  [56, 61],
  [57, 71],
  [57, 64],
]
const CURLED_PNK: readonly [Pt, Pt, Pt] = [
  [68, 65],
  [67, 73],
  [65, 67],
]
const TUCKED_THM: readonly [Pt, Pt, Pt, Pt] = [
  [35, 76],
  [31, 66],
  [39, 63],
  [48, 65],
]

const POSES: Record<string, GlyphPose> = {
  open_palm: buildUpPose({
    thumb: [
      [35, 76],
      [23, 66],
      [15, 54],
      [11, 42],
    ],
    index: [
      [25, 40],
      [24, 27],
      [23, 15],
    ],
    middle: [
      [41, 35],
      [41, 21],
      [41, 10],
    ],
    ring: [
      [58, 37],
      [59, 24],
      [60, 14],
    ],
    pinky: [
      [74, 44],
      [77, 34],
      [80, 24],
    ],
    activeTips: [4, 8, 12, 16, 20],
  }),
  closed_fist: buildUpPose({
    thumb: TUCKED_THM,
    index: CURLED_IDX,
    middle: CURLED_MID,
    ring: CURLED_RNG,
    pinky: CURLED_PNK,
    activeTips: [],
  }),
  thumbs_up: {
    activeTips: [4],
    points: [
      [30, 68], // wrist left-bottom (sideways profile)
      [42, 55],
      [46, 40],
      [47, 25],
      [48, 12], // 4 thumb straight up
      [52, 48],
      [66, 48],
      [62, 55],
      [54, 54],
      [52, 57],
      [67, 57],
      [63, 64],
      [54, 62],
      [51, 65],
      [65, 65],
      [61, 71],
      [53, 69],
      [48, 72],
      [61, 73],
      [57, 78],
      [50, 76],
    ],
  },
  thumbs_down: {
    activeTips: [4],
    points: [
      [30, 32], // wrist top-left
      [42, 45],
      [46, 60],
      [47, 75],
      [48, 88], // 4 thumb straight down
      [52, 52],
      [66, 52],
      [62, 45],
      [54, 46],
      [52, 43],
      [67, 43],
      [63, 36],
      [54, 38],
      [51, 35],
      [65, 35],
      [61, 29],
      [53, 31],
      [48, 28],
      [61, 27],
      [57, 22],
      [50, 24],
    ],
  },
  ok_sign: buildUpPose({
    thumb: [
      [34, 75],
      [25, 62],
      [27, 49],
      [36, 44],
    ],
    index: [
      [26, 42],
      [34, 38],
      [38, 44],
    ],
    middle: [
      [44, 34],
      [46, 20],
      [48, 10],
    ],
    ring: [
      [60, 37],
      [62, 24],
      [64, 13],
    ],
    pinky: [
      [75, 45],
      [78, 34],
      [81, 23],
    ],
    activeTips: [4, 8, 12, 16, 20],
  }),
  peace_sign: buildUpPose({
    thumb: TUCKED_THM,
    index: [
      [24, 39],
      [21, 26],
      [18, 14],
    ],
    middle: [
      [46, 36],
      [50, 23],
      [54, 11],
    ],
    ring: CURLED_RNG,
    pinky: CURLED_PNK,
    activeTips: [8, 12],
  }),
  pointing_index: buildUpPose({
    thumb: TUCKED_THM,
    index: [
      [31, 38],
      [33, 24],
      [34, 11],
    ],
    middle: CURLED_MID,
    ring: CURLED_RNG,
    pinky: CURLED_PNK,
    activeTips: [8],
  }),
  three_fingers: buildUpPose({
    thumb: TUCKED_THM,
    index: [
      [24, 40],
      [22, 26],
      [20, 14],
    ],
    middle: [
      [42, 35],
      [42, 22],
      [42, 10],
    ],
    ring: [
      [59, 38],
      [62, 26],
      [65, 16],
    ],
    pinky: CURLED_PNK,
    activeTips: [8, 12, 16],
  }),
  four_fingers: buildUpPose({
    thumb: TUCKED_THM,
    index: [
      [24, 40],
      [23, 26],
      [22, 14],
    ],
    middle: [
      [41, 35],
      [41, 21],
      [41, 10],
    ],
    ring: [
      [58, 37],
      [59, 24],
      [61, 13],
    ],
    pinky: [
      [74, 44],
      [77, 33],
      [79, 23],
    ],
    activeTips: [8, 12, 16, 20],
  }),
  i_love_you: buildUpPose({
    thumb: [
      [35, 76],
      [23, 66],
      [14, 57],
      [9, 46],
    ],
    index: [
      [28, 39],
      [28, 25],
      [28, 13],
    ],
    middle: CURLED_MID,
    ring: CURLED_RNG,
    pinky: [
      [74, 43],
      [77, 31],
      [80, 20],
    ],
    activeTips: [4, 8, 20],
  }),
  call_me: buildUpPose({
    thumb: [
      [35, 75],
      [22, 60],
      [15, 47],
      [12, 34],
    ],
    index: CURLED_IDX,
    middle: CURLED_MID,
    ring: CURLED_RNG,
    pinky: [
      [75, 47],
      [81, 39],
      [87, 31],
    ],
    activeTips: [4, 20],
  }),
  l_sign: buildUpPose({
    thumb: [
      [35, 76],
      [23, 72],
      [13, 69],
      [6, 66],
    ],
    index: [
      [31, 38],
      [32, 24],
      [33, 11],
    ],
    middle: CURLED_MID,
    ring: CURLED_RNG,
    pinky: CURLED_PNK,
    activeTips: [4, 8],
  }),
}

export interface HandGlyphSvgProps {
  gestureId: string
  className?: string
  accent?: string
}

/**
 * Clean architectural 21-point hand-configuration diagram rendered for each of
 * the 12 validated `landmark_core` static gestures. Active extended fingertips
 * are highlighted in warm orange; tucked knuckles stay muted slate.
 */
export default function HandGlyphSvg({
  gestureId,
  className = 'h-16 w-16',
  accent = '#FF5A1F',
}: HandGlyphSvgProps) {
  const pose = POSES[gestureId] ?? POSES.open_palm
  const activeSet = new Set(pose.activeTips)

  // Soft translucent polygon spanning wrist + outer metacarpal palm joints
  const palmPoly = [0, 1, 5, 9, 13, 17]
    .map((idx) => `${pose.points[idx][0]},${pose.points[idx][1]}`)
    .join(' ')

  return (
    <svg
      viewBox="0 0 100 100"
      className={className}
      aria-hidden="true"
    >
      <circle cx="50" cy="50" r="45" fill="#FAF4EC" stroke="#E6DACB" strokeWidth="1.2" />
      <polygon points={palmPoly} fill="#EFE4D6" opacity="0.78" />

      {EDGES.map(([a, b], i) => {
        const isExtendedSegment = activeSet.has(b) || (b <= 4 && activeSet.has(4))
        return (
          <line
            key={i}
            x1={pose.points[a][0]}
            y1={pose.points[a][1]}
            x2={pose.points[b][0]}
            y2={pose.points[b][1]}
            stroke={isExtendedSegment ? '#8A220D' : '#9E9488'}
            strokeWidth={isExtendedSegment ? '2.4' : '1.7'}
            strokeLinecap="round"
          />
        )
      })}

      {gestureId === 'ok_sign' && (
        <circle
          cx="37"
          cy="44"
          r="5"
          fill="none"
          stroke={accent}
          strokeWidth="1.6"
          opacity="0.85"
        />
      )}

      {pose.points.map(([x, y], idx) => {
        const isTip = activeSet.has(idx)
        const isWrist = idx === 0
        return (
          <circle
            key={idx}
            cx={x}
            cy={y}
            r={isTip ? 3.2 : isWrist ? 2.5 : 1.8}
            fill={isTip ? accent : isWrist ? '#121110' : '#C83E16'}
          />
        )
      })}
    </svg>
  )
}
