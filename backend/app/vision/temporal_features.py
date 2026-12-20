"""Multi-hand, 3D-orientation, and kinematic feature extraction over temporal landmark windows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .hand_detector import DetectedHand
from .landmark_features import WRIST, LandmarkValidationError, extract_landmark_features

TEMPORAL_FEATURE_DIM = 44


class TemporalSequenceError(ValueError):
    """Raised when temporal sequence timestamps or frames violate structural invariants."""


@dataclass(frozen=True, slots=True)
class TemporalFrameSample:
    """One timestamped observation carrying 0, 1, or 2 detected hands."""

    timestamp_ms: float
    frame_width: int
    frame_height: int
    hands: tuple[DetectedHand, ...] = ()

    @property
    def aspect_ratio(self) -> float:
        return float(self.frame_width) / float(max(1, self.frame_height))


@dataclass(frozen=True, slots=True)
class _SlotState:
    present: bool
    wrist_iso: np.ndarray  # (2,) isotropic height-scaled coords
    palm_normal: tuple[float, float, float]
    extensions: tuple[float, float, float, float, float]
    palm_size: float
    confidence: float


def _empty_slot() -> _SlotState:
    return _SlotState(
        present=False,
        wrist_iso=np.zeros(2, dtype=np.float32),
        palm_normal=(0.0, 0.0, 0.0),
        extensions=(0.0, 0.0, 0.0, 0.0, 0.0),
        palm_size=0.0,
        confidence=0.0,
    )


def _extract_slot(hand: DetectedHand, aspect_ratio: float) -> _SlotState:
    try:
        feats = extract_landmark_features(
            hand.landmarks,
            handedness=hand.handedness or "Right",
            aspect_ratio=aspect_ratio,
        )
    except LandmarkValidationError:
        return _empty_slot()
    ext = feats.finger_extension
    wrist_x = float(hand.landmarks[WRIST, 0]) * aspect_ratio
    wrist_y = float(hand.landmarks[WRIST, 1])
    score = float(getattr(hand, "score", 0.0) or 0.0)
    return _SlotState(
        present=True,
        wrist_iso=np.array([wrist_x, wrist_y], dtype=np.float32),
        palm_normal=feats.palm_normal,
        extensions=(ext["thumb"], ext["index"], ext["middle"], ext["ring"], ext["pinky"]),
        palm_size=feats.palm_size,
        confidence=max(0.0, min(1.0, score)),
    )


def _extract_rl_pair(sample: TemporalFrameSample) -> tuple[_SlotState, _SlotState]:
    """Extract canonical (Right, Left) slot pair per frame before dominant-hand selection."""
    if not sample.hands:
        return _empty_slot(), _empty_slot()

    right_slot: _SlotState | None = None
    left_slot: _SlotState | None = None
    unlabeled: list[_SlotState] = []

    for h in sample.hands[:2]:
        slot = _extract_slot(h, sample.aspect_ratio)
        if not slot.present:
            continue
        label = (h.handedness or "").lower()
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
    return right_slot or _empty_slot(), left_slot or _empty_slot()


def _track_energy(slots: Sequence[_SlotState]) -> tuple[float, int]:
    """Compute cumulative palm-normalized path length and valid frame count for a hand track."""
    valid = [s for s in slots if s.present]
    if len(valid) < 2:
        return (0.0, len(valid))
    mean_palm = float(np.mean([s.palm_size for s in valid])) or 1.0
    total = 0.0
    for idx in range(len(slots) - 1):
        if slots[idx].present and slots[idx + 1].present:
            disp = np.linalg.norm(slots[idx + 1].wrist_iso - slots[idx].wrist_iso)
            total += float(disp / max(mean_palm, 1e-4))
    return (total, len(valid))


def _max_consecutive_missing(slots: Sequence[_SlotState]) -> int:
    best = 0
    cur = 0
    for s in slots:
        if not s.present:
            cur += 1
            if cur > best:
                best = cur
        else:
            cur = 0
    return best


@dataclass(frozen=True, slots=True)
class TemporalWindowFeatures:
    """Aggregated dual-hand kinematic, palm-orientation, articulation, and dropout descriptors."""

    frame_count: int
    valid_hand_frames: int
    two_hand_frames: int
    dropout_fraction: float
    duration_ms: float
    max_step_gap_ms: float
    primary_net_displacement: tuple[float, float]
    primary_speed_rms: float
    primary_x_reversals: int
    primary_y_reversals: int
    primary_palm_normal_mean: tuple[float, float, float]
    secondary_palm_normal_mean: tuple[float, float, float]
    inter_hand_dist_mean: float
    inter_hand_dist_min: float
    inter_hand_dist_std: float
    feature_vector: np.ndarray  # Fixed TEMPORAL_FEATURE_DIM (44-dim) vector
    onset_frame_index: int | None = None
    peak_frame_index: int | None = None
    offset_frame_index: int | None = None
    active_frame_count: int = 0
    active_duration_ms: float = 0.0
    primary_accel_rms: float = 0.0
    primary_peak_speed: float = 0.0
    primary_handedness: str = "Right"
    mean_detection_confidence: float = 0.0
    min_detection_confidence: float = 0.0
    finger_articulation_range: tuple[float, float, float, float, float] = (0.0, 0.0, 0.0, 0.0, 0.0)
    primary_palm_orientation_delta: float = 0.0
    inter_hand_delta: float = 0.0
    max_consecutive_dropout: int = 0

    @property
    def valid_hand_fraction(self) -> float:
        return float(self.valid_hand_frames / max(1, self.frame_count))

    @property
    def two_hand_fraction(self) -> float:
        return float(self.two_hand_frames / max(1, self.frame_count))

    @property
    def motion_magnitude(self) -> float:
        dx, dy = self.primary_net_displacement
        return float(np.hypot(dx, dy))

    def summary(self) -> dict:
        return {
            "frameCount": self.frame_count,
            "validHandFrames": self.valid_hand_frames,
            "twoHandFrames": self.two_hand_frames,
            "validHandFraction": round(self.valid_hand_fraction, 4),
            "twoHandFraction": round(self.two_hand_fraction, 4),
            "dropoutFraction": round(self.dropout_fraction, 4),
            "maxConsecutiveDropout": self.max_consecutive_dropout,
            "durationMs": round(self.duration_ms, 2),
            "maxStepGapMs": round(self.max_step_gap_ms, 2),
            "primaryHandedness": self.primary_handedness,
            "meanDetectionConfidence": round(self.mean_detection_confidence, 4),
            "minDetectionConfidence": round(self.min_detection_confidence, 4),
            "primaryNetDisplacement": [
                round(self.primary_net_displacement[0], 4),
                round(self.primary_net_displacement[1], 4),
            ],
            "motionMagnitude": round(self.motion_magnitude, 4),
            "primarySpeedRms": round(self.primary_speed_rms, 4),
            "primaryPeakSpeed": round(self.primary_peak_speed, 4),
            "primaryAccelRms": round(self.primary_accel_rms, 4),
            "xReversals": self.primary_x_reversals,
            "yReversals": self.primary_y_reversals,
            "primaryPalmNormalMean": [round(v, 4) for v in self.primary_palm_normal_mean],
            "primaryPalmOrientationDelta": round(self.primary_palm_orientation_delta, 4),
            "secondaryPalmNormalMean": [round(v, 4) for v in self.secondary_palm_normal_mean],
            "interHandDistanceMean": round(self.inter_hand_dist_mean, 4),
            "interHandDelta": round(self.inter_hand_delta, 4),
            "fingerArticulationRange": [round(v, 4) for v in self.finger_articulation_range],
            "boundaries": {
                "onsetFrameIndex": self.onset_frame_index,
                "peakFrameIndex": self.peak_frame_index,
                "offsetFrameIndex": self.offset_frame_index,
                "activeFrameCount": self.active_frame_count,
                "activeDurationMs": round(self.active_duration_ms, 2),
                "hasMotionSpan": self.active_frame_count > 0,
            },
        }


def detect_sequence_boundaries(
    edge_pairs: list[tuple[int, int]],
    timestamps: list[float],
    speeds: np.ndarray,
    displacements: np.ndarray | None = None,
    deltas: np.ndarray | None = None,
    *,
    speed_floor: float = 0.08,
    min_step_disp: float = 0.025,
    min_active_steps: int = 2,
    min_active_duration_ms: float = 60.0,
) -> tuple[int | None, int | None, int | None, int, float]:
    """Identify onset, peak, and offset frame indices over contiguous movement above noise floor.

    Requires BOTH velocity above `speed_floor` AND step spatial excursion above
    `min_step_disp`, plus at least `min_active_steps` over `min_active_duration_ms`
    so single-frame high-FPS jitter spikes and multi-frame dropout jumps do not emit
    spurious motion spans.
    """
    if not edge_pairs or len(speeds) == 0:
        return (None, None, None, 0, 0.0)

    active_steps: list[int] = []
    for idx, spd in enumerate(speeds):
        disp = float(displacements[idx]) if displacements is not None else min_step_disp
        if float(spd) >= speed_floor and disp >= min_step_disp:
            active_steps.append(idx)

    if len(active_steps) < min_active_steps:
        return (None, None, None, 0, 0.0)

    # Group into contiguous movement runs so isolated jitter spikes separated by
    # stationary frames never bridge into a false motion span.
    runs: list[list[int]] = [[active_steps[0]]]
    for step_idx in active_steps[1:]:
        prev_step = runs[-1][-1]
        if step_idx == prev_step + 1 and edge_pairs[step_idx][0] <= edge_pairs[prev_step][1]:
            runs[-1].append(step_idx)
        else:
            runs.append([step_idx])

    valid_runs: list[list[int]] = []
    for run in runs:
        if len(run) < min_active_steps:
            continue
        if len(run) == 2 and deltas is not None:
            net_disp = float(np.linalg.norm(deltas[run[0]] + deltas[run[1]]))
            if net_disp < min_step_disp:
                continue
        r_onset = edge_pairs[run[0]][0]
        r_offset = edge_pairs[run[-1]][1]
        if max(0.0, float(timestamps[r_offset] - timestamps[r_onset])) >= min_active_duration_ms:
            valid_runs.append(run)

    if not valid_runs:
        return (None, None, None, 0, 0.0)

    first_step = valid_runs[0][0]
    last_step = valid_runs[-1][-1]
    all_valid_steps = [s for run in valid_runs for s in run]
    peak_step = int(max(all_valid_steps, key=lambda idx: float(speeds[idx])))
    onset_idx = edge_pairs[first_step][0]
    peak_idx = edge_pairs[peak_step][1]
    offset_idx = edge_pairs[last_step][1]
    active_duration = max(0.0, float(timestamps[offset_idx] - timestamps[onset_idx]))
    active_frames = len({i for step in all_valid_steps for i in edge_pairs[step]})
    return (onset_idx, peak_idx, offset_idx, active_frames, active_duration)


def _count_sign_reversals(deltas: np.ndarray, noise_floor: float = 0.015) -> int:
    if len(deltas) < 2:
        return 0
    filtered = [float(d) for d in deltas if abs(float(d)) >= noise_floor]
    if len(filtered) < 2:
        return 0
    reversals = 0
    prev_sign = 1 if filtered[0] > 0 else -1
    for val in filtered[1:]:
        cur_sign = 1 if val > 0 else -1
        if cur_sign != prev_sign:
            reversals += 1
            prev_sign = cur_sign
    return reversals


def extract_window_kinematics(
    samples: Sequence[TemporalFrameSample],
    *,
    max_gap_ms: float = 1500.0,
) -> TemporalWindowFeatures:
    """Validate chronological timestamps and extract dual-hand temporal window descriptors."""
    if not samples:
        raise TemporalSequenceError("Temporal window is empty.")

    timestamps: list[float] = []
    for idx, s in enumerate(samples):
        ts = float(s.timestamp_ms)
        if not np.isfinite(ts) or ts < 0.0:
            raise TemporalSequenceError(f"Invalid timestamp at frame {idx}: {s.timestamp_ms!r}")
        if timestamps and ts <= timestamps[-1]:
            raise TemporalSequenceError(
                f"Timestamps must be strictly increasing (frame {idx}: {ts} <= {timestamps[-1]})."
            )
        timestamps.append(ts)

    step_gaps = [timestamps[i] - timestamps[i - 1] for i in range(1, len(timestamps))]
    max_step_gap = float(max(step_gaps)) if step_gaps else 0.0
    if max_step_gap > max_gap_ms:
        raise TemporalSequenceError(
            f"Temporal sequence interrupted by {max_step_gap:.1f}ms gap (limit {max_gap_ms:.1f}ms)."
        )

    duration_ms = float(timestamps[-1] - timestamps[0]) if len(timestamps) > 1 else 0.0

    right_list: list[_SlotState] = []
    left_list: list[_SlotState] = []
    for s in samples:
        sr, sl = _extract_rl_pair(s)
        right_list.append(sr)
        left_list.append(sl)

    right_energy, right_count = _track_energy(right_list)
    left_energy, left_count = _track_energy(left_list)

    # Symmetry for left-handed signers: ensure an active left hand is never masked
    # by a stationary right hand, without oscillating when both tracks are equally still.
    if right_count == 0 and left_count > 0:
        use_left_primary = True
    elif left_count > 0 and left_energy > max(right_energy * 1.05, right_energy + 0.015):
        use_left_primary = True
    else:
        use_left_primary = False

    if use_left_primary:
        slot1_list, slot2_list = left_list, right_list
        primary_handedness = "Left"
    else:
        slot1_list, slot2_list = right_list, left_list
        primary_handedness = "Right" if right_count > 0 else "None"

    valid_idx = [i for i, s1 in enumerate(slot1_list) if s1.present]
    two_hand_frames = sum(1 for s1, s2 in zip(slot1_list, slot2_list) if s1.present and s2.present)
    dropout_fraction = float(1.0 - len(valid_idx) / len(samples))
    max_consec_missing = _max_consecutive_missing(slot1_list)

    edge_pairs: list[tuple[int, int]] = []
    edge_deltas: list[np.ndarray] = []
    edge_disp_norms: list[float] = []
    edge_dt_sec: list[float] = []

    if len(valid_idx) >= 2:
        mean_palm = float(np.mean([slot1_list[i].palm_size for i in valid_idx])) or 1.0
        scale = max(mean_palm, 1e-4)
        for k in range(len(valid_idx) - 1):
            i0, i1 = valid_idx[k], valid_idx[k + 1]
            dt_ms = timestamps[i1] - timestamps[i0]
            # Never bridge long dropout gaps as continuous motion
            if (i1 - i0) > 2 or dt_ms > 600.0:
                continue
            delta = (slot1_list[i1].wrist_iso - slot1_list[i0].wrist_iso) / scale
            dt_s = max(dt_ms / 1000.0, 1e-3)
            edge_pairs.append((i0, i1))
            edge_deltas.append(delta)
            edge_disp_norms.append(float(np.linalg.norm(delta)))
            edge_dt_sec.append(dt_s)

        wrists = np.stack([slot1_list[i].wrist_iso for i in valid_idx], axis=0)
        net_disp = (wrists[-1] - wrists[0]) / scale
        net_dx, net_dy = float(net_disp[0]), float(net_disp[1])
    else:
        net_dx, net_dy = 0.0, 0.0

    if edge_pairs:
        deltas_arr = np.stack(edge_deltas, axis=0)
        disp_arr = np.array(edge_disp_norms, dtype=np.float64)
        dt_arr = np.array(edge_dt_sec, dtype=np.float64)
        velocities = deltas_arr / dt_arr[:, None]
        speeds = np.linalg.norm(velocities, axis=1)
        speed_rms = float(np.sqrt(np.mean(np.square(speeds))))
        peak_speed = float(np.max(speeds))

        if len(velocities) >= 2:
            dt_mid = np.maximum(0.5 * (dt_arr[:-1] + dt_arr[1:]), 1e-3)
            accels = np.diff(velocities, axis=0) / dt_mid[:, None]
            accel_mags = np.linalg.norm(accels, axis=1)
            accel_rms = float(np.sqrt(np.mean(np.square(accel_mags))))
        else:
            accel_rms = 0.0

        x_rev = _count_sign_reversals(deltas_arr[:, 0])
        y_rev = _count_sign_reversals(deltas_arr[:, 1])
        onset_idx, peak_idx, offset_idx, active_frames, active_dur = detect_sequence_boundaries(
            edge_pairs, timestamps, speeds, displacements=disp_arr, deltas=deltas_arr
        )
    else:
        speed_rms = 0.0
        peak_speed = 0.0
        accel_rms = 0.0
        x_rev, y_rev = 0, 0
        onset_idx, peak_idx, offset_idx, active_frames, active_dur = (None, None, None, 0, 0.0)

    if valid_idx:
        p1_normals = np.array([slot1_list[i].palm_normal for i in valid_idx], dtype=np.float32)
        p1_norm_mean = tuple(float(x) for x in np.mean(p1_normals, axis=0))
        p1_norm_delta = float(np.linalg.norm(p1_normals[-1] - p1_normals[0])) if len(p1_normals) >= 2 else 0.0

        ext_mat = np.array([slot1_list[i].extensions for i in valid_idx], dtype=np.float32)
        ext_mean = np.mean(ext_mat, axis=0)
        ext_std = np.std(ext_mat, axis=0)
        ext_range = np.max(ext_mat, axis=0) - np.min(ext_mat, axis=0)

        confs = np.array([slot1_list[i].confidence for i in valid_idx], dtype=np.float32)
        mean_conf = float(np.mean(confs))
        min_conf = float(np.min(confs))
    else:
        p1_norm_mean = (0.0, 0.0, 0.0)
        p1_norm_delta = 0.0
        ext_mean = np.zeros(5, dtype=np.float32)
        ext_std = np.zeros(5, dtype=np.float32)
        ext_range = np.zeros(5, dtype=np.float32)
        mean_conf = 0.0
        min_conf = 0.0

    valid_idx2 = [i for i, s2 in enumerate(slot2_list) if s2.present]
    if valid_idx2:
        p2_normals = np.array([slot2_list[i].palm_normal for i in valid_idx2], dtype=np.float32)
        p2_norm_mean = tuple(float(x) for x in np.mean(p2_normals, axis=0))
    else:
        p2_norm_mean = (0.0, 0.0, 0.0)

    both_idx = [i for i, (s1, s2) in enumerate(zip(slot1_list, slot2_list)) if s1.present and s2.present]
    if both_idx:
        dists = [
            float(np.linalg.norm(slot1_list[i].wrist_iso - slot2_list[i].wrist_iso))
            / max((slot1_list[i].palm_size + slot2_list[i].palm_size) * 0.5, 1e-4)
            for i in both_idx
        ]
        ih_mean = float(np.mean(dists))
        ih_min = float(np.min(dists))
        ih_std = float(np.std(dists))
        ih_delta = float(dists[-1] - dists[0]) if len(dists) >= 2 else 0.0
    else:
        ih_mean, ih_min, ih_std, ih_delta = 0.0, 0.0, 0.0, 0.0

    active_dur_frac = float(active_dur / max(duration_ms, 1.0)) if active_dur > 0 else 0.0
    peak_rel_time = (
        float((timestamps[peak_idx] - timestamps[0]) / max(duration_ms, 1.0))
        if peak_idx is not None and duration_ms > 0
        else 0.0
    )

    vec = np.array(
        [
            float(len(valid_idx)) / len(samples),
            float(two_hand_frames) / len(samples),
            dropout_fraction,
            duration_ms / 1000.0,
            float(max_consec_missing) / len(samples),
            net_dx,
            net_dy,
            float(np.hypot(net_dx, net_dy)),
            speed_rms,
            peak_speed,
            accel_rms,
            float(x_rev),
            float(y_rev),
            active_dur_frac,
            peak_rel_time,
            p1_norm_mean[0],
            p1_norm_mean[1],
            p1_norm_mean[2],
            p1_norm_delta,
            p2_norm_mean[0],
            p2_norm_mean[1],
            p2_norm_mean[2],
            ih_mean,
            ih_min,
            ih_std,
            ih_delta,
            float(len(valid_idx2)) / len(samples),
            mean_conf,
            min_conf,
            *[float(v) for v in ext_mean],
            *[float(v) for v in ext_std],
            *[float(v) for v in ext_range],
        ],
        dtype=np.float32,
    )

    return TemporalWindowFeatures(
        frame_count=len(samples),
        valid_hand_frames=len(valid_idx),
        two_hand_frames=two_hand_frames,
        dropout_fraction=dropout_fraction,
        duration_ms=duration_ms,
        max_step_gap_ms=max_step_gap,
        primary_net_displacement=(net_dx, net_dy),
        primary_speed_rms=speed_rms,
        primary_x_reversals=x_rev,
        primary_y_reversals=y_rev,
        primary_palm_normal_mean=(p1_norm_mean[0], p1_norm_mean[1], p1_norm_mean[2]),
        secondary_palm_normal_mean=(p2_norm_mean[0], p2_norm_mean[1], p2_norm_mean[2]),
        inter_hand_dist_mean=ih_mean,
        inter_hand_dist_min=ih_min,
        inter_hand_dist_std=ih_std,
        feature_vector=vec,
        onset_frame_index=onset_idx,
        peak_frame_index=peak_idx,
        offset_frame_index=offset_idx,
        active_frame_count=active_frames,
        active_duration_ms=active_dur,
        primary_accel_rms=accel_rms,
        primary_peak_speed=peak_speed,
        primary_handedness=primary_handedness,
        mean_detection_confidence=mean_conf,
        min_detection_confidence=min_conf,
        finger_articulation_range=tuple(float(v) for v in ext_range),
        primary_palm_orientation_delta=p1_norm_delta,
        inter_hand_delta=ih_delta,
        max_consecutive_dropout=max_consec_missing,
    )
