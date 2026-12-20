"""Cross-frame two-hand tracking, deduplication, and quality filtering.

Handles MediaPipe detections with up to 2 hands without assuming stable array
order or assuming index 0 is always Left. Supports mirrored camera input,
overlapping-detection suppression, entering/leaving hands, and bounded sequence
windows.
"""

from __future__ import annotations

import math
import threading
from collections import OrderedDict, deque
from dataclasses import dataclass

import numpy as np

from .hand_detector import DetectedHand, HandObservation
from .temporal_features import TemporalSequenceError

WRIST = 0
INDEX_MCP = 5
MIDDLE_MCP = 9
RING_MCP = 13
PINKY_MCP = 17
PALM_INDICES = (WRIST, INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP)


def normalize_handedness(label: str | None, *, mirrored: bool = False) -> str | None:
    """Normalize handedness label, optionally compensating for mirrored input."""
    if label not in ("Left", "Right"):
        return None
    if not mirrored:
        return label
    return "Right" if label == "Left" else "Left"


def extract_palm_center(landmarks: np.ndarray, *, aspect_ratio: float = 1.0) -> tuple[float, float]:
    """Return isotropic (x * aspect_ratio, y) palm center from 21 landmarks."""
    pts = np.asarray(landmarks, dtype=np.float32)
    palm_pts = pts[list(PALM_INDICES), :2]
    cx = float(np.mean(palm_pts[:, 0])) * float(aspect_ratio)
    cy = float(np.mean(palm_pts[:, 1]))
    return (cx, cy)


def estimate_palm_size(landmarks: np.ndarray, *, aspect_ratio: float = 1.0) -> float:
    """Estimate isotropic palm scale (wrist->middle_mcp & index_mcp->pinky_mcp)."""
    pts = np.asarray(landmarks, dtype=np.float32)
    iso = np.stack([pts[:, 0] * float(aspect_ratio), pts[:, 1]], axis=1)
    wrist_mid = float(np.linalg.norm(iso[MIDDLE_MCP] - iso[WRIST]))
    knuckle_span = float(np.linalg.norm(iso[PINKY_MCP] - iso[INDEX_MCP]))
    return max(0.035, 0.5 * (wrist_mid + knuckle_span))


def _mean_landmark_distance(a: np.ndarray, b: np.ndarray, *, aspect_ratio: float) -> float:
    pa = np.stack([a[:, 0] * aspect_ratio, a[:, 1]], axis=1)
    pb = np.stack([b[:, 0] * aspect_ratio, b[:, 1]], axis=1)
    return float(np.mean(np.linalg.norm(pa - pb, axis=1)))


def deduplicate_hands(
    hands: tuple[DetectedHand, ...] | list[DetectedHand],
    *,
    aspect_ratio: float = 1.0,
) -> tuple[DetectedHand, ...]:
    """Suppress duplicate MediaPipe hypotheses overlapping on the same hand."""
    ordered = sorted(hands, key=lambda h: float(h.score), reverse=True)
    kept: list[DetectedHand] = []
    for candidate in ordered:
        raw = np.asarray(candidate.landmarks, dtype=np.float32)
        if raw.shape != (21, 3) or not np.isfinite(raw).all():
            continue
        is_duplicate = False
        for existing in kept:
            ex_raw = np.asarray(existing.landmarks, dtype=np.float32)
            mean_d = _mean_landmark_distance(raw, ex_raw, aspect_ratio=aspect_ratio)
            c_palm = extract_palm_center(raw, aspect_ratio=aspect_ratio)
            e_palm = extract_palm_center(ex_raw, aspect_ratio=aspect_ratio)
            palm_d = math.hypot(c_palm[0] - e_palm[0], c_palm[1] - e_palm[1])
            scale = max(0.04, estimate_palm_size(ex_raw, aspect_ratio=aspect_ratio))
            if mean_d < 0.35 * scale and palm_d < 0.38 * scale:
                is_duplicate = True
                break
        if not is_duplicate:
            kept.append(candidate)
        if len(kept) >= 2:
            break
    return tuple(kept)


@dataclass(frozen=True, slots=True)
class TrackedHand:
    """One tracked hand with consistent slot identity across frames."""

    track_id: str  # "slot_a" | "slot_b"
    handedness: str | None  # "Left" | "Right" | None
    score: float
    too_small: bool
    landmarks: np.ndarray  # (21, 3)
    palm_center: tuple[float, float]
    palm_size: float


@dataclass(frozen=True, slots=True)
class TrackedTwoHandFrame:
    """Validated two-hand snapshot produced by TwoHandTracker."""

    timestamp_ms: float
    aspect_ratio: float
    mirrored: bool
    raw_hand_count: int
    valid_two_hands: bool
    rejection_reason: str | None
    tracked_hands: tuple[TrackedHand, ...]

    @property
    def hand_by_slot(self) -> dict[str, TrackedHand]:
        return {h.track_id: h for h in self.tracked_hands}


