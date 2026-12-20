"""Multimodal (hands, posture anchors, facial non-manual) sequence tensors & continuous segmentation."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from .hand_detector import DetectedHand
from .landmark_features import WRIST, LandmarkValidationError, extract_landmark_features
from .temporal_classifier import (
    TemporalClassificationOutput,
    classify_temporal_category,
)
from .temporal_features import (
    TemporalFrameSample,
    TemporalSequenceError,
)

MULTIMODAL_FRAME_DIM = 48
DEFAULT_SEQUENCE_LENGTH = 24


@dataclass(frozen=True, slots=True)
class PoseAnchorObservation:
    """Upper-body pose reference landmarks normalized in frame space `[0..1]`."""

    shoulder_center: tuple[float, float]
    shoulder_width: float
    chin: tuple[float, float] | None = None
    chest: tuple[float, float] | None = None
    forehead: tuple[float, float] | None = None
    confidence: float = 0.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.shoulder_width) or self.shoulder_width <= 0.02:
            raise TemporalSequenceError("Pose shoulder_width must be finite and > 0.02.")


@dataclass(frozen=True, slots=True)
class NonManualSignalObservation:
    """Facial expression and head-movement cues carrying grammatical sign nuance."""

    brow_raise: float = 0.0  # [-1.0 furrowed .. +1.0 raised]
    head_nod_vel: float = 0.0  # vertical pitch oscillation rate
    head_shake_vel: float = 0.0  # horizontal yaw oscillation rate
    mouth_open: float = 0.0  # [0.0 closed .. 1.0 open]
    confidence: float = 0.0

    def summary_flags(self) -> dict[str, Any]:
        question = self.brow_raise >= 0.45
        negation = abs(self.head_shake_vel) >= 0.45 or self.brow_raise <= -0.45
        affirmation = abs(self.head_nod_vel) >= 0.45
        return {
            "questionCue": question,
            "negationCue": negation,
            "affirmationCue": affirmation,
            "browRaise": round(float(self.brow_raise), 4),
            "headShakeVel": round(float(self.head_shake_vel), 4),
            "headNodVel": round(float(self.head_nod_vel), 4),
            "mouthOpen": round(float(self.mouth_open), 4),
            "confidence": round(float(self.confidence), 4),
        }


@dataclass(frozen=True, slots=True)
class MultimodalFrameSample:
    """Single timestamped multimodal frame holding hands + optional pose/NMS context."""

    timestamp_ms: float
    frame_width: int
    frame_height: int
    hands: tuple[DetectedHand, ...] = ()
    pose: PoseAnchorObservation | None = None
    non_manual: NonManualSignalObservation | None = None

    @classmethod
    def from_temporal_frame(cls, sample: TemporalFrameSample) -> "MultimodalFrameSample":
        return cls(
            timestamp_ms=sample.timestamp_ms,
            frame_width=sample.frame_width,
            frame_height=sample.frame_height,
            hands=sample.hands,
        )

    @property
    def aspect_ratio(self) -> float:
        return float(self.frame_width) / float(max(1, self.frame_height))


@dataclass(frozen=True, slots=True)
class _HandSlot:
    present: bool
    wrist_iso: np.ndarray
    palm_normal: tuple[float, float, float]
    extensions: tuple[float, float, float, float, float]
    pinch: float
    palm_size: float
    confidence: float


def _empty_hand_slot() -> _HandSlot:
    return _HandSlot(
        present=False,
        wrist_iso=np.zeros(2, dtype=np.float32),
        palm_normal=(0.0, 0.0, 0.0),
        extensions=(0.0, 0.0, 0.0, 0.0, 0.0),
        pinch=0.0,
        palm_size=0.0,
        confidence=0.0,
    )


def _extract_hand_slot(hand: DetectedHand, aspect_ratio: float) -> _HandSlot:
    try:
        feats = extract_landmark_features(
            hand.landmarks,
            handedness=hand.handedness or "Right",
            aspect_ratio=aspect_ratio,
        )
    except LandmarkValidationError:
        return _empty_hand_slot()
    ext = feats.finger_extension
    wrist_x = float(hand.landmarks[WRIST, 0]) * aspect_ratio
    wrist_y = float(hand.landmarks[WRIST, 1])
    score = float(getattr(hand, "score", 0.0) or 0.0)
    return _HandSlot(
        present=True,
        wrist_iso=np.array([wrist_x, wrist_y], dtype=np.float32),
        palm_normal=feats.palm_normal,
        extensions=(ext["thumb"], ext["index"], ext["middle"], ext["ring"], ext["pinky"]),
        pinch=float(feats.thumb_index_pinch_ratio),
        palm_size=float(feats.palm_size),
        confidence=max(0.0, min(1.0, score)),
    )


def _pair_hands(sample: MultimodalFrameSample) -> tuple[_HandSlot, _HandSlot]:
    if not sample.hands:
        return _empty_hand_slot(), _empty_hand_slot()
    right_slot: _HandSlot | None = None
    left_slot: _HandSlot | None = None
    unlabeled: list[_HandSlot] = []
    for hand in sample.hands[:2]:
        slot = _extract_hand_slot(hand, sample.aspect_ratio)
        if not slot.present:
            continue
        label = (hand.handedness or "").lower()
        if label.startswith("r") and right_slot is None:
            right_slot = slot
        elif label.startswith("l") and left_slot is None:
            left_slot = slot
        else:
            unlabeled.append(slot)
    if right_slot is None and unlabeled:
        right_slot = unlabeled.pop(0)
    if left_slot is None and unlabeled:
        left_slot = unlabeled.pop(0)
    return right_slot or _empty_hand_slot(), left_slot or _empty_hand_slot()


def _track_energy(slots: Sequence[_HandSlot]) -> tuple[float, int]:
    valid = [s for s in slots if s.present]
    if len(valid) < 2:
        return (0.0, len(valid))
    mean_palm = float(np.mean([s.palm_size for s in valid])) or 1.0
    energy = 0.0
    for idx in range(len(slots) - 1):
        if slots[idx].present and slots[idx + 1].present:
            disp = float(np.linalg.norm(slots[idx + 1].wrist_iso - slots[idx].wrist_iso))
            energy += disp / max(mean_palm, 1e-4)
    return (energy, len(valid))


@dataclass(frozen=True, slots=True)
class MultimodalTensorBundle:
    """Resampled fixed-length `(target_len, 48)` multimodal sequence tensor & metadata."""

    tensor: np.ndarray  # (target_len, MULTIMODAL_FRAME_DIM), float32
    valid_mask: np.ndarray  # (target_len,), float32
    raw_frame_count: int
    valid_hand_frames: int
    two_hand_frames: int
    pose_available_fraction: float
    nms_available_fraction: float
    duration_ms: float
    primary_handedness: str
    nms_summary: dict[str, Any] = field(default_factory=dict)

    @property
    def valid_hand_fraction(self) -> float:
        return float(self.valid_hand_frames / max(1, self.raw_frame_count))

    @property
    def modality_audit(self) -> dict[str, Any]:
        """Distinguish genuinely observed modalities from zero-padded optional channels."""
        return {
            "handsObserved": self.valid_hand_frames > 0,
            "twoHandsObserved": self.two_hand_frames > 0,
            "poseAnchorsGenuinelyCaptured": self.pose_available_fraction > 0.0,
            "nonManualSignalsGenuinelyCaptured": self.nms_available_fraction > 0.0,
            "poseAvailableFraction": round(self.pose_available_fraction, 4),
            "nmsAvailableFraction": round(self.nms_available_fraction, 4),
            "anchorMode": "shoulder_center" if self.pose_available_fraction > 0.0 else "frame0_primary_wrist_fallback",
        }


def extract_multimodal_sequence_tensor(
    samples: Sequence[MultimodalFrameSample | TemporalFrameSample],
    *,
    target_len: int = DEFAULT_SEQUENCE_LENGTH,
) -> MultimodalTensorBundle:
    """Build a `(target_len, 48)` multimodal sequence tensor invariant to translation & FPS."""
    if target_len < 4 or target_len > 128:
        raise TemporalSequenceError("target_len must be between 4 and 128.")
    if not samples:
        raise TemporalSequenceError("Multimodal sequence is empty.")

    mm_samples: list[MultimodalFrameSample] = []
    last_ts = -1.0
    for idx, item in enumerate(samples):
        mm = (
            item
            if isinstance(item, MultimodalFrameSample)
            else MultimodalFrameSample.from_temporal_frame(item)
        )
        ts = float(mm.timestamp_ms)
        if not math.isfinite(ts) or ts < 0.0:
            raise TemporalSequenceError(f"Invalid timestamp at index {idx}: {mm.timestamp_ms!r}")
        if idx > 0 and ts <= last_ts:
            raise TemporalSequenceError(
                f"Timestamps must be strictly increasing (index {idx}: {ts} <= {last_ts})."
            )
        last_ts = ts
        mm_samples.append(mm)

    right_slots: list[_HandSlot] = []
    left_slots: list[_HandSlot] = []
    for mm in mm_samples:
        r, l = _pair_hands(mm)
        right_slots.append(r)
        left_slots.append(l)

    r_energy, r_cnt = _track_energy(right_slots)
    l_energy, l_cnt = _track_energy(left_slots)
    if (l_energy > r_energy * 1.05) or (r_cnt == 0 and l_cnt > 0):
        primary_slots, secondary_slots, primary_hand = left_slots, right_slots, "Left"
    else:
        primary_slots, secondary_slots, primary_hand = right_slots, left_slots, "Right"

    valid_primary = [s for s in primary_slots if s.present]
    mean_palm = float(np.mean([s.palm_size for s in valid_primary])) if valid_primary else 0.15
    mean_palm = max(mean_palm, 0.04)

    origin_iso = np.zeros(2, dtype=np.float32)
    valid_pose_samples = [mm.pose for mm in mm_samples if mm.pose is not None]
    if valid_pose_samples:
        # Center coordinates around speaker shoulder center when upper-body pose is present.
        origin_iso = np.array(
            [
                valid_pose_samples[0].shoulder_center[0] * mm_samples[0].aspect_ratio,
                valid_pose_samples[0].shoulder_center[1],
            ],
            dtype=np.float32,
        )
    elif valid_primary:
        origin_iso = valid_primary[0].wrist_iso.copy()

    raw_len = len(mm_samples)
    raw_feats = np.zeros((raw_len, MULTIMODAL_FRAME_DIM), dtype=np.float32)
    raw_mask = np.zeros((raw_len,), dtype=np.float32)

    valid_hand_frames = 0
    two_hand_frames = 0
    pose_frames = 0
    nms_frames = 0
    prev_p_rel: np.ndarray | None = None
    prev_s_rel: np.ndarray | None = None
    prev_inter_dist: float | None = None

    brow_vals: list[float] = []
    nod_vals: list[float] = []
    shake_vals: list[float] = []
    mouth_vals: list[float] = []

    for i, mm in enumerate(mm_samples):
        ps = primary_slots[i]
        ss = secondary_slots[i]
        dt_s = (
            max((mm.timestamp_ms - mm_samples[i - 1].timestamp_ms) / 1000.0, 1e-3)
            if i > 0
            else 0.05
        )
        scale = (
            float(mm.pose.shoulder_width * 0.45)
            if mm.pose is not None and mm.pose.shoulder_width > 0.05
            else mean_palm
        )
        scale = max(scale, 0.04)

        if ps.present or ss.present:
            valid_hand_frames += 1
            raw_mask[i] = 1.0
        if ps.present and ss.present:
            two_hand_frames += 1

        # [0..15] Primary hand
        if ps.present:
            p_rel = (ps.wrist_iso - origin_iso) / scale
            if prev_p_rel is not None:
                p_vel = (p_rel - prev_p_rel) / dt_s
                p_vel = np.clip(p_vel, -15.0, 15.0)
            else:
                p_vel = np.zeros(2, dtype=np.float32)
            p_speed = float(np.hypot(p_vel[0], p_vel[1]))
            prev_p_rel = p_rel
            raw_feats[i, 0] = 1.0
            raw_feats[i, 1] = float(np.clip(p_rel[0], -10.0, 10.0))
            raw_feats[i, 2] = float(np.clip(p_rel[1], -10.0, 10.0))
            raw_feats[i, 3] = float(p_vel[0])
            raw_feats[i, 4] = float(p_vel[1])
            raw_feats[i, 5] = float(p_speed)
            raw_feats[i, 6:9] = np.asarray(ps.palm_normal, dtype=np.float32)
            raw_feats[i, 9:14] = np.asarray(ps.extensions, dtype=np.float32)
            raw_feats[i, 14] = float(np.clip(ps.pinch, 0.0, 4.0))
            raw_feats[i, 15] = ps.confidence
        else:
            prev_p_rel = None

        # [16..31] Secondary hand
        if ss.present:
            s_rel = (ss.wrist_iso - origin_iso) / scale
            if prev_s_rel is not None:
                s_vel = np.clip((s_rel - prev_s_rel) / dt_s, -15.0, 15.0)
            else:
                s_vel = np.zeros(2, dtype=np.float32)
            s_speed = float(np.hypot(s_vel[0], s_vel[1]))
            prev_s_rel = s_rel
            raw_feats[i, 16] = 1.0
            raw_feats[i, 17] = float(np.clip(s_rel[0], -10.0, 10.0))
            raw_feats[i, 18] = float(np.clip(s_rel[1], -10.0, 10.0))
            raw_feats[i, 19] = float(s_vel[0])
            raw_feats[i, 20] = float(s_vel[1])
            raw_feats[i, 21] = float(s_speed)
            raw_feats[i, 22:25] = np.asarray(ss.palm_normal, dtype=np.float32)
            raw_feats[i, 25:30] = np.asarray(ss.extensions, dtype=np.float32)
            raw_feats[i, 30] = float(np.clip(ss.pinch, 0.0, 4.0))
            raw_feats[i, 31] = ss.confidence
        else:
            prev_s_rel = None

        # [32..37] Two-hand coupling
        if ps.present and ss.present:
            dx = float(raw_feats[i, 1] - raw_feats[i, 17])
            dy = float(raw_feats[i, 2] - raw_feats[i, 18])
            dist = float(math.hypot(dx, dy))
            dist_vel = (
                float(np.clip((dist - prev_inter_dist) / dt_s, -15.0, 15.0))
                if prev_inter_dist is not None
                else 0.0
            )
            prev_inter_dist = dist
            sym = float(1.0 - min(1.0, np.mean(np.abs(np.array(ps.extensions) - np.array(ss.extensions)))))
            raw_feats[i, 32] = 1.0
            raw_feats[i, 33] = dx
            raw_feats[i, 34] = dy
            raw_feats[i, 35] = dist
            raw_feats[i, 36] = dist_vel
            raw_feats[i, 37] = sym
        else:
            prev_inter_dist = None

        # [38..42] Upper-body posture & body-anchor channels
        if mm.pose is not None:
            pose_frames += 1
            raw_feats[i, 38] = 1.0
            ar = mm.aspect_ratio
            anchor_ref = ps.wrist_iso if ps.present else (ss.wrist_iso if ss.present else origin_iso)
            sw = max(mm.pose.shoulder_width * ar, 0.05)

            def _anchor_dist(pt: tuple[float, float] | None) -> float:
                if pt is None or not (ps.present or ss.present):
                    return 2.0
                ax = pt[0] * ar
                ay = pt[1]
                return float(min(4.0, math.hypot(anchor_ref[0] - ax, anchor_ref[1] - ay) / sw))

            raw_feats[i, 39] = _anchor_dist(mm.pose.chin)
            raw_feats[i, 40] = _anchor_dist(mm.pose.chest)
            raw_feats[i, 41] = _anchor_dist(mm.pose.forehead)
            raw_feats[i, 42] = float(
                np.clip((mm.pose.shoulder_center[1] - anchor_ref[1]) / max(mm.pose.shoulder_width, 0.05), -2.0, 2.0)
            )

        # [43..47] Non-manual facial & head cues
        if mm.non_manual is not None:
            nms_frames += 1
            nms = mm.non_manual
            raw_feats[i, 43] = 1.0
            raw_feats[i, 44] = float(np.clip(nms.brow_raise, -1.0, 1.0))
            raw_feats[i, 45] = float(np.clip(nms.head_nod_vel, -3.0, 3.0))
            raw_feats[i, 46] = float(np.clip(nms.head_shake_vel, -3.0, 3.0))
            raw_feats[i, 47] = float(np.clip(nms.mouth_open, 0.0, 1.0))
            brow_vals.append(float(nms.brow_raise))
            nod_vals.append(float(nms.head_nod_vel))
            shake_vals.append(float(nms.head_shake_vel))
            mouth_vals.append(float(nms.mouth_open))

    # Temporal resampling by normalized timestamp [0..1] to fixed target_len
    ts_arr = np.array([mm.timestamp_ms for mm in mm_samples], dtype=np.float64)
    duration_ms = float(ts_arr[-1] - ts_arr[0]) if raw_len > 1 else 0.0
    if raw_len == 1 or duration_ms <= 0.0:
        tensor = np.repeat(raw_feats[:1], target_len, axis=0).astype(np.float32)
        mask = np.repeat(raw_mask[:1], target_len, axis=0).astype(np.float32)
    else:
        src_t = (ts_arr - ts_arr[0]) / duration_ms
        dst_t = np.linspace(0.0, 1.0, target_len, dtype=np.float64)
        tensor = np.zeros((target_len, MULTIMODAL_FRAME_DIM), dtype=np.float32)

        def _interp_channel_group(presence_col: int, start_dim: int, end_dim: int) -> None:
            present_idx = np.where(raw_feats[:, presence_col] > 0.5)[0]
            if len(present_idx) == 0:
                return
            nearest_idx = np.searchsorted(src_t, dst_t, side="left")
            nearest_idx = np.clip(nearest_idx, 0, raw_len - 1)
            # Snap presence cleanly without blurring 0/1 flags or interpolating coords toward (0,0) on drops
            for j, target in enumerate(dst_t):
                k = int(nearest_idx[j])
                if k > 0 and abs(src_t[k - 1] - target) < abs(src_t[k] - target):
                    k = k - 1
                tensor[j, presence_col] = 1.0 if raw_feats[k, presence_col] > 0.5 else 0.0
            active_rows = tensor[:, presence_col] > 0.5
            obs_t = src_t[present_idx]
            for dim in range(start_dim, end_dim):
                interpolated = np.interp(dst_t, obs_t, raw_feats[present_idx, dim]).astype(np.float32)
                tensor[:, dim] = np.where(active_rows, interpolated, 0.0)

        _interp_channel_group(0, 1, 16)
        _interp_channel_group(16, 17, 32)
        _interp_channel_group(32, 33, 38)
        _interp_channel_group(38, 39, 43)
        _interp_channel_group(43, 44, 48)
        mask = ((tensor[:, 0] > 0.5) | (tensor[:, 16] > 0.5)).astype(np.float32)

    nms_summary: dict[str, Any] = {"available": nms_frames > 0, "questionCue": False, "negationCue": False, "affirmationCue": False}
    if nms_frames > 0:
        peak_brow = max(brow_vals, key=abs) if brow_vals else 0.0
        peak_shake = max(shake_vals, key=abs) if shake_vals else 0.0
        peak_nod = max(nod_vals, key=abs) if nod_vals else 0.0
        nms_summary = {
            "available": True,
            "questionCue": peak_brow >= 0.45,
            "negationCue": abs(peak_shake) >= 0.45 or peak_brow <= -0.45,
            "affirmationCue": abs(peak_nod) >= 0.45,
            "peakBrowRaise": round(peak_brow, 4),
            "peakHeadShakeVel": round(peak_shake, 4),
            "peakHeadNodVel": round(peak_nod, 4),
            "meanMouthOpen": round(float(np.mean(mouth_vals)), 4),
        }

    return MultimodalTensorBundle(
        tensor=tensor,
        valid_mask=mask,
        raw_frame_count=raw_len,
        valid_hand_frames=valid_hand_frames,
        two_hand_frames=two_hand_frames,
        pose_available_fraction=float(pose_frames / max(1, raw_len)),
        nms_available_fraction=float(nms_frames / max(1, raw_len)),
        duration_ms=duration_ms,
        primary_handedness=primary_hand,
        nms_summary=nms_summary,
    )


@dataclass(frozen=True, slots=True)
class ContinuousSignSegment:
    """Segmented sub-sequence detected within a continuous signing stream."""

    segment_index: int
    start_idx: int
    end_idx: int  # exclusive
    start_ms: float
    end_ms: float
    duration_ms: float
    pause_before_ms: float
    segment_kind: str  # "dynamic_motion" | "static_hold"
    peak_speed: float
    mean_speed: float
    two_hand_fraction: float
    requires_dwell: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "segmentIndex": self.segment_index,
            "startIndex": self.start_idx,
            "endIndex": self.end_idx,
            "startMs": round(self.start_ms, 2),
            "endMs": round(self.end_ms, 2),
            "durationMs": round(self.duration_ms, 2),
            "pauseBeforeMs": round(self.pause_before_ms, 2),
            "segmentKind": self.segment_kind,
            "peakSpeed": round(self.peak_speed, 4),
            "meanSpeed": round(self.mean_speed, 4),
            "twoHandFraction": round(self.two_hand_fraction, 4),
            "requiresDwell": self.requires_dwell,
        }


def segment_continuous_signing(
    samples: Sequence[MultimodalFrameSample | TemporalFrameSample],
    *,
    pause_gap_ms: float = 420.0,
    min_segment_frames: int = 4,
    dynamic_speed_threshold: float = 0.55,
    transition_valley_speed: float = 0.25,
    static_dwell_min_ms: float = 1500.0,
) -> list[ContinuousSignSegment]:
    """Segment a continuous multimodal stream into candidate sign events.

    - Splits cleanly across explicit pauses (`dt >= pause_gap_ms`) and no-hand rest frames.
    - Separates continuous dynamic bursts delimited by co-articulation velocity valleys.
    - Labels each segment honestly as `dynamic_motion` (`requires_dwell=False`) or
      `static_hold` (`requires_dwell=True`, respecting `static_dwell_min_ms` target).
    """
    if len(samples) < min_segment_frames:
        return []

    bundle = extract_multimodal_sequence_tensor(samples, target_len=max(4, min(128, len(samples))))
    mm_samples = [
        s if isinstance(s, MultimodalFrameSample) else MultimodalFrameSample.from_temporal_frame(s)
        for s in samples
    ]

    # Compute per-raw-frame motion profile directly without interpolation blurring boundaries
    n = len(mm_samples)
    right_slots, left_slots = zip(*(_pair_hands(mm) for mm in mm_samples))
    valid_flags = [r.present or l.present for r, l in zip(right_slots, left_slots)]
    two_hand_flags = [r.present and l.present for r, l in zip(right_slots, left_slots)]

    # Palm scale
    palms = [s.palm_size for s in right_slots + left_slots if s.present]
    mean_palm = max(float(np.mean(palms)) if palms else 0.12, 0.04)

    speeds = np.zeros(n, dtype=np.float32)
    for i in range(1, n):
        dt = max((mm_samples[i].timestamp_ms - mm_samples[i - 1].timestamp_ms) / 1000.0, 1e-3)
        spd = 0.0
        for arr in (right_slots, left_slots):
            if arr[i].present and arr[i - 1].present:
                d = float(np.linalg.norm(arr[i].wrist_iso - arr[i - 1].wrist_iso)) / mean_palm
                spd = max(spd, d / dt)
        speeds[i] = spd

    # Group contiguous valid signing spans split by pauses / hand loss / clear velocity valleys
    raw_spans: list[tuple[int, int, float]] = []
    span_start: int | None = None
    pause_before = 0.0
    last_active_ms: float | None = None

    for i in range(n):
        ts = mm_samples[i].timestamp_ms
        if not valid_flags[i]:
            # Bridge brief tracking blinks (<= 2 dropped frames within pause_gap_ms)
            if span_start is not None:
                resumed = False
                for look in (i + 1, i + 2):
                    if look < n and valid_flags[look] and (mm_samples[look].timestamp_ms - ts) < pause_gap_ms:
                        resumed = True
                        break
                if resumed:
                    continue
                raw_spans.append((span_start, i, pause_before))
                span_start = None
            continue

        if span_start is not None:
            gap = ts - mm_samples[i - 1].timestamp_ms
            if gap >= pause_gap_ms:
                raw_spans.append((span_start, i, pause_before))
                pause_before = gap
                span_start = i
                last_active_ms = ts
                continue

            # Split two back-to-back dynamic gestures only across sustained >=3-frame velocity valleys
            # (prevents single reversal inflection points inside periodic wave/clap signs from splitting).
            span_len = i - span_start
            if (
                i >= 2
                and span_len >= max(min_segment_frames, 8)
                and float(np.max(speeds[span_start:i])) >= dynamic_speed_threshold
                and speeds[i - 2] <= transition_valley_speed
                and speeds[i - 1] <= transition_valley_speed
                and speeds[i] <= transition_valley_speed
                and i + min_segment_frames <= n
                and float(np.max(speeds[i : min(n, i + min_segment_frames + 2)])) >= dynamic_speed_threshold
            ):
                raw_spans.append((span_start, i, pause_before))
                pause_before = max(0.0, ts - mm_samples[i - 1].timestamp_ms)
                span_start = i
        else:
            pause_before = max(0.0, ts - last_active_ms) if last_active_ms is not None else 0.0
            span_start = i
        last_active_ms = ts

    if span_start is not None:
        raw_spans.append((span_start, n, pause_before))

    segments: list[ContinuousSignSegment] = []
    seg_idx = 0
    for s_idx, e_idx, p_ms in raw_spans:
        if e_idx - s_idx < min_segment_frames:
            continue
        # Measure intra-segment motion only (exclude arrival transition edge at s_idx)
        seg_speeds = speeds[s_idx + 1 : e_idx]
        peak_spd = float(np.max(seg_speeds)) if len(seg_speeds) > 0 else 0.0
        mean_spd = float(np.mean(seg_speeds)) if len(seg_speeds) > 0 else 0.0
        start_ms = float(mm_samples[s_idx].timestamp_ms)
        end_ms = float(mm_samples[e_idx - 1].timestamp_ms)
        dur_ms = max(0.0, end_ms - start_ms)
        is_dynamic = peak_spd >= dynamic_speed_threshold and mean_spd >= transition_valley_speed * 0.6
        if not is_dynamic and dur_ms < min(800.0, static_dwell_min_ms * 0.5):
            # Ignore brief stationary transitions unless they meet minimal static observation
            continue
        two_frac = float(sum(1 for k in range(s_idx, e_idx) if two_hand_flags[k]) / (e_idx - s_idx))
        segments.append(
            ContinuousSignSegment(
                segment_index=seg_idx,
                start_idx=s_idx,
                end_idx=e_idx,
                start_ms=start_ms,
                end_ms=end_ms,
                duration_ms=dur_ms,
                pause_before_ms=p_ms,
                segment_kind="dynamic_motion" if is_dynamic else "static_hold",
                peak_speed=peak_spd,
                mean_speed=mean_spd,
                two_hand_fraction=two_frac,
                requires_dwell=not is_dynamic,
            )
        )
        seg_idx += 1

    _ = bundle  # validated input invariants cleanly
    return segments


class MultimodalNeuralSequenceClassifier:
    """Portable neural sequence runtime loading exported Keras/TFLite or JSON sequence weights.

    Strictly fail-closed: refuses confident output below calibration/margin thresholds and
    preserves explicit language separation (`ASL` vs `ISL`) and `evaluation_tier` provenance.
    """

    def __init__(
        self,
        *,
        classes: list[str],
        mean: np.ndarray,
        std: np.ndarray,
        predict_logits_fn: Any,
        engine_id: str = "syne-multimodal-seq-v1",
        version: str = "1.0.0",
        architecture: str = "conv1d_bigru",
        language: str = "ASL",
        window_size: int = DEFAULT_SEQUENCE_LENGTH,
        min_frames: int = 8,
        min_valid_hand_fraction: float = 0.60,
        min_confidence: float = 0.65,
        min_margin: float = 0.15,
        two_hand_classes: frozenset[str] = frozenset(),
        temperature: float = 1.0,
        min_motion_speed: float = 0.45,
        trained: bool = True,
        validated: bool = False,
        evaluation_tier: str = "synthetic_architecture_benchmark",
    ) -> None:
        self._classes = list(classes)
        self._mean = mean.astype(np.float32)
        self._std = np.where(std < 1e-5, 1.0, std).astype(np.float32)
        self._predict_logits = predict_logits_fn
        self.engine_id = engine_id
        self.version = version
        self.architecture = architecture
        self.language = language.upper()
        self.window_size = window_size
        self.min_frames = min_frames
        self.min_valid_hand_fraction = min_valid_hand_fraction
        self.min_confidence = min_confidence
        self.min_margin = min_margin
        self.two_hand_classes = two_hand_classes
        self.temperature = max(0.25, float(temperature))
        self.min_motion_speed = max(0.0, float(min_motion_speed))
        self.trained = trained
        self.validated = validated
        self.evaluation_tier = evaluation_tier

    @classmethod
    def from_keras_bundle(cls, bundle_dir: Path) -> "MultimodalNeuralSequenceClassifier":
        """Load an exported sequence artifact bundle (`manifest.json` + `model.keras`)."""
        import keras

        manifest = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
        model = keras.models.load_model(bundle_dir / manifest["modelFile"])
        mean = np.array(manifest["scalerMean"], dtype=np.float32)
        std = np.array(manifest["scalerStd"], dtype=np.float32)

        def _forward(x_batch: np.ndarray) -> np.ndarray:
            probs_or_logits = model(x_batch, training=False).numpy()
            # Convert softmax probs back to log-space safely so temperature scaling stays exact
            clipped = np.clip(probs_or_logits, 1e-7, 1.0)
            return np.log(clipped)

        return cls(
            classes=manifest["classes"],
            mean=mean,
            std=std,
            predict_logits_fn=_forward,
            engine_id=manifest.get("modelId", "syne-multimodal-seq-v1"),
            version=manifest.get("version", "1.0.0"),
            architecture=manifest.get("architecture", "conv1d_bigru"),
            language=manifest.get("language", "ASL"),
            window_size=int(manifest.get("sequenceLength", DEFAULT_SEQUENCE_LENGTH)),
            min_frames=int(manifest.get("minFrames", 8)),
            min_confidence=float(manifest.get("minConfidence", 0.65)),
            min_margin=float(manifest.get("minMargin", 0.15)),
            two_hand_classes=frozenset(manifest.get("twoHandClasses", [])),
            temperature=float(manifest.get("temperature", 1.0)),
            trained=True,
            validated=bool(manifest.get("validated", False)),
            evaluation_tier=manifest.get("evaluationTier", "synthetic_architecture_benchmark"),
        )

    def predict_probs(self, tensor: np.ndarray) -> np.ndarray:
        """Compute temperature-calibrated probability distributions over `(N, T, F)` inputs."""
        if tensor.ndim == 2:
            tensor = tensor[None, ...]
        norm = (tensor.astype(np.float32) - self._mean[None, None, :]) / self._std[None, None, :]
        logits = self._predict_logits(norm) / self.temperature
        logits = logits - np.max(logits, axis=-1, keepdims=True)
        exps = np.exp(logits)
        return exps / np.sum(exps, axis=-1, keepdims=True)

    def predict_sequence_samples(
        self,
        samples: Sequence[MultimodalFrameSample | TemporalFrameSample],
        *,
        min_confidence: float | None = None,
        min_margin: float | None = None,
    ) -> TemporalClassificationOutput:
        bundle = extract_multimodal_sequence_tensor(samples, target_len=self.window_size)
        stats = {
            "frameCount": bundle.raw_frame_count,
            "validHandFrames": bundle.valid_hand_frames,
            "twoHandFrames": bundle.two_hand_frames,
            "durationMs": round(bundle.duration_ms, 2),
            "poseAvailableFraction": round(bundle.pose_available_fraction, 4),
            "nmsAvailableFraction": round(bundle.nms_available_fraction, 4),
            "nmsSummary": bundle.nms_summary,
            "language": self.language,
            "architecture": self.architecture,
            "evaluationTier": self.evaluation_tier,
        }
        conf_gate = float(self.min_confidence if min_confidence is None else min_confidence)
        margin_gate = float(self.min_margin if min_margin is None else min_margin)

        if bundle.valid_hand_frames == 0:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="no_hand",
                confidence=0.0,
                margin=0.0,
                top_candidates=[],
                rejected=True,
                rejection_reason="no_hand_detected",
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )
        if bundle.raw_frame_count < self.min_frames:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=0.0,
                margin=0.0,
                top_candidates=[],
                rejected=True,
                rejection_reason="insufficient_temporal_window",
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )
        if bundle.valid_hand_fraction < self.min_valid_hand_fraction:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=0.0,
                margin=0.0,
                top_candidates=[],
                rejected=True,
                rejection_reason="interrupted_hand_dropout",
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )

        frame_speeds = np.maximum(bundle.tensor[:, 5], bundle.tensor[:, 21])
        mean_motion = float(np.mean(frame_speeds))
        primary_excursion = float(
            np.ptp(bundle.tensor[:, 1]) + np.ptp(bundle.tensor[:, 2])
        )
        peak_nms = float(
            max(
                abs(float(np.max(bundle.tensor[:, 45]))),
                abs(float(np.max(bundle.tensor[:, 46]))),
                abs(float(np.max(bundle.tensor[:, 44]))),
            )
        )
        if (
            self.min_motion_speed > 0.0
            and (mean_motion < self.min_motion_speed or primary_excursion < 0.18)
            and peak_nms < 0.35
        ):
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=0.0,
                margin=0.0,
                top_candidates=[],
                rejected=True,
                rejection_reason="insufficient_motion",
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )

        probs = self.predict_probs(bundle.tensor)[0]
        order = np.argsort(probs)[::-1]
        top_idx = int(order[0])
        top_id = self._classes[top_idx]
        top_prob = float(probs[top_idx])
        second_prob = float(probs[order[1]]) if len(order) > 1 else 0.0
        margin = top_prob - second_prob

        candidates = [
            {
                "gestureId": self._classes[int(idx)],
                "probability": round(float(probs[int(idx)]), 4),
            }
            for idx in order[:4]
        ]

        two_hand_required = top_id in self.two_hand_classes
        two_hand_fraction = float(bundle.two_hand_frames / max(1, bundle.raw_frame_count))
        if two_hand_required and two_hand_fraction < 0.25:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=round(top_prob, 4),
                margin=round(margin, 4),
                top_candidates=candidates,
                rejected=True,
                rejection_reason="missing_second_hand_for_two_hand_sign",
                window_stats=stats,
                requires_two_hands=True,
                prediction_category="incomplete_sequence",
            )

        if top_prob < conf_gate or margin < margin_gate:
            reason = "ambiguous_margin" if (top_prob >= conf_gate and margin < margin_gate) else "low_confidence"
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=round(top_prob, 4),
                margin=round(margin, 4),
                top_candidates=candidates,
                rejected=True,
                rejection_reason=reason,
                window_stats=stats,
                requires_two_hands=two_hand_required,
                prediction_category="unrecognized",
            )

        status = "recognized"
        return TemporalClassificationOutput(
            gesture_id=top_id,
            status=status,
            confidence=round(top_prob, 4),
            margin=round(margin, 4),
            top_candidates=candidates,
            rejected=False,
            rejection_reason=None,
            window_stats=stats,
            requires_two_hands=two_hand_required,
            prediction_category=classify_temporal_category(
                status=status,
                rejection_reason=None,
                trained=self.trained,
                validated=self.validated,
            ),
        )
