"""Mission 10 engineering remediation and recognition integrity regression tests."""

from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.dataset.quality import validate_temporal_sample
from app.dataset.temporal_store import HumanTemporalDatasetStore
from app.main import create_app
from app.vision.landmark_classifier import LandmarkCoreClassifier
from app.vision.landmark_features import (
    LandmarkValidationError,
    extract_landmark_features,
)
from app.vision.hand_detector import DetectedHand
from app.vision.temporal_features import (
    TemporalFrameSample,
    extract_window_kinematics,
)
from training.train_temporal import (
    _build_stationary_ood_windows,
    _build_unsupported_ood_windows,
)


def _make_hand_landmarks(
    *,
    curl_index: bool = False,
    curl_middle: bool = False,
    curl_ring: bool = False,
    curl_pinky: bool = False,
    curl_thumb: bool = False,
    x_offset: float = 0.0,
    y_offset: float = 0.0,
    z_offset: float = 0.0,
) -> np.ndarray:
    pts = np.zeros((21, 3), dtype=np.float32)
    pts[0] = [0.50 + x_offset, 0.72 + y_offset, 0.02 + z_offset]
    pts[1] = [0.44 + x_offset, 0.65 + y_offset, 0.01 + z_offset]
    pts[2] = [0.41 + x_offset, 0.58 + y_offset, 0.0 + z_offset]
    if curl_thumb:
        pts[3] = [0.46 + x_offset, 0.56 + y_offset, -0.02 + z_offset]
        pts[4] = [0.51 + x_offset, 0.58 + y_offset, -0.03 + z_offset]
    else:
        pts[3] = [0.38 + x_offset, 0.51 + y_offset, -0.01 + z_offset]
        pts[4] = [0.35 + x_offset, 0.45 + y_offset, -0.02 + z_offset]

    fingers = [
        (5, 0.45, curl_index),
        (9, 0.50, curl_middle),
        (13, 0.54, curl_ring),
        (17, 0.58, curl_pinky),
    ]
    for mcp, base_x, curled in fingers:
        pts[mcp] = [base_x + x_offset, 0.52 + y_offset, 0.0 + z_offset]
        if curled:
            pts[mcp + 1] = [base_x + x_offset, 0.48 + y_offset, -0.03 + z_offset]
            pts[mcp + 2] = [base_x + x_offset, 0.55 + y_offset, -0.05 + z_offset]
            pts[mcp + 3] = [base_x + x_offset, 0.60 + y_offset, -0.03 + z_offset]
        else:
            pts[mcp + 1] = [base_x + x_offset, 0.41 + y_offset, -0.01 + z_offset]
            pts[mcp + 2] = [base_x + x_offset, 0.33 + y_offset, -0.01 + z_offset]
            pts[mcp + 3] = [base_x + x_offset, 0.25 + y_offset, -0.02 + z_offset]
    return pts


def test_rec01_consistent_probability_margin_and_raw_margin() -> None:
    clf = LandmarkCoreClassifier()
    # Accepted open palm
    open_feats = extract_landmark_features(_make_hand_landmarks(), handedness="Right")
    accepted = clf.predict(open_feats)
    assert not accepted.rejected
    assert accepted.gesture_id == "open_palm"
    assert accepted.raw_margin is not None
    assert accepted.margin >= 0.0
    assert accepted.margin != accepted.raw_margin

    # Rejected low confidence (high min_confidence threshold)
    low_conf = clf.predict(open_feats, min_confidence=0.999)
    assert low_conf.rejected
    assert low_conf.rejection_reason == "unsupported_or_low_confidence"
    assert low_conf.margin == accepted.margin
    assert low_conf.raw_margin == accepted.raw_margin

    # Rejected ambiguous margin (high min_margin threshold)
    ambig = clf.predict(open_feats, min_confidence=0.1, min_margin=0.999)
    assert ambig.rejected
    assert ambig.rejection_reason == "ambiguous_margin"
    assert ambig.margin == accepted.margin
    assert ambig.raw_margin == accepted.raw_margin


def test_rec02_degenerate_landmarks_rejected_while_valid_fist_accepted() -> None:
    # Valid closed fist should still pass anatomical validation
    valid_fist = _make_hand_landmarks(
        curl_thumb=True,
        curl_index=True,
        curl_middle=True,
        curl_ring=True,
        curl_pinky=True,
    )
    feats = extract_landmark_features(valid_fist, handedness="Right")
    out = LandmarkCoreClassifier().predict(feats)
    assert not out.rejected
    assert out.gesture_id == "closed_fist"

    # Collapsed fingers onto MCPs must be rejected instead of classifying as closed_fist
    collapsed = valid_fist.copy()
    for mcp in (5, 9, 13, 17):
        collapsed[mcp + 1] = collapsed[mcp]
        collapsed[mcp + 2] = collapsed[mcp]
        collapsed[mcp + 3] = collapsed[mcp]
    with pytest.raises(LandmarkValidationError, match="bone-chain|collapsed"):
        extract_landmark_features(collapsed, handedness="Right")

    # Exploded malformed joint must be rejected
    exploded = valid_fist.copy()
    exploded[8] = [0.50, -0.35, 0.0]
    with pytest.raises(LandmarkValidationError, match="bone-chain|implausible"):
        extract_landmark_features(exploded, handedness="Right")