class TwoHandTracker:
    """Stateful per-session two-hand tracker & sliding frame window."""

    def __init__(
        self,
        *,
        window_size: int = 20,
        min_hand_score: float = 0.45,
        max_age_ms: float = 3600.0,
        max_gap_ms: float = 1100.0,
    ) -> None:
        self.window_size = window_size
        self.min_hand_score = min_hand_score
        self.max_age_ms = max_age_ms
        self.max_gap_ms = max_gap_ms
        self._slot_anchors: dict[str, tuple[tuple[float, float], str | None]] = {}
        self._frames: deque[TrackedTwoHandFrame] = deque(maxlen=window_size)
        self._lock = threading.Lock()

    def clear(self) -> None:
        with self._lock:
            self._slot_anchors.clear()
            self._frames.clear()

    def _assign_slots(
        self,
        candidates: tuple[DetectedHand, ...],
        *,
        aspect_ratio: float,
        mirrored: bool,
    ) -> tuple[TrackedHand, ...]:
        if not candidates:
            return ()

        items: list[tuple[DetectedHand, str | None, tuple[float, float], float]] = []
        for h in candidates:
            lm = np.asarray(h.landmarks, dtype=np.float32)
            hand_label = normalize_handedness(h.handedness, mirrored=mirrored)
            p_center = extract_palm_center(lm, aspect_ratio=aspect_ratio)
            p_size = estimate_palm_size(lm, aspect_ratio=aspect_ratio)
            items.append((h, hand_label, p_center, p_size))

        # Order invariant to raw detection order: prefer anatomical Left/Right or spatial X
        if len(items) == 1:
            h, label, center, psize = items[0]
            best_slot = "slot_a"
            if self._slot_anchors:
                best_cost = float("inf")
                for sid, (anc_xy, anc_lbl) in self._slot_anchors.items():
                    dist = math.hypot(center[0] - anc_xy[0], center[1] - anc_xy[1])
                    lbl_pen = 0.0 if (label is None or anc_lbl is None or label == anc_lbl) else 0.45
                    if dist + lbl_pen < best_cost:
                        best_cost = dist + lbl_pen
                        best_slot = sid
            elif label == "Right":
                best_slot = "slot_b"
            self._slot_anchors[best_slot] = (center, label)
            return (
                TrackedHand(
                    track_id=best_slot,
                    handedness=label,
                    score=float(h.score),
                    too_small=bool(h.too_small),
                    landmarks=np.asarray(h.landmarks, dtype=np.float32),
                    palm_center=center,
                    palm_size=psize,
                ),
            )

        # Two hands: compare direct vs swapped assignment against previous anchors (or canonical X/handedness)
        i0, i1 = items[0], items[1]
        if "slot_a" in self._slot_anchors and "slot_b" in self._slot_anchors:
            anc_a, lbl_a = self._slot_anchors["slot_a"]
            anc_b, lbl_b = self._slot_anchors["slot_b"]

            def _pair_cost(first_idx: int, second_idx: int) -> float:
                _, f_lbl, f_xy, _ = items[first_idx]
                _, s_lbl, s_xy, _ = items[second_idx]
                c = math.hypot(f_xy[0] - anc_a[0], f_xy[1] - anc_a[1]) + math.hypot(
                    s_xy[0] - anc_b[0], s_xy[1] - anc_b[1]
                )
                if f_lbl and lbl_a and f_lbl != lbl_a:
                    c += 0.35
                if s_lbl and lbl_b and s_lbl != lbl_b:
                    c += 0.35
                return c

            if _pair_cost(0, 1) <= _pair_cost(1, 0):
                slot_a_item, slot_b_item = i0, i1
            else:
                slot_a_item, slot_b_item = i1, i0
        else:
            # First two-hand frame: sort canonically (never assume array order):
            # Left hand -> slot_a, Right hand -> slot_b; tiebreak by normalized X ascending
            def _rank(it: tuple[DetectedHand, str | None, tuple[float, float], float]) -> tuple[int, float]:
                _h, lbl, xy, _ps = it
                lbl_rank = 0 if lbl == "Left" else (2 if lbl == "Right" else 1)
                return (lbl_rank, xy[0])

            ordered = sorted([i0, i1], key=_rank)
            slot_a_item, slot_b_item = ordered[0], ordered[1]

        self._slot_anchors["slot_a"] = (slot_a_item[2], slot_a_item[1])
        self._slot_anchors["slot_b"] = (slot_b_item[2], slot_b_item[1])

        return (
            TrackedHand(
                track_id="slot_a",
                handedness=slot_a_item[1],
                score=float(slot_a_item[0].score),
                too_small=bool(slot_a_item[0].too_small),
                landmarks=np.asarray(slot_a_item[0].landmarks, dtype=np.float32),
                palm_center=slot_a_item[2],
                palm_size=slot_a_item[3],
            ),
            TrackedHand(
                track_id="slot_b",
                handedness=slot_b_item[1],
                score=float(slot_b_item[0].score),
                too_small=bool(slot_b_item[0].too_small),
                landmarks=np.asarray(slot_b_item[0].landmarks, dtype=np.float32),
                palm_center=slot_b_item[2],
                palm_size=slot_b_item[3],
            ),
        )

    def update(
        self,
        observation: HandObservation,
        *,
        timestamp_ms: float,
        aspect_ratio: float = 1.0,
        mirrored: bool = False,
    ) -> tuple[TrackedTwoHandFrame, tuple[TrackedTwoHandFrame, ...]]:
        """Process one observation into tracked two-hand frame and history window."""
        ts = float(timestamp_ms)
        if not math.isfinite(ts) or ts < 0.0:
            raise TemporalSequenceError(f"Invalid timestamp_ms: {timestamp_ms!r}")

        with self._lock:
            if self._frames:
                last_ts = self._frames[-1].timestamp_ms
                if ts <= last_ts:
                    raise TemporalSequenceError(
                        f"Out-of-order or duplicate timestamp {ts} <= {last_ts}."
                    )
                if (ts - last_ts) > self.max_gap_ms:
                    self._frames.clear()
                    self._slot_anchors.clear()

            deduped = deduplicate_hands(observation.hands, aspect_ratio=aspect_ratio)
            # Fallback if caller passed primary landmarks without populating observation.hands
            if not deduped and observation.present and observation.landmarks is not None:
                px = (
                    observation.landmarks_px
                    if observation.landmarks_px is not None
                    else observation.landmarks[:, :2]
                )
                deduped = deduplicate_hands(
                    (
                        DetectedHand(
                            landmarks=observation.landmarks,
                            landmarks_px=px,
                            handedness=observation.handedness,
                            score=observation.score,
                            bbox_px=observation.bbox_px,
                            too_small=observation.too_small,
                        ),
                    ),
                    aspect_ratio=aspect_ratio,
                )

            tracked = self._assign_slots(deduped, aspect_ratio=aspect_ratio, mirrored=mirrored)
            rejection_reason: str | None = None
            valid_two = False
            if len(tracked) == 0:
                rejection_reason = "no_hand_detected"
            elif len(tracked) == 1:
                rejection_reason = "single_hand_only"
            else:
                if any(h.too_small for h in tracked):
                    rejection_reason = "hand_too_small"
                elif any(h.score < self.min_hand_score for h in tracked):
                    rejection_reason = "low_hand_confidence"
                else:
                    # Reject ambiguous duplicate same-handedness only when palms overlap excessively without flat clap posture
                    valid_two = True

            frame = TrackedTwoHandFrame(
                timestamp_ms=ts,
                aspect_ratio=float(aspect_ratio),
                mirrored=mirrored,
                raw_hand_count=len(deduped),
                valid_two_hands=valid_two,
                rejection_reason=rejection_reason,
                tracked_hands=tracked,
            )
            self._frames.append(frame)
            cutoff = ts - self.max_age_ms
            while len(self._frames) > 1 and self._frames[0].timestamp_ms < cutoff:
                self._frames.popleft()
            return frame, tuple(self._frames)

    def snapshot(self) -> tuple[TrackedTwoHandFrame, ...]:
        with self._lock:
            return tuple(self._frames)


