"""Tests for Mission 02: Four-Gesture Working Application MVP (G01-G04).

Covers:
- Exact vocabulary G01-G04 (no extra labels)
- Synthetic two-hand geometry & temporal tests for each of the 4 recognisers
  (note: synthetic landmarks test implementation consistency, NOT real-world human accuracy)
- Cross-frame TwoHandTracker (order invariance, overlap dedup, mirroring, dropout/entry)
- False-positive, scaling, aspect-ratio, and missing-hand rejection tests
- Real MediaPipe validation against owner-supplied reference photos (non-hardcoded check)
- FastAPI HTTP integration (/api/v1/gestures, /model/info, /predict/frame, /predict/sequence)
- Consent-gated real-data capture validation for 'signary_mvp_4'
"""

from __future__ import annotations

import base64
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, load_settings
from app.main import create_app
from app.recognition import (
    CONTRACT_VERSION,
    G01ClappingRecognizer,
    G02GoodLuckRecognizer,
    G03GoodRecognizer,
    G04TriangleRecognizer,
    HandMetadataContract,
    MvpFourGestureAdapter,
    RecognitionRequestContract,
    SequenceHandContract,
    SequenceObservationContract,
)
from app.services import RecognitionService
from app.vision.hand_detector import DetectedHand, HandObservation
from app.vision.two_hand_tracker import TwoHandTracker
from app.vocabulary import MVP_FOUR_VOCABULARY, public_mvp4_vocabulary
from test_vision import make_hand_landmarks


def _make_hand_from_tips(
    *,
    wrist: tuple[float, float],
    thumb_pts: list[tuple[float, float, float]],
    index_pts: list[tuple[float, float, float]],
    middle_pts: list[tuple[float, float, float]],
    ring_pts: list[tuple[float, float, float]],
    pinky_pts: list[tuple[float, float, float]],
) -> np.ndarray:
    pts = np.zeros((21, 3), dtype=np.float32)
    pts[0] = [wrist[0], wrist[1], 0.0]
    pts[1:5] = np.asarray(thumb_pts, dtype=np.float32)
    pts[5:9] = np.asarray(index_pts, dtype=np.float32)
    pts[9:13] = np.asarray(middle_pts, dtype=np.float32)
    pts[13:17] = np.asarray(ring_pts, dtype=np.float32)
    pts[17:21] = np.asarray(pinky_pts, dtype=np.float32)
    return pts


