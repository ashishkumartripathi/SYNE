"""Four-Gesture Working MVP recognisers (G01-G04) and RecognitionEngineInterface adapter.

Exact closed vocabulary (no additional labels):
- G01: Clapping  — temporal sequence of two palms approaching and separating repeatedly
- G02: Good Luck — two index fingers crossed
- G03: Good      — both hands displaying thumbs-up
- G04: Triangle  — both hands forming a triangular shape (apex fingertips + lower thumb base)

All recognisers are framework-independent (zero FastAPI imports) and reuse
Signary's `extract_landmark_features` anatomical descriptors cleanly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Sequence

import numpy as np

from app.recognition.contract import (
    CONTRACT_VERSION,
    FEATURE_SCHEMA_ID,
    AlternativeCandidateContract,
    ContractValidationError,
    EngineModelSummary,
    HandMetadataContract,
    RecognitionRequestContract,
    RecognitionResponseContract,
    RuntimeId,
    ScoreSemantics,
    SequenceObservationContract,
)
from app.recognition.interface import EngineDescriptor, RecognitionEngineInterface
from app.vision.landmark_features import (
    INDEX_MCP,
    INDEX_PIP,
    INDEX_TIP,
    THUMB_MCP,
    THUMB_TIP,
    WRIST,
    LandmarkValidationError,
    NormalizedHandFeatures,
    extract_landmark_features,
)
from app.vision.two_hand_tracker import (
    TrackedHand,
    TrackedTwoHandFrame,
    TwoHandTracker,
    estimate_palm_size,
    extract_palm_center,
)
from app.vocabulary import MVP_FOUR_MAP, MVP_FOUR_VOCABULARY

_MVP4_WARNING = (
    "signary-landmark_mvp4 scores come from uncalibrated two-hand geometric and temporal "
    "heuristics tuned to the four custom prototype gestures (G01-G04); human confirmation "
    "is mandatory before speech output and human-participant accuracy validation is pending."
)


def _range_score(val: float, low: float, high: float, margin: float = 0.16) -> float:
    if low <= val <= high:
        return 1.0
    if val < low:
        return float(max(0.0, 1.0 - (low - val) / max(margin, 1e-4)))
    return float(max(0.0, 1.0 - (val - high) / max(margin, 1e-4)))


def _conjunctive(factors: Sequence[float]) -> float:
    if not factors:
        return 0.0
    clipped = [max(0.005, min(1.0, float(f))) for f in factors]
    geom = math.exp(sum(math.log(f) for f in clipped) / len(clipped))
    return float(min(clipped) * 0.60 + geom * 0.40)


def _iso_point(lm: np.ndarray, idx: int, aspect_ratio: float) -> np.ndarray:
    return np.array([float(lm[idx, 0]) * aspect_ratio, float(lm[idx, 1])], dtype=np.float64)


def _segment_distance_and_params(
    a0: np.ndarray,
    a1: np.ndarray,
    b0: np.ndarray,
    b1: np.ndarray,
) -> tuple[float, float, float]:
    """Return (min_dist_2d, s in [0,1], t in [0,1]) between 2D segments A and B."""
    u = a1 - a0
    v = b1 - b0
    w = a0 - b0
    a = float(np.dot(u, u))
    b = float(np.dot(u, v))
    c = float(np.dot(v, v))
    d = float(np.dot(u, w))
    e = float(np.dot(v, w))
    denom = a * c - b * b

    s_n, s_d = 0.0, denom
    t_n, t_d = 0.0, denom

    if denom < 1e-9:
        s_n = 0.0
        s_d = 1.0
        t_n = e
        t_d = c
    else:
        s_n = b * e - c * d
        t_n = a * e - b * d
        if s_n < 0.0:
            s_n = 0.0
            t_n = e
            t_d = c
        elif s_n > s_d:
            s_n = s_d
            t_n = e + b
            t_d = c

    if t_n < 0.0:
        t_n = 0.0
        if -d < 0.0:
            s_n = 0.0
        elif -d > a:
            s_n = s_d
        else:
            s_n = -d
            s_d = a
    elif t_n > t_d:
        t_n = t_d
        if (-d + b) < 0.0:
            s_n = 0.0
        elif (-d + b) > a:
            s_n = s_d
        else:
            s_n = -d + b
            s_d = a

    sc = 0.0 if abs(s_n) < 1e-12 else s_n / max(s_d, 1e-12)
    tc = 0.0 if abs(t_n) < 1e-12 else t_n / max(t_d, 1e-12)
    diff = w + sc * u - tc * v
    return float(np.linalg.norm(diff)), float(sc), float(tc)


def _triangle_area_2d(p1: np.ndarray, p2: np.ndarray, p3: np.ndarray) -> float:
    return 0.5 * abs(
        float(p1[0] * (p2[1] - p3[1]) + p2[0] * (p3[1] - p1[1]) + p3[0] * (p1[1] - p2[1]))
    )


@dataclass(frozen=True, slots=True)
class GestureMatchResult:
    """Structured single-recogniser evaluation outcome."""

    gesture_id: str
    score: float
    matched: bool
    rejection_reason: str | None = None
    diagnostics: dict[str, Any] = field(default_factory=dict)


def _extract_pair_features(
    hand_a: TrackedHand,
    hand_b: TrackedHand,
    aspect_ratio: float,
) -> tuple[NormalizedHandFeatures, NormalizedHandFeatures, float]:
    fa = extract_landmark_features(
        hand_a.landmarks,
        handedness=hand_a.handedness or "Left",
        aspect_ratio=aspect_ratio,
    )
    fb = extract_landmark_features(
        hand_b.landmarks,
        handedness=hand_b.handedness or "Right",
        aspect_ratio=aspect_ratio,
    )
    pair_scale = max(0.04, 0.5 * (hand_a.palm_size + hand_b.palm_size))
    return fa, fb, pair_scale


class G01ClappingRecognizer:
    """G01 — Clapping: two flat/open hands moving repeatedly together and apart."""

    gesture_id = "G01"

    def __init__(
        self,
        *,
        min_sequence_frames: int = 6,
        min_two_hand_fraction: float = 0.50,
        contact_threshold: float = 1.32,
        min_amplitude: float = 0.40,
        min_open_posture: float = 0.52,
    ) -> None:
        self.min_sequence_frames = min_sequence_frames
        self.min_two_hand_fraction = min_two_hand_fraction
        self.contact_threshold = contact_threshold
        self.min_amplitude = min_amplitude
        self.min_open_posture = min_open_posture

    def score_sequence(self, frames: Sequence[TrackedTwoHandFrame]) -> GestureMatchResult:
        if len(frames) < self.min_sequence_frames:
            return GestureMatchResult(
                gesture_id=self.gesture_id,
                score=0.0,
                matched=False,
                rejection_reason="clapping_requires_temporal_sequence",
                diagnostics={"frameCount": len(frames), "minRequired": self.min_sequence_frames},
            )

        valid_frames = [f for f in frames if f.valid_two_hands and len(f.tracked_hands) == 2]
        two_hand_fraction = len(valid_frames) / max(1, len(frames))
        if len(valid_frames) < self.min_sequence_frames or two_hand_fraction < self.min_two_hand_fraction:
            return GestureMatchResult(
                gesture_id=self.gesture_id,
                score=0.0,
                matched=False,
                rejection_reason="incomplete_two_hand_sequence",
                diagnostics={
                    "validTwoHandFrames": len(valid_frames),
                    "twoHandFraction": round(two_hand_fraction, 3),
                },
            )

        duration_ms = valid_frames[-1].timestamp_ms - valid_frames[0].timestamp_ms
        if duration_ms < 250.0:
            return GestureMatchResult(
                gesture_id=self.gesture_id,
                score=0.0,
                matched=False,
                rejection_reason="insufficient_clapping_duration",
                diagnostics={"durationMs": round(duration_ms, 1)},
            )

        # First gather normalized two-hand distances per valid frame index so brief
        # self-occlusion troughs during physical palm contact can be bridged safely.
        per_frame_dist: dict[int, float] = {}
        open_scores: list[float] = []
        vertical_thumb_flags: list[float] = []

        for idx, f in enumerate(frames):
            if not (f.valid_two_hands and len(f.tracked_hands) == 2):
                continue
            ha, hb = f.tracked_hands[0], f.tracked_hands[1]
            try:
                fa, fb, pair_scale = _extract_pair_features(ha, hb, f.aspect_ratio)
            except LandmarkValidationError:
                continue
            palm_dist = math.hypot(
                ha.palm_center[0] - hb.palm_center[0],
                ha.palm_center[1] - hb.palm_center[1],
            )
            per_frame_dist[idx] = palm_dist / pair_scale
            open_a = 0.25 * sum(
                fa.finger_extension[k] for k in ("index", "middle", "ring", "pinky")
            )
            open_b = 0.25 * sum(
                fb.finger_extension[k] for k in ("index", "middle", "ring", "pinky")
            )
            open_scores.append(min(open_a, open_b))
            t_up = max(abs(fa.thumb_vertical_score), abs(fb.thumb_vertical_score))
            if open_a < 0.40 and open_b < 0.40 and t_up > 0.65:
                vertical_thumb_flags.append(1.0)

        dists: list[float] = []
        valid_indices = sorted(per_frame_dist.keys())
        for idx, f in enumerate(frames):
            if idx in per_frame_dist:
                dists.append(per_frame_dist[idx])
            elif (
                len(f.tracked_hands) == 1
                and not f.tracked_hands[0].too_small
                and valid_indices
            ):
                # Bridge brief overlapping-palm occlusion only when flanked by close two-hand frames
                prev_idx = max((vi for vi in valid_indices if vi < idx), default=None)
                next_idx = min((vi for vi in valid_indices if vi > idx), default=None)
                if (
                    prev_idx is not None
                    and next_idx is not None
                    and (idx - prev_idx) <= 3
                    and (next_idx - idx) <= 3
                    and (next_idx - prev_idx) <= 4
                    and per_frame_dist[prev_idx] <= 1.85
                    and per_frame_dist[next_idx] <= 1.85
                ):
                    dists.append(0.50)

        if len(dists) < self.min_sequence_frames or vertical_thumb_flags:
            return GestureMatchResult(
                gesture_id=self.gesture_id,
                score=0.0,
                matched=False,
                rejection_reason="invalid_clapping_hand_posture",
                diagnostics={"validDistanceSamples": len(dists)},
            )

        d_min = min(dists)
        d_max = max(dists)
        amp = d_max - d_min
        median_open = float(np.median(open_scores))

        if median_open < self.min_open_posture:
            return GestureMatchResult(
                gesture_id=self.gesture_id,
                score=0.08,
                matched=False,
                rejection_reason="clapping_requires_open_palms",
                diagnostics={"medianOpenScore": round(median_open, 3)},
            )

        if d_min > self.contact_threshold:
            return GestureMatchResult(
                gesture_id=self.gesture_id,
                score=0.10,
                matched=False,
                rejection_reason="hands_never_approached_clap_proximity",
                diagnostics={"minNormalizedPalmDist": round(d_min, 3)},
            )

        if amp < self.min_amplitude:
            return GestureMatchResult(
                gesture_id=self.gesture_id,
                score=0.12,
                matched=False,
                rejection_reason="insufficient_clapping_oscillation",
                diagnostics={"amplitude": round(amp, 3), "minNormalizedPalmDist": round(d_min, 3)},
            )

        # Hysteresis extrema detection to count genuine approach <-> separation transitions
        hyst = max(0.24, amp * 0.35)
        direction = 0  # +1 moving apart, -1 moving together
        anchor = dists[0]
        extrema: list[tuple[str, float]] = []
        for val in dists[1:]:
            if direction == 0:
                if val - anchor >= hyst:
                    extrema.append(("trough", anchor))
                    direction = 1
                    anchor = val
                elif anchor - val >= hyst:
                    extrema.append(("peak", anchor))
                    direction = -1
                    anchor = val
            elif direction == 1:
                if val > anchor:
                    anchor = val
                elif anchor - val >= hyst:
                    extrema.append(("peak", anchor))
                    direction = -1
                    anchor = val
            else:  # direction == -1
                if val < anchor:
                    anchor = val
                elif val - anchor >= hyst:
                    extrema.append(("trough", anchor))
                    direction = 1
                    anchor = val

        # Flush final segment endpoint if moving clearly toward close/open
        if direction == -1 and anchor <= self.contact_threshold:
            extrema.append(("trough", anchor))
        elif direction == 1 and anchor >= d_min + hyst:
            extrema.append(("peak", anchor))

        trough_count = sum(1 for kind, val in extrema if kind == "trough" and val <= self.contact_threshold + 0.15)
        peak_count = sum(1 for kind, _ in extrema if kind == "peak")
        transitions = max(0, len(extrema) - 1)

        if transitions < 2 or trough_count < 1 or (trough_count + peak_count) < 3:
            return GestureMatchResult(
                gesture_id=self.gesture_id,
                score=0.22,
                matched=False,
                rejection_reason="requires_repeated_clap_cycles",
                diagnostics={
                    "troughs": trough_count,
                    "peaks": peak_count,
                    "transitions": transitions,
                    "amplitude": round(amp, 3),
                },
            )

        proximity_score = _range_score(d_min, 0.0, self.contact_threshold, margin=0.45)
        amp_score = float(max(0.0, min(1.0, (amp - 0.32) / 0.55)))
        cycle_score = float(max(0.0, min(1.0, (transitions - 1) / 1.5)))
        open_score = float(max(0.0, min(1.0, (median_open - 0.45) / 0.35)))
        final = _conjunctive([proximity_score, amp_score, cycle_score, open_score])

        return GestureMatchResult(
            gesture_id=self.gesture_id,
            score=round(final, 4),
            matched=final >= 0.65,
            rejection_reason=None if final >= 0.65 else "weak_clapping_pattern",
            diagnostics={
                "minNormalizedPalmDist": round(d_min, 3),
                "maxNormalizedPalmDist": round(d_max, 3),
                "amplitude": round(amp, 3),
                "troughs": trough_count,
                "peaks": peak_count,
                "transitions": transitions,
                "medianOpenScore": round(median_open, 3),
            },
        )


class G02GoodLuckRecognizer:
    """G02 — Good Luck: two index fingers crossed with curled non-index fingers."""

    gesture_id = "G02"

    def score_pair(
        self,
        hand_a: TrackedHand,
        hand_b: TrackedHand,
        *,
        aspect_ratio: float = 1.0,
    ) -> GestureMatchResult:
        try:
            fa, fb, pair_scale = _extract_pair_features(hand_a, hand_b, aspect_ratio)
        except LandmarkValidationError as exc:
            return GestureMatchResult(self.gesture_id, 0.0, False, str(exc))

        # 1. Both hands extend index finger and curl middle/ring/pinky
        idx_a = _range_score(fa.finger_extension["index"], 0.56, 1.0, margin=0.22)
        idx_b = _range_score(fb.finger_extension["index"], 0.56, 1.0, margin=0.22)
        str_a = _range_score(fa.finger_straightness["index"], 0.40, 1.0, margin=0.35)
        str_b = _range_score(fb.finger_straightness["index"], 0.40, 1.0, margin=0.35)

        curled_a = max(
            fa.finger_extension["middle"],
            fa.finger_extension["ring"],
            fa.finger_extension["pinky"],
        )
        curled_b = max(
            fb.finger_extension["middle"],
            fb.finger_extension["ring"],
            fb.finger_extension["pinky"],
        )
        curl_score_a = _range_score(curled_a, 0.0, 0.48, margin=0.18)
        curl_score_b = _range_score(curled_b, 0.0, 0.48, margin=0.18)

        # 2. Index segment geometry (INDEX_MCP -> INDEX_TIP in isotropic image plane)
        a0 = _iso_point(hand_a.landmarks, INDEX_MCP, aspect_ratio)
        a1 = _iso_point(hand_a.landmarks, INDEX_TIP, aspect_ratio)
        b0 = _iso_point(hand_b.landmarks, INDEX_MCP, aspect_ratio)
        b1 = _iso_point(hand_b.landmarks, INDEX_TIP, aspect_ratio)
        va = a1 - a0
        vb = b1 - b0
        na = float(np.linalg.norm(va))
        nb = float(np.linalg.norm(vb))
        if na < 1e-4 or nb < 1e-4:
            return GestureMatchResult(self.gesture_id, 0.0, False, "degenerate_index_vector")

        seg_dist, u_param, v_param = _segment_distance_and_params(a0, a1, b0, b1)
        norm_seg_dist = seg_dist / pair_scale
        cos_theta = max(-1.0, min(1.0, float(np.dot(va, vb) / (na * nb))))
        angle_deg = math.degrees(math.acos(cos_theta))

        palm_dist = math.hypot(
            hand_a.palm_center[0] - hand_b.palm_center[0],
            hand_a.palm_center[1] - hand_b.palm_center[1],
        ) / pair_scale

        # Require crossing along interior-to-distal finger shaft (not fingertip-only touching or parallel fingers)
        cross_prox = _range_score(norm_seg_dist, 0.0, 0.28, margin=0.22)
        shaft_u = _range_score(u_param, 0.22, 0.89, margin=0.11)
        shaft_v = _range_score(v_param, 0.22, 0.89, margin=0.11)
        angle_score = _range_score(angle_deg, 24.0, 152.0, margin=16.0)
        palm_sep = _range_score(palm_dist, 0.65, 4.5, margin=0.25)

        final = _conjunctive(
            [
                idx_a,
                idx_b,
                str_a,
                str_b,
                curl_score_a,
                curl_score_b,
                cross_prox,
                shaft_u,
                shaft_v,
                angle_score,
                palm_sep,
            ]
        )

        reason = None
        if final < 0.65:
            if curled_a > 0.55 or curled_b > 0.55:
                reason = "non_index_fingers_not_curled"
            elif norm_seg_dist > 0.36 or (u_param > 0.92 and v_param > 0.92):
                reason = "index_fingers_not_crossed"
            elif angle_deg < 22.0 or angle_deg > 158.0:
                reason = "index_crossing_angle_invalid"
            elif palm_dist < 0.60:
                reason = "hands_too_overlapping"
            else:
                reason = "good_luck_geometry_incomplete"

        return GestureMatchResult(
            gesture_id=self.gesture_id,
            score=round(final, 4),
            matched=final >= 0.65,
            rejection_reason=reason,
            diagnostics={
                "normSegDist": round(norm_seg_dist, 3),
                "uParam": round(u_param, 3),
                "vParam": round(v_param, 3),
                "crossingAngleDeg": round(angle_deg, 1),
                "normPalmDist": round(palm_dist, 3),
                "maxCurledScore": round(max(curled_a, curled_b), 3),
            },
        )


class G03GoodRecognizer:
    """G03 — Good: both hands displaying upward thumbs-up."""

    gesture_id = "G03"

    def score_pair(
        self,
        hand_a: TrackedHand,
        hand_b: TrackedHand,
        *,
        aspect_ratio: float = 1.0,
    ) -> GestureMatchResult:
        try:
            fa, fb, pair_scale = _extract_pair_features(hand_a, hand_b, aspect_ratio)
        except LandmarkValidationError as exc:
            return GestureMatchResult(self.gesture_id, 0.0, False, str(exc))

        def _thumbs_up_hand(f: NormalizedHandFeatures) -> tuple[float, float]:
            t_ext = _range_score(f.finger_extension["thumb"], 0.56, 1.0, margin=0.22)
            up_pol = float(max(0.0, min(1.0, (f.thumb_vertical_score - 0.32) / 0.44)))
            other_max = max(
                f.finger_extension["index"],
                f.finger_extension["middle"],
                f.finger_extension["ring"],
                f.finger_extension["pinky"],
            )
            curled = _range_score(other_max, 0.0, 0.45, margin=0.18)
            return _conjunctive([t_ext, up_pol, curled]), other_max

        sa, other_a = _thumbs_up_hand(fa)
        sb, other_b = _thumbs_up_hand(fb)

        palm_dist = math.hypot(
            hand_a.palm_center[0] - hand_b.palm_center[0],
            hand_a.palm_center[1] - hand_b.palm_center[1],
        ) / pair_scale
        sep_score = _range_score(palm_dist, 0.72, 6.0, margin=0.28)
        min_det = _range_score(min(hand_a.score, hand_b.score), 0.50, 1.0, margin=0.20)

        final = _conjunctive([sa, sb, sep_score, min_det])
        reason = None
        if final < 0.65:
            if fa.thumb_vertical_score < 0.40 or fb.thumb_vertical_score < 0.40:
                reason = "thumbs_not_pointing_upward"
            elif max(other_a, other_b) > 0.50:
                reason = "fingers_not_flexed"
            elif palm_dist < 0.68:
                reason = "hands_not_distinct"
            else:
                reason = "both_hands_thumbs_up_required"

        return GestureMatchResult(
            gesture_id=self.gesture_id,
            score=round(final, 4),
            matched=final >= 0.65,
            rejection_reason=reason,
            diagnostics={
                "handAScore": round(sa, 3),
                "handBScore": round(sb, 3),
                "thumbVerticalMin": round(min(fa.thumb_vertical_score, fb.thumb_vertical_score), 3),
                "normPalmDist": round(palm_dist, 3),
            },
        )


class G04TriangleRecognizer:
    """G04 — Triangle: both hands forming a triangle (upper apex + horizontal thumb base)."""

    gesture_id = "G04"

    def score_pair(
        self,
        hand_a: TrackedHand,
        hand_b: TrackedHand,
        *,
        aspect_ratio: float = 1.0,
    ) -> GestureMatchResult:
        try:
            fa, fb, pair_scale = _extract_pair_features(hand_a, hand_b, aspect_ratio)
        except LandmarkValidationError as exc:
            return GestureMatchResult(self.gesture_id, 0.0, False, str(exc))

        # 1. Open palm sides + extended thumbs forming base
        def _open_triangle_hand(f: NormalizedHandFeatures) -> float:
            idx = _range_score(f.finger_extension["index"], 0.56, 1.0, margin=0.22)
            mid = _range_score(f.finger_extension["middle"], 0.52, 1.0, margin=0.22)
            ring = _range_score(f.finger_extension["ring"], 0.48, 1.0, margin=0.24)
            thumb = _range_score(f.finger_extension["thumb"], 0.42, 1.0, margin=0.24)
            return _conjunctive([idx, mid, ring, thumb])

        side_a = _open_triangle_hand(fa)
        side_b = _open_triangle_hand(fb)

        # 2. Geometric vertices in isotropic coordinates
        idx_a = _iso_point(hand_a.landmarks, INDEX_TIP, aspect_ratio)
        idx_b = _iso_point(hand_b.landmarks, INDEX_TIP, aspect_ratio)
        thumb_a = _iso_point(hand_a.landmarks, THUMB_TIP, aspect_ratio)
        thumb_b = _iso_point(hand_b.landmarks, THUMB_TIP, aspect_ratio)
        wrist_a = _iso_point(hand_a.landmarks, WRIST, aspect_ratio)
        wrist_b = _iso_point(hand_b.landmarks, WRIST, aspect_ratio)
        tcmc_a = _iso_point(hand_a.landmarks, THUMB_MCP, aspect_ratio)
        tcmc_b = _iso_point(hand_b.landmarks, THUMB_MCP, aspect_ratio)

        apex = 0.5 * (idx_a + idx_b)
        thumb_mid = 0.5 * (thumb_a + thumb_b)

        apex_gap = float(np.linalg.norm(idx_a - idx_b)) / pair_scale
        thumb_gap = float(np.linalg.norm(thumb_a - thumb_b)) / pair_scale
        wrist_span = float(np.linalg.norm(wrist_a - wrist_b)) / pair_scale
        vertical_height = float(thumb_mid[1] - apex[1]) / pair_scale  # +Y is down -> apex < thumb_mid
        base_vec = wrist_b - wrist_a
        base_len = float(np.linalg.norm(base_vec))
        # Tilt-tolerant triangle height when apex sits above the thumb baseline (reject inverted triangles strictly)
        if base_len > 1e-4 and vertical_height > 0.20:
            base_unit = base_vec / base_len
            rel = apex - wrist_a
            perp_height = abs(float(rel[0] * base_unit[1] - rel[1] * base_unit[0])) / pair_scale
            effective_height = max(vertical_height, 0.85 * perp_height)
        else:
            effective_height = vertical_height

        # Side slope angle at apex: vectors (apex -> wrist_a) and (apex -> wrist_b)
        va = wrist_a - apex
        vb = wrist_b - apex
        na = float(np.linalg.norm(va))
        nb = float(np.linalg.norm(vb))
        if na < 1e-4 or nb < 1e-4:
            return GestureMatchResult(self.gesture_id, 0.0, False, "degenerate_triangle_sides")

        cos_ap = max(-1.0, min(1.0, float(np.dot(va, vb) / (na * nb))))
        apex_angle_deg = math.degrees(math.acos(cos_ap))
        area_norm = _triangle_area_2d(apex, tcmc_a, tcmc_b) / (pair_scale * pair_scale)

        # Evaluate checks: never classify two hands just being close together
        apex_close = _range_score(apex_gap, 0.0, 0.62, margin=0.28)
        thumb_base_close = _range_score(thumb_gap, 0.0, 0.72, margin=0.35)
        upright = _range_score(effective_height, 0.42, 5.0, margin=0.30)
        wide_base = _range_score(wrist_span, 1.05, 5.5, margin=0.35)
        converge_ratio = wrist_span / max(0.22, apex_gap)
        taper_ok = _range_score(converge_ratio, 1.75, 25.0, margin=0.55)
        angle_ok = _range_score(apex_angle_deg, 24.0, 125.0, margin=16.0)
        area_ok = _range_score(area_norm, 0.35, 8.0, margin=0.22)

        final = _conjunctive(
            [
                side_a,
                side_b,
                apex_close,
                thumb_base_close,
                upright,
                wide_base,
                taper_ok,
                angle_ok,
                area_ok,
            ]
        )

        reason = None
        if final < 0.65:
            if min(side_a, side_b) < 0.50:
                reason = "triangle_requires_open_hands"
            elif apex_gap > 0.70 or thumb_gap > 0.85:
                reason = "triangle_apex_or_base_open"
            elif vertical_height < 0.38 or wrist_span < 1.0 or apex_angle_deg < 20.0:
                reason = "hands_not_forming_triangle"
            else:
                reason = "triangle_geometry_incomplete"

        return GestureMatchResult(
            gesture_id=self.gesture_id,
            score=round(final, 4),
            matched=final >= 0.65,
            rejection_reason=reason,
            diagnostics={
                "apexGap": round(apex_gap, 3),
                "thumbGap": round(thumb_gap, 3),
                "wristSpan": round(wrist_span, 3),
                "verticalHeight": round(vertical_height, 3),
                "apexAngleDeg": round(apex_angle_deg, 1),
                "enclosedArea": round(area_norm, 3),
            },
        )

    def score_sequence(self, frames: Sequence[TrackedTwoHandFrame]) -> GestureMatchResult:
        """Evaluate G04 Triangle with consecutive-frame spatial consistency."""
        recent_valid = [f for f in frames[-4:] if f.valid_two_hands and len(f.tracked_hands) == 2]
        if not recent_valid:
            return GestureMatchResult(self.gesture_id, 0.0, False, "single_hand_or_no_hand")
        latest = recent_valid[-1]
        latest_res = self.score_pair(
            latest.tracked_hands[0], latest.tracked_hands[1], aspect_ratio=latest.aspect_ratio
        )
        if len(recent_valid) == 1:
            return latest_res

        scores: list[float] = []
        apex_points: list[np.ndarray] = []
        for f in recent_valid[-3:]:
            ha, hb = f.tracked_hands[0], f.tracked_hands[1]
            r = self.score_pair(ha, hb, aspect_ratio=f.aspect_ratio)
            scores.append(r.score)
            apex_a = _iso_point(ha.landmarks, INDEX_TIP, f.aspect_ratio)
            apex_b = _iso_point(hb.landmarks, INDEX_TIP, f.aspect_ratio)
            apex_points.append(0.5 * (apex_a + apex_b))

        pts_arr = np.stack(apex_points, axis=0)
        apex_jitter = float(np.mean(np.std(pts_arr, axis=0)))
        consistency_score = _range_score(apex_jitter, 0.0, 0.075, margin=0.05)
        mean_recent = float(np.mean(scores))
        combined = _conjunctive([latest_res.score, mean_recent, consistency_score])

        return GestureMatchResult(
            gesture_id=self.gesture_id,
            score=round(combined, 4),
            matched=combined >= 0.65 and min(scores) >= 0.50,
            rejection_reason=(
                latest_res.rejection_reason
                or (None if (combined >= 0.65 and min(scores) >= 0.50) else "triangle_geometry_incomplete")
            )
            if not (combined >= 0.65 and min(scores) >= 0.50)
            else None,
            diagnostics={
                **latest_res.diagnostics,
                "recentScores": [round(s, 3) for s in scores],
                "apexJitter": round(apex_jitter, 4),
            },
        )


def _observation_from_contract_frame(
    frame: SequenceObservationContract,
    *,
    tracker: TwoHandTracker,
) -> tuple[TrackedTwoHandFrame, tuple[TrackedTwoHandFrame, ...]]:
    from app.vision.hand_detector import DetectedHand, HandObservation

    hands = tuple(
        DetectedHand(
            landmarks=np.asarray(h.raw_landmarks, dtype=np.float32),
            landmarks_px=np.asarray(h.raw_landmarks, dtype=np.float32)[:, :2],
            handedness=h.handedness,
            score=float(h.detection_score),
            too_small=bool(h.too_small),
        )
        for h in frame.hands
    )
    obs = HandObservation(
        present=len(hands) > 0,
        hand_count=len(hands),
        landmarks=hands[0].landmarks if hands else None,
        landmarks_px=hands[0].landmarks_px if hands else None,
        handedness=hands[0].handedness if hands else None,
        score=hands[0].score if hands else 0.0,
        too_small=hands[0].too_small if hands else False,
        hands=hands,
    )
    return tracker.update(
        obs,
        timestamp_ms=frame.timestamp_ms,
        aspect_ratio=frame.aspect_ratio,
        mirrored=frame.mirrored,
    )


class MvpFourGestureAdapter(RecognitionEngineInterface):
    """RecognitionEngineInterface adapter for the four custom MVP gestures (G01-G04)."""

    def __init__(
        self,
        *,
        engine_id: str = "signary-landmark_mvp4",
        engine_version: str = "1.0.0",
        runtime_id: RuntimeId = "python_server",
        min_confidence: float = 0.62,
        min_margin: float = 0.14,
    ) -> None:
        self._engine_id = engine_id
        self._engine_version = engine_version
        self._runtime_id = runtime_id
        self._min_confidence = min_confidence
        self._min_margin = min_margin
        self._g01 = G01ClappingRecognizer()
        self._g02 = G02GoodLuckRecognizer()
        self._g03 = G03GoodRecognizer()
        self._g04 = G04TriangleRecognizer()
        self._descriptor = EngineDescriptor(
            engineId=engine_id,
            engineVersion=engine_version,
            engineFamily="landmark_mvp4",
            engineType="two_hand_geometric_and_temporal_rules",
            runtimeId=runtime_id,
            supportedSchemas=(FEATURE_SCHEMA_ID,),
            supportedContractVersions=(CONTRACT_VERSION,),
            supportedInputTypes=("no_hand", "raw_landmarks", "sequence"),
            trained=False,
            calibrated=False,
            usable=True,
            vocabularySize=len(MVP_FOUR_VOCABULARY),
            requiresHumanConfirmation=True,
        )

    @property
    def descriptor(self) -> EngineDescriptor:
        return self._descriptor

    def supports_schema(
        self,
        feature_schema_id: str,
        contract_version: str = CONTRACT_VERSION,
    ) -> bool:
        return (
            feature_schema_id in self._descriptor.supported_schemas
            and contract_version in self._descriptor.supported_contract_versions
        )

    def validate_request(self, request: RecognitionRequestContract) -> None:
        if request.runtime_id != self._descriptor.runtime_id:
            raise ContractValidationError(
                "unsupported_runtime",
                f"MvpFourGestureAdapter executes on '{self._descriptor.runtime_id}', got '{request.runtime_id}'.",
            )
        if (
            request.requested_model_id is not None
            and request.requested_model_id != self._descriptor.engine_id
        ):
            raise ContractValidationError(
                "unsupported_engine",
                f"MvpFourGestureAdapter hosts '{self._descriptor.engine_id}', not '{request.requested_model_id}'.",
            )
        if not self.supports_schema(request.feature_schema_id, request.contract_version):
            raise ContractValidationError(
                "incompatible_feature_schema",
                f"Unsupported schema '{request.feature_schema_id}' / contract '{request.contract_version}'.",
            )
        if request.input_type not in self._descriptor.supported_input_types:
            raise ContractValidationError(
                "invalid_request",
                f"MvpFourGestureAdapter requires 'no_hand', 'raw_landmarks', or 'sequence', got '{request.input_type}'.",
            )

    def _model_summary(self) -> EngineModelSummary:
        return EngineModelSummary(
            id=self._engine_id,
            version=self._engine_version,
            engine="landmark_mvp4",
            engineType="two_hand_geometric_and_temporal_rules",
            usable=True,
            trained=False,
            calibrated=False,
        )

    def evaluate_tracked_frames(
        self,
        frames: Sequence[TrackedTwoHandFrame],
        *,
        request_id: str = "direct",
        contract_version: str = CONTRACT_VERSION,
        feature_schema_id: str = FEATURE_SCHEMA_ID,
        confidence_threshold: float | None = None,
        margin_threshold: float | None = None,
    ) -> RecognitionResponseContract:
        """Evaluate either a single tracked frame or a sliding window of tracked frames."""
        model_summary = self._model_summary()
        warnings = [_MVP4_WARNING]
        conf_gate = self._min_confidence if confidence_threshold is None else confidence_threshold
        margin_gate = self._min_margin if margin_threshold is None else margin_threshold

        if not frames:
            return RecognitionResponseContract(
                requestId=request_id,
                contractVersion=contract_version,
                score=0.0,
                confidence=0.0,
                scoreSemantics=ScoreSemantics(),
                margin=0.0,
                status="no_hand",
                rejectionReason="no_hand_detected",
                alternatives=[],
                engineId=self._engine_id,
                engineVersion=self._engine_version,
                runtimeId=self._runtime_id,
                featureSchemaId=feature_schema_id,
                warnings=warnings,
                requiresHumanConfirmation=True,
                modelInfo=model_summary,
            )

        latest = frames[-1]
        if latest.raw_hand_count == 0:
            # Allow brief clapping trough gap recovery if recent window clearly clapped?
            # Strict honesty: if current frame sees 0 hands cleanly report no_hand unless valid window completes cleanly.
            return RecognitionResponseContract(
                requestId=request_id,
                contractVersion=contract_version,
                score=0.0,
                confidence=0.0,
                scoreSemantics=ScoreSemantics(),
                margin=0.0,
                status="no_hand",
                rejectionReason="no_hand_detected",
                alternatives=[],
                engineId=self._engine_id,
                engineVersion=self._engine_version,
                runtimeId=self._runtime_id,
                featureSchemaId=feature_schema_id,
                warnings=warnings,
                requiresHumanConfirmation=True,
                modelInfo=model_summary,
            )

        # Evaluate temporal G01 across the window AND static/consistent G02/G03/G04 on latest two-hand pair
        g01_res = self._g01.score_sequence(frames)

        if not latest.valid_two_hands or len(latest.tracked_hands) < 2:
            # If G01 strongly matched across the window just as a hand blinked for 1 frame, surface it only if current isn't blocked by too_small
            if len(frames) >= 6 and g01_res.matched and latest.rejection_reason != "hand_too_small":
                spec = MVP_FOUR_MAP["G01"]
                return RecognitionResponseContract(
                    requestId=request_id,
                    contractVersion=contract_version,
                    predictedLabel="G01",
                    gestureLabel=spec.label,
                    displayLabel=spec.spoken_phrase,
                    kind=spec.kind,
                    meaning=spec.meaning,
                    limitations=spec.limitations,
                    score=round(g01_res.score, 4),
                    confidence=round(g01_res.score, 4),
                    scoreSemantics=ScoreSemantics(),
                    margin=round(g01_res.score, 4),
                    status="recognized",
                    rejectionReason=None,
                    alternatives=[
                        AlternativeCandidateContract(
                            gestureId="G01",
                            label=spec.label,
                            display=spec.spoken_phrase,
                            kind=spec.kind,
                            meaning=spec.meaning,
                            score=round(g01_res.score, 4),
                        )
                    ],
                    engineId=self._engine_id,
                    engineVersion=self._engine_version,
                    runtimeId=self._runtime_id,
                    featureSchemaId=feature_schema_id,
                    warnings=warnings,
                    requiresHumanConfirmation=True,
                    modelInfo=model_summary,
                )

            rej_status = (
                "unknown"
                if latest.rejection_reason in {"hand_too_small"}
                else "uncertain"
            )
            return RecognitionResponseContract(
                requestId=request_id,
                contractVersion=contract_version,
                score=0.0,
                confidence=0.0,
                scoreSemantics=ScoreSemantics(),
                margin=0.0,
                status=rej_status,
                rejectionReason=latest.rejection_reason or "incomplete_two_hand_observation",
                alternatives=[],
                engineId=self._engine_id,
                engineVersion=self._engine_version,
                runtimeId=self._runtime_id,
                featureSchemaId=feature_schema_id,
                warnings=warnings,
                requiresHumanConfirmation=True,
                modelInfo=model_summary,
            )

        ha, hb = latest.tracked_hands[0], latest.tracked_hands[1]
        g02_res = self._g02.score_pair(ha, hb, aspect_ratio=latest.aspect_ratio)
        g03_res = self._g03.score_pair(ha, hb, aspect_ratio=latest.aspect_ratio)
        g04_res = (
            self._g04.score_sequence(frames)
            if len(frames) > 1
            else self._g04.score_pair(ha, hb, aspect_ratio=latest.aspect_ratio)
        )

        results_map = {
            "G01": g01_res,
            "G02": g02_res,
            "G03": g03_res,
            "G04": g04_res,
        }
        ordered = sorted(results_map.items(), key=lambda kv: kv[1].score, reverse=True)
        top_id, top_res = ordered[0]
        second_score = ordered[1][1].score

        # Competitive softmax with OOD anchor at 0.60 so unrecognized poses drop below gate cleanly
        logits = np.array([res.score for _, res in ordered] + [0.60], dtype=np.float64) * 9.0
        exp_l = np.exp(logits - np.max(logits))
        probs = exp_l / np.sum(exp_l)

        top_prob = float(probs[0])
        second_prob = float(probs[1])
        prob_margin = float(top_prob - second_prob)
        raw_margin = float(top_res.score - second_score)

        alternatives = []
        for idx, (gid, res) in enumerate(ordered):
            spec = MVP_FOUR_MAP[gid]
            alternatives.append(
                AlternativeCandidateContract(
                    gestureId=gid,
                    label=spec.label,
                    display=spec.spoken_phrase,
                    kind=spec.kind,
                    meaning=spec.meaning,
                    score=round(float(probs[idx]), 4),
                )
            )

        if not top_res.matched or top_res.score < 0.65 or top_prob < conf_gate:
            eff_score = round(float(min(top_res.score, top_prob)), 4)
            rej_status = "unknown" if eff_score < 0.35 else "uncertain"
            return RecognitionResponseContract(
                requestId=request_id,
                contractVersion=contract_version,
                score=eff_score,
                confidence=eff_score,
                scoreSemantics=ScoreSemantics(),
                margin=round(raw_margin, 4),
                status=rej_status,
                rejectionReason=top_res.rejection_reason or "unsupported_or_low_confidence",
                alternatives=alternatives,
                engineId=self._engine_id,
                engineVersion=self._engine_version,
                runtimeId=self._runtime_id,
                featureSchemaId=feature_schema_id,
                warnings=warnings,
                requiresHumanConfirmation=True,
                modelInfo=model_summary,
            )

        if raw_margin < 0.08 or prob_margin < margin_gate:
            return RecognitionResponseContract(
                requestId=request_id,
                contractVersion=contract_version,
                score=round(top_prob, 4),
                confidence=round(top_prob, 4),
                scoreSemantics=ScoreSemantics(),
                margin=round(prob_margin, 4),
                status="uncertain",
                rejectionReason="ambiguous_margin",
                alternatives=alternatives,
                engineId=self._engine_id,
                engineVersion=self._engine_version,
                runtimeId=self._runtime_id,
                featureSchemaId=feature_schema_id,
                warnings=warnings,
                requiresHumanConfirmation=True,
                modelInfo=model_summary,
            )

        spec = MVP_FOUR_MAP[top_id]
        return RecognitionResponseContract(
            requestId=request_id,
            contractVersion=contract_version,
            predictedLabel=spec.id,
            gestureLabel=spec.label,
            displayLabel=spec.spoken_phrase,
            kind=spec.kind,
            meaning=spec.meaning,
            limitations=spec.limitations,
            score=round(top_prob, 4),
            confidence=round(top_prob, 4),
            scoreSemantics=ScoreSemantics(),
            margin=round(prob_margin, 4),
            status="recognized",
            rejectionReason=None,
            alternatives=alternatives,
            engineId=self._engine_id,
            engineVersion=self._engine_version,
            runtimeId=self._runtime_id,
            featureSchemaId=feature_schema_id,
            warnings=warnings,
            requiresHumanConfirmation=True,
            modelInfo=model_summary,
        )

    def predict(self, request: RecognitionRequestContract) -> RecognitionResponseContract:
        self.validate_request(request)
        if request.input_type == "no_hand":
            return self.evaluate_tracked_frames(
                (),
                request_id=request.request_id,
                contract_version=request.contract_version,
                feature_schema_id=request.feature_schema_id,
                confidence_threshold=request.confidence_threshold,
                margin_threshold=request.margin_threshold,
            )

        tracker = TwoHandTracker(window_size=24)
        tracked_history: tuple[TrackedTwoHandFrame, ...] = ()

        if request.input_type == "sequence":
            assert request.sequence_frames is not None
            for seq_frame in request.sequence_frames:
                _, tracked_history = _observation_from_contract_frame(seq_frame, tracker=tracker)
        else:
            # raw_landmarks single frame (optional secondaryLandmarks)
            assert request.raw_landmarks is not None and request.hand_metadata is not None
            from app.recognition.contract import SequenceHandContract

            seq_hands = [
                SequenceHandContract(
                    rawLandmarks=request.raw_landmarks,
                    handedness=request.hand_metadata.handedness,
                    detectionScore=request.hand_metadata.detection_score,
                    tooSmall=request.hand_metadata.too_small,
                )
            ]
            if request.secondary_landmarks is not None:
                sec_meta = request.secondary_hand_metadata
                seq_hands.append(
                    SequenceHandContract(
                        rawLandmarks=request.secondary_landmarks,
                        handedness=sec_meta.handedness if sec_meta else (
                            "Left" if request.hand_metadata.handedness == "Right" else "Right"
                        ),
                        detectionScore=sec_meta.detection_score if sec_meta else 1.0,
                        tooSmall=sec_meta.too_small if sec_meta else False,
                    )
                )
            seq_frame = SequenceObservationContract(
                timestampMs=100.0,
                aspectRatio=request.hand_metadata.aspect_ratio,
                mirrored=request.mirrored,
                hands=seq_hands,
            )
            _, tracked_history = _observation_from_contract_frame(seq_frame, tracker=tracker)

        return self.evaluate_tracked_frames(
            tracked_history,
            request_id=request.request_id,
            contract_version=request.contract_version,
            feature_schema_id=request.feature_schema_id,
            confidence_threshold=request.confidence_threshold,
            margin_threshold=request.margin_threshold,
        )