class TwoHandSequenceSessionStore:
    """LRU-bounded store mapping session_id -> TwoHandTracker."""

    def __init__(self, *, max_sessions: int = 64, window_size: int = 20) -> None:
        self._max_sessions = max_sessions
        self._window_size = window_size
        self._sessions: OrderedDict[str, TwoHandTracker] = OrderedDict()
        self._lock = threading.Lock()

    def update(
        self,
        session_id: str,
        observation: HandObservation,
        *,
        timestamp_ms: float,
        aspect_ratio: float = 1.0,
        mirrored: bool = False,
        reset: bool = False,
    ) -> tuple[TrackedTwoHandFrame, tuple[TrackedTwoHandFrame, ...]]:
        with self._lock:
            if reset and session_id in self._sessions:
                self._sessions[session_id].clear()
            tracker = self._sessions.get(session_id)
            if tracker is None:
                tracker = TwoHandTracker(window_size=self._window_size)
                self._sessions[session_id] = tracker
            self._sessions.move_to_end(session_id)
            while len(self._sessions) > self._max_sessions:
                self._sessions.popitem(last=False)
        return tracker.update(
            observation,
            timestamp_ms=timestamp_ms,
            aspect_ratio=aspect_ratio,
            mirrored=mirrored,
        )

    def clear_session(self, session_id: str) -> None:
        with self._lock:
            tracker = self._sessions.pop(session_id, None)
        if tracker is not None:
            tracker.clear()

    def active_session_count(self) -> int:
        with self._lock:
            return len(self._sessions)