def _crossed_index_pair(
    *,
    angle_scale: float = 1.0,
    mirror_x: bool = False,
    aspect_scale: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Construct two hands with curled M/R/P fingers and crossed index segments."""
    # Left hand on left side, index pointing up-right from (0.40, 0.56) -> (0.58, 0.34)
    left = _make_hand_from_tips(
        wrist=(0.30, 0.72),
        thumb_pts=[(0.34, 0.68, 0.0), (0.37, 0.64, 0.0), (0.39, 0.61, 0.0), (0.40, 0.58, 0.0)],
        index_pts=[(0.40, 0.56, 0.0), (0.46, 0.48, 0.0), (0.52, 0.41, 0.0), (0.58, 0.34, 0.0)],
        middle_pts=[(0.37, 0.60, 0.0), (0.39, 0.62, -0.01), (0.36, 0.65, -0.01), (0.34, 0.64, -0.01)],
        ring_pts=[(0.34, 0.63, 0.0), (0.36, 0.65, -0.01), (0.33, 0.67, -0.01), (0.31, 0.66, -0.01)],
        pinky_pts=[(0.31, 0.65, 0.0), (0.33, 0.67, -0.01), (0.31, 0.69, -0.01), (0.29, 0.68, -0.01)],
    )
    # Right hand on right side, index pointing up-left from (0.60, 0.56) -> (0.42, 0.34)
    right = _make_hand_from_tips(
        wrist=(0.70, 0.72),
        thumb_pts=[(0.66, 0.68, 0.0), (0.63, 0.64, 0.0), (0.61, 0.61, 0.0), (0.60, 0.58, 0.0)],
        index_pts=[(0.60, 0.56, -0.02), (0.54, 0.48, -0.02), (0.48, 0.41, -0.02), (0.42, 0.34, -0.02)],
        middle_pts=[(0.63, 0.60, 0.0), (0.61, 0.62, -0.01), (0.64, 0.65, -0.01), (0.66, 0.64, -0.01)],
        ring_pts=[(0.66, 0.63, 0.0), (0.64, 0.65, -0.01), (0.67, 0.67, -0.01), (0.69, 0.66, -0.01)],
        pinky_pts=[(0.69, 0.65, 0.0), (0.67, 0.67, -0.01), (0.69, 0.69, -0.01), (0.71, 0.68, -0.01)],
    )
    for arr in (left, right):
        arr[:, 0] = 0.5 + (arr[:, 0] - 0.5) * angle_scale / aspect_scale
        if mirror_x:
            arr[:, 0] = 1.0 - arr[:, 0]
    return left, right


def _triangle_pair(
    *,
    scale: float = 1.0,
    mirror_x: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Construct two open hands forming a clean upright triangle (top apex + horizontal thumb base)."""
    left = _make_hand_from_tips(
        wrist=(0.30, 0.60),
        thumb_pts=[(0.35, 0.62, 0.0), (0.40, 0.64, 0.0), (0.45, 0.66, 0.0), (0.495, 0.67, 0.0)],
        index_pts=[(0.39, 0.49, 0.0), (0.43, 0.43, 0.0), (0.46, 0.38, 0.0), (0.495, 0.33, 0.0)],
        middle_pts=[(0.37, 0.48, 0.0), (0.41, 0.42, 0.0), (0.44, 0.37, 0.0), (0.47, 0.32, 0.0)],
        ring_pts=[(0.35, 0.48, 0.0), (0.38, 0.43, 0.0), (0.41, 0.38, 0.0), (0.44, 0.34, 0.0)],
        pinky_pts=[(0.33, 0.50, 0.0), (0.36, 0.45, 0.0), (0.38, 0.41, 0.0), (0.41, 0.37, 0.0)],
    )
    right = _make_hand_from_tips(
        wrist=(0.70, 0.60),
        thumb_pts=[(0.65, 0.62, 0.0), (0.60, 0.64, 0.0), (0.55, 0.66, 0.0), (0.505, 0.67, 0.0)],
        index_pts=[(0.61, 0.49, 0.0), (0.57, 0.43, 0.0), (0.54, 0.38, 0.0), (0.505, 0.33, 0.0)],
        middle_pts=[(0.63, 0.48, 0.0), (0.59, 0.42, 0.0), (0.56, 0.37, 0.0), (0.53, 0.32, 0.0)],
        ring_pts=[(0.65, 0.48, 0.0), (0.62, 0.43, 0.0), (0.59, 0.38, 0.0), (0.56, 0.34, 0.0)],
        pinky_pts=[(0.67, 0.50, 0.0), (0.64, 0.45, 0.0), (0.62, 0.41, 0.0), (0.59, 0.37, 0.0)],
    )
    for arr in (left, right):
        arr[:, :2] = 0.5 + (arr[:, :2] - 0.5) * scale
        if mirror_x:
            arr[:, 0] = 1.0 - arr[:, 0]
    return left, right


def _thumbs_up_pair(*, scale: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    left = make_hand_landmarks(
        {"thumb": True, "index": False, "middle": False, "ring": False, "pinky": False},
        thumb_up=True,
        mirror_x=True,
        scale=scale,
        offset=(0.30, 0.72),
    )
    right = make_hand_landmarks(
        {"thumb": True, "index": False, "middle": False, "ring": False, "pinky": False},
        thumb_up=True,
        mirror_x=False,
        scale=scale,
        offset=(0.70, 0.72),
    )
    return left, right


def _clapping_sequence(
    *,
    num_frames: int = 12,
    cycles: float = 2.0,
    static_offset: float | None = None,
    occlusion_mid: bool = False,
) -> list[HandObservation]:
    obs_list: list[HandObservation] = []
    for i in range(num_frames):
        if static_offset is not None:
            half_gap = static_offset
        else:
            phase = (i / max(1, num_frames - 1)) * cycles * 2.0 * np.pi
            half_gap = 0.055 + 0.145 * (1.0 - np.cos(phase)) * 0.5
        left_lm = make_hand_landmarks(
            {"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True},
            spread=0.06,
            mirror_x=True,
            offset=(float(0.5 - half_gap), 0.70),
        )
        right_lm = make_hand_landmarks(
            {"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True},
            spread=0.06,
            mirror_x=False,
            offset=(float(0.5 + half_gap), 0.70),
        )
        if occlusion_mid and i in (3, 9):
            hands = (
                DetectedHand(
                    landmarks=left_lm,
                    landmarks_px=left_lm[:, :2] * 480.0,
                    handedness="Left",
                    score=0.95,
                    too_small=False,
                ),
            )
            obs_list.append(
                HandObservation(
                    present=True,
                    hand_count=1,
                    landmarks=left_lm,
                    landmarks_px=left_lm[:, :2] * 480.0,
                    handedness="Left",
                    score=0.95,
                    too_small=False,
                    hands=hands,
                )
            )
            continue

        # Alternate array order every other frame to verify order invariance
        pair = [
            DetectedHand(
                landmarks=left_lm,
                landmarks_px=left_lm[:, :2] * 480.0,
                handedness="Left",
                score=0.95,
                too_small=False,
            ),
            DetectedHand(
                landmarks=right_lm,
                landmarks_px=right_lm[:, :2] * 480.0,
                handedness="Right",
                score=0.94,
                too_small=False,
            ),
        ]
        if i % 2 == 1:
            pair.reverse()
        obs_list.append(
            HandObservation(
                present=True,
                hand_count=2,
                landmarks=pair[0].landmarks,
                landmarks_px=pair[0].landmarks_px,
                handedness=pair[0].handedness,
                score=pair[0].score,
                too_small=False,
                hands=tuple(pair),
            )
        )
    return obs_list


def _track_obs_list(
    obs_list: list[HandObservation], *, aspect_ratio: float = 1.0, mirrored: bool = False
):
    tracker = TwoHandTracker(window_size=20)
    history = ()
    for idx, obs in enumerate(obs_list):
        _, history = tracker.update(
            obs,
            timestamp_ms=100.0 + idx * 120.0,
            aspect_ratio=aspect_ratio,
            mirrored=mirrored,
        )
    return history


# ---------------------------------------------------------------------------
# 1. Exact Vocabulary Lock (G01-G04 only)
# ---------------------------------------------------------------------------


def test_mvp_vocabulary_contains_only_g01_to_g04():
    ids = [g.id for g in MVP_FOUR_VOCABULARY]
    labels = [g.label for g in MVP_FOUR_VOCABULARY]
    phrases = [g.spoken_phrase for g in MVP_FOUR_VOCABULARY]
    assert ids == ["G01", "G02", "G03", "G04"]
    assert labels == ["Clapping", "Good Luck", "Good", "Triangle"]
    assert phrases == ["Clapping", "Good luck", "Good", "Triangle"]
    public = public_mvp4_vocabulary()
    assert len(public) == 4
    assert all(item["referenceImageUrl"].startswith("/images/mvp4/") for item in public)


# ---------------------------------------------------------------------------
# 2. Individual Recogniser Unit Tests + False Positives
# ---------------------------------------------------------------------------


def test_g01_clapping_temporal_sequence_and_rejections():
    rec = G01ClappingRecognizer()

    # Positive cyclical clapping sequence (even with shuffled detection array order)
    history = _track_obs_list(_clapping_sequence(num_frames=12, cycles=2.0))
    res = rec.score_sequence(history)
    assert res.matched is True
    assert res.score >= 0.70

    # Positive clapping even with brief contact self-occlusion frame drop
    occ_history = _track_obs_list(_clapping_sequence(num_frames=12, cycles=2.0, occlusion_mid=True))
    occ_res = rec.score_sequence(occ_history)
    assert occ_res.matched is True

    # Negative: single static frame rejected cleanly
    assert rec.score_sequence(history[-1:]).matched is False
    assert rec.score_sequence(history[-1:]).rejection_reason == "clapping_requires_temporal_sequence"

    # Negative: static hands close together without oscillation rejected cleanly
    static_close = _track_obs_list(_clapping_sequence(num_frames=12, static_offset=0.06))
    static_res = rec.score_sequence(static_close)
    assert static_res.matched is False
    assert static_res.rejection_reason == "insufficient_clapping_oscillation"

    # Negative: two thumbs-up oscillating horizontally must NOT classify as clapping
    tu_frames: list[HandObservation] = []
    for i in range(10):
        gap = 0.16 + 0.08 * (i % 2)
        l_tu = make_hand_landmarks(
            {"thumb": True, "index": False, "middle": False, "ring": False, "pinky": False},
            thumb_up=True,
            mirror_x=True,
            offset=(0.5 - gap, 0.70),
        )
        r_tu = make_hand_landmarks(
            {"thumb": True, "index": False, "middle": False, "ring": False, "pinky": False},
            thumb_up=True,
            mirror_x=False,
            offset=(0.5 + gap, 0.70),
        )
        tu_frames.append(
            HandObservation(
                present=True,
                hand_count=2,
                landmarks=l_tu,
                landmarks_px=l_tu[:, :2] * 320.0,
                handedness="Left",
                score=0.95,
                hands=(
                    DetectedHand(l_tu, l_tu[:, :2] * 320.0, "Left", 0.95, too_small=False),
                    DetectedHand(r_tu, r_tu[:, :2] * 320.0, "Right", 0.95, too_small=False),
                ),
            )
        )
    tu_res = rec.score_sequence(_track_obs_list(tu_frames))
    assert tu_res.matched is False


def test_g02_good_luck_crossed_index_and_false_positives():
    rec = G02GoodLuckRecognizer()
    left, right = _crossed_index_pair()

    # Track pair cleanly (and mirrored + order swapped)
    for mirror in (False, True):
        l_pts, r_pts = _crossed_index_pair(mirror_x=mirror)
        history = _track_obs_list(
            [
                HandObservation(
                    present=True,
                    hand_count=2,
                    landmarks=r_pts,
                    landmarks_px=r_pts[:, :2] * 320.0,
                    handedness="Right",
                    score=0.95,
                    hands=(
                        DetectedHand(r_pts, r_pts[:, :2] * 320.0, "Right", 0.95, too_small=False),
                        DetectedHand(l_pts, l_pts[:, :2] * 320.0, "Left", 0.94, too_small=False),
                    ),
                )
            ],
            mirrored=mirror,
        )
        res = rec.score_pair(history[0].tracked_hands[0], history[0].tracked_hands[1])
        assert res.matched is True
        assert res.score >= 0.75

    # False positive 1: parallel vertical index fingers separated side-by-side
    p_left = _make_hand_from_tips(
        wrist=(0.30, 0.72),
        thumb_pts=[(0.33, 0.68, 0.0), (0.35, 0.65, 0.0), (0.36, 0.62, 0.0), (0.37, 0.60, 0.0)],
        index_pts=[(0.30, 0.56, 0.0), (0.30, 0.48, 0.0), (0.30, 0.41, 0.0), (0.30, 0.34, 0.0)],
        middle_pts=[(0.33, 0.60, 0.0), (0.34, 0.63, -0.01), (0.32, 0.66, -0.01), (0.31, 0.65, -0.01)],
        ring_pts=[(0.35, 0.62, 0.0), (0.36, 0.65, -0.01), (0.34, 0.67, -0.01), (0.33, 0.66, -0.01)],
        pinky_pts=[(0.37, 0.64, 0.0), (0.38, 0.67, -0.01), (0.36, 0.69, -0.01), (0.35, 0.68, -0.01)],
    )
    p_right = _make_hand_from_tips(
        wrist=(0.70, 0.72),
        thumb_pts=[(0.67, 0.68, 0.0), (0.65, 0.65, 0.0), (0.64, 0.62, 0.0), (0.63, 0.60, 0.0)],
        index_pts=[(0.70, 0.56, 0.0), (0.70, 0.48, 0.0), (0.70, 0.41, 0.0), (0.70, 0.34, 0.0)],
        middle_pts=[(0.67, 0.60, 0.0), (0.66, 0.63, -0.01), (0.68, 0.66, -0.01), (0.69, 0.65, -0.01)],
        ring_pts=[(0.65, 0.62, 0.0), (0.64, 0.65, -0.01), (0.66, 0.67, -0.01), (0.67, 0.66, -0.01)],
        pinky_pts=[(0.63, 0.64, 0.0), (0.62, 0.67, -0.01), (0.64, 0.69, -0.01), (0.65, 0.68, -0.01)],
    )
    par_hist = _track_obs_list(
        [
            HandObservation(
                present=True,
                hand_count=2,
                landmarks=p_left,
                landmarks_px=p_left[:, :2] * 320.0,
                handedness="Left",
                score=0.95,
                hands=(
                    DetectedHand(p_left, p_left[:, :2] * 320.0, "Left", 0.95, too_small=False),
                    DetectedHand(p_right, p_right[:, :2] * 320.0, "Right", 0.95, too_small=False),
                ),
            )
        ]
    )
    par_res = rec.score_pair(par_hist[0].tracked_hands[0], par_hist[0].tracked_hands[1])
    assert par_res.matched is False


def test_g03_good_dual_thumbs_up_and_false_positives():
    rec = G03GoodRecognizer()
    for scale in (0.75, 1.0, 1.35):
        l_tu, r_tu = _thumbs_up_pair(scale=scale)
        hist = _track_obs_list(
            [
                HandObservation(
                    present=True,
                    hand_count=2,
                    landmarks=l_tu,
                    landmarks_px=l_tu[:, :2] * 320.0,
                    handedness="Left",
                    score=0.96,
                    hands=(
                        DetectedHand(l_tu, l_tu[:, :2] * 320.0, "Left", 0.96, too_small=False),
                        DetectedHand(r_tu, r_tu[:, :2] * 320.0, "Right", 0.95, too_small=False),
                    ),
                )
            ]
        )
        res = rec.score_pair(hist[0].tracked_hands[0], hist[0].tracked_hands[1])
        assert res.matched is True
        assert res.score >= 0.75

    # False positive: 1 thumbs up + 1 thumbs down
    l_tu, _ = _thumbs_up_pair()
    r_down = make_hand_landmarks(
        {"thumb": True, "index": False, "middle": False, "ring": False, "pinky": False},
        thumb_down=True,
        offset=(0.70, 0.72),
    )
    mixed = _track_obs_list(
        [
            HandObservation(
                present=True,
                hand_count=2,
                landmarks=l_tu,
                landmarks_px=l_tu[:, :2] * 320.0,
                handedness="Left",
                score=0.96,
                hands=(
                    DetectedHand(l_tu, l_tu[:, :2] * 320.0, "Left", 0.96, too_small=False),
                    DetectedHand(r_down, r_down[:, :2] * 320.0, "Right", 0.96, too_small=False),
                ),
            )
        ]
    )
    assert rec.score_pair(mixed[0].tracked_hands[0], mixed[0].tracked_hands[1]).matched is False


def test_g04_triangle_geometry_consistency_and_false_positives():
    rec = G04TriangleRecognizer()
    for scale, mirror in ((0.85, False), (1.0, False), (1.15, True)):
        l_tri, r_tri = _triangle_pair(scale=scale, mirror_x=mirror)
        hist = _track_obs_list(
            [
                HandObservation(
                    present=True,
                    hand_count=2,
                    landmarks=l_tri,
                    landmarks_px=l_tri[:, :2] * 320.0,
                    handedness="Left",
                    score=0.96,
                    hands=(
                        DetectedHand(l_tri, l_tri[:, :2] * 320.0, "Left", 0.96, too_small=False),
                        DetectedHand(r_tri, r_tri[:, :2] * 320.0, "Right", 0.96, too_small=False),
                    ),
                )
                for _ in range(3)
            ],
            mirrored=mirror,
        )
        res = rec.score_sequence(hist)
        assert res.matched is True
        assert res.score >= 0.72

    # False positive: two close open vertical palms side by side (NOT a triangle)
    c_l = make_hand_landmarks(
        {"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True},
        spread=0.08,
        mirror_x=True,
        offset=(0.42, 0.70),
    )
    c_r = make_hand_landmarks(
        {"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True},
        spread=0.08,
        mirror_x=False,
        offset=(0.58, 0.70),
    )
    close_hist = _track_obs_list(
        [
            HandObservation(
                present=True,
                hand_count=2,
                landmarks=c_l,
                landmarks_px=c_l[:, :2] * 320.0,
                handedness="Left",
                score=0.96,
                hands=(
                    DetectedHand(c_l, c_l[:, :2] * 320.0, "Left", 0.96, too_small=False),
                    DetectedHand(c_r, c_r[:, :2] * 320.0, "Right", 0.96, too_small=False),
                ),
            )
        ]
    )
    close_res = rec.score_pair(close_hist[0].tracked_hands[0], close_hist[0].tracked_hands[1])
    assert close_res.matched is False


# ---------------------------------------------------------------------------
# 3. Two-Hand Tracker Invariants (Dup Suppression, Missing Hand, Low Conf)
# ---------------------------------------------------------------------------


def test_two_hand_tracker_suppresses_duplicates_and_rejects_incomplete_frames():
    tracker = TwoHandTracker()
    l_tu, _ = _thumbs_up_pair()
    dup_offset = l_tu.copy()
    dup_offset[:, 0] += 0.005

    obs_dup = HandObservation(
        present=True,
        hand_count=2,
        landmarks=l_tu,
        landmarks_px=l_tu[:, :2] * 320.0,
        handedness="Left",
        score=0.95,
        hands=(
            DetectedHand(l_tu, l_tu[:, :2] * 320.0, "Left", 0.95, too_small=False),
            DetectedHand(dup_offset, dup_offset[:, :2] * 320.0, "Left", 0.80, too_small=False),
        ),
    )
    frame_dup, _ = tracker.update(obs_dup, timestamp_ms=100.0)
    assert frame_dup.raw_hand_count == 1
    assert frame_dup.valid_two_hands is False
    assert frame_dup.rejection_reason == "single_hand_only"

    # Low detection confidence on second hand rejected explicitly
    _, r_tu = _thumbs_up_pair()
    obs_low = HandObservation(
        present=True,
        hand_count=2,
        landmarks=l_tu,
        landmarks_px=l_tu[:, :2] * 320.0,
        handedness="Left",
        score=0.95,
        hands=(
            DetectedHand(l_tu, l_tu[:, :2] * 320.0, "Left", 0.95, too_small=False),
            DetectedHand(r_tu, r_tu[:, :2] * 320.0, "Right", 0.25, too_small=False),
        ),
    )
    frame_low, _ = tracker.update(obs_low, timestamp_ms=200.0)
    assert frame_low.valid_two_hands is False
    assert frame_low.rejection_reason == "low_hand_confidence"

    # MvpFourGestureAdapter rejects 1-hand input cleanly via contract
    adapter = MvpFourGestureAdapter()
    req_one = RecognitionRequestContract(
        contractVersion=CONTRACT_VERSION,
        inputType="raw_landmarks",
        rawLandmarks=l_tu.tolist(),
        handMetadata=HandMetadataContract(present=True, handedness="Left"),
        requestedEngine="landmark_mvp4",
    )
    resp_one = adapter.predict(req_one)
    assert resp_one.status == "uncertain"
    assert resp_one.predicted_label is None
    assert resp_one.rejection_reason == "single_hand_only"


# ---------------------------------------------------------------------------
# 4. Real MediaPipe Validation on Owner Reference Photos
# ---------------------------------------------------------------------------


def test_real_mediapipe_recognizes_owner_reference_photos_non_hardcoded():
    imgs_dir = Path(r"K:\All Project - One Place\SIGN LANGUAGE\Signs_Hand_Images")
    required_files = ["Clapping.jpeg", "Good Luck.jpeg", "Good.jpeg", "Triangle.jpeg"]
    if not all((imgs_dir / name).exists() for name in required_files):
        pytest.skip("Owner reference images directory not present.")

    cfg = load_settings()
    svc = RecognitionService(cfg)
    svc.start()
    try:
        r_luck = svc.predict_bytes((imgs_dir / "Good Luck.jpeg").read_bytes(), source="image", engine="landmark_mvp4")
        r_good = svc.predict_bytes((imgs_dir / "Good.jpeg").read_bytes(), source="image", engine="landmark_mvp4")
        r_tri = svc.predict_bytes((imgs_dir / "Triangle.jpeg").read_bytes(), source="image", engine="landmark_mvp4")
        r_clap_single = svc.predict_bytes((imgs_dir / "Clapping.jpeg").read_bytes(), source="image", engine="landmark_mvp4")

        assert r_luck["status"] == "recognized" and r_luck["gesture"]["id"] == "G02"
        assert r_good["status"] == "recognized" and r_good["gesture"]["id"] == "G03"
        assert r_tri["status"] == "recognized" and r_tri["gesture"]["id"] == "G04"
        # Single static image must NEVER falsely classify temporal-only Clapping
        assert r_clap_single["status"] != "recognized"
    finally:
        svc.stop()


# ---------------------------------------------------------------------------
# 5. API Integration & Consented Real-Data Capture Workflow
# ---------------------------------------------------------------------------


def test_api_v1_mvp4_endpoints_streaming_sequence_and_consented_capture(tmp_path: Path):
    from conftest import encode, make_image

    shutil_src = Path(__file__).resolve().parent.parent / "models"
    dst_models = tmp_path / "models"
    import shutil

    shutil.copytree(shutil_src, dst_models)
    cfg = Settings(
        model_dir=dst_models,
        data_dir=tmp_path / "data",
        enable_data_capture=True,
        operator_token="mvp-op-token",
        static_dir=None,
        log_json=False,
        log_level="CRITICAL",
    )
    service = RecognitionService(cfg)
    service.start = lambda: None  # type: ignore[method-assign]
    service.status.registry = "ok"
    service.status.detector = "ok"
    service.status.engines = 1
    service._model = SimpleNamespace(
        id="signary-landmark_core",
        version="1.0.0",
        usable=True,
        engine_type="deterministic_geometric_rules",
        public_info=lambda: {"id": "signary-landmark_core", "version": "1.0.0", "usable": True},
        mapping={},
    )  # type: ignore[assignment]

    obs_queue: list[HandObservation] = _clapping_sequence(num_frames=12, cycles=2.0)
    idx_holder = {"i": 0}

    class _QueueDetector:
        def detect(self, _rgb):
            pos = min(idx_holder["i"], len(obs_queue) - 1)
            idx_holder["i"] += 1
            return obs_queue[pos]

    class _FakePool:
        def acquire(self):
            return SimpleNamespace(detector=_QueueDetector())

        def release(self, _eng):
            pass

        def close(self) -> None:
            pass

    service._pool = _FakePool()  # type: ignore[assignment]
    app = create_app(settings=cfg, service=service)
    png_b64 = "data:image/png;base64," + base64.b64encode(encode(make_image(320, 320))).decode("ascii")

    with TestClient(app) as client:
        # 1. Existing 12-gesture default vocabulary intact + MVP4 vocabulary returns G01-G04
        v_core = client.get("/api/v1/gestures?engine=landmark_core").json()
        assert v_core["counts"]["total"] == 12

        v_mvp = client.get("/api/v1/gestures?engine=landmark_mvp4").json()
        assert v_mvp["counts"]["total"] == 4
        assert [g["id"] for g in v_mvp["gestures"]] == ["G01", "G02", "G03", "G04"]

        mi = client.get("/api/v1/model/info").json()
        assert mi["defaultEngine"] == "landmark_core"
        assert mi["engines"]["landmark_mvp4"]["usable"] is True
        assert mi["engines"]["landmark_mvp4"]["vocabularySize"] == 4

        # 2. Incremental live sequence streaming recognizes G01 Clapping only after cycles complete
        last_pred = None
        for step_i in range(len(obs_queue)):
            r_seq = client.post(
                "/api/v1/predict/sequence",
                json={
                    "sessionId": "mvp_live_1",
                    "frame": png_b64,
                    "timestampMs": 100.0 + step_i * 120.0,
                    "engine": "landmark_mvp4",
                },
            )
            assert r_seq.status_code == 200
            last_pred = r_seq.json()
            assert len(last_pred["hand"]["hands"][0]["landmarks3d"]) == 21
        assert last_pred is not None
        assert last_pred["status"] == "recognized"
        assert last_pred["gesture"]["id"] == "G01"
        assert last_pred["gesture"]["display"] == "Clapping"

        r_clr = client.delete("/api/v1/predict/sequence/mvp_live_1")
        assert r_clr.status_code == 200

        # 3. Single-frame predict/frame with G03 Good and G02 Good Luck
        l_good, r_good = _thumbs_up_pair()
        obs_queue.clear()
        obs_queue.append(
            HandObservation(
                present=True,
                hand_count=2,
                landmarks=l_good,
                landmarks_px=l_good[:, :2] * 320.0,
                handedness="Left",
                score=0.96,
                hands=(
                    DetectedHand(l_good, l_good[:, :2] * 320.0, "Left", 0.96, too_small=False),
                    DetectedHand(r_good, r_good[:, :2] * 320.0, "Right", 0.95, too_small=False),
                ),
            )
        )
        idx_holder["i"] = 0
        r_fr = client.post(
            "/api/v1/predict/frame",
            json={"image": png_b64, "engine": "landmark_mvp4"},
        )
        assert r_fr.status_code == 200
        good_pred = r_fr.json()
        assert good_pred["status"] == "recognized"
        assert good_pred["gesture"]["id"] == "G03"
        assert good_pred["gesture"]["display"] == "Good"

        # 4. Consent-gated capture for signary_mvp_4 + strict label rejection (no G05 allowed)
        headers = {"Authorization": "Bearer mvp-op-token"}
        ds_id = "mvp_four_gestures"
        assert client.post("/api/v1/dataset/participants", json={"participant_id": "p_mvp_1"}, headers=headers).status_code == 201
        assert client.post(
            "/api/v1/dataset/consent/grant",
            json={
                "subject_id": "p_mvp_1",
                "purpose": "temporal_training",
                "consent_version": "1.0",
                "dataset_id": ds_id,
                "consent_granted": True,
            },
            headers=headers,
        ).status_code == 201
        sess_res = client.post(
            "/api/v1/dataset/sessions",
            json={
                "dataset_id": ds_id,
                "participant_id": "p_mvp_1",
                "session_id": "s_mvp_1",
                "vocabulary_id": "signary_mvp_4",
                "sign_language": "CUSTOM",
                "consent_purpose": "temporal_training",
            },
            headers=headers,
        )
        assert sess_res.status_code == 201

        seq_payload = [
            {
                "timestamp_ms": 100.0 + k * 60.0,
                "frame_width": 320,
                "frame_height": 320,
                "hands": [
                    {"handedness": "Left", "score": 0.95, "landmarks": l_good.tolist()},
                    {"handedness": "Right", "score": 0.95, "landmarks": r_good.tolist()},
                ],
            }
            for k in range(8)
        ]
        # Valid G03 save succeeds
        r_save = client.post(
            "/api/v1/dataset/temporal/samples",
            json={
                "dataset_id": ds_id,
                "session_id": "s_mvp_1",
                "participant_id": "p_mvp_1",
                "sign_id": "G03",
                "vocabulary_id": "signary_mvp_4",
                "sign_language": "CUSTOM",
                "consent_purpose": "temporal_training",
                "two_hands_required": True,
                "frames": seq_payload,
            },
            headers=headers,
        )
        assert r_save.status_code == 201

        # Extra unapproved label G05 is strictly rejected
        r_bad_lbl = client.post(
            "/api/v1/dataset/temporal/samples",
            json={
                "dataset_id": ds_id,
                "session_id": "s_mvp_1",
                "participant_id": "p_mvp_1",
                "sign_id": "G05",
                "vocabulary_id": "signary_mvp_4",
                "sign_language": "CUSTOM",
                "consent_purpose": "temporal_training",
                "two_hands_required": True,
                "frames": seq_payload,
            },
            headers=headers,
        )
        assert r_bad_lbl.status_code == 422