def test_rec03_isolated_jitter_spikes_do_not_bridge_into_motion_span() -> None:
    base = _make_hand_landmarks()
    frames: list[TemporalFrameSample] = []
    for i in range(12):
        # Two isolated single-frame jitter spikes at i=1 and i=9 separated by stillness
        dx = 0.06 if i in (1, 9) else 0.0
        pts = base.copy()
        pts[:, 0] += dx
        frames.append(
            TemporalFrameSample(
                timestamp_ms=float(i * 60),
                frame_width=640,
                frame_height=480,
                hands=(
                    DetectedHand(
                        landmarks=pts,
                        landmarks_px=pts[:, :2] * np.array([640.0, 480.0], dtype=np.float32),
                        handedness="Right",
                        score=0.95,
                        bbox_px=(180, 90, 420, 390),
                        too_small=False,
                    ),
                ),
            )
        )
    kin = extract_window_kinematics(frames)
    assert kin.active_frame_count == 0
    assert kin.onset_frame_index is None


def test_rec04_left_handed_signing_with_stationary_right_hand() -> None:
    right_static = _make_hand_landmarks(x_offset=0.18)
    frames: list[TemporalFrameSample] = []
    for i in range(10):
        left_pts = _make_hand_landmarks(x_offset=-0.18 + i * 0.025, y_offset=-i * 0.01)
        frames.append(
            TemporalFrameSample(
                timestamp_ms=float(i * 60),
                frame_width=640,
                frame_height=480,
                hands=(
                    DetectedHand(
                        landmarks=right_static,
                        landmarks_px=right_static[:, :2] * np.array([640.0, 480.0], dtype=np.float32),
                        handedness="Right",
                        score=0.95,
                        bbox_px=(280, 90, 520, 390),
                        too_small=False,
                    ),
                    DetectedHand(
                        landmarks=left_pts,
                        landmarks_px=left_pts[:, :2] * np.array([640.0, 480.0], dtype=np.float32),
                        handedness="Left",
                        score=0.94,
                        bbox_px=(80, 90, 320, 390),
                        too_small=False,
                    ),
                ),
            )
        )
    kin = extract_window_kinematics(frames)
    assert kin.primary_handedness == "Left"
    assert kin.active_frame_count >= 4


def test_rec05_realistic_stationary_and_unsupported_ood_windows() -> None:
    stat = _build_stationary_ood_windows(count=4)
    unsup = _build_unsupported_ood_windows(count=4)
    assert len(stat) == 4
    assert len(unsup) == 4
    assert all(w.active_frame_count == 0 for w in stat)
    assert all(w.primary_speed_rms > 0.0 for w in unsup)


def test_arc01_two_hand_depth_and_timestamp_validation(tmp_path) -> None:
    left_pts = _make_hand_landmarks(x_offset=-0.15, z_offset=-0.04)
    right_pts = _make_hand_landmarks(x_offset=0.15, z_offset=0.03)
    frames = []
    for i in range(8):
        hands = []
        if i != 3:  # temporary one-hand dropout on frame 3
            hands.append({"handedness": "Left", "score": 0.94, "landmarks": left_pts.tolist()})
        if i not in (3, 4):  # both hands disappear on frame 3, right missing on frame 4
            hands.append({"handedness": "Right", "score": 0.95, "landmarks": right_pts.tolist()})
        frames.append(
            {
                "timestamp_ms": 100.0 + i * 50.0,
                "frame_width": 640,
                "frame_height": 480,
                "hands": hands,
                "pose": None,
                "non_manual": None,
            }
        )
    norm_frames, _ = HumanTemporalDatasetStore._normalize_frame_payload(frames)
    assert len(norm_frames[0]["hands"]) == 2
    assert norm_frames[0]["hands"][0]["handedness"] == "Left"
    assert abs(norm_frames[0]["hands"][0]["landmarks"][0][2] - float(left_pts[0, 2])) < 1e-5
    assert len(norm_frames[3]["hands"]) == 0
    assert len(norm_frames[4]["hands"]) == 1

    # Non-monotonic timestamps must fail technical quality checks
    bad_frames = [dict(f) for f in norm_frames]
    bad_frames[5] = {**bad_frames[5], "timestamp_ms": bad_frames[4]["timestamp_ms"]}
    q_res = validate_temporal_sample(
        frames=bad_frames,
        sample_id="sample_bad_ts",
        sequence_hash="hash_bad_ts",
        existing_sample_ids=set(),
        existing_sequence_hashes=set(),
        vocab_info={"spec_requires_two_hands": True},
        consent_ref={"status": "granted", "consent_id": "c1"},
        session_record={"session_id": "s1"},
        participant_id="p_001",
        two_hands_required=True,
    )
    assert not q_res.technically_valid
    assert any(issue.code == "non_monotonic_timestamps" for issue in q_res.issues)


def test_arc06_gestures_landmark_ml_supported() -> None:
    app = create_app()
    client = TestClient(app)
    resp = client.get("/api/v1/gestures", params={"engine": "landmark_ml"})
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["engine"] == "landmark_ml"
    assert payload["scope"]["calibrated"] is False
